"""
refill_log.py — Event-log persistente delle ricariche liquidi.

Stesso pattern di fsm_log: le ricariche sono eventi rari (una ogni
settimane), ma /api/refills le ricostruiva scandendo bucket da 1 minuto
su tutto il periodo richiesto (10k+ bucket per 7 giorni, ad ogni
richiesta). Qui vengono registrate quando avvengono e servite dalla
memoria. Il DB resta la fonte per l'export CSV (le measure refill_*
continuano ad essere scritte).

Formato file (config/refill_history.json):
  {"events": [[ts_ms, "ph_down"], [ts_ms, "nutrients"], ...]}
"""
import os
import threading

import config_manager

RETENTION_DAYS = 400
_RETENTION_MS = RETENTION_DAYS * 86_400_000

_lock = threading.Lock()
_path = None
_events = []        # [[ts_ms, type], ...] ordinati per ts crescente


def init(path):
    """Carica il log da disco. File assente → log vuoto, illeggibile → messo da parte."""
    global _path, _events
    _path = path
    try:
        evs = config_manager.read_json(path).get("events", [])
        _events = [[int(e[0]), str(e[1])] for e in evs
                   if isinstance(e, (list, tuple)) and len(e) == 2]
        _events.sort(key=lambda e: e[0])
        print(f"[REFILL][LOG] caricate {len(_events)} ricariche da {os.path.basename(path)}")
    except (ValueError, TypeError) as e:
        config_manager.set_aside(path, e)


def _save_unlocked():
    try:
        config_manager.save_config({"events": _events}, _path, indent=None)
    except (OSError, TypeError) as e:
        print(f"[REFILL][LOG] save fail: {e}")


def record(refill_type, ts_ms):
    """Registra una ricarica (chiamata da /api/liquids/refill)."""
    with _lock:
        if _path is None:
            return
        _events.append([int(ts_ms), str(refill_type)])
        cutoff = int(ts_ms) - _RETENTION_MS
        while _events and _events[0][0] < cutoff:
            _events.pop(0)
        _save_unlocked()


def history(days, now_ms):
    """Ricariche degli ultimi `days` giorni, più recenti per prime
    (stesso contratto del vecchio /api/refills)."""
    start_ms = now_ms - days * 86_400_000
    with _lock:
        return [{"ts": ts, "type": t} for ts, t in reversed(_events)
                if ts >= start_ms]
