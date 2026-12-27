"""
fsm_log.py — Event-log persistente delle transizioni FSM.

Sostituisce la query InfluxDB usata da /api/fsm: le transizioni sono eventi
sparsi (decine al giorno), ma venivano ricostruite con aggregateWindow a
bucket da 1 secondo su 7 giorni (~600k bucket) ad ogni richiesta — e la UI
richiedeva l'endpoint ogni 7s con il tab System aperto. Qui le transizioni
vengono registrate al momento in cui avvengono (enter_state) e servite da
un log JSON in memoria: costo per richiesta ~zero.

Il DB resta la fonte per l'export CSV (enter_state continua a scrivere la
measure fsm_state); questo log serve solo la tabella "FSM history" della UI.

Formato file (config/fsm_history.json):
  {"events": [[ts_ms, "IDLE"], [ts_ms, "IRRIGATING"], ...]}
"""
import os
import threading

import config_manager

RETENTION_DAYS = 30
_RETENTION_MS = RETENTION_DAYS * 86_400_000

_lock = threading.Lock()
_path = None
_events = []        # [[ts_ms, state_name], ...] ordinati per ts crescente


def init(path):
    """Carica il log da disco. File assente → log vuoto, illeggibile → messo da parte."""
    global _path, _events
    _path = path
    try:
        evs = config_manager.read_json(path).get("events", [])
        # [ts, stato] o [ts, stato, dettaglio]: il dettaglio (pH|EC sui DOSING)
        # c'è solo dagli eventi registrati dopo il 24/09/2026.
        _events = [[int(e[0]), str(e[1])] + ([str(e[2])] if len(e) == 3 else [])
                   for e in evs if isinstance(e, (list, tuple)) and len(e) in (2, 3)]
        _events.sort(key=lambda e: e[0])
        print(f"[FSM][LOG] caricate {len(_events)} transizioni da {os.path.basename(path)}")
    except (ValueError, TypeError) as e:
        config_manager.set_aside(path, e)


def _save_unlocked():
    try:
        config_manager.save_config({"events": _events}, _path, indent=None)
    except (OSError, TypeError) as e:
        print(f"[FSM][LOG] save fail: {e}")


def _prune_unlocked(now_ms):
    cutoff = now_ms - _RETENTION_MS
    # L'ultimo evento non si elimina mai: definisce lo stato corrente.
    while len(_events) > 1 and _events[0][0] < cutoff:
        _events.pop(0)


def record(state_name, ts_ms, detail=None):
    """Registra una transizione (chiamata da enter_state e al boot). detail: per
    DOSING quale correzione (pH|EC), così i marcatori sui grafici sanno la pompa
    anche se il ciclo viene interrotto e non arriva mai nel dose_log."""
    with _lock:
        if _path is None:
            return
        _events.append([int(ts_ms), str(state_name)] + ([str(detail)] if detail else []))
        _prune_unlocked(int(ts_ms))
        _save_unlocked()


def history(days, now_ms):
    """Lista cronologica di {ts, state, duration_min} per gli ultimi `days`
    giorni. La durata dell'ultimo evento (stato corrente) arriva fino ad ora."""
    start_ms = now_ms - days * 86_400_000
    with _lock:
        evs = list(_events)
    out = []
    for i, e in enumerate(evs):
        ts, name = e[0], e[1]
        if ts < start_ms:
            continue
        nxt = evs[i + 1][0] if i + 1 < len(evs) else now_ms
        out.append({
            "ts": ts,
            "state": name,
            "detail": e[2] if len(e) == 3 else None,
            "duration_min": round((nxt - ts) / 60000, 2),
        })
    return out


def dosing_state():
    """(ts_ms dell'ultimo DOSING o None, numero di DOSING dopo l'ultima IRRIGATING).

    Serve al boot: pausa tra le dosi e tentativi stanno in memoria e un riavvio li
    azzerava. ponytail: conta anche le dosi manuali, che in memoria non sono
    tentativi; il limite è dosare meno fino alla prossima irrigazione.
    """
    with _lock:
        evs = list(_events)
    last = next((e[0] for e in reversed(evs) if e[1] == "DOSING"), None)
    attempts = 0
    for e in reversed(evs):
        if e[1] == "IRRIGATING":
            break
        attempts += e[1] == "DOSING"
    return last, attempts


def irrigations_done(since_ms):
    """ts delle irrigazioni arrivate in fondo (IRRIGATING → DRAINING) da since_ms.

    Serve al boot: le ore già irrigate stavano solo in memoria e a ogni riavvio si
    irrigava di nuovo (fino a 6 volte nella stessa ora il 05/12/2026). Un'irrigazione
    interrotta dal riavvio non conta: si rifà."""
    with _lock:
        evs = list(_events)
    return [a[0] for a, b in zip(evs, evs[1:])
            if a[0] >= since_ms and a[1] == "IRRIGATING" and b[1] == "DRAINING"]


def _demo():
    """Self-check: `python3 fsm_log.py`."""
    assert dosing_state() == (None, 0)
    _events[:] = [[1, "DOSING"], [2, "IRRIGATING"], [3, "DOSING", "EC"], [4, "MIXING"],
                  [5, "DOSING", "pH"], [6, "IDLE"]]
    assert dosing_state() == (5, 2)
    _events.append([7, "IRRIGATING"])
    assert dosing_state() == (5, 0)
    # 2 interrotta (segue DOSING), 7 e 9 finite; since taglia le più vecchie
    _events.extend([[8, "DRAINING"], [9, "IRRIGATING"], [10, "DRAINING"]])
    assert irrigations_done(0) == [7, 9] and irrigations_done(8) == [9]
    print("fsm_log self-check OK")


if __name__ == "__main__":
    _demo()
