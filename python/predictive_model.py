"""
predictive_model.py — Modello predittivo consumi liquidi (Fase 2).

Implementa la sezione E del documento LIQUIDI_DESIGN.md.

Algoritmi (deliberatamente semplici, spiegabili, senza ML pesante):

1. **Consumo medio giornaliero** — somma di `dispense_ml_<bid>` aggregata 1d
   sugli ultimi N giorni, divisa per N. (Già usato da
   `liquids_manager.estimate_autonomy_days`; qui esponiamo la serie completa.)

2. **Regressione lineare semplice**
   y = a + b·x dove x = indice giorno (0..N-1), y = ml/giorno.
   Stima per i prossimi `k` giorni: somma di `a + b·(x_i)` per i in [N..N+k-1].
   Banda di incertezza = ±2σ residui.

3. **Detection anomalia (z-score)**
   z = (consumo_oggi − μ_7d) / σ_7d.
   Se z > 2.5 → flag "consumo anomalo" (perdite, sovradosaggio…).

4. **Efficacia dose**
   ΔpH (o ΔEC) medio per ml dosato, dai cicli di dose_log (pompa + ml per
   ciclo) negli ultimi N giorni. Restituisce
   il coefficiente correttivo `k_ph_per_ml` / `k_ec_per_ml` empirico,
   utile a calibrare il guadagno del PID (sezione J Step 2 del doc).

5. **Consumo per litro irrigato**
   ml_per_L_acqua = dispense_totali / L_irrigati
   Usa la measure `tank_irrigated_L` (introdotta in Fase 2).

Non scriviamo nulla nel DB qui — sola lettura (l'efficacia legge dose_log). Il caching opzionale
`consumption_forecast_cache` può essere fatto a livello chiamante.
"""

from __future__ import annotations

import datetime
import math
import statistics
import time
from typing import Optional
from zoneinfo import ZoneInfo

import dose_log

# Riferimento al TimeSeriesStore (iniettato da main.py)
_db = None
# Timezone per "oggi" (sovrascritta da main.py con quella del config)
tz = ZoneInfo("Europe/Rome")


def init(db) -> None:
    """Aggancia il TimeSeriesStore InfluxDB."""
    global _db
    _db = db


# ============================================================================
# Helpers
# ============================================================================

def _ts_to_ms(ts) -> Optional[int]:
    """Normalizza il timestamp ritornato da read_samples in epoch-ms (int).

    Il MockTimeSeriesStore (SIM) ritorna già int ms, ma il TimeSeriesStore
    reale (InfluxDB App Lab) ritorna stringhe ISO-8601 (es. '2025-06-07T..Z').
    Senza questa normalizzazione `int(ts)` sollevava ValueError in produzione,
    rompendo forecast/autonomia/anomalie/efficacia. Ritorna None se non parsabile
    (il campione viene scartato dal chiamante)."""
    if isinstance(ts, bool):
        return None
    if isinstance(ts, (int, float)):
        return int(ts)
    if isinstance(ts, str):
        s = ts.strip()
        if s.isdigit():
            return int(s)
        try:
            return int(datetime.datetime.fromisoformat(
                s.replace("Z", "+00:00")).timestamp() * 1000)
        except ValueError:
            return None
    return None

def _read_daily_sum(measure: str, days: int) -> list:
    """Legge `measure` aggregata in finestre da 1 giorno, somma. Ritorna
    una lista [(ts_ms, value), ...] in ordine crescente, con value > 0 solo."""
    if _db is None:
        return []
    try:
        rows = _db.read_samples(
            measure=measure,
            start_from=f"-{int(days)}d",
            aggr_window="1d",
            aggr_func="sum",
            limit=int(days) + 5,
        ) or []
    except Exception as e:  # noqa: BLE001
        print(f"[FORECAST] read {measure} fail: {e}")
        return []
    out = []
    for s in rows:
        # s = (idx, ts, value)
        if len(s) < 3:
            continue
        ts, val = s[1], s[2]
        if val is None or (isinstance(val, float) and math.isnan(val)):
            continue
        if val < 0:
            continue
        ts_ms = _ts_to_ms(ts)
        if ts_ms is None:
            continue
        out.append((ts_ms, float(val)))
    return out


def _linear_regression(daily_values: list) -> Optional[dict]:
    """Regressione lineare OLS su (x=indice, y=valore).

    Returns dict con a (intercetta), b (slope), sigma (deviazione std residui),
    r2 (coefficiente determinazione). None se < 3 punti."""
    n = len(daily_values)
    if n < 3:
        return None
    xs = list(range(n))
    ys = list(daily_values)
    mean_x = sum(xs) / n
    mean_y = sum(ys) / n
    num = sum((xs[i] - mean_x) * (ys[i] - mean_y) for i in range(n))
    den = sum((xs[i] - mean_x) ** 2 for i in range(n))
    if den == 0:
        return {"a": mean_y, "b": 0.0, "sigma": 0.0, "r2": 1.0}
    b = num / den
    a = mean_y - b * mean_x
    # Residui
    residuals = [ys[i] - (a + b * xs[i]) for i in range(n)]
    sigma = (sum(r * r for r in residuals) / max(1, n - 2)) ** 0.5
    # R^2
    ss_tot = sum((y - mean_y) ** 2 for y in ys)
    ss_res = sum(r * r for r in residuals)
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else 0.0
    return {"a": a, "b": b, "sigma": sigma, "r2": r2}


# ============================================================================
# Pubblico
# ============================================================================

def consumption_series(bottle_id: str, days: int = 30) -> dict:
    """Serie temporale consumi giornalieri + forecast lineare.

    Args:
        bottle_id: "ph_down" | "nutrients"
        days: finestra storica giorni.

    Returns:
        {
          "bottle_id": ...,
          "history": [{"ts": ms, "ml": ...}],
          "avg_ml_per_day": float | None,
          "regression": {"a": ..., "b": ..., "sigma": ..., "r2": ...} | None,
          "forecast": [{"day_offset": i, "ml": expected, "ml_low": ..., "ml_high": ...}],
          "samples": N,
        }
    """
    days = max(2, min(int(days), 365))
    rows = _read_daily_sum(f"dispense_ml_{bottle_id}", days)
    history = [{"ts": ts, "ml": round(ml, 2)} for ts, ml in rows]
    daily_vals = [ml for _, ml in rows]
    out = {
        "bottle_id": bottle_id,
        "history": history,
        "avg_ml_per_day": None,
        "regression": None,
        "forecast": [],
        "samples": len(daily_vals),
    }
    if not daily_vals:
        return out
    out["avg_ml_per_day"] = round(sum(daily_vals) / len(daily_vals), 2)
    reg = _linear_regression(daily_vals)
    if reg is None:
        return out
    out["regression"] = {
        "a": round(reg["a"], 4),
        "b": round(reg["b"], 4),
        "sigma": round(reg["sigma"], 4),
        "r2": round(reg["r2"], 4),
    }
    n = len(daily_vals)
    forecast_days = 7
    forecast = []
    for k in range(1, forecast_days + 1):
        x_i = n - 1 + k
        y = reg["a"] + reg["b"] * x_i
        band = 2.0 * reg["sigma"]
        forecast.append({
            "day_offset": k,
            "ml": round(max(0.0, y), 2),
            "ml_low": round(max(0.0, y - band), 2),
            "ml_high": round(max(0.0, y + band), 2),
        })
    out["forecast"] = forecast
    return out


def estimate_autonomy(bottle_id: str, current_level_ml: float,
                      days_window: int = 7) -> Optional[dict]:
    """Stima giorni residui usando la media mobile + intervallo basato su σ.

    Args:
        bottle_id: id bottiglia.
        current_level_ml: livello attuale (dal liquids_manager).
        days_window: giorni storia.

    Returns:
        dict con days_remaining / days_low / days_high, o None se dati scarsi.
    """
    if current_level_ml is None or current_level_ml <= 0:
        return None
    days_window = max(2, int(days_window))
    rows = _read_daily_sum(f"dispense_ml_{bottle_id}", days_window)
    daily = [ml for _, ml in rows]
    if not daily:
        return None
    # I giorni senza dosaggi non hanno bucket: sono consumo zero, non dati
    # mancanti. Stessa correzione già fatta in liquids_manager.estimate_autonomy_days
    # — senza, una settimana con un solo giorno di correzioni dava autonomia
    # pessimista e le due stime in UI non coincidevano.
    daily += [0.0] * (days_window - len(daily))
    avg = sum(daily) / len(daily)
    if avg <= 0:
        return None
    # Banda usando σ campionario (se >1 punto)
    if len(daily) > 1:
        sigma = statistics.pstdev(daily)
    else:
        sigma = 0.0
    days_central = current_level_ml / avg
    avg_low  = max(0.001, avg - 2 * sigma)
    avg_high = max(0.001, avg + 2 * sigma)
    days_low  = current_level_ml / avg_high   # caso "consumo alto" → meno giorni
    days_high = current_level_ml / avg_low
    return {
        "bottle_id": bottle_id,
        "current_level_ml": round(float(current_level_ml), 2),
        "avg_ml_per_day": round(avg, 2),
        "sigma_ml_per_day": round(sigma, 3),
        "days_remaining": round(days_central, 1),
        "days_low": round(days_low, 1),
        "days_high": round(days_high, 1),
        "samples_used": len(daily),
        "window_days": days_window,
    }


def _daily_by_local_date(measure: str, days: int) -> dict:
    """{data locale: somma} per gli ultimi `days` giorni, da bucket ORARI.

    I bucket da 1 giorno non dicono quale sia "oggi": InfluxDB li allinea alla
    mezzanotte UTC e li data a fine finestra, il mock SIM a metà. Da bucket
    orari (ts - 30 min cade dentro l'ora in entrambi i casi) si sbaglia al
    massimo di mezz'ora, e i giorni senza dosaggi risultano zero, non assenti."""
    if _db is None:
        return {}
    try:
        rows = _db.read_samples(measure=measure, start_from=f"-{int(days)}d",
                                aggr_window="1h", aggr_func="sum",
                                limit=int(days) * 24 + 30) or []
    except Exception as e:  # noqa: BLE001
        print(f"[FORECAST] read {measure} fail: {e}")
        return {}
    out = {}
    for s in rows:
        if len(s) < 3 or s[2] is None or (isinstance(s[2], float) and math.isnan(s[2])):
            continue
        ts_ms = _ts_to_ms(s[1])
        if ts_ms is None or s[2] < 0:
            continue
        d = datetime.datetime.fromtimestamp((ts_ms - 1_800_000) / 1000, tz).date()
        out[d] = out.get(d, 0.0) + float(s[2])
    return out


def detect_anomaly(bottle_id: str, days_window: int = 7,
                   z_threshold: float = 2.5) -> dict:
    """Detection consumo anomalo (z-score).

    Confronta il consumo di OGGI (data locale) con μ ± σ dei `days_window`
    giorni precedenti, giorni senza dosaggi inclusi come zero. Prima "oggi" era
    l'ultimo giorno CON dosaggi, anche di giorni fa: un'anomalia vecchia
    restava segnalata finché non si dosava di nuovo.
    """
    days_window = max(3, int(days_window))
    by_day = _daily_by_local_date(f"dispense_ml_{bottle_id}", days_window + 1)
    today = datetime.datetime.now(tz).date()
    today_ml = by_day.get(today, 0.0)
    baseline = [by_day.get(today - datetime.timedelta(days=i), 0.0)
                for i in range(1, days_window + 1)]
    active_days = sum(1 for v in baseline if v > 0)
    if active_days < 3:
        return {
            "bottle_id": bottle_id,
            "anomaly": False,
            "reason": "dati insufficienti",
            "samples": active_days,
        }
    mu = sum(baseline) / len(baseline)
    sigma = statistics.pstdev(baseline)
    if sigma == 0:
        return {
            "bottle_id": bottle_id,
            "anomaly": False,
            "today_ml": round(today_ml, 2),
            "mu_baseline": round(mu, 2),
            "sigma_baseline": 0.0,
            "z_score": 0.0,
            "reason": "σ baseline = 0",
        }
    z = (today_ml - mu) / sigma
    # Solo verso l'alto: oggi è un giorno PARZIALE, al mattino sarebbe sempre
    # "anomalo basso". Consumo alto (perdita, sovradosaggio) è anche l'unico
    # che serve segnalare.
    anomaly = z > float(z_threshold)
    return {
        "bottle_id": bottle_id,
        "anomaly": anomaly,
        "today_ml": round(today_ml, 2),
        "mu_baseline": round(mu, 2),
        "sigma_baseline": round(sigma, 2),
        "z_score": round(z, 2),
        "z_threshold": float(z_threshold),
        "direction": "high" if z > 0 else "low",
        "samples": active_days,
    }


def consumption_per_liter_irrigated(bottle_id: str, days: int = 30) -> dict:
    """ml di concentrato dispensato per litro di acqua irrigata, finestra N gg.

    Richiede la measure `tank_irrigated_L` (volume cumulato in L).
    Se assente, ritorna None nel campo `ml_per_l`.
    """
    days = max(1, min(int(days), 365))
    # Disp totale dal periodo
    rows_disp = _read_daily_sum(f"dispense_ml_{bottle_id}", days)
    total_ml = sum(ml for _, ml in rows_disp)
    rows_irr = _read_daily_sum("tank_irrigated_L", days)
    total_l = sum(v for _, v in rows_irr)
    out = {
        "bottle_id": bottle_id,
        "window_days": days,
        "total_dispensed_ml": round(total_ml, 2),
        "total_irrigated_l": round(total_l, 2),
        "ml_per_l": None,
        "samples_disp": len(rows_disp),
        "samples_irr": len(rows_irr),
    }
    if total_l > 0:
        out["ml_per_l"] = round(total_ml / total_l, 4)
    return out


# ============================================================================
# Efficacia dose (sezione I → /api/liquids/efficacy)
# ============================================================================

def dose_efficacy(bottle_id: str, days: int = 30) -> dict:
    """ΔpH (o ΔEC) per ml dosato — coefficiente correttivo empirico.

    Sorgente: dose_log, che per ogni ciclo completato registra pompa e ml.
    Prima si accoppiavano le serie before/after del DB — dove un ciclo EC e uno
    pH sono indistinguibili, quindi l'efficacia del pH down mescolava i cicli
    dei nutrienti — e i ml per ciclo erano stimati come media giornaliera /
    cicli al giorno. Ora: solo i cicli di QUESTA pompa, ognuno con i suoi ml.
    I cicli registrati prima di questa modifica non hanno la pompa e vengono
    esclusi (contati in `samples_unattributed`).

    Returns:
        {
          "bottle_id": ..., "window_days": N,
          "samples": cicli usati,
          "samples_unattributed": cicli senza pompa/ml (storico vecchio),
          "delta_avg": media ΔpH/ΔEC per ciclo,
          "ml_avg": ml medi per ciclo,
          "k_per_ml": effetto medio per ml, positivo se la dose funziona,
          "k_per_ml_sigma": deviazione std,
          "cycles": [{"ts", "before", "after", "delta", "ml", "k_per_ml"}, ...]
        }
    """
    if bottle_id == "ph_down":
        b_key, a_key = "ph_before", "ph_after"
        sign = -1.0   # pH down → ΔpH atteso negativo: k positivo se efficace
    elif bottle_id == "nutrients":
        b_key, a_key = "ec_before", "ec_after"
        sign = +1.0   # EC sale dopo nutrienti → ΔEC positivo
    else:
        return {"bottle_id": bottle_id, "error": "bottiglia non supportata"}

    days = max(1, min(int(days), 365))
    now_ms = int(time.time() * 1000)
    rows = dose_log.history(days=days, now_ms=now_ms)   # più recenti per primi
    unattributed = sum(1 for r in rows if r.get("pump") is None)

    cycles = []
    ks = []
    for r in reversed(rows):
        if r.get("pump") != bottle_id:
            continue
        vb, va, ml = r.get(b_key), r.get(a_key), r.get("ml")
        if vb is None or va is None or not ml or ml <= 0:
            continue
        delta = va - vb
        k = delta * sign / ml
        cycles.append({
            "ts": r["ts"],
            "before": round(vb, 3),
            "after": round(va, 3),
            "delta": round(delta, 3),
            "ml": round(ml, 3),
            "k_per_ml": round(k, 5),
        })
        if abs(k) < 5:  # filtro outlier crudo (sensore impazzito, ml ~0)
            ks.append(k)

    return {
        "bottle_id": bottle_id,
        "window_days": days,
        "samples": len(cycles),
        "samples_unattributed": unattributed,
        "delta_avg": round(statistics.fmean(c["delta"] for c in cycles), 4) if cycles else None,
        "ml_avg": round(statistics.fmean(c["ml"] for c in cycles), 3) if cycles else None,
        "k_per_ml": round(statistics.fmean(ks), 5) if ks else None,
        "k_per_ml_sigma": round(statistics.pstdev(ks), 5) if len(ks) > 1 else 0.0,
        "cycles": cycles[-50:],  # ultime 50 per non sforare payload
    }
