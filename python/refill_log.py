"""
refill_log.py — Event-log persistente delle ricariche liquidi.

Stesso pattern di fsm_log: le ricariche sono eventi rari (una ogni
settimane), ma /api/refills le ricostruiva scandendo bucket da 1 minuto
su tutto il periodo richiesto (10k+ bucket per 7 giorni, ad ogni
richiesta). Qui vengono registrate quando avvengono e servite dalla
memoria. Il DB resta la fonte per l'export CSV (le measure refill_*
continuano ad essere scritte).

Formato file (config/refill_history.json):
  {"backfilled": bool, "events": [[ts_ms, "ph_down"], [ts_ms, "nutrients"], ...]}
"""
import json
import os
import threading

RETENTION_DAYS = 400
_RETENTION_MS = RETENTION_DAYS * 86_400_000

_lock = threading.Lock()
_path = None
_events = []        # [[ts_ms, type], ...] ordinati per ts crescente
_backfilled = False


def init(path):
    """Carica il log da disco. File assente o corrotto → log vuoto."""
    global _path, _events, _backfilled
    _path = path
    try:
        with open(path, "r") as f:
            data = json.load(f)
        evs = data.get("events", [])
        if isinstance(evs, list):
            _events = [[int(e[0]), str(e[1])] for e in evs
                       if isinstance(e, (list, tuple)) and len(e) == 2]
            _events.sort(key=lambda e: e[0])
        _backfilled = bool(data.get("backfilled"))
        print(f"[REFILL][LOG] caricate {len(_events)} ricariche da {os.path.basename(path)}")
    except FileNotFoundError:
        pass
    except (OSError, json.JSONDecodeError, ValueError, TypeError) as e:
        print(f"[REFILL][LOG] load fail ({e}): riparto con log vuoto")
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
        print(f"[REFILL][LOG] save fail: {e}")


def record(refill_type, ts_ms):
    """Registra una ricarica (chiamata dagli endpoint refill legacy e v2)."""
    with _lock:
        if _path is None:
            return
        _events.append([int(ts_ms), str(refill_type)])
        cutoff = int(ts_ms) - _RETENTION_MS
        while _events and _events[0][0] < cutoff:
            _events.pop(0)
        _save_unlocked()


def is_backfilled():
    with _lock:
        return _backfilled


def merge_backfill(old_events):
    """Importa una tantum le ricariche storiche dal DB (solo quelle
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
    """Ricariche degli ultimi `days` giorni, più recenti per prime
    (stesso contratto del vecchio /api/refills)."""
    start_ms = now_ms - days * 86_400_000
    with _lock:
        return [{"ts": ts, "type": t} for ts, t in reversed(_events)
                if ts >= start_ms]
