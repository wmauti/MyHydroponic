# forecast/ — analisi previsionale su server, board invariata

Gira **sul server GPU**, mai sulla UNO Q. Non per la RAM (pure, ma quello si
aggira): il loop Python della board e' l'heartbeat del failsafe MCU, 180 s senza
RPC e l'MCU stacca gli attuatori da solo. Qui si fanno **solo GET** verso la
board — nessun comando puo' raggiungere le pompe.

## Avvio (server GPU / ZimaOS)

```bash
docker compose build
docker compose run --rm forecast gpucheck        # 1. la GPU si vede? catena ok?
docker compose run --rm forecast collect         # 2. riempi lo store
docker compose up -d collector                   # 3. tienilo aggiornato da solo
docker compose run --rm forecast compare --models persistence,naive,timesfm
```

`gpucheck` non si limita a chiedere a torch se vede la GPU: carica il modello e
fa un forecast vero. I modi di fallire a meta' sono parecchi — ruota CPU-only
installata da pip al posto di quella CUDA, pesi non scaricabili perche' la
licenza non e' stata accettata su HF, VRAM insufficiente — e nessuno di questi
si vede da `nvidia-smi`.

Se dice `could not select device driver nvidia`, l'host usa lo stile vecchio:

```bash
docker compose -f compose.yml -f compose.gpu.yml run --rm forecast gpucheck
```

**Batch, non servizio.** A differenza di Ollama il container carica il modello,
calcola ed esce. Su una GPU condivisa e' la scelta giusta: tenere ~2 GB di VRAM
occupati h24 per un'inferenza ogni 30 minuti li toglierebbe a chi la usa davvero.
Il prezzo e' il caricamento del modello a ogni run, che a quella cadenza non conta.

Il servizio `collector` **non usa la GPU** ed e' l'unico con una scadenza: oltre
~14 giorni l'export a 1m non e' piu' richiedibile, quindi cio' che non raccogli
adesso e' perso anche se InfluxDB lo conserva. Accendilo per primo.

Senza docker, per le sole baseline (non serve torch, basta numpy):

```bash
python run.py collect && python run.py compare
```

## Comandi

| comando | cosa fa |
|---|---|
| `gpucheck` | GPU visibile + smoke test del modello fino a un forecast vero |
| `collect` | scarica dalla board e appende allo store (idempotente) |
| `stats` | copertura e buchi dello store |
| `backtest --model X` | MAE per canale a origine scorrevole |
| `compare --models a,b,c` | tabellone: chi vince su quale canale |
| `once --dry-run` | forecast + check anomalie, senza inviare alert |

## Perche' lo store locale, se TimesFM e' zero-shot

Non serve per addestrare: TimesFM e' pre-addestrato e non vuole i tuoi dati.
Serve perche' `/api/export_csv/{days}/{aggr}` restituisce **sempre gli ultimi N
giorni** e a `1m` regge fino a ~14 (oltre, `limit=20000` taglia in silenzio i
dati piu' recenti). Non esiste un endpoint con start+end: una finestra piu'
vecchia di due settimane non e' piu' richiedibile, anche se InfluxDB la conserva.
Lo store e' l'unico modo per avere una storia lunga da dare in contesto e su cui
fare backtest.

## Baseline misurate (03/09/2026, 10 giorni a 1m, orizzonte 3h × 8 origini)

| canale | persistence | seasonal-naive | migliore |
|---|---|---|---|
| `temp_c` | 0.9528 | **0.5330** | naive |
| `ec_ms` | **0.0159** | 0.1236 | persistence |
| `ph_value` | **0.0760** | 0.2340 | persistence |
| `ph_mv` | **13.5932** | 41.5474 | persistence |

Nessuna baseline vince ovunque: la temperatura ha un ciclo giornaliero netto,
EC e pH no (derivano e vengono resettati dai dosaggi). **E' questa la soglia che
TimesFM deve battere**, canale per canale — e la copertura della banda q10-q90
deve avvicinarsi all'80%, mentre le baseline stanno fra il 15% e il 99%, cioe'
sono mal calibrate in entrambe le direzioni.

## Licenza dei pesi

TimesFM **3.0** e' sotto `timesfm-non-commercial-license-v1.0`: non commerciale
e non-production. Per uso personale va bene; se il progetto viene pubblicato o
venduto serve la **2.5** (`--model timesfm25`, 200M, Apache-2.0). Per questo il
checkpoint e' un parametro e non e' cablato da nessuna parte.

## Cosa NON fa

Non tocca il PID. Il dosaggio e' controllo ad anello chiuso: un forecast dice
dove andra' il pH, non quanti ml di acido servono — quello lo dice `k_per_ml`,
che `predictive_model.dose_efficacy()` gia' stima dai dati veri.
