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
  {"backfilled": bool, "events": [[ts_ms, "IDLE"], [ts_ms, "IRRIGATING"], ...]}
"""
import json
import os
import threading

RETENTION_DAYS = 30
_RETENTION_MS = RETENTION_DAYS * 86_400_000

_lock = threading.Lock()
_path = None
_events = []        # [[ts_ms, state_name], ...] ordinati per ts crescente
_backfilled = False  # True dopo l'import una tantum dello storico dal DB


def init(path):
    """Carica il log da disco. File assente o corrotto → log vuoto."""
    global _path, _events, _backfilled
    _path = path
    try:
        with open(path, "r") as f:
            data = json.load(f)
        evs = data.get("events", [])
        if isinstance(evs, list):
            # [ts, stato] o [ts, stato, dettaglio]: il dettaglio (pH|EC sui DOSING)
            # c'è solo dagli eventi registrati dopo il 24/09/2026.
            _events = [[int(e[0]), str(e[1])] + ([str(e[2])] if len(e) == 3 else [])
                       for e in evs if isinstance(e, (list, tuple)) and len(e) in (2, 3)]
            _events.sort(key=lambda e: e[0])
        _backfilled = bool(data.get("backfilled"))
        print(f"[FSM][LOG] caricate {len(_events)} transizioni da {os.path.basename(path)}")
    except FileNotFoundError:
        pass
    except (OSError, json.JSONDecodeError, ValueError, TypeError) as e:
        print(f"[FSM][LOG] load fail ({e}): riparto con log vuoto")
        _events = []
        _backfilled = False


def _save_unlocked():
    # audit H4/M1: scrittura atomica — scrivi su .tmp poi os.replace (atomico su
    # POSIX). Un crash a metà json.dump lasciava il file corrotto e init() lo
    # scartava ripartendo da vuoto, perdendo TUTTO lo storico.
    try:
        tmp = _path + ".tmp"
        with open(tmp, "w") as f:
            json.dump({"backfilled": _backfilled, "events": _events}, f)
        os.replace(tmp, _path)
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


def is_backfilled():
    with _lock:
        return _backfilled


def merge_backfill(old_events):
    """Importa una tantum le transizioni storiche dal DB (solo quelle
    precedenti al primo evento già registrato nel log)."""
    global _backfilled
    with _lock:
        first_ts = _events[0][0] if _events else None
        merged = [[int(t), str(n)] for t, n in old_events
                  if first_ts is None or int(t) < first_ts]
        if merged:
            merged.sort(key=lambda e: e[0])
            _events[:0] = merged
        _backfilled = True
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
            "duration_min": round((nxt - ts) / 60000, 1),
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


def _demo():
    """Self-check: `python3 fsm_log.py`."""
    assert dosing_state() == (None, 0)
    _events[:] = [[1, "DOSING"], [2, "IRRIGATING"], [3, "DOSING", "EC"], [4, "MIXING"],
                  [5, "DOSING", "pH"], [6, "IDLE"]]
    assert dosing_state() == (5, 2)
    _events.append([7, "IRRIGATING"])
    assert dosing_state() == (5, 0)
    print("fsm_log self-check OK")


if __name__ == "__main__":
    _demo()
