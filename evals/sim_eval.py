#!/usr/bin/env python3
"""sim_eval.py — regression eval del controller idroponico (nessun hardware).

Cosa significa "meglio" per questo sistema (in ordine di priorità):
  1. SICUREZZA   — invarianti mai violate: pompe spente in IDLE/ERROR, valvola
                   refill chiusa in ERROR, solo transizioni FSM legali,
                   heartbeat Python ben dentro il failsafe MCU (180s).
  2. STABILITÀ   — il pH/EC raggiunge la banda configurata e ci resta
                   (time-in-band): è quello che la pianta sente davvero.
  3. DISCIPLINA  — ogni dosaggio muove la lettura VERSO la banda, senza
                   overshoot oltre il lato opposto.
  Consumi (ml) e numero di cicli sono colonne di costo, mai obiettivi.

Modalità:
  python3 evals/sim_eval.py --fast   # ~5s, statico: py_compile, node --check, ui_check.js,
                                     # contratto provide_safe ↔ bridge.call,
                                     # margine interval vs failsafe MCU
  python3 evals/sim_eval.py          # --fast + 10 scenari SIM (~15 min; con --winter
                                     # solo D ed E, ~5 min):
                                     #  A dosaggio: entra in banda, no overshoot
                                     #  B refill:   REFILLING → IDLE, valvola chiusa
                                     #  C guasto:   refill timeout → ERROR (valvola
                                     #              CHIUSA) → auto-recovery → IDLE
                                     #  D inverno: acqua chiusa e livello basso,
                                     #              irriga e dosa a impulsi lo stesso
                                     #  E inverno: livello basso troppo a lungo → ERROR
                                     #  F bridge: risposte perse su ON e OFF
                                     #  G riavvio nell'ora già irrigata, dose
                                     #              manuale, STOP ALL
                                     #  H comandi, file rovinati, rabbocco, orario
                                     #  I database fermo, sonda staccata, test
                                     #              pompa interrotto
                                     #  J nutrienti vuoti, il pH si corregge

Gli scenari girano su una COPIA temporanea del working tree con config/
pre-seminata (timing accelerati): il config e i dati di sviluppo non vengono
toccati. Exit code 0 = tutto ok, 1 = almeno un FAIL (usabile da deploy.sh).
"""
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PY = REPO / "python"

RESULTS = []  # (ok: bool, label: str, detail: str)


def check(ok, label, detail=""):
    RESULTS.append((bool(ok), label, detail))
    print(f"  [{'PASS' if ok else 'FAIL'}] {label}" + (f" — {detail}" if detail else ""))
    return ok


def note(label, detail=""):
    print(f"  [info] {label}" + (f" — {detail}" if detail else ""))


# ============================================================================
# Controlli statici (--fast)
# ============================================================================

# Transizioni legali della FSM (specchio di main_loop; aggiornare INSIEME).
LEGAL = {
    "IDLE":          {"REFILLING", "DOSING", "IRRIGATING", "RECIRCULATING"},
    "REFILLING":     {"IDLE", "ERROR"},
    "DOSING":        {"MIXING"},
    "MIXING":        {"IDLE", "DOSING"},
    "IRRIGATING":    {"DRAINING"},
    "DRAINING":      {"RECIRCULATING"},
    "RECIRCULATING": {"IDLE"},
    "ERROR":         {"IDLE"},
}


def fast_checks():
    print("\n== Controlli statici ==")

    # 1. compilazione
    py_files = sorted(str(p) for p in PY.glob("*.py")) + sorted(str(p) for p in (PY / "sim").glob("*.py"))
    r = subprocess.run([sys.executable, "-m", "py_compile", *py_files],
                       capture_output=True, text=True)
    check(r.returncode == 0, "py_compile python/", r.stderr.strip()[:200])

    if shutil.which("node"):
        r = subprocess.run(["node", "--check", str(REPO / "assets/app.js")],
                           capture_output=True, text=True)
        check(r.returncode == 0, "node --check assets/app.js", r.stderr.strip()[:200])
        r = subprocess.run(["node", str(REPO / "evals/ui_check.js")], capture_output=True, text=True)
        check(r.returncode == 0, "pagina: id, chiamate, periodi, testi (ui_check.js)",
              next((l for l in r.stderr.splitlines() if "Error" in l), "")[:200])

    # 2. contratto MCU ↔ Python: ogni bridge.call() Python deve esistere tra i
    #    provide_safe() dello sketch. È l'intero contratto tra i due processori:
    #    una rinomina da un lato solo passa silenziosa fino all'hardware.
    sketch = (REPO / "sketch/sketch.ino").read_text(errors="replace")
    provided = set(re.findall(r'provide_safe\(\s*"([^"]+)"', sketch))
    called = set()
    for p in PY.glob("*.py"):
        called |= set(re.findall(r'bridge\.call\(\s*"([^"]+)"',
                                 p.read_text(errors="replace"), re.IGNORECASE))
    # le RPC degli attuatori stanno nella tabella _PUMP_RPC di main.py
    table = re.search(r"^_PUMP_RPC = \{(.*?)^\}", (PY / "main.py").read_text(), re.S | re.M)
    pumps = re.findall(r'\("(\w+)", "(\w+)"\)', table.group(1)) if table else []
    check(len(pumps) == 5, "tabella _PUMP_RPC letta (5 attuatori)", f"{len(pumps)}")
    called |= {n for pair in pumps for n in pair}
    missing = sorted(called - provided)
    check(not missing, "contratto MCU: bridge.call ⊆ provide_safe",
          f"mancanti nello sketch: {missing}" if missing else f"{len(called)} RPC verificate")
    # MockBridge: una RPC non gestita in SIM diventa un no-op silenzioso
    mock_src = (PY / "sim/bridge.py").read_text(errors="replace")
    unmocked = sorted(n for n in called if f'"{n}"' not in mock_src)
    if unmocked:
        note("RPC non gestite dal MockBridge (no-op in SIM)", str(unmocked))

    # 3. margine failsafe: l'intervallo sensori Python è l'heartbeat che tiene
    #    vivo il watchdog MCU. Clamp Python * margine deve stare sotto i 180s.
    m_fs = re.search(r"FAILSAFE_TIMEOUT_MS\s+(\d+)", sketch)
    main_src = (PY / "main.py").read_text(errors="replace")
    clamps = [int(x) for x in re.findall(
        r'min\(int\((?:CFG\["timings"\]\["interval"\]|sensor_interval)\),\s*(\d+)\)', main_src)]
    ok = bool(m_fs) and clamps and max(clamps) * 1000 * 1.4 <= int(m_fs.group(1))
    check(ok, "margine heartbeat vs failsafe MCU",
          f"clamp interval max {max(clamps) if clamps else '?'}s * 1.4 <= "
          f"{int(m_fs.group(1)) // 1000 if m_fs else '?'}s failsafe")


# ============================================================================
# Runner SIM
# ============================================================================

def api(port, path, method="GET", timeout=15):
    # X-Idro: senza, il server rifiuta i comandi (python/command_guard.py)
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", method=method,
                                 headers={"X-Idro": "1"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def api_try(port, path):
    try:
        return api(port, path)
    except (urllib.error.URLError, json.JSONDecodeError, OSError, TimeoutError):
        return None


class Sim:
    """Boot di una copia isolata del working tree in SIM_MODE."""

    _next_port = 5701

    def __init__(self, cfg_overrides, env=None, files=None):
        self.port = Sim._next_port
        Sim._next_port += 1
        self.tmp = Path(tempfile.mkdtemp(prefix="idro_eval_"))
        self.app = self.tmp / "app"
        shutil.copytree(
            REPO, self.app,
            ignore=shutil.ignore_patterns(
                ".git", ".venv", "__pycache__", "data", "config", "wiki",
                ".claude*", ".codex", ".trunk", ".agents", ".DS_Store", "docs"),
            symlinks=True)
        (self.app / "config").mkdir()
        (self.app / "config" / "config.json").write_text(json.dumps(cfg_overrides))
        for name, text in (files or {}).items():
            (self.app / "config" / name).write_text(text)
        self.log = open(self.tmp / "sim.log", "w")
        env = dict(os.environ, SIM_MODE="1", SIM_PORT=str(self.port), **(env or {}))
        self.proc = subprocess.Popen(
            [sys.executable, "main.py"], cwd=self.app / "python", env=env,
            stdout=self.log, stderr=subprocess.STDOUT, start_new_session=True)

    def wait_ready(self, timeout=45):
        t0 = time.time()
        while time.time() - t0 < timeout:
            if self.proc.poll() is not None:
                return False
            st = api_try(self.port, "/api/system_status")
            if st and "state" in st:
                return True
            time.sleep(1)
        return False

    def stop(self):
        try:
            os.killpg(os.getpgid(self.proc.pid), signal.SIGTERM)
            self.proc.wait(timeout=10)
        except (ProcessLookupError, subprocess.TimeoutExpired, PermissionError):
            try:
                os.killpg(os.getpgid(self.proc.pid), signal.SIGKILL)
            except Exception:
                pass
        self.log.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def tail(self, n=15):
        try:
            return "\n".join((self.tmp / "sim.log").read_text(errors="replace").splitlines()[-n:])
        except OSError:
            return "?"


def poll_states(sim, seconds, samples=None, states_seen=None):
    """Campiona sensori+stato ogni ~1s. Ritorna l'elenco stati distinti visti."""
    states_seen = states_seen if states_seen is not None else []
    t0 = time.time()
    while time.time() - t0 < seconds:
        st = api_try(sim.port, "/api/system_status")
        cs = api_try(sim.port, "/api/current_sensors")
        if st and "state" in st:
            if not states_seen or states_seen[-1][0] != st["state"]:
                states_seen.append((st["state"], dict(st.get("pumps") or {})))
            else:
                states_seen[-1] = (st["state"], dict(st.get("pumps") or {}))
        if samples is not None and cs and cs.get("status") == "ok":
            samples.append((time.time(), cs["ph"], cs["ec"], st["state"] if st else "?"))
        time.sleep(1)
    return states_seen


def wait_state(sim, targets, timeout, states_seen, samples=None):
    """Attende che la FSM entri in uno di `targets`. Ritorna lo stato o None."""
    t0 = time.time()
    while time.time() - t0 < timeout:
        poll_states(sim, 1, samples=samples, states_seen=states_seen)
        if states_seen and states_seen[-1][0] in targets:
            return states_seen[-1][0]
    return None


def check_legality(seq_states, label):
    bad = [f"{a}→{b}" for a, b in zip(seq_states, seq_states[1:])
           if b not in LEGAL.get(a, set()) and a != b]
    check(not bad, f"{label}: solo transizioni FSM legali",
          f"illegali: {bad}" if bad else "→".join(seq_states[:12]))


# ============================================================================
# Scenari
# ============================================================================

# Timing accelerati comuni: interval 5s è il minimo (clamp in main.py).
# watering_hours=[2]: non si può usare [] perché on_system_status indicizza
# watering_hours[0]; alle 02:xx l'eval attraversa un'irrigazione (15s, legale).
BASE_TIMINGS = {"interval": 5, "recirculation_sec": 10, "irrigation_sec": 15,
                "drain_wait_sec": 15, "startup_settling_sec": 2}
BASE = {"schedule": {"watering_hours": [2]}}


def scenario_dosing():
    """A — la vasca parte a pH 5.15 con banda forzata [4.0, 4.8]: il controller
    deve dosare pH-down a cicli DOSING→MIXING→IDLE fino in banda, senza
    overshoot sotto 4.0, e chiudere con tutte le pompe spente."""
    print("\n== Scenario A: dosaggio automatico fino in banda ==")
    cfg = dict(BASE)
    cfg["thresholds"] = {"ph_min": 4.0, "ph_max": 4.8, "ec_min": 0.3, "ec_max": 2.0}
    cfg["timings"] = dict(BASE_TIMINGS, dosing_sec=10, mixing_sec=8,
                          dosing_cooldown_sec=5, refill_timeout_sec=60)
    sim = Sim(cfg)
    try:
        if not check(sim.wait_ready(), "SIM avviato", sim.tail(3) if sim.proc.poll() is not None else ""):
            return
        samples, seen = [], []
        deadline = time.time() + 300
        while time.time() < deadline:
            poll_states(sim, 3, samples=samples, states_seen=seen)
            cycles = api_try(sim.port, "/api/dosaggio/1") or []
            in_band = samples and 4.0 <= samples[-1][1] <= 4.8
            if isinstance(cycles, list) and len(cycles) >= 2 and in_band \
                    and seen and seen[-1][0] == "IDLE":
                break
        cycles = api_try(sim.port, "/api/dosaggio/1") or []
        cycles = [c for c in cycles if isinstance(c, dict) and c.get("source") == "auto"]

        check(len(cycles) >= 2, "≥2 cicli di dosaggio completati nel dose_log",
              f"{len(cycles)} cicli")
        wrong_dir = [c for c in cycles if (c.get("delta_ph") or 0) >= 0]
        check(cycles and not wrong_dir, "ogni dose muove il pH verso la banda (Δ<0)",
              f"cicli con Δ>=0: {len(wrong_dir)}" if wrong_dir else
              f"Δ medio {sum(c['delta_ph'] for c in cycles)/max(1,len(cycles)):.3f} pH/ciclo")
        reached = any(4.0 <= s[1] <= 4.8 for s in samples)
        check(reached, "pH raggiunge la banda entro 300s",
              f"ultimo pH {samples[-1][1]:.2f}" if samples else "nessun campione")

        with urllib.request.urlopen(f"http://127.0.0.1:{sim.port}/api/export_csv/1/1m", timeout=15) as r:
            head, *lines = [x.split(",") for x in r.read().decode().splitlines()]
        lines = [dict(zip(head, r)) for r in lines]
        acid = [r for r in lines if r["is_dosing_ph"] == "1"]
        check(acid and all(float(r["ph_down_ml"]) > 0 and r["ph_before"] and r["ph_after"] for r in acid)
              and not any(r["is_dosing_ec"] == "1" for r in lines),
              "CSV: dosi di acido con ml, prima e dopo, nessuna di nutrienti", f"{len(acid)} righe")

        # tenuta: altri 45s dopo il raggiungimento — resta in banda, no overshoot
        poll_states(sim, 45, samples=samples, states_seen=seen)
        tail = [s for s in samples if s[0] >= time.time() - 45]
        if tail:
            in_pct = 100.0 * sum(1 for s in tail if 3.9 <= s[1] <= 4.9) / len(tail)
            check(in_pct >= 80.0, "time-in-band ≥80% negli ultimi 45s", f"{in_pct:.0f}%")
        min_ph = min((s[1] for s in samples), default=99)
        check(min_ph >= 4.0 - 0.15, "nessun overshoot sotto ph_min", f"min pH {min_ph:.2f}")

        # chiusura: torna IDLE con tutte le pompe spente
        final = wait_state(sim, {"IDLE"}, 90, seen, samples=samples)
        pumps = (api_try(sim.port, "/api/system_status") or {}).get("pumps") or {}
        on = [k for k, v in pumps.items() if v]
        check(final == "IDLE" and not on, "fine ciclo: IDLE con pompe tutte spente",
              f"state={final} pompe accese={on}")

        check_legality([s for s, _ in seen], "scenario A")
        liq = api_try(sim.port, "/api/liquids") or {}
        note("scorecard A", f"cicli={len(cycles)}, campioni={len(samples)}, "
                            f"min pH={min_ph:.2f}")
    finally:
        sim.stop()


def scenario_refill_ok():
    """B — livello basso al boot (soglia 11cm, vasca a 12cm): REFILLING deve
    partire, riempire fino a 9cm e tornare IDLE con la valvola chiusa."""
    print("\n== Scenario B: refill automatico riuscito ==")
    cfg = dict(BASE)
    cfg["thresholds"] = {"ph_min": 3.0, "ph_max": 9.0, "ec_min": 0.1, "ec_max": 5.0}
    cfg["timings"] = dict(BASE_TIMINGS, refill_timeout_sec=60)
    cfg["level_sensor"] = {"refill_distance_cm": 11.0, "full_distance_cm": 9.0}
    sim = Sim(cfg)
    try:
        if not check(sim.wait_ready(), "SIM avviato", ""):
            return
        seen = []
        got = wait_state(sim, {"REFILLING"}, 120, seen)
        check(got == "REFILLING", "livello basso → REFILLING", f"stati: {[s for s,_ in seen]}")
        got = wait_state(sim, {"IDLE", "ERROR"}, 120, seen)
        pumps = (api_try(sim.port, "/api/system_status") or {}).get("pumps") or {}
        check(got == "IDLE", "vasca piena → IDLE (non ERROR)", f"stato finale: {got}")
        check(not pumps.get("refill"), "valvola refill CHIUSA a fine riempimento",
              f"pumps={pumps}")
        cs = api_try(sim.port, "/api/current_sensors") or {}
        note("scorecard B", f"level_cm finale={cs.get('level_cm')}")
        check_legality([s for s, _ in seen], "scenario B")
    finally:
        sim.stop()


def scenario_refill_fail():
    """C — refill impossibile (full_distance=1cm irraggiungibile, timeout 20s):
    deve andare in ERROR con la valvola CHIUSA, poi auto-recovery → IDLE.
    È il percorso che a valvola aperta allagherebbe il balcone."""
    print("\n== Scenario C: refill in timeout → ERROR → auto-recovery ==")
    cfg = dict(BASE)
    cfg["thresholds"] = {"ph_min": 3.0, "ph_max": 9.0, "ec_min": 0.1, "ec_max": 5.0}
    cfg["timings"] = dict(BASE_TIMINGS, refill_timeout_sec=20, error_auto_recover_sec=10)
    cfg["level_sensor"] = {"refill_distance_cm": 11.0, "full_distance_cm": 1.0}
    sim = Sim(cfg)
    try:
        if not check(sim.wait_ready(), "SIM avviato", ""):
            return
        seen = []
        got = wait_state(sim, {"REFILLING"}, 120, seen)
        check(got == "REFILLING", "livello basso → REFILLING", f"stati: {[s for s,_ in seen]}")
        got = wait_state(sim, {"ERROR"}, 60, seen)
        pumps = (api_try(sim.port, "/api/system_status") or {}).get("pumps") or {}
        check(got == "ERROR", "timeout refill → ERROR", f"stato: {got}")
        check(not pumps.get("refill"), "valvola refill CHIUSA in ERROR (anti-allagamento)",
              f"pumps={pumps}")
        got = wait_state(sim, {"IDLE"}, 60, seen)
        check(got == "IDLE", "auto-recovery ERROR → IDLE (galleggiante OK)",
              f"stato: {got}")
        check_legality([s for s, _ in seen], "scenario C")
    finally:
        sim.stop()


# Come la board d'inverno: niente ultrasuoni, galleggiante LOW, valvola senza acqua.
WINTER_ENV = {"SIM_LEVEL_CM": "29", "SIM_REFILL_BROKEN": "1"}


def scenario_winter_pulses():
    """D — acqua di rabbocco chiusa e livello basso: l'impianto irriga e dosa lo stesso,
    senza aprire la valvola. La dose di nutrienti va a impulsi, scala dalla bottiglia i
    secondi di pompa veri, e STOP ALL in pausa non la fa ripartire."""
    print("\n== Scenario D: rabbocco chiuso, dose nutrienti a impulsi ==")
    # solo l'ora corrente: con tutte, a cavallo dell'ora una seconda irrigazione sposta la dose
    cfg = dict(BASE, schedule={"watering_hours": [time.localtime().tm_hour]},
               level_sensor={"enabled": False}, refill={"water_off": True},
               thresholds={"ph_min": 3.0, "ph_max": 9.0, "ec_min": 1.5, "ec_max": 2.0})
    cfg["timings"] = dict(BASE_TIMINGS, dosing_sec=20, nutrient_pulse_sec=8,
                          nutrient_pause_sec=10, mixing_sec=8, dosing_cooldown_sec=5)
    sim = Sim(cfg, env=WINTER_ENV)
    try:
        if not check(sim.wait_ready(), "SIM avviato", ""):
            return
        bottle = lambda: api(sim.port, "/api/liquids")["bottles"]["nutrients"]
        before, flow = bottle()["current_level_ml"], bottle()["pump_flow_ml_min"]
        seen, on, runs, t0 = [], False, [], time.time()
        # irriga subito (è l'ora), poi un minuto di IDLE prima della dose (FLOW_SETTLE_SEC)
        while time.time() - t0 < 200 and not (seen and seen[-1] == "MIXING"):
            st = api_try(sim.port, "/api/system_status")
            if st:
                if not seen or seen[-1] != st["state"]:
                    seen.append(st["state"])
                if st["pumps"]["nutrients"] != on:
                    on = not on
                    runs.append(time.time())
            time.sleep(0.1)
        pulses = [round(b - a, 1) for a, b in zip(runs[::2], runs[1::2])]
        pauses = [round(b - a, 1) for a, b in zip(runs[1::2], runs[2::2])]
        check({"IRRIGATING", "DOSING"} <= set(seen) and "REFILLING" not in seen,
              "livello basso, acqua chiusa: irriga e dosa, valvola mai aperta", "→".join(seen))
        check(len(pulses) == 3 and all(p <= 9 for p in pulses) and abs(sum(pulses) - 20) < 2,
              "20 s di pompa in impulsi da 8 s", f"impulsi {pulses}")
        check(all(9 <= p <= 12 for p in pauses), "pause da 10 s", f"{pauses}")
        used = before - bottle()["current_level_ml"]
        check(abs(used - flow * 20 / 60) < flow * 1.5 / 60, "dalla bottiglia escono i secondi di "
              "pompa, non le pause", f"{used:.1f} ml, attesi {flow * 20 / 60:.1f}")

        # STOP ALL durante una pausa della dose successiva
        t0, stopped = time.time(), False
        while time.time() - t0 < 120 and not stopped:
            st = api_try(sim.port, "/api/system_status") or {}
            if st.get("state") == "DOSING" and st["pumps"]["nutrients"]:
                level = bottle()["current_level_ml"]
                while api(sim.port, "/api/system_status")["pumps"]["nutrients"]:
                    time.sleep(0.1)
                api(sim.port, "/api/command/stop_all")
                stopped = True
            time.sleep(0.1)
        check(stopped, "seconda dose interrotta con STOP ALL in pausa")
        used = level - bottle()["current_level_ml"] if stopped else 0
        check(abs(used - flow * 8 / 60) < flow * 1.5 / 60, "STOP ALL: contato l'impulso già "
              "uscito", f"{used:.1f} ml, attesi {flow * 8 / 60:.1f}")
    finally:
        sim.stop()


def scenario_winter_limit():
    """E — il livello era basso già da prima del riavvio: il conto riprende dal disco e,
    scaduto il limite, prova il rabbocco e si ferma. Ridichiarare l'acqua chiusa dà altre ore."""
    print("\n== Scenario E: rabbocco chiuso, livello basso oltre il limite ==")
    cfg = dict(BASE, level_sensor={"enabled": False},
               refill={"water_off": True, "low_max_hours": 1},
               thresholds={"ph_min": 3.0, "ph_max": 9.0, "ec_min": 0.1, "ec_max": 5.0})
    cfg["timings"] = dict(BASE_TIMINGS, refill_timeout_sec=10, refill_pulse_sec=10)
    sim = Sim(cfg, env=WINTER_ENV, files={"low_since.txt": str(time.time() - 3600 + 40)})
    try:
        if not check(sim.wait_ready(), "SIM avviato", ""):
            return
        time.sleep(12)
        st = api(sim.port, "/api/system_status")
        check(st["refill"]["low_hours"] and st["refill"]["low_hours"] > 0.98
              and st["state"] in ("IDLE", "RECIRCULATING"), "il conto sopravvive al riavvio",
              f"{st['state']}, {st['refill']}")
        got = wait_state(sim, {"ERROR"}, 90, [])
        st = json.dumps(api(sim.port, "/api/system_status"), ensure_ascii=False)
        check(got == "ERROR" and "rabbocco chiusa" in st, "oltre il limite → ERROR col motivo", f"{got}")
        api(sim.port, "/api/config/update?water_off=0")
        api(sim.port, "/api/config/update?water_off=1")
        got = wait_state(sim, {"IDLE"}, 30, [])
        check(got == "IDLE", "acqua ridichiarata chiusa → riparte", f"{got}")
    finally:
        sim.stop()


def scenario_lost_reply():
    """F — l'MCU accende la pompa dell'acido ma la risposta si perde due volte: la pompa va
    spenta, i ml usciti vanno contati e la pausa deve partire, altrimenti l'acido riparte
    a ogni giro. Anche l'OFF del ricircolo non confermato va ritentato. Un taglio del
    supervisore MCU la cui risposta si perde arriva alla lettura dopo, una volta sola."""
    print("\n== Scenario F: risposte del bridge perse ==")
    cfg = dict(BASE, thresholds={"ph_min": 4.0, "ph_max": 4.8, "ec_min": 0.3, "ec_max": 2.0})
    cfg["timings"] = dict(BASE_TIMINGS, dosing_sec=10, mixing_sec=9, dosing_cooldown_sec=600)
    sim = Sim(cfg, env={"SIM_LOST_REPLY": "ph_down_on:2,stop_recirculation:2,get_sensor_data:1,cut_ack:1",
                        "SIM_CUTOFF_MASK": "0x10", "SIM_CUTOFF_AT_SEC": "0", "PYTHONUNBUFFERED": "1"})
    try:
        if not check(sim.wait_ready(), "SIM avviato", ""):
            return
        bottle = lambda: api(sim.port, "/api/liquids")["bottles"]["ph_down"]
        before, flow = bottle()["current_level_ml"], bottle()["pump_flow_ml_min"]
        seen, t0 = [], time.time()
        while time.time() - t0 < 170 and not api_try(sim.port, "/api/dosaggio/1"):
            poll_states(sim, 1, states_seen=seen)
        poll_states(sim, 15, states_seen=seen)
        used = before - bottle()["current_level_ml"]
        check(flow * 5 / 60 < used < flow * 9 / 60, "contati i secondi di pompa senza risposta",
              f"{used:.1f} ml, attesi circa {flow * 6 / 60:.1f}")
        cycles = api(sim.port, "/api/dosaggio/1")
        check(len(cycles) == 1 and cycles[0].get("ml"), "un solo ciclo nel registro, con i ml",
              f"{cycles}")
        check([s for s, _ in seen].count("DOSING") <= 1, "nessuna seconda dose nella pausa",
              "→".join(s for s, _ in seen))
        st = api(sim.port, "/api/system_status")
        check(st["state"] == "IDLE" and not any(st["pumps"].values()),
              "alla fine IDLE con pompe spente", f"{st['state']} {st['pumps']}")
        cuts = sim.tail(10**6).count("[MCU] supervisore")
        check(cuts == 1, "taglio dell'MCU con la risposta persa: gestito una volta", f"{cuts}")
    finally:
        sim.stop()


def scenario_manual_restart():
    """G — riavvio nell'ora già irrigata: non si irriga di nuovo. Poi la dose manuale segue
    la strada di quella automatica, e STOP ALL conta solo quello che è uscito."""
    print("\n== Scenario G: riavvio nella stessa ora, dose manuale ==")
    now = time.time()
    cfg = dict(BASE, schedule={"watering_hours": [time.localtime(now - 20).tm_hour]},
               timezone=os.environ.get("TZ") or "Europe/Rome",
               thresholds={"ph_min": 3.0, "ph_max": 9.0, "ec_min": 0.1, "ec_max": 5.0})
    cfg["timings"] = dict(BASE_TIMINGS, interval=30, mixing_sec=12, manual_dose_cooldown=1)
    log = {"events": [[int((now - 20) * 1000), "IRRIGATING"], [int((now - 10) * 1000), "DRAINING"]]}
    sim = Sim(cfg, files={"fsm_history.json": json.dumps(log)})
    try:
        if not check(sim.wait_ready(), "SIM avviato", ""):
            return
        seen = []
        poll_states(sim, 15, states_seen=seen)
        check("IRRIGATING" not in [s for s, _ in seen], "ora già irrigata prima del riavvio: "
              "non ripete", "→".join(s for s, _ in seen))
        wait_state(sim, {"IDLE"}, 60, seen)
        bottle = lambda: api(sim.port, "/api/liquids")["bottles"]["nutrients"]
        level, flow = bottle()["current_level_ml"], bottle()["pump_flow_ml_min"]
        r = api(sim.port, "/api/manual_dose/nutrients/5")
        seen, on, quiet, t0 = [], 0, False, time.time()
        while time.time() - t0 < 60 and (not seen or seen[-1] != "IDLE"):
            st = api_try(sim.port, "/api/system_status")
            if st:
                if not seen or seen[-1] != st["state"]:
                    seen.append(st["state"])
                if st["pumps"]["nutrients"]:
                    on = time.time() - t0
                quiet |= st["state"] == "MIXING" and st["state_elapsed_sec"] > 9 \
                    and not st["pumps"]["recirculation"]
            time.sleep(0.2)
        check(r["status"] == "ok" and seen == ["DOSING", "MIXING", "IDLE"],
              "dose manuale: DOSING→MIXING→IDLE", f"{r} {seen}")
        check(4 < on < 6.5, "pompa accesa 5 s anche con letture ogni 30 s", f"{on:.1f} s")
        check(quiet, "ricircolo fermo prima della lettura finale")
        used = level - bottle()["current_level_ml"]
        row = (api(sim.port, "/api/dosaggio/1") or [{}])[0]
        check(abs(used - flow * 5 / 60) < flow / 60 and row.get("source") == "manual"
              and row.get("pump") == "nutrients", "bottiglia e registro giusti", f"{used:.1f} ml {row}")

        level = bottle()["current_level_ml"]
        api(sim.port, "/api/manual_dose/nutrients/12")
        time.sleep(3)
        api(sim.port, "/api/command/stop_all")
        time.sleep(1)
        used = level - bottle()["current_level_ml"]
        check(abs(used - flow * 3 / 60) < flow * 1.5 / 60, "STOP ALL: contati solo i 3 s usciti",
              f"{used:.1f} ml")
        api(sim.port, "/api/pump_test/irrigation/8", "POST")
        time.sleep(1)
        api(sim.port, "/api/command/stop_all")
        api(sim.port, "/api/command/start_irrigation")
        time.sleep(10)
        st = api(sim.port, "/api/system_status")
        check(st["state"] == "IRRIGATING" and st["pumps"]["irrigation"],
              "il test annullato non spegne l'irrigazione avviata dopo", f"{st['state']}")
        wait_state(sim, {"DRAINING"}, 20, [])
        check(not api(sim.port, "/api/system_status")["pumps"]["irrigation"],
              "irrigazione chiusa dalla FSM")
    finally:
        sim.stop()


def scenario_api():
    """H — comandi rifiutati a chi non è la pagina, file di configurazione rovinati messi da
    parte e non sovrascritti, rabbocco con composizione nuova, orario svuotato."""
    print("\n== Scenario H: comandi, file rovinati, rabbocco, orario ==")
    bad = '{"thresholds": {"ph_min": 5.'
    sim = Sim(BASE, files={"phdata.txt": "neutralVoltage=abc\\n", "config.json": bad})
    try:
        if not check(sim.wait_ready(), "SIM avviato coi file rovinati", sim.tail(5)):
            return
        kept = {p.name.split(".rotto")[0]: p.read_text() for p in (sim.app / "config").glob("*.rotto-*")}
        st = api(sim.port, "/api/system_status")
        check(kept.get("config.json") == bad and "phdata.txt" in kept
              and "phdata.txt" in (st["alerts"]["files"] or ""), "originali conservati e avviso in UI",
              f"{sorted(kept)}")

        def code(path, method="GET", **headers):
            req = urllib.request.Request(f"http://127.0.0.1:{sim.port}{path}", method=method,
                                         headers=headers)
            try:
                return urllib.request.urlopen(req, timeout=15).status
            except urllib.error.HTTPError as e:
                return e.code
        cmd = "/api/command/start_irrigation"
        got = [code(cmd), code("/api/pump_test/ph_down/5", "POST"),
               code(cmd, **{"X-Idro": "1", "Origin": "http://altro.example"})]
        check(got == [403] * 3 and not any(api(sim.port, "/api/system_status")["pumps"].values()),
              "comandi da fuori pagina rifiutati", f"{got}")
        got = [code("/api/command/stop_all"), code("/api/error_reset"), code("/api/system_status")]
        check(got == [200] * 3, "STOP ALL, reset ERROR e letture sempre aperti", f"{got}")

        r = api(sim.port, "/api/liquids/refill/ph_down?bottle_volume_ml=500&pure_amount=45", "POST")
        b = api(sim.port, "/api/liquids")["bottles"]["ph_down"]
        check(r["status"] == "ok" and b["bottle_volume_ml"] == b["current_level_ml"] == 500
              and b["pure_amount"] == 45 and api(sim.port, "/api/refills/1")[0]["type"] == "ph_down",
              "rabbocco con la composizione nuova", f"{b['current_level_ml']} ml")
        r = api(sim.port, "/api/liquids/config/ph_down?pump_flow_ml_min=0&notes=ciao", "POST")["bottle"]
        check(r["pump_flow_ml_min"] > 0 and r["notes"] == "ciao", "portata 0 ignorata, il resto salvato")
        r = api(sim.port, "/api/pid/config?pid_enabled=false&ph_kp=2.5&max_ineffective_cycles=x", "POST")
        check(r["config"]["ph"]["kp"] == 2.5 and r["config"]["max_ineffective_cycles"] >= 1,
              "PID: valore salvato, valore non valido scartato")
        api(sim.port, "/api/config/update?watering_hours=-")
        st = api(sim.port, "/api/system_status")
        check(st["watering_hours"] == [] and st["next_irrigation"] == "disattivata",
              "orario svuotato", f"{st['watering_hours']}")
    finally:
        sim.stop()


def scenario_empty_bottle():
    """J — bottiglia nutrienti vuota ed EC bassa: i tentativi a vuoto non contano, quindi
    quando il pH sale l'acido parte."""
    print("\n== Scenario J: nutrienti vuoti, il pH si corregge lo stesso ==")
    cfg = dict(BASE, thresholds={"ph_min": 3.0, "ph_max": 9.0, "ec_min": 1.5, "ec_max": 2.0})
    cfg["timings"] = dict(BASE_TIMINGS, dosing_cooldown_sec=5)
    sim = Sim(cfg, env={"PYTHONUNBUFFERED": "1"})
    try:
        if not check(sim.wait_ready(), "SIM avviato", ""):
            return
        api(sim.port, "/api/liquids/config/nutrients?current_level_ml=10", "POST")
        blocked, t0 = 0, time.time()
        while time.time() - t0 < 140 and blocked < 4:   # più dei 3 tentativi ammessi
            time.sleep(1)
            blocked = sim.tail(10**6).count("condizione non trattabile")
        check(blocked >= 4, "nutrienti vuoti: nessuna dose", f"{blocked} rifiuti")
        api(sim.port, "/api/config/update?ph_max=4.5")
        seen = []
        got = wait_state(sim, {"DOSING"}, 40, seen)
        check(got == "DOSING", "pH alto: l'acido parte", "→".join(s for s, _ in seen))
    finally:
        sim.stop()


def scenario_upstream():
    """I — guasti a monte della FSM: con InfluxDB fermo all'avvio si irriga lo stesso e i dati
    riprendono da soli; una lettura pH impossibile (sonda a 0 V) non fa dosare acido; un test pompa fermato da
    STOP ALL non cambia la portata. Dei primi due la pagina avvisa."""
    print("\n== Scenario I: database fermo, sonda staccata, test interrotto ==")
    cfg = dict(BASE, schedule={"watering_hours": [time.localtime().tm_hour]},
               level_sensor={"enabled": False},
               thresholds={"ph_min": 3.0, "ph_max": 9.0, "ec_min": 0.1, "ec_max": 5.0})
    cfg["timings"] = dict(BASE_TIMINGS, dosing_cooldown_sec=5, manual_dose_cooldown=1)
    sim = Sim(cfg, env={"SIM_DB_DOWN_FOR_SEC": "25", "SIM_PH": "15.45"})
    alert = lambda: str(api(sim.port, "/api/system_status")["alerts"])
    try:
        if not check(sim.wait_ready(), "SIM avviato", ""):
            return
        seen = []
        got = wait_state(sim, {"IRRIGATING"}, 20, seen)
        check(got == "IRRIGATING", "irriga a database fermo", f"{got}")
        check("Database fermo" in alert() and "acido sospeso" in alert(), "la pagina avvisa di entrambi",
              alert())
        wait_state(sim, {"IDLE"}, 80, seen)
        idle_at, rows = time.time(), None
        while not rows and time.time() - idle_at < 30:
            time.sleep(1)
            rows = api_try(sim.port, "/get_samples/ph_value/-1h/1m")
        check(rows and "Database" not in alert(), "tornato il database, i dati riprendono", alert())

        def calibrate(stop):
            r = api(sim.port, "/api/pump_test/nutrients/2", "POST")
            if stop:
                api(sim.port, "/api/command/stop_all")
            time.sleep(3)
            return r["status"], api(sim.port, "/api/liquids/pump_calibrate/nutrients/2/1.5", "POST")["status"]
        got = calibrate(True), calibrate(False)
        check(got == (("ok", "error"), ("ok", "ok")), "calibra solo un test arrivato in fondo", f"{got}")
        # oltre il minuto di IDLE che precede ogni dose (FLOW_SETTLE_SEC)
        poll_states(sim, 85 - (time.time() - idle_at), states_seen=seen)
        check("DOSING" not in [s for s, _ in seen], "pH 15.45 da sonda staccata: niente acido",
              "→".join(s for s, _ in seen))
    finally:
        sim.stop()


# ============================================================================
# Main
# ============================================================================

def main():
    fast_only = "--fast" in sys.argv
    fast_checks()
    if not fast_only:
        try:
            import flask, flask_socketio  # noqa: F401
        except ImportError:
            check(False, "dipendenze SIM presenti",
                  "pip install -r python/requirements_sim.txt --break-system-packages")
        else:
            if "--winter" not in sys.argv:
                scenario_dosing()
                scenario_refill_ok()
                scenario_refill_fail()
                scenario_lost_reply()
                scenario_manual_restart()
                scenario_api()
                scenario_upstream()
                scenario_empty_bottle()
            scenario_winter_pulses()
            scenario_winter_limit()

    fails = [r for r in RESULTS if not r[0]]
    print(f"\n{'FAIL' if fails else 'OK'}: {len(RESULTS) - len(fails)}/{len(RESULTS)} check passati"
          + (f" — falliti: {[r[1] for r in fails]}" if fails else ""))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
