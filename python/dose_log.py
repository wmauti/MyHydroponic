"""
dose_log.py — Event-log persistente dei cicli di dosaggio completati.

Stesso pattern di fsm_log/refill_log (terzo della famiglia, near-identical
by design): /api/dosaggio ricostruiva i cicli accoppiando i bucket
dosing_ph_before/after letti dal DB ad ogni richiesta, con due difetti
osservati in campo:
  - il limit sulla query troncava i giorni più RECENTI nelle finestre lunghe;
  - i tentativi bloccati (bottiglia vuota) scrivono before + after=NaN, e il
    pairing scartando i NaN accoppiava quel before col primo after valido —
    anche di un giorno dopo (cicli fantasma "pH 7.1→6.0" mai avvenuti).
Qui il ciclo viene registrato quando si chiude davvero (fine MIXING, dose
reale), con i valori già noti alla FSM. Il DB resta la fonte per l'export CSV.

Formato file (config/dose_history.json):
  {"backfilled": bool,
   "events": [[ts_ms, {"ph_before": .., "ph_after": .., "ec_before": ..,
                       "ec_after": .., "source": "auto"|"manual"}], ...]}
"""
import bisect
import json
import os
import threading

# 60 giorni, non 400 come refill_log: i dosaggi possono essere decine al
# giorno e ogni record() riscrive l'intero JSON su eMMC — la UI guarda
# 7-30 giorni e il DB resta la fonte completa per l'export CSV.
RETENTION_DAYS = 60
_RETENTION_MS = RETENTION_DAYS * 86_400_000

_lock = threading.Lock()
_path = None
_events = []        # [[ts_ms, payload_dict], ...] ordinati per ts crescente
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
            _events = [[int(e[0]), dict(e[1])] for e in evs
                       if isinstance(e, (list, tuple)) and len(e) == 2
                       and isinstance(e[1], dict)]
            _events.sort(key=lambda e: e[0])
        _backfilled = bool(data.get("backfilled"))
        print(f"[DOSE][LOG] caricati {len(_events)} cicli da {os.path.basename(path)}")
    except FileNotFoundError:
        pass
    except (OSError, json.JSONDecodeError, ValueError, TypeError) as e:
        print(f"[DOSE][LOG] load fail ({e}): riparto con log vuoto")
        _events = []
        _backfilled = False


def _save_unlocked():
    # Scrittura atomica (.tmp + os.replace), come fsm_log/refill_log.
    try:
        tmp = _path + ".tmp"
        with open(tmp, "w") as f:
            json.dump({"backfilled": _backfilled, "events": _events}, f)
        os.replace(tmp, _path)
    except (OSError, TypeError) as e:
        print(f"[DOSE][LOG] save fail: {e}")


def record(ts_ms, ph_before, ph_after, ec_before, ec_after, source, pump=None, ml=None):
    """Registra un ciclo di dosaggio COMPLETATO (dose reale + mixing finito).
    I tentativi bloccati non arrivano qui: niente cicli fantasma.
    pump ("ph_down" | "nutrients") e ml dispensati servono a dose_efficacy():
    senza, un ciclo EC e uno pH erano indistinguibili. Gli eventi vecchi non li hanno."""
    with _lock:
        if _path is None:
            return
        payload = {
            "ph_before": round(float(ph_before), 2),
            "ph_after":  round(float(ph_after), 2),
            "ec_before": round(float(ec_before), 3) if ec_before is not None else None,
            "ec_after":  round(float(ec_after), 3)  if ec_after  is not None else None,
            "source":    str(source),
            "pump":      pump,
            "ml":        round(float(ml), 3) if ml is not None else None,
        }
        _events.append([int(ts_ms), payload])
        cutoff = int(ts_ms) - _RETENTION_MS
        while _events and _events[0][0] < cutoff:
            _events.pop(0)
        _save_unlocked()


def is_backfilled():
    with _lock:
        return _backfilled


def merge_backfill(old_events):
    """Importa una tantum i cicli storici dal DB (solo quelli precedenti al
    primo evento già registrato nel log). old_events: [(ts_ms, payload), ...]"""
    global _backfilled
    with _lock:
        first_ts = _events[0][0] if _events else None
        merged = [[int(t), dict(p)] for t, p in old_events
                  if first_ts is None or int(t) < first_ts]
        if merged:
            merged.sort(key=lambda e: e[0])
            _events[:0] = merged
        _backfilled = True
        _save_unlocked()


def history(days, now_ms):
    """Cicli degli ultimi `days` giorni, più recenti per primi
    (stesso contratto del vecchio /api/dosaggio, ts in epoch-ms)."""
    start_ms = now_ms - days * 86_400_000
    out = []
    with _lock:
        for ts, p in reversed(_events):
            if ts < start_ms:
                break
            row = {"ts": ts}
            row.update(p)
            row["delta_ph"] = (round(p["ph_after"] - p["ph_before"], 3)
                               if p.get("ph_after") is not None and p.get("ph_before") is not None
                               else None)
            row["delta_ec"] = (round(p["ec_after"] - p["ec_before"], 3)
                               if p.get("ec_after") is not None and p.get("ec_before") is not None
                               else None)
            out.append(row)
    return out


def pair_to_dosing(dosing_ts, rows, window_ms=30 * 60_000):
    """Associa i cicli del log (history(), cronologici) agli ingressi in DOSING
    (dosing_ts crescenti) → {indice DOSING: riga}.

    Un ciclo viene registrato a fine MIXING e appartiene all'ULTIMO DOSING
    partito prima: un ciclo interrotto (STOP ALL) non ha riga, e prenderne una
    dalla dose successiva mostrava un pH down come "Nutrienti" (23/09/2026).
    Le righe importate dal DB (senza chiave "pump") hanno invece il ts della
    lettura "before", un attimo prima della transizione: 1 min di tolleranza."""
    out = {}
    for r in rows:
        t = r["ts"] + (0 if "pump" in r else 60_000)
        k = bisect.bisect_left(dosing_ts, t) - 1
        if k >= 0 and t - dosing_ts[k] <= window_ms:
            out[k] = r
    return out


def _demo():
    """Self-check: `python3 dose_log.py`."""
    m = 60_000
    # 23/09: pH alle 0 (interrotto, niente riga), EC a 19 min; poi sequenza PID
    # EC a 60 → pH a 66, dove la riga EC ha lo stesso istante del DOSING pH.
    dosing = [0, 19 * m, 60 * m, 66 * m]
    rows = [{"ts": 24 * m, "pump": "nutrients"},
            {"ts": 66 * m, "pump": "nutrients"},
            {"ts": 71 * m, "pump": "ph_down"}]
    got = pair_to_dosing(dosing, rows)
    assert 0 not in got, got                       # il ciclo interrotto resta senza riga
    assert got[1] is rows[0] and got[2] is rows[1] and got[3] is rows[2], got
    # riga importata dal DB: ts "before", pochi ms PRIMA del suo DOSING
    assert pair_to_dosing([100 * m], [{"ts": 100 * m - 5}]) == {0: {"ts": 100 * m - 5}}
    print("dose_log self-check OK")


if __name__ == "__main__":
    _demo()
