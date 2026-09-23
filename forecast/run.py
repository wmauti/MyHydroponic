#!/usr/bin/env python3
"""
run.py — scarica lo storico dalla board, lo mette su griglia regolare, confronta
i modelli e (a regime) segnala le anomalie.

Gira SUL SERVER, mai sulla board: la UNO Q ha 2-4 GB condivisi con InfluxDB e
soprattutto il suo loop Python e' l'heartbeat del failsafe MCU (180 s senza RPC
e l'MCU stacca gli attuatori). Qui si fanno solo GET: nessun comando puo' partire
verso l'impianto.

    python run.py collect                 # append incrementale sullo store locale
    python run.py stats                   # copertura e buchi dello store
    python run.py backtest --model naive  # MAE per canale, origine scorrevole
    python run.py once --dry-run          # forecast + check anomalie, senza alert

Perche' lo store locale, se TimesFM e' zero-shot e non serve addestrarlo:
`/api/export_csv/{days}/{aggr}` prende SEMPRE gli ultimi N giorni e a 1m regge
fino a ~14 (oltre, `limit=20000` taglia in silenzio i dati recenti). Non esiste
un endpoint con start+end, quindi finestre piu' vecchie di due settimane non
sono piu' richiedibili: o le si accumula qui, o sono perse per l'analisi anche
se InfluxDB le conserva.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sqlite3
import urllib.parse
import urllib.request

import numpy as np

import model as M

BOARD = os.environ.get("IDRO_BOARD", "http://100.83.148.42:7000")
STORE = os.environ.get("IDRO_STORE", os.path.join(os.path.dirname(__file__), "history.db"))

# Canali continui: cosa il modello deve prevedere.
TARGETS = ["temp_c", "ec_ms", "ph_value", "ph_mv"]
# Note solo nel passato: sono conseguenze di decisioni gia' prese.
PAST_COV = ["is_dosing_ph", "is_dosing_ec", "is_manual"]
# Note anche nel futuro: la schedule di irrigazione e' deterministica, quindi
# l'orizzonte si conosce in anticipo. E' la feature nuova della 3.0.
PF_COV = ["fsm_state", "is_refilling"]

FSM = {"IDLE": 0, "REFILLING": 1, "IRRIGATING": 2, "DOSING": 3,
       "MIXING": 4, "RECIRCULATING": 5, "ERROR": 6, "DRAINING": 7}

COLS = TARGETS + PAST_COV + PF_COV


# ---------------------------------------------------------------- fetch/store

def fetch(days=10, aggr="1m"):
    """CSV dalla board → [(ts_utc, {col: float})].

    NB: l'endpoint non restituisce text/csv ma una STRINGA JSON con \\n escapati.
    Senza json.loads() si parsa una riga sola e sembra che non ci siano dati.
    """
    url = f"{BOARD}/api/export_csv/{int(days)}/{urllib.parse.quote(aggr)}"
    raw = urllib.request.urlopen(url, timeout=300).read().decode()
    lines = json.loads(raw).split("\n")
    hdr = lines[0].split(",")
    idx = {c: hdr.index(c) for c in hdr}
    out = []
    for ln in lines[1:]:
        if not ln.strip():
            continue
        f = ln.split(",")
        ts = dt.datetime.fromisoformat(f[idx["timestamp"]].replace("Z", "+00:00"))
        rec = {}
        for c in COLS:
            raw_v = f[idx[c]].strip() if idx[c] < len(f) else ""
            if not raw_v:
                continue
            rec[c] = float(FSM[raw_v]) if c == "fsm_state" else float(raw_v)
        out.append((ts.replace(microsecond=0), rec))
    return out


def _db():
    con = sqlite3.connect(STORE)
    con.execute("CREATE TABLE IF NOT EXISTS samples ("
                "ts INTEGER PRIMARY KEY, " +
                ", ".join(f"{c} REAL" for c in COLS) + ")")
    return con


def collect(days=10, aggr="1m"):
    """Append idempotente: rilanciarlo non duplica nulla (ts e' PRIMARY KEY).
    INSERT OR REPLACE e non IGNORE perche' l'ultimo bucket della finestra e'
    ancora parziale quando lo si scarica, e alla passata dopo va corretto."""
    rows = fetch(days, aggr)
    con = _db()
    with con:
        before = con.execute("SELECT COUNT(*) FROM samples").fetchone()[0]
        con.executemany(
            f"INSERT OR REPLACE INTO samples (ts,{','.join(COLS)}) "
            f"VALUES (?{',?' * len(COLS)})",
            [(int(ts.timestamp()), *(rec.get(c) for c in COLS)) for ts, rec in rows])
        after = con.execute("SELECT COUNT(*) FROM samples").fetchone()[0]
    con.close()
    return len(rows), after - before, after


def load(days=None):
    """Store → griglia REGOLARE a 1 minuto. TimesFM vuole passi equispaziati:
    con i buchi lasciati dai blocchi del bridge, passargli l'array grezzo
    significa dirgli che il tempo scorre a velocita' variabile."""
    con = _db()
    q = "SELECT ts,%s FROM samples" % ",".join(COLS)
    if days:
        q += f" WHERE ts >= {int((dt.datetime.now(dt.UTC) - dt.timedelta(days=days)).timestamp())}"
    rows = con.execute(q + " ORDER BY ts").fetchall()
    con.close()
    if not rows:
        raise SystemExit("store vuoto — lancia prima `run.py collect`")

    ts = np.array([r[0] for r in rows], dtype=np.int64)
    grid = np.arange(ts[0], ts[-1] + 1, 60, dtype=np.int64)
    data = {}
    for i, c in enumerate(COLS, start=1):
        v = np.array([np.nan if r[i] is None else r[i] for r in rows], dtype=np.float64)
        ok = ~np.isnan(v)
        if ok.sum() < 2:
            data[c] = np.zeros(len(grid))
            continue
        if c in ("fsm_state",) or c.startswith("is_"):
            # Stati ed eventi: ultimo valore noto. Interpolarli inventerebbe
            # uno stato "2.5" a meta' fra IRRIGATING e DOSING.
            j = np.searchsorted(ts[ok], grid, side="right") - 1
            data[c] = np.where(j >= 0, v[ok][np.clip(j, 0, None)], v[ok][0])
        else:
            data[c] = np.interp(grid, ts[ok], v[ok])
    return grid, data


def _stack(data, names):
    return np.vstack([data[c] for c in names]) if names else None


# ------------------------------------------------------------------ backtest

def backtest(mdl, grid, data, horizon=180, origins=8, context=None):
    """Origine scorrevole: si taglia la storia a un istante passato, si prevede
    in avanti, si confronta con quello che e' successo davvero. Il modello non
    vede mai il futuro che deve indovinare.

    Ritorna MAE per canale, in unita' fisiche (°C, mS/cm, pH), non normalizzato:
    per decidere serve sapere se sbaglia di 0.02 pH o di 0.4.
    """
    Y = _stack(data, TARGETS)
    P, F = _stack(data, PAST_COV), _stack(data, PF_COV)
    N = Y.shape[1]
    need = horizon * (origins + 1)
    if N < need:
        raise SystemExit(f"storia insufficiente: {N} punti, ne servono {need} "
                         f"per {origins} origini a orizzonte {horizon}")

    errs, cov = [], []
    for k in range(origins):
        cut = N - (k + 1) * horizon                 # origini piu' recenti per prime
        lo = max(0, cut - context) if context else 0
        pt, qt = mdl.predict(
            Y[:, lo:cut], horizon,
            past_cov=None if P is None else P[:, lo:cut],
            pf_cov=None if F is None else F[:, lo:cut + horizon])
        truth = Y[:, cut:cut + horizon]
        errs.append(np.abs(pt - truth).mean(axis=1))
        # Copertura: quanto spesso il vero cade dentro [q10, q90]. Attesa ~80%.
        inside = (truth >= qt[:, :, M.Q_LOW]) & (truth <= qt[:, :, M.Q_HIGH])
        cov.append(inside.mean(axis=1))
    return np.array(errs).mean(axis=0), np.array(cov).mean(axis=0)


# --------------------------------------------------------------------- anomalie

def check(mdl, grid, data, horizon=180, context=None, consecutive=10):
    """Confronta l'ultimo tratto REALE con quello che il modello si aspettava
    prevedendolo da prima. Fuori dalla banda [q10,q90] per N campioni di fila
    = anomalia. Il requisito "di fila" e' quello che separa un sensore che sta
    derivando da un singolo campione rumoroso."""
    Y = _stack(data, TARGETS)
    P, F = _stack(data, PAST_COV), _stack(data, PF_COV)
    cut = Y.shape[1] - horizon
    lo = max(0, cut - context) if context else 0
    pt, qt = mdl.predict(Y[:, lo:cut], horizon,
                         past_cov=None if P is None else P[:, lo:cut],
                         pf_cov=None if F is None else F[:, lo:cut + horizon])
    truth = Y[:, cut:]
    out = []
    for v, name in enumerate(TARGETS):
        bad = (truth[v] < qt[v, :, M.Q_LOW]) | (truth[v] > qt[v, :, M.Q_HIGH])
        run = best = 0
        for b in bad:
            run = run + 1 if b else 0
            best = max(best, run)
        out.append({"canale": name, "fuori_banda_pct": 100 * bad.mean(),
                    "run_max": best, "anomalia": best >= consecutive,
                    "ultimo": truth[v, -1], "atteso": pt[v, -1],
                    "banda": (qt[v, -1, M.Q_LOW], qt[v, -1, M.Q_HIGH])})
    return out


def alert(msg: str) -> bool:
    """Telegram, stesso bot del watchdog di board. Le credenziali arrivano
    dall'ambiente (TG_TOKEN/TG_CHAT, gli stessi nomi di /etc/idro-watchdog.env):
    senza, resta muto e lo dice — un alert che fallisce in silenzio e' peggio
    di nessun alert."""
    tok, chat = os.environ.get("TG_TOKEN"), os.environ.get("TG_CHAT")
    if not tok or not chat:
        print("[alert] TG_TOKEN/TG_CHAT non impostati — nessun invio")
        return False
    data = urllib.parse.urlencode({"chat_id": chat, "text": msg}).encode()
    try:
        urllib.request.urlopen(
            f"https://api.telegram.org/bot{tok}/sendMessage", data=data, timeout=20)
        return True
    except Exception as e:                                    # noqa: BLE001
        print(f"[alert] invio fallito: {e}")
        return False


# -------------------------------------------------------------------- CLI

def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["gpucheck", "collect", "stats", "backtest", "compare", "once"])
    ap.add_argument("--days", type=int, default=10)
    ap.add_argument("--aggr", default="1m")
    ap.add_argument("--model", default="naive")
    ap.add_argument("--horizon", type=int, default=180, help="passi da prevedere (min)")
    ap.add_argument("--origins", type=int, default=8)
    ap.add_argument("--context", type=int, default=None, help="passi di storia in ingresso")
    ap.add_argument("--device", default=os.environ.get("IDRO_DEVICE", "cuda"),
                    help="cuda | cpu (env: IDRO_DEVICE). Su CPU usa --model timesfm25: "
                         "200M invece di ~500M, altrimenti sono minuti per forecast")
    ap.add_argument("--models", default="persistence,naive",
                    help="lista per `compare`, es. persistence,naive,timesfm")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    if a.cmd == "gpucheck":
        # Non basta che torch veda la GPU: si prova la catena intera fino a un
        # forecast vero, perche' i modi di fallire a meta' sono parecchi (ruota
        # CPU-only, pesi non scaricati per licenza non accettata, VRAM insufficiente).
        import time
        try:
            import torch
        except ImportError:
            torch = None
            print("torch assente (fuori dal container) — le baseline girano lo stesso")
        ok = bool(torch) and torch.cuda.is_available()
        if torch:
            print(f"torch {torch.__version__}   build CUDA {torch.version.cuda}")
            print(f"cuda disponibile: {ok}")
        if ok:
            for i in range(torch.cuda.device_count()):
                pr = torch.cuda.get_device_properties(i)
                print(f"  [{i}] {pr.name}  {pr.total_memory/2**30:.1f} GiB")
        elif torch and a.device == "cuda":
            print("  → nessuna GPU visibile. O manca nvidia-container-toolkit, o il\n"
                  "    compose non la sta passando: prova -f compose.gpu.yml.\n"
                  "    Ripiego su CPU: usa --device cpu --model timesfm25 (200M).")

        print(f"\ncarico {a.model} su {a.device} …")
        t0 = time.time()
        m = M.build(a.model, device=a.device) if a.model.startswith("timesfm") else M.build(a.model)
        y = np.sin(np.linspace(0, 24, 512))[None, :].repeat(2, axis=0)
        pt, qt = m.predict(y, horizon=24)
        print(f"ok in {time.time()-t0:.1f}s   point {pt.shape}  quantili {qt.shape}")
        assert pt.shape == (2, 24) and qt.shape == (2, 24, 9), "forme inattese"
        print("catena completa funzionante")
        return

    if a.cmd == "collect":
        got, new, tot = collect(a.days, a.aggr)
        print(f"scaricati {got}, nuovi {new}, totale nello store {tot}")
        return

    if a.cmd == "stats":
        grid, data = load()
        d0 = dt.datetime.fromtimestamp(grid[0], dt.UTC)
        d1 = dt.datetime.fromtimestamp(grid[-1], dt.UTC)
        print(f"store: {STORE}")
        print(f"periodo: {d0:%Y-%m-%d %H:%M} → {d1:%Y-%m-%d %H:%M} "
              f"({(grid[-1]-grid[0])/86400:.2f} giorni, {len(grid)} passi su griglia 1m)")
        con = _db()
        ts = np.array([r[0] for r in con.execute("SELECT ts FROM samples ORDER BY ts")])
        con.close()
        gaps = np.diff(ts)
        big = gaps[gaps > 300]
        print(f"campioni reali: {len(ts)}  buchi >5min: {len(big)}  "
              f"ore mancanti: {big.sum()/3600:.1f}")
        return

    kw = {"device": a.device} if a.model.startswith("timesfm") else {}
    mdl = M.build(a.model, **kw)
    grid, data = load()

    if a.cmd == "backtest":
        mae, cov = backtest(mdl, grid, data, a.horizon, a.origins, a.context)
        print(f"modello: {mdl.name}   orizzonte {a.horizon} min × {a.origins} origini")
        print(f"{'canale':<10} {'MAE':>10} {'copertura q10-q90':>20}")
        for i, c in enumerate(TARGETS):
            print(f"{c:<10} {mae[i]:>10.4f} {cov[i]*100:>19.1f}%")
        return

    if a.cmd == "compare":
        # Il tabellone: stessi dati, stesse origini, stesso orizzonte per tutti.
        # La colonna che conta e' l'ultima — quale modello va usato su QUEL canale.
        names = a.models.split(",")
        res = {}
        for n in names:
            k = {"device": a.device} if n.startswith("timesfm") else {}
            m = M.build(n, **k)
            res[m.name] = backtest(m, grid, data, a.horizon, a.origins, a.context)
        print(f"MAE — orizzonte {a.horizon} min × {a.origins} origini "
              f"(copertura attesa della banda q10-q90: 80%)\n")
        w = max(len(n) for n in res) + 2
        print(f"{'canale':<10}" + "".join(f"{n:>{w}}" for n in res) + "   migliore")
        for i, c in enumerate(TARGETS):
            row = {n: v[0][i] for n, v in res.items()}
            best = min(row, key=row.get)
            print(f"{c:<10}" + "".join(f"{row[n]:>{w}.4f}" for n in res) + f"   {best}")
        print()
        print(f"{'copertura':<10}" + "".join(f"{n:>{w}}" for n in res))
        for i, c in enumerate(TARGETS):
            print(f"{c:<10}" + "".join(f"{v[1][i]*100:>{w-1}.1f}%" for v in res.values()))
        return

    if a.cmd == "once":
        res = check(mdl, grid, data, a.horizon, a.context)
        for r in res:
            flag = "ANOMALIA" if r["anomalia"] else "ok"
            print(f"{r['canale']:<10} {flag:<9} fuori banda {r['fuori_banda_pct']:5.1f}% "
                  f"(run max {r['run_max']:3d})  ultimo={r['ultimo']:.3f} "
                  f"atteso={r['atteso']:.3f} [{r['banda'][0]:.3f},{r['banda'][1]:.3f}]")
        bad = [r for r in res if r["anomalia"]]
        if not bad:
            return
        if a.dry_run:
            print(f"\n--dry-run: {len(bad)} anomalie, nessun alert inviato")
            return
        txt = "IDROPONICA — scostamento dal previsto (%s)\n" % mdl.name + "\n".join(
            f"{r['canale']}: {r['ultimo']:.3f} atteso {r['atteso']:.3f} "
            f"[{r['banda'][0]:.3f},{r['banda'][1]:.3f}], {r['run_max']} campioni di fila fuori banda"
            for r in bad)
        print("inviato" if alert(txt) else "NON inviato")


if __name__ == "__main__":
    main()
