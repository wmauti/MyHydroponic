"""
model.py — un'unica firma di forecast, tre implementazioni intercambiabili.

L'astrazione esiste per una ragione sola: poter mettere TimesFM e una baseline
stupida sugli STESSI dati e sullo stesso orizzonte, e vedere chi vince. Senza
questo confronto non c'e' modo di sapere se mezzo miliardo di parametri sta
guadagnando qualcosa o sta solo scaldando la GPU.

Contratto comune:

    predict(context, horizon, past_cov=None, pf_cov=None) -> (point, quantiles)

      context   (V, N)      V serie target, N passi di storia
      past_cov  (P, N)      covariate note solo nel passato
      pf_cov    (F, N+H)    covariate note anche nel futuro (schedule irrigazione)
      point     (V, H)
      quantiles (V, H, 9)   quantili 0.1 … 0.9, mediana all'indice 4

Le forme sono quelle di TimesFM 3.0 (`predict_batch`), cosi' la baseline non
richiede adattatori a valle.
"""

from __future__ import annotations

import numpy as np

# TimesFM 3.0 emette 9 quantili fissi. La baseline usa gli stessi livelli per
# essere confrontabile quantile a quantile, non solo sul punto.
QUANTILE_LEVELS = np.array([0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9])
Q_MEDIAN, Q_LOW, Q_HIGH = 4, 0, 8


class SeasonalNaive:
    """"Fra 3 ore sara' come era 3 ore fa ieri." Con banda empirica.

    Non e' un uomo di paglia: su serie dominate dal ciclo giorno/notte (la
    temperatura di una vasca lo e') e' una baseline dura da battere, ed e' il
    metro con cui si giudica TimesFM. Se vince lei, il container GPU non serve.
    """

    def __init__(self, period: int = 1440):   # 1440 campioni = 24h a 1 minuto
        self.period = int(period)
        self.name = f"seasonal-naive({self.period})"

    def predict(self, context, horizon, past_cov=None, pf_cov=None):
        # Le covariate le ignora per costruzione: e' il suo bello, mostra quanto
        # si ottiene senza sapere nulla dell'impianto.
        y = np.asarray(context, dtype=np.float64)
        V, N = y.shape
        p = min(self.period, N)

        # Punto: il valore alla stessa fase del ciclo precedente. Il modulo serve
        # per orizzonti piu' lunghi del periodo (si riavvolge invece di sforare).
        idx = [-p + (h % p) for h in range(horizon)]
        point = y[:, idx]

        # Banda: quantili empirici dell'errore storico a lag p, cioe' "di quanto
        # sbaglia di solito questa regola su questa serie". Niente ipotesi di
        # gaussianita': la distribuzione la si prende com'e'.
        quant = np.empty((V, horizon, len(QUANTILE_LEVELS)))
        for v in range(V):
            resid = y[v, p:] - y[v, :-p] if N > p else np.zeros(1)
            offs = np.quantile(resid, QUANTILE_LEVELS)
            quant[v] = point[v][:, None] + offs[None, :]
        return point, quant


class Persistence:
    """"Restera' com'e' adesso." Il pavimento: qualsiasi modello utile la batte."""

    name = "persistence"

    def predict(self, context, horizon, past_cov=None, pf_cov=None):
        y = np.asarray(context, dtype=np.float64)
        V, N = y.shape
        point = np.repeat(y[:, -1:], horizon, axis=1)
        quant = np.empty((V, horizon, len(QUANTILE_LEVELS)))
        for v in range(V):
            d = np.diff(y[v]) if N > 1 else np.zeros(1)
            # L'incertezza di un random walk cresce come √h, non resta piatta.
            step = np.quantile(d, QUANTILE_LEVELS)
            growth = np.sqrt(np.arange(1, horizon + 1))[:, None]
            quant[v] = point[v][:, None] + step[None, :] * growth
        return point, quant


class TimesFM:
    """Adapter su `timesfm3.TimesFM3Evaluator.predict_batch`.

    Import pigro: il modulo si carica anche dove torch non c'e' (es. il portatile),
    cosi' baseline e backtest restano eseguibili senza GPU. Il checkpoint e' un
    parametro e non e' cablato perche' i pesi 3.0 sono sotto licenza
    NON COMMERCIALE / non-production: per un uso pubblicato serve la 2.5, Apache-2.0.
    """

    def __init__(self, checkpoint="google/timesfm-3.0-pytorch",
                 device="cuda", batch_size=32, max_context=16384):
        self.checkpoint, self.device = checkpoint, device
        self.batch_size, self.max_context = batch_size, int(max_context)
        self.name = f"timesfm({checkpoint.split('/')[-1]})"
        self._fc = None

    def _model(self):
        if self._fc is None:
            try:
                from timesfm3 import ModelConfig, TimesFM3Evaluator   # noqa: PLC0415
            except ImportError as e:
                raise SystemExit(
                    "timesfm non installato: questo modello gira nel container.\n"
                    "  docker compose run --rm forecast gpucheck\n"
                    "Fuori dal container restano le baseline: --model naive | persistence"
                ) from e
            self._fc = TimesFM3Evaluator(ModelConfig(
                checkpoint_path=self.checkpoint,
                per_core_batch_size=self.batch_size,
                device=self.device,
            ))
        return self._fc

    def predict(self, context, horizon, past_cov=None, pf_cov=None):
        y = np.asarray(context, dtype=np.float32)
        n = min(y.shape[1], self.max_context)
        y = y[:, -n:]

        kw = {}
        if past_cov is not None:
            kw["past_only_covariates"] = [np.asarray(past_cov, np.float32)[:, -n:]]
        if pf_cov is not None:
            # Le past-and-future coprono contesto + orizzonte: si taglia dalla
            # coda tenendo l'orizzonte, non dalla testa.
            pf = np.asarray(pf_cov, np.float32)
            kw["past_future_covariates"] = [pf[:, -(n + horizon):]]

        out = list(self._model().predict_batch(
            contexts=[y], horizon=horizon,
            return_quantiles=True, use_symmetric_averaging=False, **kw))[0]
        return np.asarray(out.forecast), np.asarray(out.quantiles)


def build(name: str, period: int = 1440, **kw):
    """Fabbrica per la CLI: 'naive' | 'persistence' | 'timesfm' | 'timesfm25'."""
    if name == "naive":
        return SeasonalNaive(period)
    if name == "persistence":
        return Persistence()
    if name == "timesfm":
        return TimesFM(**kw)
    if name == "timesfm25":
        return TimesFM(checkpoint="google/timesfm-2.5-200m-pytorch", **kw)
    raise ValueError(f"modello sconosciuto: {name}")


def _self_check():
    """Check minimo: la baseline deve ricostruire una sinusoide periodica quasi
    esattamente, e i quantili devono essere ordinati. Se questo si rompe, i MAE
    del backtest sono spazzatura e non se ne accorgerebbe nessuno."""
    n, p = 5000, 1440
    t = np.arange(n)
    y = np.vstack([np.sin(2 * np.pi * t / p), 10 + 0.5 * np.cos(2 * np.pi * t / p)])

    point, quant = SeasonalNaive(p).predict(y, horizon=120)
    assert point.shape == (2, 120), point.shape
    assert quant.shape == (2, 120, 9), quant.shape
    # Segnale esattamente periodico → il naive e' quasi perfetto.
    truth = np.vstack([np.sin(2 * np.pi * np.arange(n, n + 120) / p),
                       10 + 0.5 * np.cos(2 * np.pi * np.arange(n, n + 120) / p)])
    assert np.abs(point - truth).max() < 1e-6, np.abs(point - truth).max()
    # Quantili monotoni su ogni (serie, passo).
    assert (np.diff(quant, axis=2) >= -1e-9).all(), "quantili non ordinati"

    pt2, q2 = Persistence().predict(y, horizon=10)
    assert pt2.shape == (2, 10) and q2.shape == (2, 10, 9)
    assert np.allclose(pt2, y[:, -1:], atol=0), "persistence non tiene l'ultimo valore"
    # La banda deve allargarsi con l'orizzonte, non restare piatta.
    w = q2[:, :, Q_HIGH] - q2[:, :, Q_LOW]
    assert (w[:, -1] >= w[:, 0]).all(), "banda della persistence non cresce"

    # Orizzonte piu' lungo del periodo: si riavvolge invece di sforare l'indice.
    assert SeasonalNaive(100).predict(y, horizon=250)[0].shape == (2, 250)
    print("model.py: self-check ok")


if __name__ == "__main__":
    _self_check()
