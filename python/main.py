import bisect
import datetime
import math
import time
import threading
import json
from enum import Enum
from zoneinfo import ZoneInfo
import os

# fix bug #4: lock per proteggere le transizioni di stato FSM e l'attivazione
# delle pompe da race condition tra il thread HTTP (manual dose) e main_loop().
# Il lock viene acquisito solo durante le sezioni critiche, MAI durante i sleep.
_fsm_lock = threading.Lock()

_SIM = bool(os.getenv("SIM_MODE"))
if _SIM:
    from sim.bridge import MockBridge as Bridge
    from sim.tsstore import MockTimeSeriesStore as TimeSeriesStore
    from sim.webui import MockWebUI as WebUI
    from sim.app import MockApp as App
    print("[SIM] Modalità simulazione attiva — hardware Arduino non necessario")
else:
    from arduino.app_bricks.dbstorage_tsstore import TimeSeriesStore
    from arduino.app_bricks.web_ui import WebUI
    from arduino.app_utils import App, Bridge
from DFRobot_PH import DFRobot_PH
import time_manager
from time_manager import get_current_time
import config_manager
import liquids_manager
import pid_controller          # Fase 2 — PID pH/EC (dry-run di default)
import predictive_model        # Fase 2 — forecast consumi + anomalie
import fsm_log                 # Event-log transizioni FSM (serve /api/fsm senza query DB)
import refill_log              # Event-log ricariche liquidi (serve /api/refills senza query DB)
import dose_log                # Event-log cicli dosaggio (serve /api/dosaggio senza query DB)
import litime_battery          # Lettura batteria LiTime via BLE (lato MPU, thread daemon)
import static_cache            # gzip + Cache-Control sugli asset della web UI

# Tutte le configurazioni vivono in <repo>/config, ancorata alla posizione di
# QUESTO file (non alla CWD): App Lab può lanciare l'app da directory diverse e
# i path relativi alla CWD generavano set di config duplicati (root vs python/).
_BASE_DIR   = os.path.dirname(os.path.abspath(__file__))      # .../python
_CONFIG_DIR = os.path.join(os.path.dirname(_BASE_DIR), "config")  # .../config
try:
    os.makedirs(_CONFIG_DIR, exist_ok=True)
except OSError as e:
    print(f"[CONFIG] impossibile creare {_CONFIG_DIR} ({e}) — uso comunque i path")
# Visibilità diagnostica: dove vivono i config e se sono scrivibili. Se NON
# scrivibile, le modifiche da WebUI restano solo in memoria (perse al riavvio).
print(f"[CONFIG] cartella configurazioni: {_CONFIG_DIR} "
      f"({'scrivibile' if os.access(_CONFIG_DIR, os.W_OK) else 'SOLA LETTURA — le modifiche da UI NON verranno salvate'})")

PHDATA_PATH         = os.path.join(_CONFIG_DIR, "phdata.txt")
CONFIG_PATH         = os.path.join(_CONFIG_DIR, "config.json")
LIQUIDS_CONFIG_PATH = os.path.join(_CONFIG_DIR, "liquids_config.json")
PID_CONFIG_PATH     = os.path.join(_CONFIG_DIR, "pid_config.json")
PID_QUEUE_PATH      = os.path.join(_CONFIG_DIR, "pid_queue.json")  # BUG FIX #6: persistenza coda PID tra restart
FSM_LOG_PATH        = os.path.join(_CONFIG_DIR, "fsm_history.json")  # event-log transizioni FSM
REFILL_LOG_PATH     = os.path.join(_CONFIG_DIR, "refill_history.json")  # event-log ricariche liquidi
DOSE_LOG_PATH       = os.path.join(_CONFIG_DIR, "dose_history.json")  # event-log cicli dosaggio

# Config esterna (thresholds, timings, schedule, timezone) — deep-merge con default
CFG = config_manager.load_config(CONFIG_PATH)

# =========================
# Gestione file calibrazione pH
# =========================

def ensure_phdata_exists():
    default_neutral = 1500.0
    default_acid    = 2032.44

    # se il file non esiste, crealo con default
    if not os.path.exists(PHDATA_PATH):
        print("[PH] phdata.txt non trovato, lo creo con valori di default.")
        with open(PHDATA_PATH, "w") as f:
            f.write(f"neutralVoltage={default_neutral}\n")
            f.write(f"acidVoltage={default_acid}\n")
        return

    # se esiste, prova a leggerlo; se è corrotto, ricrea
    try:
        with open(PHDATA_PATH, "r") as f:
            neutral_line = f.readline().strip()
            acid_line    = f.readline().strip()

        if not neutral_line.startswith("neutralVoltage=") or not acid_line.startswith("acidVoltage="):
            raise ValueError("Formato phdata.txt non valido")

        float(neutral_line.split("=", 1)[1])
        float(acid_line.split("=", 1)[1])

        print("[PH] phdata.txt trovato e valido.")
    except Exception as e:
        print(f"[PH] phdata.txt invalido ({e}), ricreo con valori di default.")
        with open(PHDATA_PATH, "w") as f:
            f.write(f"neutralVoltage={default_neutral}\n")
            f.write(f"acidVoltage={default_acid}\n")

# =========================
# Config & globali
# =========================

# Istanza bridge verso Arduino
bridge = Bridge()
time_manager.init(bridge)

# Time-series DB. retention_days esplicito: il brick in start() riscrive la
# retention del bucket col SUO default (7 giorni) a ogni avvio dell'app —
# reboot, restart del watchdog, restart da App Lab — e InfluxDB cancellava lo
# storico più vecchio entro ~30 min. 365 gg = 8760h, il valore che controllano
# deploy.sh e board/install-board-fixes.sh.
db = TimeSeriesStore(retention_days=365)

# Gestione bottiglie correttori (pH down + nutrienti EC)
# - Persistenza su liquids_config.json
# - Decrementa livello su ogni dosaggio (auto + manuale)
# - Tiene calibrazione portata pompe e composizione bottiglie
liquids_manager.init(LIQUIDS_CONFIG_PATH, db=db)

# Event-log ricariche: alimentato dagli endpoint refill (legacy e v2),
# servito da /api/refills senza più scandire bucket InfluxDB da 1 minuto.
refill_log.init(REFILL_LOG_PATH)
dose_log.init(DOSE_LOG_PATH)

# Fase 2: predictive model + PID controller (PID di default in dry-run)
# I setpoint vengono passati come media min/max delle soglie correnti.
predictive_model.init(db)
pid_controller.init(
    path=PID_CONFIG_PATH,
    ph_setpoint=(CFG["thresholds"]["ph_min"] + CFG["thresholds"]["ph_max"]) / 2.0,
    ec_setpoint=(CFG["thresholds"]["ec_min"] + CFG["thresholds"]["ec_max"]) / 2.0,
)

# Web UI
ui = WebUI()
# gzip + cache degli asset (il brick li serve no-store e non compressi): prima
# dell'avvio del server, Starlette rifiuta middleware aggiunti dopo.
if static_cache.install(ui):
    print("[WEBUI] gzip + cache asset attivi")

# Espone endpoint REST per la UI (grafici storici)
def on_get_samples(resource: str, start: str, aggr_window: str):
    samples = db.read_samples(
        measure=resource,
        start_from=start,
        aggr_window=aggr_window,
        aggr_func="mean",
        limit=500,
    )
    return [{"ts": s[1], "value": s[2]} for s in samples]

ui.expose_api("GET", "/get_samples/{resource}/{start}/{aggr_window}", on_get_samples)

# API per comandi manuali
def on_command(cmd: str):
    # fix bug #1: dichiarazione global spostata a livello funzione
    global _dosing_attempts_since_irrigation, _manual_op_gen, _manual_op_until
    print(f"[API] Ricevuto comando: {cmd}")
    if cmd not in ("start_irrigation", "stop_all", "start_recirculation", "refill_on"):
        return {"status": "error", "message": f"comando sconosciuto: {cmd}"}
    with _fsm_lock:
        if cmd != "stop_all" and _manual_busy():
            return {"status": "error", "message": "Operazione manuale in corso, attendere la fine"}
        if cmd == "start_irrigation":
            # Guard FSM: i comandi manuali di avvio sono validi solo da IDLE.
            # Impedisce di avviare irrigazione mentre è in corso ricircolo/refill/draining.
            if state != State.IDLE:
                print(f"[API] start_irrigation rifiutato: FSM in {state.name}")
                return {"status": "error", "message": f"FSM in {state.name}, attendere IDLE"}
            _dosing_attempts_since_irrigation = 0  # reset contatore come fa la FSM automatica
            # fix bug #6: registra l'irrigazione manuale in irrigated_today così la FSM
            # non scatena un secondo ciclo automatico nella stessa ora programmata
            # get_cached_time: mai I/O di rete sotto _fsm_lock — get_current_time()
            # poteva bloccare ~5s sul retry NTP, deadlockando main_loop() mentre le
            # pompe restano accese senza supervisione FSM (audit C1).
            now_dt = time_manager.get_cached_time()
            today_str = now_dt.strftime("%Y-%m-%d")
            if now_dt.hour in WATERING_HOURS:
                irrigated_today.setdefault(now_dt.hour, []).append(today_str)
            enter_state(State.IRRIGATING)
            bridge.call("start_irrigation")
            set_pump("irrigation", True)
            lcd_show_status(1)
        elif cmd == "stop_all":
            # Annulla un dosaggio/test manuale in corso: senza questo il thread
            # manuale, al risveglio, riaccendeva il ricircolo e rientrava in MIXING
            # dopo che l'utente aveva premuto stop.
            _manual_op_gen += 1
            _manual_op_until = 0
            # fix bug #manual-drain: se l'irrigazione è in corso, non saltare il DRAINING
            # (il drenaggio è necessario per non allagare il substrato tra un ciclo e l'altro).
            # In tutti gli altri stati → IDLE immediato (emergency stop).
            failed = _pumps_off(*_OFF_RPC)
            _dose_bill()
            if state == State.IRRIGATING:
                enter_state(State.DRAINING)
                lcd_show_status(7)
            else:
                enter_state(State.IDLE)
                lcd_show_status(0)
            if failed:
                return {"status": "error",
                        "message": f"STOP: spegnimento non confermato per {', '.join(failed)}"}
        elif cmd == "start_recirculation":
            if state != State.IDLE:
                print(f"[API] start_recirculation rifiutato: FSM in {state.name}")
                return {"status": "error", "message": f"FSM in {state.name}, attendere IDLE"}
            enter_state(State.RECIRCULATING)
            bridge.call("start_recirculation")
            set_pump("recirculation", True)
            lcd_show_status(4)
        elif cmd == "refill_on":
            if state != State.IDLE:
                print(f"[API] refill_on rifiutato: FSM in {state.name}")
                return {"status": "error", "message": f"FSM in {state.name}, attendere IDLE"}
            enter_state(State.REFILLING)
            bridge.call("refill_on")
            set_pump("refill", True)
            _refill_begin()
            lcd_show_status(5)
    
    return {"status": "ok", "cmd": cmd}

ui.expose_api("GET", "/api/command/{cmd}", on_command)

# API per stato sistema (pompe, prossima irrigazione, config)
def on_system_status():
    # get_cached_time: mai I/O di rete in un handler HTTP — con internet giù
    # get_current_time() poteva bloccare la risposta fino a ~5s per ritentare
    # il sync NTP/HTTP.
    now_dt = time_manager.get_cached_time()
    hour_now = now_dt.hour
    today_str = now_dt.strftime("%Y-%m-%d")

    # Calcola prossima irrigazione
    next_irrig = None
    for h in sorted(WATERING_HOURS):
        if h > hour_now:
            days_for_hour = irrigated_today.get(h, [])
            if today_str not in days_for_hour:
                next_irrig = f"{h:02d}:00"
                break
    if next_irrig is None:
        # Lista vuota = irrigazione automatica disattivata: prima qui era IndexError
        # e /api/system_status rispondeva 500 per sempre.
        next_irrig = (f"{sorted(WATERING_HOURS)[0]:02d}:00 (domani)" if WATERING_HOURS
                      else "disattivata")

    state_elapsed = round(elapsed_in_state())
    state_duration = _state_duration()
    state_remaining = max(0, state_duration - state_elapsed) if state_duration is not None else None
    hint = _idle_hint() if state == State.IDLE and not _manual_busy() else None

    return {
        "state": state.name,
        "state_detail": (_dose_label if state == State.DOSING else
                         _error_info["short"] if state == State.ERROR else
                         hint[0] if hint else None),
        # Testo esteso per il tooltip: perché siamo in ERROR (o perché in IDLE
        # non si corregge un valore fuori soglia) e cosa controllare.
        "state_detail_full": (_error_info["full"] if state == State.ERROR else
                              hint[1] if hint else None),
        # Il tab Dosing conta il cooldown nel browser invece di interrogare ogni 5s
        "manual_cooldown_sec": max(0, math.ceil(MANUAL_DOSE_COOLDOWN - (time.time() - _last_manual_dose_ts))),
        "state_elapsed_sec": state_elapsed,
        "state_duration_sec": state_duration,
        "state_remaining_sec": state_remaining,
        "pumps": pump_status,
        "next_irrigation": next_irrig,
        "watering_hours": WATERING_HOURS,
        "thresholds": {
            "ph_min": PH_MIN, "ph_max": PH_MAX,
            "ec_min": EC_MIN, "ec_max": EC_MAX,
        },
        "uptime_sec": round(time.time() - _app_start_ts),
        "sensor_interval": interval,
        "timings": {
            "irrigation_sec":    IRRIGATION_SEC,
            "mixing_sec":        MIXING_SEC,
            "dosing_sec":        DOSING_SEC,
            "recirculation_sec": RECIRCULATION_SEC,
            "refill_timeout_sec": REFILL_TIMEOUT_SEC,   # budget totale valvola aperta
            "refill_pulse_sec":   REFILL_PULSE_SEC,
            "refill_settle_sec":  REFILL_SETTLE_SEC,
            "drain_wait_sec":     DRAIN_WAIT_SEC,
        },
        "ec_calibration": {
            "voltage_zero": EC_CAL_V0,
            "voltage_ref":  EC_CAL_VREF,
            "ec_ref_ms":    EC_CAL_REF_MS,
            "temp_coeff":   EC_CAL_TCOEF,
        },
        "level_sensor": {
            "enabled":            LEVEL_ENABLED,
            "refill_distance_cm": LEVEL_REFILL_CM,
            "full_distance_cm":   LEVEL_FULL_CM,
            "tank_empty_cm":      LEVEL_TANK_EMPTY_CM,
            "tank_full_cm":       LEVEL_TANK_FULL_CM,
            "median_samples":     LEVEL_MEDIAN_SAMPLES,
        },
        "refill": {
            "water_off": WATER_OFF,
            "low_max_hours": LOW_MAX_HOURS,
            "low_hours": None if _low_hours() is None else round(_low_hours(), 2),
        },
        "mcu_healthy": _mcu_healthy,
        "mcu_last_ok_sec_ago": round(time.time() - _last_mcu_ok_ts),
        "battery": litime_battery.snapshot(),
    }

ui.expose_api("GET", "/api/system_status", on_system_status)

# Risposta standard quando una modifica è applicata in memoria ma la scrittura
# su disco è fallita (es. config/ non scrivibile). Evita il falso "ok" → la UI
# mostra un errore esplicito e l'utente sa che al riavvio andrà persa.
def _persist_error(e, path=None):
    where = f" ({path})" if path else " (config/ non scrivibile)"
    return {"status": "error",
            "message": (f"Applicato in memoria ma NON salvato su disco{where}: "
                        f"{e}. Andrà perso al riavvio.")}


def _num(s, current):
    """Parametro float opzionale da querystring: "" → valore corrente.
    NaN/inf rifiutati: float("nan") passava tutti i confronti di validazione."""
    if s == "":
        return current
    v = float(s)
    if not math.isfinite(v):
        raise ValueError(f"valore non valido: {s}")
    return v


# API per aggiornamento configurazione da UI
def on_update_config(ph_min: str = "", ph_max: str = "", ec_min: str = "", ec_max: str = "",
                     sensor_interval: str = "",
                     irrigation_sec: str = "", mixing_sec: str = "",
                     dosing_sec: str = "", recirculation_sec: str = "",
                     refill_timeout_sec: str = "", drain_wait_sec: str = "",
                     watering_hours: str = "",
                     level_enabled: str = "", refill_distance_cm: str = "",
                     full_distance_cm: str = "", tank_empty_cm: str = "",
                     tank_full_cm: str = "", level_median_samples: str = "",
                     ec_cal_v0: str = "", ec_cal_vref: str = "", ec_cal_ref_ms: str = "",
                     ec_cal_tcoef: str = "", water_off: str = "", low_max_hours: str = ""):
    global PH_MIN, PH_MAX, EC_MIN, EC_MAX, interval
    global IRRIGATION_SEC, MIXING_SEC, DOSING_SEC, RECIRCULATION_SEC
    global REFILL_TIMEOUT_SEC, DRAIN_WAIT_SEC
    global LEVEL_ENABLED, LEVEL_REFILL_CM, LEVEL_FULL_CM, WATER_OFF, LOW_MAX_HOURS
    global LEVEL_TANK_EMPTY_CM, LEVEL_TANK_FULL_CM, LEVEL_MEDIAN_SAMPLES
    global EC_CAL_V0, EC_CAL_VREF, EC_CAL_REF_MS, EC_CAL_TCOEF
    try:
        # audit H2: le soglie/timing globali si leggono nel main_loop sotto
        # _fsm_lock (need_dosing/start_dosing). Muta l'intero gruppo sotto lo
        # stesso lock così il main_loop non legge mai un set parziale (es. PH_MIN
        # nuovo + PH_MAX vecchio → dose falso-positivo). Nessun I/O qui dentro:
        # save_config su disco resta FUORI dal lock. I return di validazione
        # rilasciano il lock tramite il context manager.
        with _fsm_lock:
            # Parsing e validazione di TUTTO prima di mutare qualsiasi globale:
            # prima soglie e timing venivano scritti subito e un errore di
            # validazione più sotto (es. calibrazione EC) lasciava in memoria un
            # set parziale, attivo ma mai salvato né propagato al PID.
            new_ph_min = _num(ph_min, PH_MIN)
            new_ph_max = _num(ph_max, PH_MAX)
            new_ec_min = _num(ec_min, EC_MIN)
            new_ec_max = _num(ec_max, EC_MAX)
            # min >= max faceva scattare need_dosing() a ogni ciclo.
            if not new_ph_min < new_ph_max:
                return {"status": "error", "message": "ph_min deve essere < ph_max"}
            if not new_ec_min < new_ec_max:
                return {"status": "error", "message": "ec_min deve essere < ec_max"}

            # Calibrazione EC (2 punti). Valida che lo span tensione sia positivo.
            new_v0   = _num(ec_cal_v0,     EC_CAL_V0)
            new_vref = _num(ec_cal_vref,   EC_CAL_VREF)
            new_ref  = _num(ec_cal_ref_ms, EC_CAL_REF_MS)
            if new_vref <= new_v0:
                return {"status": "error",
                        "message": "ec_cal_vref deve essere > ec_cal_v0"}
            if new_ref <= 0:
                return {"status": "error",
                        "message": "ec_cal_ref_ms deve essere > 0"}
            new_tc = _num(ec_cal_tcoef, EC_CAL_TCOEF)
            # 0 = compensazione spenta. Il limite superiore evita che un refuso
            # (0.2 invece di 0.02) faccia esplodere il denominatore a bassa temperatura.
            if not (0.0 <= new_tc <= 0.05):
                return {"status": "error",
                        "message": "ec_cal_tcoef fuori range: atteso 0 (spento) … 0.05 /°C"}

            # --- Sensore livello a ultrasuoni ---
            # La distanza CRESCE quando la vasca si svuota → refill > pieno, vuota > piena.
            new_refill = _num(refill_distance_cm, LEVEL_REFILL_CM)
            new_full   = _num(full_distance_cm,   LEVEL_FULL_CM)
            new_empty  = _num(tank_empty_cm,      LEVEL_TANK_EMPTY_CM)
            new_tfull  = _num(tank_full_cm,       LEVEL_TANK_FULL_CM)
            if new_refill <= new_full:
                return {"status": "error",
                        "message": "refill_distance_cm deve essere > full_distance_cm"}
            if new_empty <= new_tfull:
                return {"status": "error",
                        "message": "tank_empty_cm deve essere > tank_full_cm"}

            # Upper bound oltre al lower bound: evita valori assurdi dalla UI e
            # garantisce il contratto col failsafe watchdog MCU (heartbeat
            # get_sensor_data ogni `interval` ≤ 120s < FAILSAFE_TIMEOUT_MS 180s).
            new_interval = max(5, min(int(sensor_interval), 120)) if sensor_interval else interval
            new_irr  = max(10, min(int(irrigation_sec), 1800))    if irrigation_sec    else IRRIGATION_SEC
            new_mix  = max(10, min(int(mixing_sec), 1800))        if mixing_sec        else MIXING_SEC
            new_dose = max(1,  min(int(dosing_sec), 120))         if dosing_sec        else DOSING_SEC
            new_rec  = max(10, min(int(recirculation_sec), 1800)) if recirculation_sec else RECIRCULATION_SEC
            new_rto  = max(10, min(int(refill_timeout_sec), 1800)) if refill_timeout_sec else REFILL_TIMEOUT_SEC
            new_drain = max(10, min(int(drain_wait_sec), 3600))   if drain_wait_sec    else DRAIN_WAIT_SEC
            new_median = max(1, int(level_median_samples)) if level_median_samples else LEVEL_MEDIAN_SAMPLES
            new_low_h = max(1.0, min(_num(low_max_hours, LOW_MAX_HOURS), 720.0))

            # Validazione superata: da qui in poi solo assegnazioni.
            PH_MIN, PH_MAX, EC_MIN, EC_MAX = new_ph_min, new_ph_max, new_ec_min, new_ec_max
            EC_CAL_V0, EC_CAL_VREF, EC_CAL_REF_MS, EC_CAL_TCOEF = new_v0, new_vref, new_ref, new_tc
            interval, IRRIGATION_SEC, MIXING_SEC, DOSING_SEC = new_interval, new_irr, new_mix, new_dose
            RECIRCULATION_SEC, REFILL_TIMEOUT_SEC, DRAIN_WAIT_SEC = new_rec, new_rto, new_drain
            if watering_hours:
                parsed = sorted(set(
                    int(h) for h in watering_hours.split(",")
                    if h.strip().lstrip("-").isdigit() and 0 <= int(h.strip()) <= 23
                ))
                WATERING_HOURS[:] = parsed  # modifica in-place per mantenere il riferimento
            LEVEL_REFILL_CM     = new_refill
            LEVEL_FULL_CM       = new_full
            LEVEL_TANK_EMPTY_CM = new_empty
            LEVEL_TANK_FULL_CM  = new_tfull
            if level_enabled != "":
                LEVEL_ENABLED = level_enabled.strip().lower() in ("1", "true", "on", "yes")
            LEVEL_MEDIAN_SAMPLES = new_median
            LOW_MAX_HOURS = new_low_h
            if water_off != "":
                _was_off, WATER_OFF = WATER_OFF, water_off.strip().lower() in ("1", "true", "on", "yes")
                if WATER_OFF and not _was_off and _low_since:
                    _set_low_since(now_ts())   # le ore contano da quando lo si dichiara

            # Persisti su config.json
            CFG["thresholds"]["ph_min"] = PH_MIN
            CFG["thresholds"]["ph_max"] = PH_MAX
            CFG["thresholds"]["ec_min"] = EC_MIN
            CFG["thresholds"]["ec_max"] = EC_MAX
            CFG["timings"]["interval"]          = interval
            CFG["timings"]["irrigation_sec"]    = IRRIGATION_SEC
            CFG["timings"]["mixing_sec"]        = MIXING_SEC
            CFG["timings"]["dosing_sec"]        = DOSING_SEC
            CFG["timings"]["recirculation_sec"] = RECIRCULATION_SEC
            CFG["timings"]["refill_timeout_sec"] = REFILL_TIMEOUT_SEC
            CFG["timings"]["drain_wait_sec"]     = DRAIN_WAIT_SEC
            CFG["schedule"]["watering_hours"]   = WATERING_HOURS
            CFG.setdefault("level_sensor", {})
            CFG["level_sensor"]["enabled"]            = LEVEL_ENABLED
            CFG["level_sensor"]["refill_distance_cm"] = LEVEL_REFILL_CM
            CFG["level_sensor"]["full_distance_cm"]   = LEVEL_FULL_CM
            CFG["level_sensor"]["tank_empty_cm"]      = LEVEL_TANK_EMPTY_CM
            CFG["level_sensor"]["tank_full_cm"]       = LEVEL_TANK_FULL_CM
            CFG["level_sensor"]["median_samples"]     = LEVEL_MEDIAN_SAMPLES
            CFG["refill"]["water_off"] = WATER_OFF
            CFG["refill"]["low_max_hours"] = LOW_MAX_HOURS
            CFG.setdefault("ec_calibration", {})
            CFG["ec_calibration"]["voltage_zero"] = EC_CAL_V0
            CFG["ec_calibration"]["voltage_ref"]  = EC_CAL_VREF
            CFG["ec_calibration"]["ec_ref_ms"]    = EC_CAL_REF_MS
            CFG["ec_calibration"]["temp_coeff"]   = EC_CAL_TCOEF
            # Fase 2: il setpoint PID dipende da min/max soglie → aggiorna live
            try:
                pid_controller.update_setpoints(PH_MIN, PH_MAX, EC_MIN, EC_MAX)
            except Exception as e:
                print(f"[PID] update_setpoints fail: {e}")
        print(f"[CONFIG] pH [{PH_MIN}-{PH_MAX}] EC [{EC_MIN}-{EC_MAX}] interval={interval}s "
              f"irrigation={IRRIGATION_SEC}s mixing={MIXING_SEC}s schedule={WATERING_HOURS}")
        # IMPORTANTE: le modifiche sopra sono già attive IN MEMORIA. Se la
        # scrittura su disco fallisce NON mentiamo con "ok": la UI deve sapere
        # che al riavvio i valori andranno persi (causa: config/ non scrivibile).
        try:
            config_manager.save_config(CFG, CONFIG_PATH)
        except (PermissionError, OSError) as e:
            print(f"[CONFIG] persist fail: {e}")
            return _persist_error(e, CONFIG_PATH)
        return {"status": "ok"}
    except (ValueError, TypeError) as e:
        return {"status": "error", "message": str(e)}

ui.expose_api("GET", "/api/config/update", on_update_config)

# ── Dosaggio manuale (rispetta soglie + safety) ──────────────────
MANUAL_DOSE_SEC = CFG["timings"]["manual_dose_sec"]
MANUAL_DOSE_COOLDOWN = CFG["timings"]["manual_dose_cooldown"]
_last_manual_dose_ts = 0
_manual_op_until = 0.0  # deadline: finche' now_ts()<questo una pompa manuale e' attiva -> main_loop NON avvia cicli automatici
_manual_op_gen = 0      # incrementato da stop_all: i thread manuali col gen vecchio si fermano

def _manual_busy():
    """True mentre un dosaggio o un test manuale guida pompe e stato. Il test
    lascia lo stato in IDLE: senza questo controllo un IRRIGATE o un dosaggio
    manuale partivano in sovrapposizione, e a fine test il thread spegneva la
    pompa sotto i piedi della FSM."""
    return time.time() < _manual_op_until

def _get_latest_sensors():
    """Legge sensori correnti per verifica safety."""
    try:
        data = _read_sensor_data()
        temp_c, ec_v, ph_mv, float_ok = [float(x) for x in data[:4]]
        ph_val = ph_sensor.read_PH(ph_mv, temp_c)
        ec_val = ec_from_voltage(ec_v, temp_c)
        # Lettura grezza ultrasuoni (no mediana: non tocca lo storico di main_loop)
        level_cm = _parse_level_cm(data)
        return {
            "ph": ph_val, "ec": ec_val, "temp": temp_c,
            "level": float_ok >= 0.5,            # safety primaria = galleggiante
            "level_cm": level_cm,
            "level_pct": _level_pct_from_cm(level_cm),
        }
    except Exception as e:
        print(f"[MANUAL] Errore lettura sensori: {e}")
        return None

def on_manual_dose(pump: str, duration: str = ""):
    """
    Dosaggio manuale singola pompa.
    pump = 'ph_down' | 'nutrients'
    Rispetta: soglie min/max, cooldown, stato FSM (solo da IDLE).
    """
    global _last_manual_dose_ts, _manual_op_until
    global _dose_label, _dose_active_sec, _dose_pid_kind

    # audit M6: duration arriva dall'URL — un valore non numerico faceva esplodere
    # int() con un 500 non gestito. Valida e rispondi con errore pulito.
    try:
        dose_sec = int(duration) if duration else MANUAL_DOSE_SEC
    except (ValueError, TypeError):
        return {"status": "error", "message": f"durata non valida: '{duration}'"}
    dose_sec = max(1, min(dose_sec, 30))  # clamp 1-30s

    # 1) Pre-check senza lock (fast path — evita acquisizione se chiaramente non IDLE)
    if state != State.IDLE:
        return {"status": "error", "message": f"FSM in {state.name}, attendere IDLE"}

    # 2) Cooldown (senza lock — la verifica definitiva avviene sotto lock)
    elapsed = time.time() - _last_manual_dose_ts
    if elapsed < MANUAL_DOSE_COOLDOWN:
        remaining = math.ceil(MANUAL_DOSE_COOLDOWN - elapsed)
        return {"status": "error", "message": f"Cooldown attivo, attendere {remaining}s"}

    # 3) Lettura sensori per safety check (fuori lock — può durare fino a 5s via Bridge)
    sensors = _get_latest_sensors()
    if sensors is None:
        return {"status": "error", "message": "Impossibile leggere sensori"}

    if not sensors["level"] and not _low_tolerated():
        return {"status": "error", "message": "Livello acqua basso, dosaggio non sicuro"}

    # 4) fix bug #4: acquisisce il lock prima di attivare la pompa.
    # Re-check stato dentro il lock perché main_loop potrebbe aver cambiato state
    # durante _get_latest_sensors() (che blocca per una RPC Bridge).
    with _fsm_lock:
        if state != State.IDLE:
            return {"status": "error", "message": f"FSM cambiata in {state.name}, attendere IDLE"}
        if _manual_busy():
            return {"status": "error", "message": "Un test attuatore è in corso, attendere la fine"}

        if pump == "ph_down":
            if sensors["ph"] <= PH_MIN:
                return {"status": "error", "message": f"pH gia basso ({sensors['ph']:.2f} <= {PH_MIN}), non serve pH down"}
            print(f"[MANUAL] pH down manuale per {dose_sec}s (pH attuale: {sensors['ph']:.2f})")
            bridge.call("ph_down_on")
            set_pump("ph_down", True)
            _dose_label = "pH"

        elif pump == "nutrients":
            if sensors["ec"] >= EC_MAX:
                return {"status": "error", "message": f"EC gia alto ({sensors['ec']:.3f} >= {EC_MAX}), non serve nutrienti"}
            print(f"[MANUAL] Nutrienti manuali per {dose_sec}s (EC attuale: {sensors['ec']:.3f})")
            bridge.call("nutrients_on")
            set_pump("nutrients", True)
            _dose_label = "EC"

        else:
            return {"status": "error", "message": f"Pompa '{pump}' non valida (usa ph_down o nutrients)"}

        # Stato sincronizzato: il dosaggio manuale entra in DOSING come quello
        # automatico (header + pompe coerenti). Il main_loop si ferma finché
        # _manual_op_until è attivo; il thread _stop_manual_dose guiderà
        # DOSING→MIXING→IDLE.
        t_on = time.time()
        _manual_op_until = t_on + dose_sec + 2.0
        gen = _manual_op_gen           # cambia se arriva stop_all mentre il thread dorme
        _dose_pid_kind = None          # dose manuale: nessun PID supervisor
        _dose_active_sec = dose_sec    # countdown DOSING corretto in UI
        enter_state(State.DOSING)
        lcd_show_status(2)

    # 5) Log ciclo "before" su DB (per tabella Dosaggi UI + flag source=manual)
    ts_start = int(datetime.datetime.now(tz).timestamp() * 1000)
    ph_before = float(sensors["ph"])
    ec_before = float(sensors["ec"])
    try:
        db.write_sample("dosing_ph_before", ph_before, ts_start)
        db.write_sample("dosing_ec_before", ec_before, ts_start)
        db.write_sample("dose_source", 1, ts_start)  # 1 = manual
    except Exception as e:
        print(f"[DB] manual dose before write fail: {e}")

    # 6) Timer: spegni dopo dose_sec + log "after"
    _last_manual_dose_ts = time.time()

    def _stop_manual_dose():
        global _manual_op_until, _dose_label, _dose_active_sec
        time.sleep(dose_sec)
        # Tieni il guard del main_loop attivo per TUTTA la sequenza residua
        # (stop pompa → mix → IDLE), senza buchi tra le fasi: così la FSM
        # automatica non si intromette mentre il thread guida le transizioni.
        # fix bug #4: lock per disattivare la pompa in modo atomico
        # fix bug #5: try/except intorno alla RPC bridge — se la chiamata fallisce
        # il thread non deve crashare prima di aggiornare i livelli liquidi.
        # audit C2: il guard _manual_op_until si rinnova SOTTO _fsm_lock, coerente
        # con la lettura del main_loop (anch'essa sotto lock) — niente finestra in
        # cui il main_loop vede il deadline scaduto mentre il thread lo estende.
        try:
            with _fsm_lock:
                _manual_op_until = time.time() + MIXING_SEC + 10.0
                if _pumps_off(pump):
                    print(f"[MANUAL] {pump} OFF NON confermato dopo {dose_sec}s — resta ON in UI")
                    _dose_overrun[pump] = (t_on, dose_sec)   # se la spegne l'MCU: _on_mcu_cutoff
                else:
                    print(f"[MANUAL] {pump} OFF dopo {dose_sec}s")
        except Exception as e:
            print(f"[MANUAL] bridge stop fail ({pump}): {e} — decremento livello comunque")
        # Decrementa livello bottiglia + log dispense (post-lock per non bloccare RPC)
        _manual_ml_dispensed = None
        try:
            disp = liquids_manager.register_dose(pump, dose_sec, source="manual")
            if disp is not None:
                _manual_ml_dispensed = disp.get("ml_dispensed")
                print(f"[LIQUIDS] manual dispense: {pump} → {_manual_ml_dispensed:.2f} ml "
                      f"(livello residuo: {disp.get('current_level_ml', '?'):.1f} ml)")
                ui.send_message("liquids_update", liquids_manager.summary())
        except Exception as e:
            print(f"[LIQUIDS] register_dose manual fail: {e}")
        # Aggiorna cap orario PID — il dosaggio manuale consuma capacità della pompa
        # alla stessa stregua di un dosaggio automatico (fix bug #manual-pid).
        if _manual_ml_dispensed is not None:
            pid_kind = "ph" if pump == "ph_down" else "ec"
            try:
                pid_controller.register_executed_dose(pid_kind, _manual_ml_dispensed)
                print(f"[PID] manual dose registrata: {pid_kind} +{_manual_ml_dispensed:.2f} ml nel cap orario")
            except Exception as e:
                print(f"[PID] register_executed_dose manual fail: {e}")
        # Issue 5: MIX (ricircolo) come il dosaggio automatico (DOSING→MIXING).
        # Stato sincronizzato: enter_state(MIXING) allinea header e pompe; il
        # main_loop resta fermo (guard _manual_op_until impostato in cima al thread).
        # audit C2: guard rinnovato sotto _fsm_lock (vedi nota sopra).
        try:
            with _fsm_lock:
                if _manual_op_gen != gen:
                    print("[MANUAL] stop_all durante la dose: niente MIX")
                    return
                _manual_op_until = time.time() + MIXING_SEC + 10.0
                bridge.call("start_recirculation")
                set_pump("recirculation", True)
                enter_state(State.MIXING)
                lcd_show_status(3)
            print(f"[MANUAL] MIX (ricircolo) per {MIXING_SEC}s")
            time.sleep(MIXING_SEC)
        except Exception as e:
            print(f"[MANUAL] mix fail: {e}")

        # Fine mix: stop ricircolo e ritorno a IDLE (ultima transizione, sempre
        # eseguita così lo stato non resta bloccato su MIXING).
        try:
            with _fsm_lock:
                if _manual_op_gen != gen:
                    print("[MANUAL] stop_all durante il MIX: stato già gestito dallo stop")
                    return
                bridge.call("stop_recirculation")
                set_pump("recirculation", False)
                _dose_label = None
                _dose_active_sec = None
                enter_state(State.IDLE)
                lcd_show_status(0)
        except Exception as e:
            print(f"[MANUAL] stop recirc fail: {e}")
            with _fsm_lock:
                set_pump("recirculation", False)
                _dose_label = None
                _dose_active_sec = None
                enter_state(State.IDLE)

        # Lettura "after" (post-mix, riflette la soluzione omogeneizzata)
        after = _get_latest_sensors()
        ts_end = int(datetime.datetime.now(tz).timestamp() * 1000)
        if after is not None:
            try:
                db.write_sample("dosing_ph_after", float(after["ph"]), ts_end)
                db.write_sample("dosing_ec_after", float(after["ec"]), ts_end)
            except Exception as e:
                print(f"[DB] manual dose after write fail: {e}")
            print(f"[MANUAL] ciclo: pH {ph_before:.2f}→{after['ph']:.2f}, EC {ec_before:.3f}→{after['ec']:.3f}")
            dose_log.record(ts_end, ph_before, after["ph"],
                            ec_before, after["ec"], source="manual",
                            pump=pump, ml=_manual_ml_dispensed)
        else:
            try:
                db.write_sample("dosing_ph_after", float('nan'), ts_end)
                db.write_sample("dosing_ec_after", float('nan'), ts_end)
            except Exception as e:
                print(f"[DB] manual dose after NaN write fail: {e}")
        # enter_state(IDLE) ha già invalidato la cache analitica.
        _analytics_invalidate()
        # audit M4: sequenza completa e stato a IDLE → libera subito il guard sotto
        # lock, così il main_loop riprende senza aspettare il margine residuo (~10s).
        # Ogni fase ha già il suo try/except + transizione IDLE "sempre eseguita":
        # se qualcosa lancia fuori da quei blocchi, il guard scade comunque da solo
        # (deadline assoluto), quindi resta self-healing.
        with _fsm_lock:
            _manual_op_until = 0

    threading.Thread(target=_stop_manual_dose, daemon=True).start()

    return {
        "status": "ok",
        "pump": pump,
        "duration": dose_sec,
        "sensors_before": {
            "ph": round(sensors["ph"], 2),
            "ec": round(sensors["ec"], 3),
        },
    }

ui.expose_api("GET", "/api/manual_dose/{pump}", on_manual_dose)
ui.expose_api("GET", "/api/manual_dose/{pump}/{duration}", on_manual_dose)

# Endpoint per leggere sensori attuali (usato dalla UI per feedback)
def on_current_sensors():
    # Ultima lettura del main_loop se recente: nessuna RPC. Prima ogni chiamata
    # era una get_sensor_data sul bridge (il tab Dosing la faceva ogni 5s per
    # ogni browser aperto). Il dosaggio manuale continua a leggere dal vivo.
    fresh = _last_values and time.time() - _last_values["ts"] < 2.5 * interval
    sensors = _last_values if fresh else _get_latest_sensors()
    if sensors is None:
        return {"status": "error"}
    return {
        "status": "ok",
        "ph": round(sensors["ph"], 2),
        "ec": round(sensors["ec"], 3),
        "temp": round(sensors["temp"], 1),
        "level": sensors["level"],
        "level_cm": sensors.get("level_cm"),
        "level_pct": sensors.get("level_pct"),
        "thresholds": {"ph_min": PH_MIN, "ph_max": PH_MAX, "ec_min": EC_MIN, "ec_max": EC_MAX},
        "fsm_state": state.name,
        "cooldown_remaining": max(0, math.ceil(MANUAL_DOSE_COOLDOWN - (time.time() - _last_manual_dose_ts))),
    }

ui.expose_api("GET", "/api/current_sensors", on_current_sensors)

# API per reset manuale da stato ERROR (utile senza intervento fisico)
def on_error_reset():
    global _error_ok_count, _error_last_alert_ts
    # fix bug #4: lock per serializzare con main_loop
    with _fsm_lock:
        if state != State.ERROR:
            return {"status": "ok", "message": f"FSM gia' in {state.name}"}
        _error_ok_count = 0
        _error_last_alert_ts = 0  # audit H3: pronto a riallertare al prossimo ERROR
        enter_state(State.IDLE)
        lcd_show_status(0)
    print("[API] Reset manuale ERROR → IDLE")
    return {"status": "ok"}

ui.expose_api("GET", "/api/error_reset", on_error_reset)

# ============================================================================
# Cache TTL per gli endpoint analitici derivati (dosaggi, refills, consumi).
# I dati sottostanti cambiano solo quando avviene un dosaggio o una ricarica
# (eventi rari, distanziati dal cooldown), ma la UI può richiedere gli endpoint
# più volte ravvicinate (ingresso tab, eventi socket, più client aperti) e ogni
# richiesta costava 5-10 query InfluxDB sulla board. La cache viene svuotata
# ad ogni transizione FSM e ad ogni dosaggio manuale/ricarica registrata.
# ============================================================================
_analytics_cache = {}
_analytics_cache_lock = threading.Lock()
_ANALYTICS_TTL_SEC = 60.0

def _analytics_cached(key, builder):
    now = time.time()
    with _analytics_cache_lock:
        hit = _analytics_cache.get(key)
        if hit and hit[0] > now:
            return hit[1]
    val = builder()
    # Non cachare risposte di errore (es. DB momentaneamente non pronto)
    is_err = isinstance(val, dict) and ("error" in val or val.get("status") == "error")
    if not is_err:
        with _analytics_cache_lock:
            _analytics_cache[key] = (now + _ANALYTICS_TTL_SEC, val)
    return val

def _analytics_invalidate():
    with _analytics_cache_lock:
        _analytics_cache.clear()

# API storico cicli dosaggio: servito dall'event-log in memoria (dose_log,
# stesso pattern di /api/fsm e /api/refills). Il vecchio pairing per-request
# dei bucket DB aveva due difetti visti in campo: il limit troncava i giorni
# più RECENTI sulle finestre lunghe, e i tentativi bloccati (after=NaN,
# scartato) venivano accoppiati con l'after del primo ciclo reale successivo
# anche a giorni di distanza (cicli fantasma). _build_dosaggio resta solo per
# il backfill una tantum.
def on_dosaggio(days: str = "7"):
    try:
        d = max(1, min(int(days), 365))
    except (TypeError, ValueError) as e:
        return {"error": str(e)}
    _ensure_dose_backfill()
    now_ms = int(datetime.datetime.now(tz).timestamp() * 1000)
    return dose_log.history(days=d, now_ms=now_ms)

_dose_backfill_lock = threading.Lock()

def _ensure_dose_backfill():
    """Import una tantum dei cicli storici dal DB nell'event-log (30 giorni,
    come il backfill dei refill). Da lì in poi /api/dosaggio non tocca il DB."""
    if dose_log.is_backfilled():
        return
    if not _dose_backfill_lock.acquire(blocking=False):
        return  # backfill già in corso su un altro thread
    try:
        if dose_log.is_backfilled():
            return
        cycles = _build_dosaggio(30)
        if isinstance(cycles, dict):
            # Errore DB: non marcare backfilled, riproverà alla prossima richiesta
            print(f"[DOSE][LOG] backfill fallito (riproverò): {cycles.get('error')}")
            return
        events = [(c["ts"], {"ph_before": c["ph_before"], "ph_after": c["ph_after"],
                             "ec_before": c["ec_before"], "ec_after": c["ec_after"],
                             "source": c["source"]})
                  for c in cycles if c.get("ts") is not None]
        dose_log.merge_backfill(events)
        print(f"[DOSE][LOG] backfill dal DB completato: {len(events)} cicli storici")
    finally:
        _dose_backfill_lock.release()

def _build_dosaggio(d):
    try:
        start = f"-{d}d"
        aggr  = "2m"   # dosing before/after sono almeno 5 min apart: 2m è sicuro
        # Limit = tutti i bucket del periodo: d giorni × 1440 min/gg ÷ 2 min + margine
        lim = d * 1440 // 2 + 20
        ph_b = db.read_samples(measure="dosing_ph_before", start_from=start, aggr_window=aggr, aggr_func="mean", limit=lim) or []
        ph_a = db.read_samples(measure="dosing_ph_after",  start_from=start, aggr_window=aggr, aggr_func="mean", limit=lim) or []
        ec_b = db.read_samples(measure="dosing_ec_before", start_from=start, aggr_window=aggr, aggr_func="mean", limit=lim) or []
        ec_a = db.read_samples(measure="dosing_ec_after",  start_from=start, aggr_window=aggr, aggr_func="mean", limit=lim) or []

        # Converti in dict ts_ms -> value per lookup O(1)
        def to_map(samples):
            return {s[1]: s[2] for s in samples if s[2] is not None and not math.isnan(s[2])}

        src_raw = db.read_samples(measure="dose_source", start_from=start,
                                  aggr_window=aggr, aggr_func="max", limit=lim) or []
        src_map = {s[1]: int(round(s[2])) for s in src_raw
                   if s[2] is not None and not math.isnan(s[2])}

        ph_a_map = to_map(ph_a)
        ec_b_map = to_map(ec_b)
        ec_a_map = to_map(ec_a)
        ph_a_ts  = sorted(ph_a_map.keys())   # timestamp after in ordine

        cycles = []
        # Pairing two-pointer O(n): before e after sono entrambi in ordine
        # cronologico, quindi l'indice sugli after avanza solo in avanti.
        # Prima per OGNI before si riscandiva l'intera lista after dall'inizio
        # (O(n²)): con mesi di cicli il costo cresceva quadraticamente.
        a_idx = 0
        n_after = len(ph_a_ts)
        for s in sorted(ph_b, key=lambda r: r[1]):
            before_ts   = s[1]
            ph_before_v = s[2]
            if ph_before_v is None or math.isnan(ph_before_v):
                continue
            # Primo after con ts > before_ts (i precedenti sono già consumati)
            while a_idx < n_after and ph_a_ts[a_idx] <= before_ts:
                a_idx += 1
            if a_idx >= n_after:
                break
            after_ts = ph_a_ts[a_idx]
            # In un ciclo reale l'after arriva ~DOSING+MIXING dopo il before
            # (minuti). Un gap maggiore = tentativo bloccato (il suo after NaN è
            # stato scartato): si salta il before SENZA consumare l'after, che
            # appartiene a un ciclo successivo. Senza questo tetto i tentativi a
            # bottiglia vuota generavano cicli fantasma con after di giorni dopo.
            b_ms = _sample_ts_ms(before_ts)
            a_ms = _sample_ts_ms(after_ts)
            if b_ms is None or a_ms is None or (a_ms - b_ms) > 30 * 60_000:
                continue
            a_idx += 1
            ph_after_v = ph_a_map[after_ts]

            ec_before_v = ec_b_map.get(before_ts)
            ec_after_v  = ec_a_map.get(after_ts)
            delta_ec = (
                round(ec_after_v - ec_before_v, 3)
                if ec_before_v is not None and ec_after_v is not None else None
            )
            # source: 1=manuale, 0=auto — cerca nel bucket più vicino al before_ts
            src_val = src_map.get(before_ts)
            source  = "manual" if src_val == 1 else "auto"

            cycles.append({
                "ts":        b_ms,   # epoch-ms (stesso formato di dose_log)
                "ph_before": round(ph_before_v, 2),
                "ph_after":  round(ph_after_v, 2),
                "delta_ph":  round(ph_after_v - ph_before_v, 3),
                "ec_before": round(ec_before_v, 3) if ec_before_v is not None else None,
                "ec_after":  round(ec_after_v, 3)  if ec_after_v  is not None else None,
                "delta_ec":  delta_ec,
                "source":    source,
            })
        return list(reversed(cycles))   # newest first
    except Exception as e:
        return {"error": str(e)}

ui.expose_api("GET", "/api/dosaggio",        on_dosaggio)
ui.expose_api("GET", "/api/dosaggio/{days}", on_dosaggio)

# API storico transizioni FSM (legge da InfluxDB, dedup + durate server-side)
_FSM_STATE_NAMES = {
    0: "IDLE", 1: "REFILLING", 2: "IRRIGATING", 3: "DOSING",
    4: "MIXING", 5: "RECIRCULATING", 6: "ERROR", 7: "DRAINING",
}


def _sample_ts_ms(ts):
    """Normalizza il timestamp di read_samples in epoch-ms (int).
    Il MockTimeSeriesStore (SIM) ritorna int ms; il TimeSeriesStore reale
    (InfluxDB App Lab) ritorna stringhe ISO-8601. Senza questo, l'aritmetica
    sulle durate (next_ts - ts) sollevava TypeError in produzione. Ritorna None
    se non parsabile (il campione viene scartato dal chiamante)."""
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

_fsm_backfill_lock = threading.Lock()

def _ensure_fsm_backfill():
    """Import una tantum dello storico fsm_state dal DB nell'event-log.

    Serve solo alla prima richiesta dopo l'introduzione del log (o se il file
    viene perso): da lì in poi /api/fsm non tocca più il DB. La vecchia query
    (aggregateWindow a bucket da 1s su 7 giorni, ad OGNI richiesta, ogni 7s
    con il tab System aperto) era la singola operazione ricorrente più
    costosa dell'app. fsm_state è un evento sparso: a 1s ogni transizione è un
    punto distinto (distano sempre ≥1s), quindi "max" è la transizione stessa.
    Era "last", che il brick rifiuta: sulla board il backfill falliva sempre."""
    if fsm_log.is_backfilled():
        return
    if not _fsm_backfill_lock.acquire(blocking=False):
        return  # backfill già in corso su un altro thread
    try:
        if fsm_log.is_backfilled():
            return
        raw = db.read_samples(measure="fsm_state",
                              start_from=f"-{fsm_log.RETENTION_DAYS}d",
                              aggr_window="1s", aggr_func="max", limit=5000) or []
        events = []
        prev_val = None
        for s in raw:
            if s[2] is None or (isinstance(s[2], float) and math.isnan(s[2])):
                continue
            v = int(round(s[2]))
            if v == prev_val:
                continue  # dedup artefatti di aggregazione
            ts_ms = _sample_ts_ms(s[1])
            if ts_ms is None:
                continue
            events.append((ts_ms, _FSM_STATE_NAMES.get(v, f"STATE_{v}")))
            prev_val = v
        fsm_log.merge_backfill(events)
        print(f"[FSM][LOG] backfill dal DB completato: {len(events)} transizioni storiche")
    except Exception as e:
        # Non marcare backfilled: riproverà alla prossima richiesta
        print(f"[FSM][LOG] backfill fallito (riproverò): {e}")
    finally:
        _fsm_backfill_lock.release()

def on_fsm_history(days: str = "7"):
    try:
        d = max(1, min(int(days), 365))
        _ensure_fsm_backfill()
        now_ms = int(datetime.datetime.now(tz).timestamp() * 1000)
        result = []
        for ev in fsm_log.history(days=d, now_ms=now_ms):
            # Salta periodi IDLE lunghi (non informativi; include le notti
            # a sistema spento, chiuse dall'evento IDLE registrato al boot)
            if ev["state"] == "IDLE" and ev["duration_min"] > 60:
                continue
            result.append(ev)
        return list(reversed(result))   # newest first
    except Exception as e:
        return {"error": str(e)}

ui.expose_api("GET", "/api/fsm",        on_fsm_history)
ui.expose_api("GET", "/api/fsm/{days}", on_fsm_history)

# Eventi da sovrapporre ai grafici pH/EC: inizio di dosaggi, rabbocchi vasca e
# irrigazioni. Dal log FSM (istanti esatti, e per i DOSING la pompa: dettaglio
# pH|EC) e dal dose_log (ml e sorgente): niente query DB.
_DOSE_PUMP = {"pH": "ph_down", "EC": "nutrients"}

def on_chart_events(days: str = "1"):
    try:
        d = max(1, min(int(days), fsm_log.RETENTION_DAYS))
    except (TypeError, ValueError) as e:
        return {"error": str(e)}
    _ensure_fsm_backfill()
    _ensure_dose_backfill()
    now_ms = int(datetime.datetime.now(tz).timestamp() * 1000)
    fsm = fsm_log.history(days=d, now_ms=now_ms)
    dosing = [i for i, ev in enumerate(fsm) if ev["state"] == "DOSING"]
    # ml e sorgente di ogni DOSING dal dose_log (regole in dose_log.pair_to_dosing)
    rows = list(reversed(dose_log.history(days=d, now_ms=now_ms)))   # cronologico
    row_of = {dosing[k]: r for k, r in
              dose_log.pair_to_dosing([fsm[i]["ts"] for i in dosing], rows).items()}
    out = []
    for i, ev in enumerate(fsm):
        ts, st = ev["ts"], ev["state"]
        if st == "IRRIGATING":
            out.append({"ts": ts, "kind": "irrigation"})
        elif st == "REFILLING":
            out.append({"ts": ts, "kind": "refill", "min": ev["duration_min"]})
        elif st == "DOSING":
            m = row_of.get(i) or {}
            out.append({"ts": ts, "kind": "dose",
                        "pump": _DOSE_PUMP.get(ev.get("detail")) or m.get("pump"),
                        "ml": m.get("ml"), "source": m.get("source")})
    return out

ui.expose_api("GET", "/api/chart_events/{days}", on_chart_events)

# API registro ricariche liquidi (pH down / nutrienti)
def on_refill(liquid_type: str):
    if liquid_type not in {"ph_down", "nutrients"}:
        return {"error": "tipo non valido (usa ph_down o nutrients)"}
    # BUG FIX: usa ms (come il resto del codice), non now_ts() che ritorna secondi
    ts = int(datetime.datetime.now(tz).timestamp() * 1000)
    try:
        db.write_sample(f"refill_{liquid_type}", 1, ts)
    except Exception as e:
        return {"error": str(e)}
    # BUG FIX: prima loggava solo l'evento senza toccare l'inventario bottiglia:
    # il livello restava a 0 e la protezione dry-run continuava a bloccare il
    # dosaggio. Ora ricarica anche liquids_manager (composizione invariata),
    # come il refill v2 di /api/liquids/refill/{bottle_id}.
    try:
        if liquids_manager.record_refill(liquid_type, {}) is None:
            return {"error": f"bottle '{liquid_type}' sconosciuta"}
    except (PermissionError, OSError) as e:
        return _persist_error(e, LIQUIDS_CONFIG_PATH)
    refill_log.record(liquid_type, ts)
    _analytics_invalidate()
    try:
        ui.send_message("liquids_update", liquids_manager.summary())
    except Exception:  # noqa: BLE001
        pass
    return {"ok": True, "ts": ts, "type": liquid_type}

_refill_backfill_lock = threading.Lock()

def _ensure_refill_backfill():
    """Import una tantum delle ricariche storiche dal DB nell'event-log.

    La vecchia /api/refills ricostruiva gli eventi scandendo bucket da 1
    minuto su tutto il periodo (10k+ bucket per 7 giorni) ad ogni richiesta.
    Qui la scansione gira un'unica volta su una finestra di 30 giorni (la UI
    mostra 7 giorni); da lì in poi l'endpoint serve dalla memoria."""
    if refill_log.is_backfilled():
        return
    if not _refill_backfill_lock.acquire(blocking=False):
        return  # backfill già in corso su un altro thread
    try:
        if refill_log.is_backfilled():
            return
        _BACKFILL_DAYS = 30
        lim = _BACKFILL_DAYS * 1440 + 20
        events = []
        for meas, rtype in (("refill_ph_down", "ph_down"),
                            ("refill_nutrients", "nutrients")):
            raw = db.read_samples(measure=meas, start_from=f"-{_BACKFILL_DAYS}d",
                                  aggr_window="1m", aggr_func="sum", limit=lim) or []
            for s in raw:
                if s[2] is not None and not math.isnan(s[2]) and s[2] > 0:
                    ts_ms = _sample_ts_ms(s[1])
                    if ts_ms is not None:
                        events.append((ts_ms, rtype))
        refill_log.merge_backfill(events)
        print(f"[REFILL][LOG] backfill dal DB completato: {len(events)} ricariche storiche")
    except Exception as e:
        # Non marcare backfilled: riproverà alla prossima richiesta
        print(f"[REFILL][LOG] backfill fallito (riproverò): {e}")
    finally:
        _refill_backfill_lock.release()

def on_refill_history(days: str = "7"):
    try:
        d = max(1, min(int(days), 365))
        _ensure_refill_backfill()
        now_ms = int(datetime.datetime.now(tz).timestamp() * 1000)
        return refill_log.history(days=d, now_ms=now_ms)
    except Exception as e:
        return {"error": str(e)}

ui.expose_api("POST", "/api/refill/{liquid_type}", on_refill)
ui.expose_api("GET",  "/api/refills",              on_refill_history)
ui.expose_api("GET",  "/api/refills/{days}",       on_refill_history)

# ============================================================================
# API LIQUIDI (Fase 1: config bottiglie, livelli, test pompe, refill con metadati)
# ============================================================================
# Mapping legacy refill_type → bottle_id del manager
_LIQUID_TYPE_TO_BOTTLE = {"ph_down": "ph_down", "nutrients": "nutrients"}


def on_liquids_get():
    """Snapshot completo bottiglie: composizione, livello %, autonomia stimata."""
    s = liquids_manager.summary()
    return s if s else {"error": "liquids_manager non inizializzato"}


def on_liquids_config(bottle_id: str, request=None,
                      bottle_volume_ml: str = "",
                      pure_amount: str = "",
                      pure_unit: str = "",
                      scoop_volume_ml: str = "",
                      scoop_grams: str = "",
                      density_g_ml: str = "",
                      water_added_ml: str = "",
                      pump_flow_ml_min: str = "",
                      current_level_ml: str = "",
                      name: str = "",
                      product: str = "",
                      notes: str = ""):
    """Aggiorna campi configurazione di una bottiglia.
    Accetta querystring (pattern affidabile App Lab) o body JSON (fallback).
    Esempi di campi: bottle_volume_ml, pure_amount, pure_unit, scoop_grams,
      water_added_ml, pump_flow_ml_min, name, product, notes.
    """
    if bottle_id not in liquids_manager.get_state()["bottles"]:
        return {"status": "error", "message": f"bottle '{bottle_id}' sconosciuta"}
    fields = {}
    # Tenta body JSON (funziona se il framework inietta request)
    try:
        if request is not None:
            body = getattr(request, "json", None)
            if callable(body):
                fields = body() or {}
            elif isinstance(body, dict):
                fields = body
    except Exception:  # noqa: BLE001
        fields = {}
    # Fallback primario: query string params passati come kwargs dalla funzione.
    # Il framework App Lab passa path/query params come argomenti, non il body.
    if not fields:
        raw = {
            "bottle_volume_ml": bottle_volume_ml,
            "pure_amount":      pure_amount,
            "pure_unit":        pure_unit,
            "scoop_volume_ml":  scoop_volume_ml,
            "scoop_grams":      scoop_grams,
            "density_g_ml":     density_g_ml,
            "water_added_ml":   water_added_ml,
            "pump_flow_ml_min": pump_flow_ml_min,
            "current_level_ml": current_level_ml,
            "name":             name,
            "product":          product,
            "notes":            notes,
        }
        fields = {k: v for k, v in raw.items() if v != ""}
    try:
        updated = liquids_manager.update_bottle(bottle_id, fields)
    except (PermissionError, OSError) as e:
        return _persist_error(e, LIQUIDS_CONFIG_PATH)
    if updated is None:
        return {"status": "error", "message": "update fallito"}
    return {"status": "ok", "bottle": updated}


def on_liquids_refill_v2(bottle_id: str, request=None):
    """Registra un rabbocco. Body JSON opzionale con nuova composizione:
      {"bottle_volume_ml": 750, "pure_amount": 90, "pure_unit": "ml",
       "scoop_grams": 50.55, "water_added_ml": 660}
    Riempie il livello al bottle_volume_ml e segna timestamp."""
    if bottle_id not in liquids_manager.get_state()["bottles"]:
        return {"status": "error", "message": f"bottle '{bottle_id}' sconosciuta"}
    fields = {}
    try:
        if request is not None:
            body = getattr(request, "json", None)
            if callable(body):
                fields = body() or {}
            elif isinstance(body, dict):
                fields = body
    except Exception:  # noqa: BLE001
        fields = {}
    try:
        updated = liquids_manager.record_refill(bottle_id, fields)
    except (PermissionError, OSError) as e:
        return _persist_error(e, LIQUIDS_CONFIG_PATH)
    if updated is None:
        return {"status": "error", "message": "refill fallito"}
    refill_log.record(bottle_id, updated.get("last_refill_ts")
                      or int(datetime.datetime.now(tz).timestamp() * 1000))
    _analytics_invalidate()
    # Notifica UI in realtime
    try:
        ui.send_message("liquids_update", liquids_manager.summary())
    except Exception:  # noqa: BLE001
        pass
    return {"status": "ok", "bottle": updated}


# RPC di accensione/spegnimento per attuatore (contratto provide_safe dello sketch).
_PUMP_RPC = {
    "irrigation":    ("start_irrigation", "stop_irrigation"),
    "ph_down":       ("ph_down_on", "ph_down_off"),
    "nutrients":     ("nutrients_on", "nutrients_off"),
    "recirculation": ("start_recirculation", "stop_recirculation"),
    "refill":        ("refill_on", "refill_off"),
}


def on_liquids_pump_test(pump: str, duration: str = "5"):
    """Accende un attuatore per `duration` secondi e lo spegne da solo.

    Serve sia alla calibrazione della portata delle pompe dosatrici (poi
    /api/liquids/pump_calibrate con i ml misurati) sia al box "Test attuatori"
    del tab System, per tutti e 5 gli attuatori. NON decrementa il livello
    bottiglia e NON richiede il livello acqua OK (test a banco). Solo da IDLE;
    lo stato resta IDLE e _manual_op_until ferma la FSM automatica per la durata.
    STOP ALL lo interrompe (spegne tutto e azzera il guard).
    """
    global _last_manual_dose_ts, _manual_op_until
    if pump not in _PUMP_RPC:
        return {"status": "error", "message": f"pump '{pump}' non valida"}
    on_rpc, off_rpc = _PUMP_RPC[pump]
    dosing = pump in ("ph_down", "nutrients")
    try:
        dur = int(duration)
    except (ValueError, TypeError):
        return {"status": "error", "message": "duration non numerica"}
    dur = max(1, min(dur, 60))  # clamp 1-60s per test
    # Pre-check FSM (test pompa solo da IDLE)
    if state != State.IDLE:
        return {"status": "error", "message": f"FSM in {state.name}, attendere IDLE"}
    # Cooldown condiviso col dosaggio manuale, solo per le pompe dosatrici: testare
    # l'irrigazione non deve bloccare un dosaggio, né il contrario.
    elapsed = time.time() - _last_manual_dose_ts
    if dosing and elapsed < MANUAL_DOSE_COOLDOWN:
        return {"status": "error",
                "message": f"Cooldown attivo, attendere {math.ceil(MANUAL_DOSE_COOLDOWN - elapsed)}s"}
    with _fsm_lock:
        if state != State.IDLE:
            return {"status": "error", "message": f"FSM cambiata in {state.name}"}
        if _manual_busy():
            return {"status": "error", "message": "Un'altra operazione manuale è in corso"}
        bridge.call(on_rpc)
        set_pump(pump, True)
        print(f"[PUMP_TEST] {pump} ON per {dur}s — test (no decrement livello)")
        _manual_op_until = time.time() + dur + 2.0
    if dosing:
        _last_manual_dose_ts = time.time()

    def _stop_pump_test():
        time.sleep(dur)
        # Senza try un errore RPC uccideva il thread in silenzio: pompa accesa
        # fino al failsafe MCU (che non scatta, il main_loop continua a chiamare).
        # Un secondo tentativo; se fallisce anche quello pump_status resta ON e la
        # UI lo mostra.
        for attempt in (1, 2):
            try:
                with _fsm_lock:
                    bridge.call(off_rpc)
                    set_pump(pump, False)
                break
            except Exception as e:
                print(f"[PUMP_TEST] stop {pump} fallito ({attempt}/2): {e}")
        print(f"[PUMP_TEST] {pump} OFF dopo {dur}s")
        try:
            ui.send_message("pump_test_done", {"pump": pump, "duration_sec": dur})
        except Exception:  # noqa: BLE001
            pass

    threading.Thread(target=_stop_pump_test, daemon=True).start()
    out = {"status": "ok", "pump": pump, "duration": dur}
    if dosing:
        out["next_step"] = "misura i ml raccolti e invia POST /api/liquids/pump_calibrate"
    return out


def on_liquids_pump_calibrate(pump: str, duration: str, measured_ml: str):
    """Registra una misura di portata empirica. URL:
       POST /api/liquids/pump_calibrate/{pump}/{duration}/{measured_ml}
    Aggiorna pump_flow_ml_min come media mobile delle ultime 3 misure.
    """
    if pump not in {"ph_down", "nutrients"}:
        return {"status": "error", "message": f"pump '{pump}' non valida"}
    try:
        result = liquids_manager.record_pump_calibration(pump, duration, measured_ml)
    except (PermissionError, OSError) as e:
        return _persist_error(e, LIQUIDS_CONFIG_PATH)
    if result is None:
        return {"status": "error", "message": "calibrazione fallita (parametri invalidi)"}
    try:
        ui.send_message("liquids_update", liquids_manager.summary())
    except Exception:  # noqa: BLE001
        pass
    return {"status": "ok", "calibration": result}


def on_liquids_tank(volume_l: str = "", calibrated_l: str = ""):
    """Aggiorna volume vasca (nominale + calibrato)."""
    try:
        v = float(volume_l) if volume_l else None
        c = float(calibrated_l) if calibrated_l else None
    except ValueError:
        return {"status": "error", "message": "valori non numerici"}
    try:
        result = liquids_manager.update_tank_volume(v, c)
    except (PermissionError, OSError) as e:
        return _persist_error(e, LIQUIDS_CONFIG_PATH)
    return {"status": "ok", "tank": result}


ui.expose_api("GET",  "/api/liquids",                                       on_liquids_get)
ui.expose_api("POST", "/api/liquids/config/{bottle_id}",                    on_liquids_config)
ui.expose_api("POST", "/api/liquids/refill/{bottle_id}",                    on_liquids_refill_v2)
ui.expose_api("POST", "/api/liquids/pump_test/{pump}/{duration}",           on_liquids_pump_test)
ui.expose_api("POST", "/api/pump_test/{pump}/{duration}",                   on_liquids_pump_test)
ui.expose_api("POST", "/api/liquids/pump_calibrate/{pump}/{duration}/{measured_ml}",
              on_liquids_pump_calibrate)
ui.expose_api("GET",  "/api/liquids/tank",                                  on_liquids_tank)


# ============================================================================
# API FASE 2 — Modello predittivo + PID
# ============================================================================
# Vedi LIQUIDI_DESIGN.md sezione I (API previste in Fase 2).
#
# Esempi request/response:
#
#   GET /api/liquids/consumption/ph_down/30
#   → { "bottle_id": "ph_down", "samples": 12, "avg_ml_per_day": 18.5,
#       "history": [{"ts": 1715817600000, "ml": 22.1}, ...],
#       "regression": {"a": 19.2, "b": -0.15, "sigma": 3.4, "r2": 0.41},
#       "forecast": [{"day_offset": 1, "ml": 17.8, "ml_low": 11.0, "ml_high": 24.6}, ...],
#       "autonomy": {"days_remaining": 12.3, "days_low": 9.8, "days_high": 16.4, ...},
#       "anomaly": {"anomaly": false, "today_ml": 19.0, "z_score": 0.12, ...} }
#
#   GET /api/liquids/efficacy/ph_down/30
#   → { "bottle_id": "ph_down", "samples": 14, "samples_unattributed": 3,
#       "delta_avg": -0.18, "ml_avg": 4.2, "k_per_ml": 0.042, "k_per_ml_sigma": 0.011,
#       "cycles": [{"ts": ..., "before": 6.85, "after": 6.62, "delta": -0.23,
#                   "ml": 4.3, "k_per_ml": 0.054}, ...] }
#     (k_per_ml positivo = la dose sposta il valore nella direzione voluta;
#      solo cicli di questa pompa, da dose_log)
#
#   POST /api/pid/config   body JSON
#   → { "pid_enabled": true,
#       "ph": {"kp": 1.5, "ki": 0.05, "kd": 0.0, "deadband": 0.10,
#              "dose_max_per_cycle_ml": 3.0, "dose_max_per_hour_ml": 9.0},
#       "ec": {"kp": 8.0, "ki": 0.3, "kd": 0.0, ...},
#       "ultra_conservative": true,
#       "max_lockout_noisy": 5, "max_ineffective_cycles": 3 }
#   ← { "status": "ok", "config": {...config aggiornata...} }
#
#   GET /api/pid/status
#   → { "enabled": false, "dry_run": true, "ultra_conservative": true,
#       "setpoints": {"ph": 6.0, "ec": 1.5},
#       "ph": { "params": {...}, "raw_params": {...},
#               "state": {"integral": 0.012, "last_error": 0.32,
#                         "last_u_ml": 1.5, "hourly_dispensed_ml": 1.5,
#                         "noisy_count": 0, "ineffective_count": 0,
#                         "lockout_until_ts": null, "in_lockout": false, "last_sigma": 0.04} },
#       "ec": {...} }


def on_liquids_consumption(bottle_id: str, days: str = "30"):
    """Serie temporale consumo giornaliero + forecast lineare + autonomia + anomalia.

    GET /api/liquids/consumption/{bottle_id}/{days}
    """
    if bottle_id not in {"ph_down", "nutrients"}:
        return {"status": "error", "message": f"bottle_id '{bottle_id}' non valido"}
    try:
        d = max(2, min(int(days), 365))
    except (TypeError, ValueError):
        d = 30
    # ~5 query DB per chiamata (serie + autonomia + anomalia + per-litro):
    # cacheata, invalidata su dosaggi/ricariche come gli altri endpoint analitici
    return _analytics_cached(("consumption", bottle_id, d),
                             lambda: _build_liquids_consumption(bottle_id, d))

def _build_liquids_consumption(bottle_id, d):
    try:
        series = predictive_model.consumption_series(bottle_id, d)
    except Exception as e:  # noqa: BLE001
        return {"status": "error", "message": f"forecast fail: {e}"}
    # Autonomia residua dal modello (più ricca della stima Fase 1)
    bottle = liquids_manager.get_bottle(bottle_id) or {}
    autonomy = predictive_model.estimate_autonomy(
        bottle_id, bottle.get("current_level_ml"), days_window=min(d, 7)
    )
    anomaly = predictive_model.detect_anomaly(bottle_id, days_window=min(d, 7))
    per_l = predictive_model.consumption_per_liter_irrigated(bottle_id, days=d)
    series["autonomy"] = autonomy
    series["anomaly"] = anomaly
    series["per_liter_irrigated"] = per_l
    series["status"] = "ok"
    return series


def on_liquids_efficacy(bottle_id: str, days: str = "30"):
    """Efficacia dose: ΔpH (o ΔEC) per ml dosato — k_*_per_ml empirico.

    GET /api/liquids/efficacy/{bottle_id}/{days}
    """
    if bottle_id not in {"ph_down", "nutrients"}:
        return {"status": "error", "message": f"bottle_id '{bottle_id}' non valido"}
    try:
        d = max(1, min(int(days), 365))
    except (TypeError, ValueError):
        d = 30
    try:
        out = predictive_model.dose_efficacy(bottle_id, d)
    except Exception as e:  # noqa: BLE001
        return {"status": "error", "message": f"efficacy fail: {e}"}
    out["status"] = "ok"
    return out


def on_pid_config(request=None,
                  pid_enabled: str = "",
                  ultra_conservative: str = "",
                  max_lockout_noisy: str = "",
                  max_ineffective_cycles: str = "",
                  ph_kp: str = "", ph_ki: str = "", ph_kd: str = "",
                  ph_deadband: str = "",
                  ph_dose_max_per_cycle_ml: str = "",
                  ph_dose_max_per_hour_ml: str = "",
                  ph_dose_min_sec: str = "", ph_dose_max_sec: str = "",
                  ec_kp: str = "", ec_ki: str = "", ec_kd: str = "",
                  ec_deadband: str = "",
                  ec_dose_max_per_cycle_ml: str = "",
                  ec_dose_max_per_hour_ml: str = "",
                  ec_dose_min_sec: str = "", ec_dose_max_sec: str = ""):
    """Aggiorna configurazione PID (Kp/Ki/Kd, deadband, dose_max, abilitazione).

    POST /api/pid/config  — accetta body JSON (se framework inietta request)
    o query string params (fallback affidabile App Lab WebUI).
    """
    fields = {}
    # Tenta body JSON
    try:
        if request is not None:
            body = getattr(request, "json", None)
            if callable(body):
                fields = body() or {}
            elif isinstance(body, dict):
                fields = body
    except Exception:  # noqa: BLE001
        fields = {}

    # Fallback: query string params come kwargs
    if not fields:
        def _bool(s):
            return s.lower() in ("true", "1", "yes") if s != "" else None

        if pid_enabled != "":
            fields["pid_enabled"] = _bool(pid_enabled)
        if ultra_conservative != "":
            fields["ultra_conservative"] = _bool(ultra_conservative)
        # Stringhe grezze: update_config le converte al tipo del default e scarta
        # quelle non valide. Prima int("2.5")/float("abc") qui → 500 non gestito.
        if max_lockout_noisy != "":
            fields["max_lockout_noisy"] = max_lockout_noisy
        if max_ineffective_cycles != "":
            fields["max_ineffective_cycles"] = max_ineffective_cycles
        for kind, raws in (
            ("ph", dict(kp=ph_kp, ki=ph_ki, kd=ph_kd, deadband=ph_deadband,
                        dose_max_per_cycle_ml=ph_dose_max_per_cycle_ml,
                        dose_max_per_hour_ml=ph_dose_max_per_hour_ml,
                        dose_min_sec=ph_dose_min_sec, dose_max_sec=ph_dose_max_sec)),
            ("ec", dict(kp=ec_kp, ki=ec_ki, kd=ec_kd, deadband=ec_deadband,
                        dose_max_per_cycle_ml=ec_dose_max_per_cycle_ml,
                        dose_max_per_hour_ml=ec_dose_max_per_hour_ml,
                        dose_min_sec=ec_dose_min_sec, dose_max_sec=ec_dose_max_sec)),
        ):
            patch = {k: v for k, v in raws.items() if v != ""}
            if patch:
                fields[kind] = patch

    try:
        new_cfg = pid_controller.update_config(fields)
    except (PermissionError, OSError) as e:
        # Config PID applicata in memoria ma non scritta su pid_config.json
        return _persist_error(e, PID_CONFIG_PATH)
    except Exception as e:  # noqa: BLE001
        return {"status": "error", "message": f"pid update fail: {e}"}
    # Notifica UI lo stato aggiornato
    try:
        ui.send_message("pid_status", pid_controller.status_snapshot())
    except Exception:  # noqa: BLE001
        pass
    print(f"[PID] config aggiornata: enabled={new_cfg['pid_enabled']} "
          f"ultra_conservative={new_cfg['ultra_conservative']}")
    return {"status": "ok", "config": new_cfg}


def on_pid_status():
    """Stato corrente PID (errore, output, integratore, lockout, ultima dose).

    GET /api/pid/status
    """
    return {"status": "ok", "pid": pid_controller.status_snapshot(),
            "last_decision": _last_pid_result}


def on_pid_reset():
    """Pulisce eventuali lockout PID. Endpoint di emergenza/debug.

    GET /api/pid/reset
    """
    pid_controller.force_reset_lockouts()
    try:
        ui.send_message("pid_status", pid_controller.status_snapshot())
    except Exception:
        pass
    return {"status": "ok"}


# Endpoint per loggare il volume cumulato irrigato per ciclo (sezione E).
# Chiamabile da una futura misura volumetrica sull'irrigazione, oppure stimato
# da `IRRIGATION_SEC` × portata pompa irrigazione (sezione K roadmap punto 1).
def on_tank_irrigated(liters: str):
    try:
        l = float(liters)
        if l <= 0 or l > 10000:
            return {"status": "error", "message": "litri fuori range"}
        ts_ms = int(datetime.datetime.now(tz).timestamp() * 1000)
        db.write_sample("tank_irrigated_L", l, ts_ms)
        return {"status": "ok", "tank_irrigated_L": l, "ts": ts_ms}
    except (ValueError, TypeError) as e:
        return {"status": "error", "message": str(e)}


ui.expose_api("GET",  "/api/liquids/consumption/{bottle_id}/{days}", on_liquids_consumption)
ui.expose_api("GET",  "/api/liquids/consumption/{bottle_id}",        on_liquids_consumption)
ui.expose_api("GET",  "/api/liquids/efficacy/{bottle_id}/{days}",    on_liquids_efficacy)
ui.expose_api("GET",  "/api/liquids/efficacy/{bottle_id}",           on_liquids_efficacy)
ui.expose_api("POST", "/api/pid/config",                             on_pid_config)
ui.expose_api("GET",  "/api/pid/status",                             on_pid_status)
ui.expose_api("GET",  "/api/pid/reset",                              on_pid_reset)
ui.expose_api("POST", "/api/tank_irrigated/{liters}",                on_tank_irrigated)

# Export CSV completo: sensori + FSM + dosaggi + ricariche unite per timestamp
_EXPORT_AGGR_MIN = {"1m": 1, "5m": 5, "15m": 15, "1h": 60, "6h": 360}  # in ordine crescente

def on_export_csv(days: str = "7", aggr: str = "5m"):
    try:
        d = max(1, min(int(days), 365))
        start = f"-{d}d"
        if aggr not in _EXPORT_AGGR_MIN:
            aggr = "5m"
        # limit=20000 per measure e il brick tronca i dati RECENTI senza errore
        # (vedi CLAUDE.md): 3 mesi a 5m o 1 mese a 1m tornavano un CSV vuoto.
        # Si sale di aggregazione finché la finestra ci sta.
        for a, m in _EXPORT_AGGR_MIN.items():
            if m >= _EXPORT_AGGR_MIN[aggr] and d * 1440 / m <= 20000:
                if a != aggr:
                    print(f"[CSV] {d}gg a {aggr} supera il limit: uso {a}")
                aggr = a
                break

        # Sensori aggregati (mean)
        sensors = {}
        for m in ("temp_c", "ec_ms", "ph_value", "ph_mv", "float_ok", "level_cm"):
            for s in (db.read_samples(measure=m, start_from=start,
                                      aggr_window=aggr, aggr_func="mean", limit=20000) or []):
                if s[2] is not None and not math.isnan(s[2]):
                    sensors.setdefault(s[1], {})[m] = s[2]

        # Stato FSM: il DB lo ha solo alle transizioni, quindi ogni riga prende
        # l'ultimo stato noto (fsm_state) e fsm_entered elenca gli stati entrati
        # nella finestra (un REFILLING da 30 s sparisce dentro un 5m). Il vecchio
        # aggr "max" sui codici lasciava vuoto l'85% delle righe e faceva vincere
        # DRAINING=7 su tutto. Transizioni esatte dall'event-log (RETENTION_DAYS),
        # prima di lì dal DB. Il brick accetta solo mean/max/min/sum ("last" dava
        # errore e rompeva l'export oltre i 30 giorni, deploy del 09/11) e
        # read_samples non ha una fine: si legge a 1m, a pezzi da 13 giorni (18720
        # finestre, sotto limit, che conta anche quelle vuote: verificato sulla board).
        # Con due stati nello stesso minuto vale il "max" (DOSING→MIXING, IDLE→
        # IRRIGATING), tranne REFILLING+IDLE: l'impulso di rabbocco torna quasi
        # sempre in IDLE entro il minuto. Misurato sui 30 giorni del registro: solo
        # "max" sbaglia il 15,5% dei minuti (REFILLING tirato fino all'ora dopo),
        # così il 4%, quasi tutto il minuto di ritardo con cui si data la transizione.
        now_ms = int(datetime.datetime.now(tz).timestamp() * 1000)
        trans = [(e["ts"], e["state"])
                 for e in fsm_log.history(days=fsm_log.RETENTION_DAYS, now_ms=now_ms)]
        log_start = trans[0][0] if trans else now_ms
        back = d
        while back > 0 and now_ms - back * 86_400_000 < log_start:
            hi, lo = ({_sample_ts_ms(s[1]): int(round(s[2]))
                       for s in (db.read_samples(measure="fsm_state", start_from=f"-{back}d",
                                                 aggr_window="1m", aggr_func=f, limit=20000) or [])
                       if s[2] is not None and not math.isnan(s[2])}
                      for f in ("max", "min"))
            for t, v in hi.items():
                if t is not None and t < log_start:
                    if (v, lo.get(t, v)) == (1, 0):   # REFILLING + IDLE
                        v = 0
                    trans.append((t, _FSM_STATE_NAMES.get(v, "")))
            back -= 13
        trans = sorted(set(trans))  # i pezzi si sovrappongono di quasi un giorno
        trans_ts = [t for t, _ in trans]
        aggr_ms = _EXPORT_AGGR_MIN[aggr] * 60_000

        # Eventi alla stessa aggregazione dei sensori: le righe si allineano e il
        # limit non tronca. Col "1m" fisso, da 14 giorni in su limit=20000 (ordine
        # crescente, finestre vuote incluse) teneva solo i ~14 giorni più vecchi:
        # colonne dosi/rabbocchi vuote, e centinaia di migliaia di finestre su Influx.
        ev_by_ts = {}
        def _add_ev(ts, key, val):
            ev_by_ts.setdefault(ts, {"dose": [], "source": "", "refill": ""})
            if key == "dose":     ev_by_ts[ts]["dose"].append(val)
            elif key == "source": ev_by_ts[ts]["source"] = val
            elif key == "refill": ev_by_ts[ts]["refill"] = val

        for meas, kind in (("dosing_ph_before", "ph_before"), ("dosing_ph_after", "ph_after"),
                           ("dosing_ec_before", "ec_before"), ("dosing_ec_after", "ec_after")):
            for s in (db.read_samples(measure=meas, start_from=start, aggr_window=aggr,
                                      aggr_func="mean", limit=20000) or []):
                if s[2] is not None and not math.isnan(s[2]):
                    _add_ev(s[1], "dose", kind)
        for s in (db.read_samples(measure="dose_source", start_from=start, aggr_window=aggr,
                                  aggr_func="max", limit=20000) or []):
            if s[2] is not None and not math.isnan(s[2]):
                _add_ev(s[1], "source", "manual" if int(round(s[2])) == 1 else "auto")
        for s in (db.read_samples(measure="refill_ph_down", start_from=start, aggr_window=aggr,
                                  aggr_func="sum", limit=20000) or []):
            if s[2] is not None and not math.isnan(s[2]) and s[2] > 0:
                _add_ev(s[1], "refill", "ph_down")
        for s in (db.read_samples(measure="refill_nutrients", start_from=start, aggr_window=aggr,
                                  aggr_func="sum", limit=20000) or []):
            if s[2] is not None and not math.isnan(s[2]) and s[2] > 0:
                _add_ev(s[1], "refill", "nutrients")

        all_ts = sorted(set(list(sensors.keys()) + list(ev_by_ts.keys())))
        # Colonne booleane 0/1 derivate dagli eventi: più comode per analisi/plot
        # (refill_event era quasi sempre vuota → sostituita da is_refilling).
        rows = ["timestamp,temp_c,ec_ms,ph_value,ph_mv,level,level_cm,fsm_state,"
                "dosing_event,dose_source,is_dosing_ph,is_dosing_ec,is_refilling,is_manual,"
                "fsm_entered"]
        prev_ms = None
        for ts in all_ts:
            iso = str(ts).replace("+00:00", "Z")  # ts è già ISO da TimeSeriesStore
            r = sensors.get(ts, {})
            # ts di Influx = fine finestra: stato a fine finestra, entrati in (riga prima, ts]
            ts_ms = _sample_ts_ms(ts)
            fsm_cur = fsm_new = ""
            if ts_ms is not None:
                i = bisect.bisect_right(trans_ts, ts_ms)
                lo = bisect.bisect_right(trans_ts, prev_ms if prev_ms is not None else ts_ms - aggr_ms)
                fsm_cur = trans[i - 1][1] if i else ""
                fsm_new = "|".join(n for _, n in trans[lo:i])
                prev_ms = ts_ms
            ev = ev_by_ts.get(ts, {"dose": [], "source": "", "refill": ""})
            dose = ev["dose"]
            rows.append(",".join([
                iso,
                f"{r['temp_c']:.3f}"   if "temp_c"   in r else "",
                f"{r['ec_ms']:.4f}"    if "ec_ms"    in r else "",
                f"{r['ph_value']:.3f}" if "ph_value" in r else "",
                f"{r['ph_mv']:.2f}"    if "ph_mv"    in r else "",
                f"{r['float_ok']:.3f}" if "float_ok" in r else "",
                f"{r['level_cm']:.1f}" if "level_cm" in r else "",
                fsm_cur,
                "|".join(dose),
                ev["source"],
                "1" if any(d.startswith("ph") for d in dose) else "0",
                "1" if any(d.startswith("ec") for d in dose) else "0",
                "1" if ev["refill"] else "0",
                "1" if ev["source"] == "manual" else "0",
                fsm_new,
            ]))
        return "\n".join(rows)
    except Exception as e:
        return f"error,{e}"

ui.expose_api("GET", "/api/export_csv",                on_export_csv)
ui.expose_api("GET", "/api/export_csv/{days}",         on_export_csv)
ui.expose_api("GET", "/api/export_csv/{days}/{aggr}",  on_export_csv)

# API per impostare manualmente RTC (scenario offline senza NTP/timeapi.io)
def on_set_time(year: str, month: str, day: str, hour: str, minute: str, second: str = "0"):
    try:
        y, mo, d, h, mi, s = int(year), int(month), int(day), int(hour), int(minute), int(second)
        # Valida PRIMA dell'RPC: datetime() rifiuta 31/02 & co., e l'MCU scarta in
        # silenzio anni fuori 2000-2099 — prima Python adottava comunque l'ora
        # sbagliata e la FSM si fermava su "ORA NON VALIDA".
        new_dt = datetime.datetime(y, mo, d, h, mi, s, tzinfo=tz)
        if not 2025 <= y <= 2099:
            return {"status": "error", "message": f"anno fuori range (2025-2099): {y}"}
        bridge.call("rtc_set_datetime", y, mo, d, h, mi, s)
        # fix bug #3: aggiorna time_manager immediatamente così la FSM vede il nuovo
        # orario al prossimo ciclo (senza aspettare RTC_SYNC_INTERVAL_SEC=60s)
        time_manager._last_valid_dt = new_dt
        time_manager._last_valid_ts = time.time()
        time_manager._rtc_reliable  = True
        print(f"[API] RTC impostato manualmente: {year}-{month}-{day} {hour}:{minute}:{second}")
        return {"status": "ok"}
    except Exception as e:
        return {"status": "error", "message": str(e)}

ui.expose_api("GET", "/api/set_time/{year}/{month}/{day}/{hour}/{minute}", on_set_time)
ui.expose_api("GET", "/api/set_time/{year}/{month}/{day}/{hour}/{minute}/{second}", on_set_time)

# Diagnostica remota ora/RTC: confronta le tre sorgenti (RTC hardware, ora
# usata dalla FSM, system clock Linux) e lo stato sync di time_manager.
# Es. RTC con CR2032 scarica → rtc_now nullo o anno 2000 dopo ogni power-cycle.
def on_debug_time():
    info = time_manager.debug_status()
    rtc_dt = time_manager.read_rtc_datetime()  # RPC veloce; None se RTC ko
    info["rtc_now"]     = rtc_dt.isoformat() if rtc_dt else None
    info["fsm_time"]    = time_manager.get_cached_time().isoformat()
    info["system_time"] = datetime.datetime.now(tz).isoformat()
    return info

ui.expose_api("GET", "/api/debug/time", on_debug_time)

# Timezone (da config). La stessa per time_manager, che aveva Europe/Rome
# cablato: con un'altra timezone in config RTC e FSM parlavano due fusi diversi.
tz = ZoneInfo(CFG.get("timezone", "Europe/Rome"))
time_manager.tz = tz
predictive_model.tz = tz

# Libreria pH
ensure_phdata_exists()
ph_sensor = DFRobot_PH(PHDATA_PATH)   # path calibrazione in config/
ph_sensor.begin()   # legge config/phdata.txt

# Ore irrigazione automatica (da config)
WATERING_HOURS = list(CFG["schedule"]["watering_hours"])
irrigated_today = {}  # {hour: [list_of_dates_str]}

# Intervallo lettura sensori (secondi, da config).
# Clamp [5, 120]: limite superiore necessario al contratto col failsafe
# watchdog MCU (FAILSAFE_TIMEOUT_MS=180s nello sketch).
interval = max(5, min(int(CFG["timings"]["interval"]), 120))

# Soglie dosaggio (da config, modificabili da UI)
PH_MIN = CFG["thresholds"]["ph_min"]
PH_MAX = CFG["thresholds"]["ph_max"]
EC_MIN = CFG["thresholds"]["ec_min"]
EC_MAX = CFG["thresholds"]["ec_max"]

# Calibrazione EC (da config, modificabile da UI) — prima cablata in ec_from_voltage()
_EC_CAL = CFG.get("ec_calibration", {})
EC_CAL_V0     = float(_EC_CAL.get("voltage_zero", 0.0))   # V a 0 mS/cm
EC_CAL_VREF   = float(_EC_CAL.get("voltage_ref", 2.5))    # V a ec_ref_ms
EC_CAL_REF_MS = float(_EC_CAL.get("ec_ref_ms", 1.5))      # mS/cm a voltage_ref
EC_CAL_TCOEF  = float(_EC_CAL.get("temp_coeff", 0.020))   # 1/°C, 0 = nessuna compensazione

# =========================
# Sensore livello a ultrasuoni (SEAFRONT)
# Misura la distanza dalla superficie: distanza grande = vasca vuota.
# Logica: ultrasuoni primario (start/stop refill con isteresi) + galleggiante
# come safety; se la lettura ultrasuoni è invalida → fallback al galleggiante.
# =========================
_LS = CFG.get("level_sensor", {})
LEVEL_ENABLED        = bool(_LS.get("enabled", True))
LEVEL_REFILL_CM      = float(_LS.get("refill_distance_cm", 25.0))  # >= → basso → refill
LEVEL_FULL_CM        = float(_LS.get("full_distance_cm", 10.0))    # <= → pieno → stop
LEVEL_TANK_EMPTY_CM  = float(_LS.get("tank_empty_cm", 30.0))       # solo per % UI
LEVEL_TANK_FULL_CM   = float(_LS.get("tank_full_cm", 8.0))         # solo per % UI
LEVEL_MEDIAN_SAMPLES = max(1, int(_LS.get("median_samples", 3)))
WATER_OFF            = bool(CFG["refill"]["water_off"])        # rabbocco chiuso (inverno)
LOW_MAX_HOURS        = float(CFG["refill"]["low_max_hours"])
# Da quando il livello è basso di fila (0 = ok). Su disco: la board si riavvia da sola
# (11 volte il 13/12/2026) e ripartendo da zero le LOW_MAX_HOURS non scadrebbero mai.
LOW_SINCE_PATH = os.path.join(_CONFIG_DIR, "low_since.txt")
try:
    with open(LOW_SINCE_PATH) as _f:
        _low_since = float(_f.read())
except (OSError, ValueError):
    _low_since = 0.0


def _set_low_since(ts):
    global _low_since
    if ts == _low_since:
        return
    _low_since = ts
    try:
        with open(LOW_SINCE_PATH, "w") as f:
            f.write(str(ts))
    except OSError as e:
        print(f"[LEVEL] {LOW_SINCE_PATH} non scrivibile: {e}")
_level_history = []  # ultime letture valide (cm) per mediana anti-spike (solo main_loop)
# Ultima lettura del main_loop (ph, ec, temp, level, level_cm, level_pct, ts):
# servita da /api/current_sensors senza RPC e usata da _idle_hint().
_last_values = {}


def _level_pct_from_cm(cm):
    """Converte la distanza (cm) in % di riempimento (0=vuoto, 100=pieno) per la UI."""
    if cm is None or cm < 0:
        return None
    span = LEVEL_TANK_EMPTY_CM - LEVEL_TANK_FULL_CM
    if span <= 0:
        return None
    pct = (LEVEL_TANK_EMPTY_CM - cm) / span * 100.0
    return round(max(0.0, min(100.0, pct)), 1)


def _push_level_reading(cm):
    """Aggiunge una lettura valida e ritorna la mediana della finestra (anti-spike)."""
    _level_history.append(float(cm))
    if len(_level_history) > LEVEL_MEDIAN_SAMPLES:
        _level_history.pop(0)
    s = sorted(_level_history)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2.0


def _parse_level_cm(data):
    """Estrae la distanza ultrasuoni (cm) dal payload get_sensor_data.
    Ritorna None se il sensore è disabilitato o la lettura non è valida (MCU → -1.0).
    BUG FIX #3: legge LEVEL_ENABLED da CFG a runtime per riflettere modifiche config
    senza bisogno di riavvio."""
    _ls_cfg = CFG.get("level_sensor", {})
    if not bool(_ls_cfg.get("enabled", True)) or len(data) < 5:
        return None
    try:
        cm = float(data[4])
    except (TypeError, ValueError):
        return None
    return cm if cm >= 0.0 else None

# Stato pompe in tempo reale
pump_status = {
    "irrigation": False,
    "ph_down": False,
    "nutrients": False,
    "recirculation": False,
    "refill": False,
}

# 6a voce di get_sensor_data: attuatori spenti dal supervisore dello sketch
# dall'ultima lettura (l'MCU la azzera a ogni chiamata). Bit i = ordine ACT_*
# dello sketch; 0x80 = spenti per heartbeat perso, altrimenti per tempo max.
_MCU_CUT_PUMPS = ("ph_down", "nutrients", "recirculation", "irrigation", "refill")
_MCU_CUT_FAILSAFE = 0x80
# Tetto MCU di accensione continua delle pompe di dosaggio (sketch: maxOnMs
# 130000): nessuna dose può essere durata di più.
MCU_DOSE_CAP_SEC = 130
_PUMP_NAMES_IT = {"ph_down": "pH Down", "nutrients": "nutrienti", "recirculation": "ricircolo",
                  "irrigation": "irrigazione", "refill": "valvola rabbocco"}
# Dose manuale con OFF non confermato: pump → (ts accensione, s già registrati).
# Se poi la spegne l'MCU si registra la differenza; una nuova accensione la chiude.
_dose_overrun = {}


def _read_sensor_data():
    """get_sensor_data + interventi del supervisore MCU. Tutti i chiamanti passano
    di qui: la maschera la vede solo chi legge per primo. Firmware a 5 voci → 0."""
    data = bridge.call("get_sensor_data")
    mask = int(data[5]) if len(data) > 5 else 0
    if mask:
        _on_mcu_cutoff(mask)
    return data


def _on_mcu_cutoff(mask):
    """L'MCU ha spento attuatori da solo: allinea pump_status, conta i ml veri
    delle dosi interrotte e avvisa la UI."""
    cut = [p for i, p in enumerate(_MCU_CUT_PUMPS) if mask & (1 << i)]
    failsafe = bool(mask & _MCU_CUT_FAILSAFE)
    print(f"[MCU] supervisore: OFF {cut} "
          f"({'heartbeat perso' if failsafe else 'tempo max di accensione'}), mask=0x{mask:02x}")
    with _fsm_lock:
        for p in cut:
            set_pump(p, False)
    for p in cut:
        ov = _dose_overrun.pop(p, None)
        extra = min(time.time() - ov[0], MCU_DOSE_CAP_SEC) - ov[1] if ov else 0
        if extra <= 0:
            continue
        # Bottiglia e cap orario PID devono contare l'acido uscito dopo l'OFF fallito.
        try:
            disp = liquids_manager.register_dose(p, extra, source="manual")
            ml = disp.get("ml_dispensed") if disp else None
            print(f"[MCU] {p}: +{extra:.0f}s oltre la dose manuale → {ml} ml")
            if ml is not None:
                pid_controller.register_executed_dose("ph" if p == "ph_down" else "ec", ml)
                ui.send_message("liquids_update", liquids_manager.summary())
        except Exception as e:
            print(f"[LIQUIDS] register_dose sforamento fail: {e}")
    why = ("Python non lo interrogava da oltre 180 s (failsafe)" if failsafe
           else "tempo massimo di accensione superato, lo spegnimento non era arrivato")
    try:
        ui.send_message("alert", {
            "kind": "mcu_cutoff",
            "message": f"Alle {time_manager.get_cached_time().strftime('%H:%M')} l'MCU ha spento "
                       f"da solo: {', '.join(_PUMP_NAMES_IT[p] for p in cut) or 'attuatori'}. "
                       f"Motivo: {why}. Controlla l'impianto.",
        })
    except Exception:
        pass

# Timestamp avvio app
_app_start_ts = time.time()

# =========================
# Conversioni sensori (EC)
# =========================

def ec_from_voltage(ec_v, temperature_c):
    """
    Conversione EC lineare a 2 punti, parametri da config (ec_calibration):
      (EC_CAL_V0 → 0 mS/cm) e (EC_CAL_VREF → EC_CAL_REF_MS),
    seguita da compensazione termica a 25 °C.

    **La conducibilità di una soluzione sale di circa il 2% per °C.** Senza
    compensare, la lettura insegue il ciclo termico della vasca invece della
    concentrazione: misurato sull'impianto il 12/09/2026 con 11 °C di escursione
    giornaliera, `corr(EC, temperatura) = +0.83` e un'escursione EC di ±22% —
    e il PID dosava nutrienti contro quel segnale.

    Formula standard:  EC25 = EC_letta / (1 + k·(T − 25))

    Due avvertenze che valgono più della formula:

    1. **Cambia il significato di `ec_ms`.** Lo storico in DB è NON compensato,
       i nuovi campioni lo sono: a 24 °C la differenza è ~2%, a 33 °C ~14%.
       Soglie (`ec_min`/`ec_max`) e setpoint PID sono tarati sulle letture vecchie
       e vanno ricontrollati, non ereditati.
    2. **Presuppone calibrazione fatta a 25 °C.** Se le due soluzioni di
       riferimento sono state misurate a un'altra temperatura resta un offset:
       ricalibrare, o tarare `temp_coeff` sul posto.
    """
    if ec_v <= EC_CAL_V0:
        return 0.0

    span_v = EC_CAL_VREF - EC_CAL_V0
    if span_v <= 0:
        return 0.0

    ec_ms = EC_CAL_REF_MS * (ec_v - EC_CAL_V0) / span_v

    # Temperatura assente o implausibile (NTC scollegato → valori assurdi):
    # meglio una lettura non compensata che una moltiplicata per spazzatura.
    if EC_CAL_TCOEF and temperature_c is not None:
        try:
            t = float(temperature_c)
        except (TypeError, ValueError):
            t = None
        if t is not None and 0.0 < t < 60.0:
            denom = 1.0 + EC_CAL_TCOEF * (t - 25.0)
            if denom > 0.1:          # guardia: coefficiente assurdo → niente divisione esplosiva
                ec_ms = ec_ms / denom

    return round(ec_ms, 3)

# =========================
# Macchina a stati
# =========================

class State(Enum):
    IDLE          = 0
    REFILLING     = 1
    IRRIGATING    = 2
    DOSING        = 3
    MIXING        = 4
    RECIRCULATING = 5
    ERROR         = 6
    DRAINING      = 7

state = State.IDLE
state_start_ts = time.time()

# Event-log FSM: carica lo storico e registra lo stato di boot. L'evento di
# boot chiude la durata dell'ultimo stato della sessione precedente (il
# sistema viene spento di notte: senza questo marker l'ultimo stato di ieri
# "durerebbe" anche le ore da spento).
fsm_log.init(FSM_LOG_PATH)
fsm_log.record(state.name, int(datetime.datetime.now(tz).timestamp() * 1000))

# parametri temporali (da config)
_T = CFG["timings"]
STARTUP_SETTLING_SEC         = _T["startup_settling_sec"]
REFILL_TIMEOUT_SEC           = _T["refill_timeout_sec"]   # budget TOTALE valvola aperta
# Tetto 1800 s come refill_timeout_sec: l'MCU spegne da sé la valvola dopo 1900 s
# di apertura continua (supervisore nello sketch), un impulso più lungo verrebbe troncato.
REFILL_PULSE_SEC             = max(1, min(int(_T["refill_pulse_sec"]), 1800))
REFILL_SETTLE_SEC            = _T["refill_settle_sec"]

# Stato del rabbocco a impulsi. Dopo un'irrigazione una parte dell'acqua resta nei vasi
# e rientra piano: la valvola aperta a colpo secco per REFILL_TIMEOUT_SEC dichiarava
# ERROR prima che il livello avesse finito di risalire. Ora si alterna impulso/assestamento
# e si rilegge il galleggiante tra l'uno e l'altro, con REFILL_TIMEOUT_SEC come tetto
# cumulativo di acqua immessa (protezione anti-allagamento se il galleggiante è bloccato).
# dict e non globali sciolte: mutarlo non richiede `global` in ogni funzione che lo tocca.
_refill = {"open_sec": 0.0, "phase_ts": 0.0, "valve_open": False, "pulses": 0}

def _low_hours():
    """Ore di livello basso di fila, None se il livello è a posto."""
    return max(0.0, now_ts() - _low_since) / 3600 if _low_since else None


def _low_tolerated():
    """Acqua di rabbocco chiusa a mano: il livello basso non ferma l'impianto, fino a
    LOW_MAX_HOURS."""
    return WATER_OFF and (_low_hours() or 0) < LOW_MAX_HOURS


def _refill_begin():
    """Azzera il budget e marca la valvola come appena aperta (primo impulso)."""
    _refill.update(open_sec=0.0, phase_ts=now_ts(), valve_open=True, pulses=1)

# Motivo dell'ERROR corrente: "short" finisce accanto allo stato nell'header,
# "full" nel tooltip. Prima l'header diceva solo "ERROR" e per capire il perché
# bisognava aprire i log via ssh.
_error_info = {"short": None, "full": None}
IRRIGATION_SEC               = _T["irrigation_sec"]
DRAIN_WAIT_SEC               = _T["drain_wait_sec"]
RECIRCULATION_SEC            = _T["recirculation_sec"]
DOSING_SEC                   = _T["dosing_sec"]
NUTRIENT_PULSE_SEC           = max(5, min(int(_T["nutrient_pulse_sec"]), 120))   # MCU: max 130 s
NUTRIENT_PAUSE_SEC           = max(1, min(int(_T["nutrient_pause_sec"]), 300))
MIXING_SEC                   = _T["mixing_sec"]
DOSING_COOLDOWN_SEC          = _T["dosing_cooldown_sec"]
MAX_DOSING_BEFORE_IRRIGATION = _T["max_dosing_before_irrigation"]
# audit H3: clamp [0, 600]. La finestra serve solo a confermare che il livello è
# STABILMENTE OK (debounce contro un sensore che sfarfalla durante il refill), non
# ad aspettare. Un config.json con un valore enorme lasciava la pianta bloccata in
# ERROR (dosaggio/irrigazione off) per ore anche dopo il ripristino dell'acqua.
ERROR_AUTO_RECOVER_SEC       = max(0, min(_T["error_auto_recover_sec"], 600))
# Ri-allerta a questa cadenza finché si resta bloccati in ERROR (vedi main_loop).
ERROR_REALERT_SEC            = 300
FLOAT_DEBOUNCE_SAMPLES       = _T["float_debounce_samples"]
MCU_HEALTH_TIMEOUT_SEC       = _T["mcu_health_timeout_sec"]

# Il ricircolo sposta le letture e ci mette fino a 1 min a tornare (vedi MIXING).
FLOW_SETTLE_SEC = 60
ERRORS_BEFORE_PUMPS_OFF = 3  # cicli di main_loop falliti di fila (circa 1 min col bridge muto)

# Pausa e tentativi ripartono dal log FSM: in memoria si azzeravano a ogni riavvio e
# un deploy faceva partire subito una dose. min(): con l'orologio indietro al boot la
# pausa vale dall'avvio, invece di bloccare il dosaggio finché non si riallinea.
_last_dose_ms, _dosing_attempts_since_irrigation = fsm_log.dosing_state()
last_dosing_ts = min(_last_dose_ms / 1000, time.time()) if _last_dose_ms else 0  # timestamp ultimo dosaggio
print(f"[FSM] Boot: {_dosing_attempts_since_irrigation} tentativi dall'ultima irrigazione, "
      f"ultima dose {int(time.time() - last_dosing_ts)}s fa")
# Pompa e ml del ciclo in corso, fissati a fine DOSING e letti a fine MIXING
# per dose_log (dict: mutarlo non richiede `global`, come _refill).
_dose_done = {"pump": None, "ml": None}
_last_recirc_hour = None  # "YYYY-MM-DD HH" dell'ultimo ricircolo orario
_dose_ph_before = None  # pH letto all'ingresso in DOSING
_dose_ec_before = None  # EC letto all'ingresso in DOSING
_float_history = []  # ultimi N campioni per debounce
_error_ok_count = 0  # conta letture livello OK consecutive in ERROR
_error_last_alert_ts = 0  # audit H3: ultimo alert ERROR emesso (0 = nessuno → allerta subito)
_last_mcu_ok_ts = time.time()  # timestamp ultima RPC MCU riuscita
_mcu_healthy = True  # False se MCU non risponde da >MCU_HEALTH_TIMEOUT_SEC

# ─── Fase 2 — stato PID corrente (per UI + supervisor effectiveness) ───
# Ultimo risultato PID (struttura ritornata da pid_controller.compute)
_last_pid_result = {"ph": None, "ec": None}
# Quale loop ha generato il dosaggio in corso ("ph" | "ec" | None se soglia fallback)
_dose_pid_kind = None
# Etichetta UI del dosaggio in corso ("pH" | "EC" | None): mostra all'utente
# se la pompa sta correggendo pH o EC mentre lo stato è DOSING.
_dose_label = None
# Durata della dose corrente (overrides DOSING_SEC fisso quando PID attivo)
_dose_active_sec = None
# ml previsti per la dose corrente (per registrare effective hourly cap)
_dose_active_ml = None
# Soglia minima livello bottiglia per consentire pompa (dry-run protection #15)
# ora in pid_config.json (dry_run_protect_ml), letta live via
# pid_controller.get_dry_run_protect_ml().
# Mini-buffer per σ (rumore sensore, sezione F)
_ph_recent_readings = []
_ec_recent_readings = []
_PID_NOISE_BUFFER_SIZE = 3

# Coda PID: se entrambi i loop richiedono dosaggio, EC va prima,
# poi pH viene messo in coda e servito al termine del MIXING successivo.
_pid_pending_queue: list = []

def now_ts():
    return time.time()

# Dose automatica in corso. on_sec = secondi di pompa già erogati; on_ts = da quando è
# accesa (None = spenta); resume_at = quando riparte dopo la pausa tra due impulsi (None =
# nessun altro impulso: finita, oppure spenta da altri — STOP ALL, MCU, cicli falliti).
# Le dosi manuali non passano di qui (pump None): le guida il loro thread.
_dose_run = {"pump": None, "on_sec": 0.0, "on_ts": None, "resume_at": None}


def _dose_begin(pump):
    """Pompa di dosaggio appena accesa dalla FSM."""
    _dose_run.update(pump=pump, on_sec=0.0, on_ts=now_ts(), resume_at=None)


def _dose_total_sec():
    return _dose_active_sec if _dose_active_sec is not None else DOSING_SEC


def _dose_pulse_sec():
    """Durata massima di un impulso: solo i nutrienti vanno a impulsi."""
    return NUTRIENT_PULSE_SEC if _dose_run["pump"] == "nutrients" else math.inf


def _dose_on_sec():
    """Secondi di pompa reali: ciò che è uscito dalla bottiglia. Un'accensione non conta
    mai oltre il tetto MCU, dove il supervisore l'ha spenta da solo."""
    t = _dose_run["on_ts"]
    return _dose_run["on_sec"] + (min(now_ts() - t, MCU_DOSE_CAP_SEC) if t else 0.0)


def _dose_left():
    """Secondi alla prossima scadenza: fine impulso, fine pausa o fine dose."""
    if _dose_run["on_ts"] is None:
        return (_dose_run["resume_at"] or 0) - now_ts()
    return min(_dose_pulse_sec() - (now_ts() - _dose_run["on_ts"]),
               _dose_total_sec() - _dose_on_sec())


def _dose_bill():
    """Scala dalla bottiglia e dal cap orario del PID i secondi di pompa reali della dose
    automatica, una volta sola. Pompa già spenta."""
    pump, sec = _dose_run["pump"], round(_dose_on_sec(), 1)
    _dose_run.update(pump=None, on_sec=0.0, on_ts=None, resume_at=None)
    _dose_done.update(pump=pump, ml=None)
    if pump is None or sec <= 0:
        return
    try:
        disp = liquids_manager.register_dose(pump, sec, source="auto")
        if disp is not None:
            _dose_done["ml"] = disp.get("ml_dispensed")
            ui.send_message("liquids_update", disp)
    except Exception as e:
        print(f"[LIQUIDS] register_dose auto fail: {e}")
    # ml REALI (tempo di pompa × portata), non quelli pianificati: un ritardo nello
    # spegnimento va contato nel cap.
    ml = _dose_done["ml"] if _dose_done["ml"] is not None else _dose_active_ml
    if _dose_pid_kind is not None and ml is not None:
        try:
            pid_controller.register_executed_dose(_dose_pid_kind, ml)
        except Exception as e:
            print(f"[PID] register_executed_dose fail: {e}")


def set_pump(name, on):
    if on:
        _dose_overrun.pop(name, None)
    elif name == _dose_run["pump"] and _dose_run["on_ts"]:
        _dose_run.update(on_sec=_dose_on_sec(), on_ts=None)   # chiunque l'abbia spenta
    pump_status[name] = on
    ui.send_message("pump_status", pump_status)

def enter_state(new_state: State):
    global state, state_start_ts, _dose_ph_before, _dose_ec_before
    ts_ms = int(datetime.datetime.now(tz).timestamp() * 1000)
    # Ciclo dosaggio pendente e uscita da DOSING/MIXING: scrivi after=NaN per
    # mantenere allineate le serie before/after. IDLE incluso: la fine normale
    # del MIXING azzera _dose_ph_before e la coda PRIMA di entrare in IDLE, quindi
    # qui IDLE con ciclo aperto significa stop_all — prima il before restava
    # appeso e veniva chiuso "abortito" dalla transizione successiva, ore dopo.
    if _pid_pending_queue and new_state not in (State.DOSING, State.MIXING):
        _pid_pending_queue.clear()
        _save_pid_queue()  # BUG FIX #6: persisti dopo ogni mutazione della coda
    if _dose_ph_before is not None and new_state not in (State.DOSING, State.MIXING):
        try:
            db.write_sample("dosing_ph_after", float('nan'), ts_ms)
            db.write_sample("dosing_ec_after", float('nan'), ts_ms)
            print(f"[DOSING] ciclo abortito in {state.name}→{new_state.name}")
        except Exception as e:
            print(f"[DB] dosing_after abort write fail: {e}")
        _dose_ph_before = None
        _dose_ec_before = None
    state = new_state
    state_start_ts = now_ts()
    print(f"[FSM] → {state.name}")
    # ts: la UI mette il marcatore dell'evento sui grafici Live nel punto giusto
    _payload = {"state": state.name, "duration_sec": _state_duration(), "ts": ts_ms}
    if state == State.DOSING and _dose_label:
        _payload["detail"] = _dose_label   # pH | EC: l'utente vede cosa sta correggendo
    elif state == State.ERROR and _error_info["short"]:
        _payload["detail"] = _error_info["short"]
        _payload["detail_full"] = _error_info["full"]
    ui.send_message("state_changed", _payload)
    # Event-log per /api/fsm (il DB resta la fonte per l'export CSV)
    fsm_log.record(state.name, ts_ms, _dose_label if state == State.DOSING else None)
    # Ogni ciclo di dosaggio/refill automatico è delimitato da transizioni FSM:
    # invalidare qui copre tutte le scritture dosing_* del main_loop.
    _analytics_invalidate()
    try:
        db.write_sample("fsm_state", int(state.value), ts_ms)
    except Exception as e:
        print(f"[DB] fsm_state write fail: {e}")

def elapsed_in_state():
    return now_ts() - state_start_ts

def _state_duration():
    """Ritorna la durata totale attesa (secondi) per lo stato corrente.
    None per stati condition-based (IDLE, ERROR recovery variabile)."""
    _dose_dur = _dose_total_sec()
    if _dose_dur > _dose_pulse_sec():   # più le pause tra gli impulsi
        _dose_dur += NUTRIENT_PAUSE_SEC * (math.ceil(_dose_dur / _dose_pulse_sec()) - 1)
    return {
        State.REFILLING:     REFILL_TIMEOUT_SEC,
        State.IRRIGATING:    IRRIGATION_SEC,
        State.DRAINING:      DRAIN_WAIT_SEC,
        State.DOSING:        _dose_dur,
        State.MIXING:        MIXING_SEC,
        State.RECIRCULATING: RECIRCULATION_SEC,
        State.IDLE:          None,
        State.ERROR:         None,
    }.get(state)

def _sleep_budget():
    """Secondi da dormire a fine ciclo: `interval`, accorciato alla prossima
    scadenza della FSM. Le scadenze si controllano solo al risveglio: con
    interval=30s una dose da 10s teneva la pompa accesa 30s (misurato in SIM,
    23/09/2026) e una dose PID da 2s ne durava 30 — il cap per ciclo era finto."""
    if now_ts() < _manual_op_until:
        return interval          # il thread manuale guida le transizioni
    if state == State.REFILLING:
        phase = REFILL_PULSE_SEC if _refill["valve_open"] else REFILL_SETTLE_SEC
        left = phase - (now_ts() - _refill["phase_ts"])
    elif state == State.DOSING and _dose_run["pump"]:
        left = _dose_left()
    else:
        dur = _state_duration()
        if dur is None:
            return interval
        left = dur - elapsed_in_state()
    # +0.1: i check della FSM sono "elapsed > durata", strettamente maggiore
    return max(0.2, min(interval, left + 0.1))

# Logica soglie per capire se serve dosaggio
def need_dosing(ph_value, ec_ms) -> bool:
    if ph_value < PH_MIN or ph_value > PH_MAX:
        return True
    if ec_ms < EC_MIN or ec_ms > EC_MAX:
        return True
    return False

def _idle_hint():
    """Perché la FSM in IDLE non sta correggendo un valore fuori soglia (o perché
    è ferma): (breve, esteso) per header e tooltip, None se non c'è nulla da dire.
    Prima l'header diceva solo IDLE con il pH a 7.5 e il motivo stava nei log.
    Segue l'ordine dei controlli del ramo IDLE del main_loop e di start_dosing()."""
    if time_manager.get_cached_time().year < 2025:
        return ("ora non valida",
                "Orologio non affidabile (batteria RTC scarica?): la FSM resta ferma "
                "finché non imposti l'ora (/api/set_time).")
    low_h = _low_hours()
    if low_h is not None and _low_tolerated():
        return ("acqua bassa · rabbocco chiuso",
                f"Livello basso da {low_h:.0f} ore e acqua di rabbocco chiusa: aggiungi acqua "
                f"a mano. L'impianto continua, ma tra {LOW_MAX_HOURS - low_h:.0f} ore si ferma "
                f"per non far girare le pompe a secco.")
    ph, ec = _last_values.get("ph"), _last_values.get("ec")
    if ph is None or ec is None or not need_dosing(ph, ec):
        return None
    if ec < EC_MIN:
        what, full, kind, bottle = (f"EC bassa {ec:.2f}", f"EC {ec:.3f} < {EC_MIN}.",
                                    "ec", "nutrients")
    elif ec > EC_MAX:
        return (f"EC alta {ec:.2f}",
                f"EC {ec:.3f} > {EC_MAX}: non c'è una pompa di diluizione, "
                f"scende con la prossima irrigazione.")
    elif ph > PH_MAX:
        what, full, kind, bottle = (f"pH alto {ph:.2f}", f"pH {ph:.2f} > {PH_MAX}.",
                                    "ph", "ph_down")
    else:
        return (f"pH basso {ph:.2f}",
                f"pH {ph:.2f} < {PH_MIN}: non c'è una pompa pH-up, serve un intervento manuale.")
    n, cap = _dosing_attempts_since_irrigation, MAX_DOSING_BEFORE_IRRIGATION
    if n >= cap:
        return (f"{what} · {n}/{cap} tentativi",
                f"{full} Fatti {n} dosaggi senza rientrare in soglia: si riprova dopo "
                f"la prossima irrigazione, che azzera il contatore.")
    wait = DOSING_COOLDOWN_SEC - (now_ts() - last_dosing_ts)
    if wait > 0:
        mins = math.ceil(wait / 60)
        return (f"{what} · tra {mins} min",
                f"{full} Pausa tra un dosaggio e l'altro ({DOSING_COOLDOWN_SEC // 60} min): "
                f"prossimo tentativo ({n + 1}/{cap}) tra {mins} min.")
    if pid_controller.is_in_lockout(kind):
        return (f"{what} · PID in blocco",
                f"{full} I dosaggi precedenti non hanno spostato il valore: blocco "
                f"temporaneo (Reset lockout nel tab Dosing).")
    if not _has_enough_in_bottle(bottle, 0):
        return (f"{what} · bottiglia vuota",
                f"{full} Bottiglia {bottle} sotto la soglia di protezione: ricaricala "
                f"e registra il rabbocco.")
    return (f"{what} · dosaggio in arrivo", f"{full} Parte alla prossima lettura.")

def _bottle_block_dose(pump_name, label) -> bool:
    """Issue 4: se la bottiglia della pompa è vuota (sotto la soglia di protezione
    dry-run), NON dosare e segnala l'interruzione come errore. Ritorna True se il
    dosaggio va interrotto. Riusa _has_enough_in_bottle (stessa soglia del PID)."""
    bottle_id = pump_name  # già "nutrients" | "ph_down"
    if _has_enough_in_bottle(bottle_id, 0):
        return False
    print(f"[DOSING] bottiglia '{bottle_id}' vuota → dosaggio {label} interrotto")
    try:
        ui.send_message("pid_alert", {
            "kind": label, "type": "bottle_empty", "bottle_id": bottle_id,
            "message": f"Bottiglia {bottle_id} vuota: dosaggio interrotto, ricaricare",
        })
    except Exception:
        pass
    return True

def start_dosing(ph_value, ec_ms) -> bool:
    """
    Decide quale pompa usare e la attiva.
    ORDINE: EC prima, pH dopo (i nutrienti alterano il pH,
    quindi va corretto prima l'EC per evitare dosaggi inutili).
    Se l'EC non si può correggere (troppo alta, lockout, bottiglia vuota) si
    passa al pH: prima si usciva e il pH restava senza dosi.

    Ritorna True se una pompa è stata effettivamente attivata,
    False se la condizione non è trattabile (EC troppo alta, pH troppo basso,
    o nessun dosaggio necessario) — in questo caso la FSM NON deve entrare
    in DOSING né incrementare il contatore dei tentativi. (fix bug #2)
    """
    global _dose_label
    if ec_ms < EC_MIN:
        if pid_controller.is_in_lockout("ec"):
            print("[DOSING] EC in lockout (cicli inefficaci) — niente nutrienti")
        elif not _bottle_block_dose("nutrients", "EC"):
            print("[DOSING] EC bassa → nutrients_on")
            bridge.call("nutrients_on")
            set_pump("nutrients", True)
            _dose_begin("nutrients")
            _dose_label = "EC"
            return True
    elif ec_ms > EC_MAX:
        # Nessuna pompa di diluizione disponibile: l'EC si abbassa solo irrigando
        print(f"[DOSING] EC troppo alta ({ec_ms:.3f} > {EC_MAX}) — "
              f"nessuna azione automatica possibile, diluire con irrigazione")
    if ph_value > PH_MAX:
        if pid_controller.is_in_lockout("ph"):
            print("[DOSING] pH in lockout (cicli inefficaci) — nessun dosaggio")
            return False
        if _bottle_block_dose("ph_down", "pH"):
            return False
        print("[DOSING] pH alto → pH_down_on")
        bridge.call("ph_down_on")
        set_pump("ph_down", True)
        _dose_begin("ph_down")
        _dose_label = "pH"
        return True
    if ph_value < PH_MIN:
        # Nessuna pompa pH-up disponibile nel sistema
        print(f"[DOSING] pH basso ({ph_value:.2f} < {PH_MIN}) — "
              f"nessuna pompa pH-up disponibile, intervento manuale richiesto")
    elif EC_MIN <= ec_ms <= EC_MAX:
        print("[DOSING] nessun dosaggio necessario")
    return False

# RPC di spegnimento per pompa; dosaggio per primo (l'acido è il più pericoloso).
_OFF_RPC = {"ph_down": "ph_down_off", "nutrients": "nutrients_off",
            "irrigation": "stop_irrigation", "recirculation": "stop_recirculation",
            "refill": "refill_off"}
# Timeout corto: gli OFF girano sotto _fsm_lock (default del bridge: 10 s l'uno).
_OFF_RPC_TIMEOUT_SEC = 3


def _pumps_off(*pumps):
    """Spegne ogni pompa nel suo try, 2 tentativi: un RPC fallito non salta
    più gli altri (STOP ALL si fermava al primo errore lasciando accese le
    pompe successive). pump_status va a False solo a OFF confermato, così la
    UI mostra ON quelle non spente. Ritorna le pompe NON confermate."""
    failed = []
    for p in pumps:
        for attempt in (1, 2):
            try:
                bridge.call(_OFF_RPC[p], timeout=_OFF_RPC_TIMEOUT_SEC)
                set_pump(p, False)
                break
            except Exception as e:
                print(f"[BRIDGE] {_OFF_RPC[p]} fallito ({attempt}/2): {e}")
        else:
            failed.append(p)
    return failed


def stop_all_dosing():
    return _pumps_off("ph_down", "nutrients")


# =============================================================
# Fase 2 — helpers PID
# =============================================================

def _push_recent_reading(buf, value):
    if not math.isfinite(value):
        return  # un NaN nel buffer rendeva σ NaN per 3 cicli (e NaN nel JSON verso la UI)
    buf.append(float(value))
    if len(buf) > _PID_NOISE_BUFFER_SIZE:
        buf.pop(0)


def _sigma_of(buf):
    """σ campionario sulle ultime letture. None se < 2 campioni."""
    if len(buf) < 2:
        return None
    n = len(buf)
    mean = sum(buf) / n
    var = sum((x - mean) ** 2 for x in buf) / n  # popolazionale: σ_n
    return var ** 0.5


def _has_enough_in_bottle(bottle_id, needed_ml):
    """Dry-run protection (sezione G #15): rifiuta la pompa se la bottiglia
    è quasi vuota. Soglia da pid_config (dry_run_protect_ml), letta live."""
    b = liquids_manager.get_bottle(bottle_id)
    if not b:
        return False
    level = float(b.get("current_level_ml", 0) or 0)
    if level < pid_controller.get_dry_run_protect_ml():
        return False
    if level < float(needed_ml or 0):
        return False
    return True


def _pid_decide(ph_value, ec_ms):
    """Calcola decisione PID per entrambi i loop e ritorna quella prioritaria.

    Priorità: EC prima di pH (sezione FSM: "EC before pH"). Se EC necessita
    correzione → usa EC; altrimenti pH; altrimenti None.

    Aggiorna `_last_pid_result` per la UI (anche in dry-run).
    """
    global _last_pid_result
    sigma_ph = _sigma_of(_ph_recent_readings)
    sigma_ec = _sigma_of(_ec_recent_readings)

    # Calcola entrambi (sempre, anche in dry-run, per UI/forecast)
    res_ec = pid_controller.compute("ec", ec_ms, sigma=sigma_ec)
    res_ph = pid_controller.compute("ph", ph_value, sigma=sigma_ph)

    # Applica portata pompa effettiva (dalla bottiglia)
    pump_flow_ec = liquids_manager.get_pump_flow_ml_min("nutrients")
    pump_flow_ph = liquids_manager.get_pump_flow_ml_min("ph_down")
    pid_controller.apply_pump_flow(res_ec, pump_flow_ec)
    pid_controller.apply_pump_flow(res_ph, pump_flow_ph)

    _last_pid_result = {"ph": res_ph, "ec": res_ec}

    # Notifica UI (anche in dry-run, utente vede comunque cosa farebbe il PID)
    try:
        ui.send_message("pid_status", pid_controller.status_snapshot())
    except Exception:
        pass

    # Priorità EC → pH, ma ritorna tutti i loop attivi per sequenza separata
    decisions = []
    if res_ec.get("allow_dose"):
        decisions.append(("ec", res_ec))
    if res_ph.get("allow_dose"):
        decisions.append(("ph", res_ph))
    return decisions


def _start_pid_dose(kind, decision):
    """Attiva fisicamente la pompa secondo la decisione PID (kind = ph|ec).

    Pre-condizioni: FSM = IDLE, lvl_ok, decision.allow_dose, !dry_run.
    Aggiorna _dose_pid_kind / _dose_active_sec / _dose_active_ml.
    Ritorna True se la pompa è stata davvero attivata.
    """
    global _dose_pid_kind, _dose_active_sec, _dose_active_ml, _dose_label
    if not decision.get("allow_dose"):
        return False
    if decision.get("dry_run"):
        print(f"[PID][DRY-RUN] {kind}: avrebbe dosato {decision['dose_ml']:.2f} ml "
              f"({decision['duration_sec']}s). Pompa NON attivata "
              f"(pid_enabled=False).")
        return False
    bottle_id = "nutrients" if kind == "ec" else "ph_down"
    if not _has_enough_in_bottle(bottle_id, decision.get("dose_ml", 0)):
        print(f"[PID][SAFETY] {kind}: bottiglia {bottle_id} sotto soglia dry-run "
              f"({pid_controller.get_dry_run_protect_ml()} ml). Pompa NON attivata.")
        try:
            ui.send_message("pid_alert", {
                "kind": kind, "type": "bottle_low",
                "bottle_id": bottle_id,
                "message": f"Bottiglia {bottle_id} quasi vuota — dosaggio bloccato",
            })
        except Exception:
            pass
        return False
    dur_sec = int(decision["duration_sec"])
    dose_ml = float(decision["dose_ml"])
    if kind == "ec":
        bridge.call("nutrients_on")
        set_pump("nutrients", True)
    else:
        bridge.call("ph_down_on")
        set_pump("ph_down", True)
    _dose_begin(bottle_id)
    pid_controller.commit_integral(kind)   # l'integrale avanza solo su dosi reali
    _dose_pid_kind = kind
    _dose_active_sec = dur_sec
    _dose_active_ml = dose_ml
    _dose_label = "EC" if kind == "ec" else "pH"
    print(f"[PID] {kind} → dose {dose_ml:.2f} ml su {dur_sec}s "
          f"(pump_flow={decision.get('pump_flow_ml_min', '?')} ml/min)")
    return True

# =============================================================
# OLED CHIAMATE (via Bridge RPC)
# Lo sketch espone: oled_set_state, oled_msg1, oled_msg2,
#                   oled_clear_msg, oled_push_sensors
# =============================================================

_oled_last = {"code": None, "ts": 0.0}

def lcd_show_status(code: int):
    """Aggiorna la zona stato dell'OLED.

    I rami IDLE ed ERROR del main_loop la chiamano a ogni ciclo: era un'RPC
    sul bridge per riscrivere lo stesso stato. Ora si manda solo se il codice
    cambia, e comunque una volta al minuto, così un OLED reinizializzato
    dall'MCU torna a mostrare lo stato da solo."""
    now = time.time()
    if code == _oled_last["code"] and now - _oled_last["ts"] < 60:
        return
    try:
        bridge.call("oled_set_state", int(code))
        _oled_last.update(code=code, ts=now)
    except Exception as e:
        print(f"[OLED] Errore oled_set_state: {e}")

def oled_push_sensors(temp_c, ph_value, ec_ms, float_ok_bool):
    """Invia i dati sensore all'OLED (zona slide)."""
    try:
        bridge.call("oled_push_sensors", [float(temp_c), float(ph_value), float(ec_ms * 1000.0), 1.0 if float_ok_bool else 0.0])
    except Exception as e:
        print(f"[OLED] Errore oled_push_sensors: {e}")

# =========================
# Loop principale
# =========================

# BUG FIX #6: persistenza _pid_pending_queue tra restart
def _save_pid_queue():
    """Salva la coda PID su disco per persistenza tra restart."""
    try:
        with open(PID_QUEUE_PATH, "w") as f:
            json.dump(_pid_pending_queue, f)
    except (OSError, TypeError) as e:
        print(f"[PID][QUEUE] save fail: {e}")

def _load_pid_queue():
    """Carica la coda PID da disco. Ignora se il file non esiste o è corrotto."""
    global _pid_pending_queue
    try:
        with open(PID_QUEUE_PATH, "r") as f:
            data = json.load(f)
        if isinstance(data, list) and all(isinstance(x, str) for x in data):
            _pid_pending_queue = data
            print(f"[PID][QUEUE] loaded {len(_pid_pending_queue)} pending items from disk")
        else:
            print("[PID][QUEUE] invalid format, starting with empty queue")
            _pid_pending_queue = []
    except FileNotFoundError:
        pass  # nessun file = nessuna coda pendente
    except (OSError, json.JSONDecodeError) as e:
        _pid_pending_queue = []  # FIX: il messaggio promette "empty" → azzera davvero
        print(f"[PID][QUEUE] load fail: {e}, starting empty")

def _debounced_float(raw_ok: bool) -> bool:
    """Mantiene ultimi FLOAT_DEBOUNCE_SAMPLES letture. Torna stato stabile:
    OK solo se tutti OK, LOW solo se tutti LOW, altrimenti mantiene ultimo stabile."""
    _float_history.append(raw_ok)
    if len(_float_history) > FLOAT_DEBOUNCE_SAMPLES:
        _float_history.pop(0)
    if len(_float_history) < FLOAT_DEBOUNCE_SAMPLES:
        return True  # boot: assume OK finché non abbiamo abbastanza campioni
    if all(_float_history):
        return True
    if not any(_float_history):
        return False
    return True  # stato misto: non scatenare REFILLING su rumore

def main_loop():
    global last_dosing_ts, _dosing_attempts_since_irrigation, _error_ok_count
    global _last_mcu_ok_ts, _mcu_healthy, _error_last_alert_ts, _last_recirc_hour
    global _dose_ph_before, _dose_ec_before, _pid_pending_queue
    # Fase 2: variabili dose corrente (PID o fallback soglie)
    global _dose_pid_kind, _dose_active_sec, _dose_active_ml

    _consecutive_errors = 0

    # BUG FIX #4: pre-seed _float_history con la lettura corrente del galleggiante
    # per evitare il bias "assume OK" dei primi FLOAT_DEBOUNCE_SAMPLES cicli.
    global _float_history
    try:
        _seed_data = _read_sensor_data()
        _seed_float = float(_seed_data[3]) if len(_seed_data) > 3 else 1.0
        _seed_ok = (_seed_float >= 0.5)
        _float_history = [_seed_ok] * FLOAT_DEBOUNCE_SAMPLES
        print(f"[INIT] float_history seeded with MCU reading: raw={_seed_float}, ok={_seed_ok}")
    except Exception as e:
        print(f"[INIT] float seed RPC failed ({e}), using safe default (all True)")
        _float_history = [True] * FLOAT_DEBOUNCE_SAMPLES

    # BUG FIX #6: carica coda PID pendente da disco (se presente)
    _load_pid_queue()

    while True:
        try:
            # Con una pompa accesa niente sync di rete/RTC: il loop si sveglia alla
            # scadenza della dose e get_current_time() da offline bloccava ~5 s
            # (NTP + HTTP, DNS senza timeout) PRIMA dello spegnimento — una dose
            # da 2 s ne durava 7. In IDLE il sync in ritardo non costa nulla.
            now_dt = time_manager.get_cached_time() if any(pump_status.values()) else get_current_time()

            # fix bug #5: purge irrigated_today — rimuove date più vecchie di ieri
            # per evitare crescita illimitata in sessioni multi-giorno.
            _yesterday = (now_dt - datetime.timedelta(days=1)).strftime("%Y-%m-%d")
            for h in list(irrigated_today.keys()):
                irrigated_today[h] = [d for d in irrigated_today[h] if d >= _yesterday]
                if not irrigated_today[h]:
                    del irrigated_today[h]

            # 1. Richiesta sensori grezzi ad Arduino (RPC)
            data = _read_sensor_data()
            # RPC riuscita → MCU vivo
            _last_mcu_ok_ts = time.time()
            if not _mcu_healthy:
                print("[MCU] Ripristinato: RPC torna a rispondere")
                _mcu_healthy = True
                # Senza questo la UI restava sul banner "MCU muto" fino al reload.
                ui.send_message("mcu_status", {"healthy": True, "silence_sec": 0})

            # Atteso: [temp_c, ec_v, ph_mv, float_ok, level_cm, cut_mask]
            temp_c, ec_v, ph_mv, float_ok = [float(x) for x in data[:4]]

            float_raw_ok = (float_ok >= 0.5)
            float_ok_bool = _debounced_float(float_raw_ok)

            # Sensore livello a ultrasuoni: distanza grezza → mediana anti-spike.
            level_cm_raw = _parse_level_cm(data)
            ultra_valid = level_cm_raw is not None
            if ultra_valid:
                level_cm = _push_level_reading(level_cm_raw)
            else:
                level_cm = None
                _level_history.clear()  # buco di lettura: non mischiare campioni vecchi
            level_pct = _level_pct_from_cm(level_cm)
            # Stato livello derivato (isteresi: REFILL_CM > FULL_CM)
            ultra_low  = ultra_valid and level_cm >= LEVEL_REFILL_CM
            ultra_full = ultra_valid and level_cm <= LEVEL_FULL_CM

            # 1.a Temperatura (già calcolata in °C da Arduino)
            temperature_c = temp_c

            # 1.b pH ed EC con la nuova temperatura
            ph_value = ph_sensor.read_PH(ph_mv, temperature_c)
            ec_ms    = ec_from_voltage(ec_v, temperature_c)
            _last_values.update(ph=ph_value, ec=ec_ms, temp=temperature_c,
                                level=float_ok_bool, level_cm=level_cm,
                                level_pct=level_pct, ts=time.time())
            # Buffer σ del PID a OGNI lettura: riempito solo in _pid_decide (dopo il
            # cooldown) prendeva 3 campioni a 15+ min l'uno dall'altro e misurava
            # l'effetto delle dosi, non il rumore del sensore.
            _push_recent_reading(_ph_recent_readings, ph_value)
            _push_recent_reading(_ec_recent_readings, ec_ms)

            ts = int(datetime.datetime.now(tz).timestamp() * 1000)

            # 2. Scrittura su DB
            db.write_sample("temp_c",   float(temperature_c), ts)
            db.write_sample("ph_mv",    float(ph_mv),         ts)
            db.write_sample("ph_value", float(ph_value),      ts)
            db.write_sample("ec_v",     float(ec_v),          ts)
            db.write_sample("ec_ms",    float(ec_ms),         ts)
            db.write_sample("float_ok", int(float_ok_bool),   ts)
            if level_cm is not None:
                db.write_sample("level_cm", float(level_cm), ts)
                if level_pct is not None:
                    db.write_sample("level_pct", float(level_pct), ts)

            # 3. Realtime WebUI
            ui.send_message("temp_c",   {"value": float(temperature_c), "ts": ts})
            ui.send_message("ph_mv",    {"value": float(ph_mv),         "ts": ts})
            ui.send_message("ph_value", {"value": float(ph_value),      "ts": ts})
            ui.send_message("ec_v",     {"value": float(ec_v),          "ts": ts})
            ui.send_message("ec_ms",    {"value": float(ec_ms),         "ts": ts})
            ui.send_message("float_ok", {"value": int(float_ok_bool),   "ts": ts})
            ui.send_message("level_cm", {"value": level_cm, "pct": level_pct,
                                         "valid": ultra_valid, "ts": ts})
            ui.send_message("pump_status", pump_status)
            ui.send_message("server_time", {"time": now_dt.strftime("%H:%M:%S")})

            _level_str = f"{level_cm:.1f}cm ({level_pct:.0f}%)" if level_cm is not None else "n/d"
            print(
                f"[SENSOR] T={temperature_c:.2f}°C, "
                f"pH={ph_value:.2f} ({ph_mv:.1f} mV), "
                f"EC={ec_ms:.3f} mS/cm ({ec_v:.3f} V), "
                f"Float_OK={float_ok_bool}, Level={_level_str}"
            )

            # 3.b Aggiornamento OLED da Python (sensori già calcolati)
            oled_push_sensors(temperature_c, ph_value, ec_ms, float_ok_bool)

            # 4. MACCHINA A STATI (now_dt letto in cima al ciclo: una seconda
            # get_current_time() qui costava un'RPC RTC in più ogni minuto)
            lvl_ok = float_ok_bool
            _low = (not lvl_ok) or ultra_low
            _set_low_since((_low_since or now_ts()) if _low else 0.0)

            # Assestamento iniziale: legge sensori ma non attiva attuatori.
            # In SIM_MODE il settling è ridotto a 2s (nessun sensore reale da stabilizzare).
            _settling = 2 if _SIM else STARTUP_SETTLING_SEC
            if now_ts() - _app_start_ts < _settling:
                settling_left = int(_settling - (now_ts() - _app_start_ts))
                print(f"[FSM] Assestamento sensori... ({settling_left}s rimanenti)")
                # BUG FIX #1 (rivisto): durante l'assestamento si campiona con cap a 2s,
                # così la fine del settling viene rilevata prontamente. Con interval=30s
                # un sleep pieno ritarderebbe l'uscita dal settling fino a ~interval.
                time.sleep(min(interval, 2))
                continue

            # Protezione: senza ora affidabile la FSM non deve attivare attuatori
            # (WATERING_HOURS userebbe hour sbagliato). Se anno < 2025 → RTC invalido.
            if now_dt.year < 2025:
                print(f"[FSM] ORA NON AFFIDABILE (anno={now_dt.year}). FSM in attesa.")
                try:
                    bridge.call("oled_msg1", "ORA NON VALIDA")
                    bridge.call("oled_msg2", "imposta RTC da UI")
                except Exception:
                    pass
                time.sleep(interval)
                continue

            with _fsm_lock:
                if now_ts() < _manual_op_until:
                    # Operazione manuale in corso (dosaggio/test): il thread manuale
                    # guida pompe E transizioni di stato (DOSING→MIXING→IDLE). La FSM
                    # automatica non tocca nulla, così header/pompe restano coerenti.
                    pass
                elif state == State.IDLE:
                    lcd_show_status(0)
                    # (niente guard _manual_op_until qui: il ramo sopra l'ha già escluso)

                    # Verifica se è ora di irrigare
                    _irrigation_due = False
                    if now_dt.hour in WATERING_HOURS:
                        today_str = now_dt.strftime("%Y-%m-%d")
                        days_for_hour = irrigated_today.get(now_dt.hour, [])
                        _irrigation_due = (today_str not in days_for_hour)

                    # a) Controllo livello → REFILLING
                    #    Avvia se il galleggiante è LOW (safety) OPPURE l'ultrasuoni
                    #    misura distanza >= soglia_basso (livello primario, se valido).
                    #    Con l'acqua chiusa si passa oltre: dosi e irrigazione continuano.
                    if _low and not _low_tolerated():
                        _why = "galleggiante LOW" if not lvl_ok else f"ultrasuoni {level_cm:.1f}cm >= {LEVEL_REFILL_CM:.0f}cm"
                        print(f"[FSM] IDLE: livello basso ({_why}) → REFILLING")
                        bridge.call("refill_on")
                        set_pump("refill", True)
                        _refill_begin()
                        enter_state(State.REFILLING)
                        lcd_show_status(5)

                    # b) Dosaggio EC/pH con cooldown (EC prima, pH dopo)
                    #    Il cap sui tentativi vale SEMPRE, non solo quando è ora di
                    #    irrigare. La condizione precedente ("and not (_irrigation_due
                    #    and attempts >= MAX)") di notte era inerte: fuori dalle
                    #    WATERING_HOURS _irrigation_due è False, quindi il cap non
                    #    scattava mai e la FSM dosava a ogni cooldown senza limite.
                    #    Il 28/07/2026 questo ha lasciato 19 cicli di dosaggio in 4h20
                    #    senza risposta del pH, poi 6.39 → 3.84. Causa non accertata: il log
                    #    non registrava la pompa e l'acido versato a mano non è tracciato.
                    #    Bloccare qui NON ferma l'irrigazione: la catena elif prosegue
                    #    al ramo (c), che irriga e azzera il contatore.
                    #    Mai nel primo minuto di IDLE: il "prima" della dose si leggerebbe
                    #    con l'effetto del ricircolo appena fermato.
                    elif need_dosing(ph_value, ec_ms) and (now_ts() - last_dosing_ts > DOSING_COOLDOWN_SEC) \
                            and _dosing_attempts_since_irrigation < MAX_DOSING_BEFORE_IRRIGATION \
                            and elapsed_in_state() > FLOW_SETTLE_SEC:
                        print(f"[FSM] IDLE: serve DOSING (tentativo {_dosing_attempts_since_irrigation + 1}/{MAX_DOSING_BEFORE_IRRIGATION})")
                        _dose_ph_before = float(ph_value)
                        _dose_ec_before = float(ec_ms)
                        # Fase 2: il PID calcola la decisione (anche in dry-run, per UI).
                        # Se pid_enabled e decide di dosare → usa il suo output.
                        # Altrimenti fallback alle soglie classiche di Fase 1.
                        pid_decisions = _pid_decide(ph_value, ec_ms)
                        pid_decision = None
                        started = False
                        # EC prima, pH dopo; ma se la pompa dell'EC non parte (bottiglia
                        # sotto soglia) si prova il pH nello stesso ciclo. Prima si
                        # tentava solo il primo: dal 04 all'08/11/2026 la bottiglia
                        # nutrienti vuota ha lasciato il pH a 6.5-6.7 per 4 giorni
                        # senza una dose. Quelli dopo il loop partito vanno in coda.
                        _pid_pending_queue = []
                        for i, (pid_kind, pid_decision) in enumerate(pid_decisions):
                            if (pid_decision.get("allow_dose") and not pid_decision.get("dry_run")
                                    and _start_pid_dose(pid_kind, pid_decision)):
                                started = True
                                _pid_pending_queue = [k for k, d in pid_decisions[i + 1:]]
                                break
                        _save_pid_queue()  # BUG FIX #6: persisti dopo assegnazione
                        # Soglie classiche SOLO col PID in dry-run. Col PID attivo il suo
                        # rifiuto (cap orario, rumore σ, deadband, lockout, bottiglia) è
                        # la decisione: prima qui si ricadeva su start_dosing() a durata
                        # fissa, che guarda solo il lockout, e il cap orario e la guardia
                        # rumore non valevano nulla.
                        if not started and not pid_controller.is_enabled():
                            # (in dry-run i risultati PID restano in _last_pid_result per UI)
                            if pid_decision is not None and pid_decision.get("dry_run"):
                                print("[FSM] PID dry-run: uso soglie classiche per dosaggio reale.")
                            _dose_pid_kind = None
                            _dose_active_sec = None
                            _dose_active_ml = None
                            started = start_dosing(ph_value, ec_ms)
                        # fix bug #2: entra in DOSING solo se una pompa è stata attivata
                        if started:
                            # "before" su DB solo a pompa partita: scritti prima della
                            # decisione, un rifiuto del PID lasciava nel CSV una dose
                            # "auto" mai avvenuta (e il NaN "after" Influx lo scarta).
                            try:
                                db.write_sample("dosing_ph_before", _dose_ph_before, ts)
                                db.write_sample("dosing_ec_before", _dose_ec_before, ts)
                                db.write_sample("dose_source", 0, ts)  # 0 = auto
                            except Exception as e:
                                print(f"[DB] dosing_before write fail: {e}")
                            _dosing_attempts_since_irrigation += 1
                            enter_state(State.DOSING)
                            lcd_show_status(2)
                        else:
                            _dosing_attempts_since_irrigation += 1
                            last_dosing_ts = now_ts()  # evita retry immediato
                            print("[FSM] IDLE: condizione non trattabile → rimango IDLE")
                            _dose_ph_before = None
                            _dose_ec_before = None

                    # c) Irrigazione oraria (anche forzata dopo troppi dosaggi)
                    elif _irrigation_due:
                        if _dosing_attempts_since_irrigation >= MAX_DOSING_BEFORE_IRRIGATION:
                            print(f"[AUTO] Irrigazione FORZATA dopo {_dosing_attempts_since_irrigation} dosaggi senza successo (pH={ph_value:.2f}, EC={ec_ms:.3f})")
                        else:
                            print(f"[AUTO] Irrigazione programmata ore {now_dt.hour}:00!")
                        bridge.call("start_irrigation")
                        set_pump("irrigation", True)
                        irrigated_today.setdefault(now_dt.hour, []).append(today_str)
                        _dosing_attempts_since_irrigation = 0
                        enter_state(State.IRRIGATING)
                        lcd_show_status(1)

                    # d) Ricircolo orario. Prima: "minute == 0 and second < 30", una
                    #    finestra di 30s campionata ogni ~interval+RPC → saltava
                    #    ogni volta che il ciclo la scavalcava (sempre, con
                    #    interval ≥ 30 e un ciclo lento). Ora: una volta per ora
                    #    nei primi 5 minuti. Se a xx:00 era in corso altro (dose →
                    #    mix = già ricircolo) oltre i 5 minuti si salta, come prima.
                    elif now_dt.minute < 5 and _last_recirc_hour != now_dt.strftime("%Y-%m-%d %H"):
                        _last_recirc_hour = now_dt.strftime("%Y-%m-%d %H")
                        print("[FSM] IDLE: ricircolo orario → RECIRCULATING")
                        bridge.call("start_recirculation")
                        set_pump("recirculation", True)
                        enter_state(State.RECIRCULATING)
                        lcd_show_status(4)

                elif state == State.REFILLING:
                    # Ferma quando il galleggiante è OK E l'ultrasuoni segna "pieno".
                    # Se l'ultrasuoni non è valido → fallback al solo galleggiante.
                    refill_done = lvl_ok and (ultra_full or not ultra_valid)
                    _rnow = now_ts()
                    if refill_done:
                        _why = "galleggiante OK" if not ultra_valid else f"ultrasuoni {level_cm:.1f}cm <= {LEVEL_FULL_CM:.0f}cm + galleggiante OK"
                        print(f"[FSM] REFILLING: vasca piena ({_why}) → IDLE")
                        bridge.call("refill_off")
                        set_pump("refill", False)
                        _refill["valve_open"] = False
                        enter_state(State.IDLE)
                        lcd_show_status(0)
                    elif _refill["valve_open"]:
                        # Impulso in corso: chiudi allo scadere e passa all'assestamento,
                        # così il livello si stabilizza prima di rileggere il galleggiante.
                        if _rnow - _refill["phase_ts"] >= REFILL_PULSE_SEC:
                            _refill["open_sec"] += _rnow - _refill["phase_ts"]
                            bridge.call("refill_off")
                            set_pump("refill", False)
                            _refill["valve_open"] = False
                            _refill["phase_ts"] = _rnow
                            if _refill["open_sec"] >= REFILL_TIMEOUT_SEC:
                                print(f"[FSM] REFILLING: budget acqua esaurito "
                                      f"({_refill['open_sec']:.0f}s di valvola) → ERROR")
                                _error_info["short"] = "rabbocco fallito"
                                _error_info["full"] = (
                                    f"Livello basso da più di {LOW_MAX_HOURS:.0f} ore con "
                                    f"l'acqua di rabbocco chiusa: mi fermo per non far girare "
                                    f"le pompe a secco. Aggiungi acqua a mano. "
                                    f"L'impianto riparte da solo appena il livello risale."
                                ) if WATER_OFF else (
                                    f"Rabbocco fallito il {now_dt.strftime('%d/%m alle %H:%M')}. "
                                    f"{_refill['pulses']} impulsi per {_refill['open_sec']:.0f}s "
                                    f"di valvola aperta (budget {REFILL_TIMEOUT_SEC}s), "
                                    f"galleggiante ancora LOW. "
                                    f"Verifica che arrivi acqua al rabbocco e che il "
                                    f"galleggiante sia libero di muoversi. "
                                    f"L'impianto riparte da solo appena il livello risale."
                                )
                                enter_state(State.ERROR)
                                lcd_show_status(6)
                            else:
                                print(f"[FSM] REFILLING: impulso chiuso "
                                      f"({_refill['open_sec']:.0f}/{REFILL_TIMEOUT_SEC}s), "
                                      f"assestamento {REFILL_SETTLE_SEC}s")
                    elif _rnow - _refill["phase_ts"] >= REFILL_SETTLE_SEC:
                        # Assestamento finito e livello ancora basso: altro impulso.
                        print(f"[FSM] REFILLING: livello ancora basso dopo l'assestamento "
                              f"→ nuovo impulso ({_refill['open_sec']:.0f}/{REFILL_TIMEOUT_SEC}s usati)")
                        bridge.call("refill_on")
                        set_pump("refill", True)
                        _refill["valve_open"] = True
                        _refill["phase_ts"] = _rnow
                        _refill["pulses"] += 1

                elif state == State.IRRIGATING:
                    if elapsed_in_state() > IRRIGATION_SEC:
                        print("[FSM] IRRIGATING: fine → DRAINING")
                        bridge.call("stop_irrigation")
                        set_pump("irrigation", False)
                        enter_state(State.DRAINING)
                        lcd_show_status(7)

                elif state == State.DRAINING:
                    if elapsed_in_state() > DRAIN_WAIT_SEC:
                        print("[FSM] DRAINING: fine → RECIRCULATING")
                        bridge.call("start_recirculation")
                        set_pump("recirculation", True)
                        enter_state(State.RECIRCULATING)
                        lcd_show_status(4)

                elif state == State.DOSING:
                    # Durata = secondi di POMPA: quelli del PID, o DOSING_SEC con le soglie.
                    _p, _now = _dose_run["pump"], now_ts()
                    _over = _dose_on_sec() > _dose_total_sec()
                    if _dose_run["on_ts"] and (_over or _now - _dose_run["on_ts"] > _dose_pulse_sec()):
                        if _p in stop_all_dosing():
                            # Resta in DOSING: il prossimo giro ritenta l'OFF.
                            raise RuntimeError(f"OFF {_p} non confermato")
                        if not _over:
                            _dose_run["resume_at"] = _now + NUTRIENT_PAUSE_SEC
                            print(f"[FSM] DOSING: impulso chiuso ({_dose_on_sec():.0f}/"
                                  f"{_dose_total_sec()}s di pompa), pausa {NUTRIENT_PAUSE_SEC}s")
                    elif _dose_run["on_ts"] is None and _dose_run["resume_at"] and _now >= _dose_run["resume_at"]:
                        bridge.call("nutrients_on")
                        set_pump("nutrients", True)
                        _dose_run.update(on_ts=now_ts(), resume_at=None)
                    # Pompa spenta senza un impulso in programma: finita, o spenta da altri
                    # (MCU, cicli falliti) → non si riaccende, si contano i ml e si mescola.
                    # Senza _p è una dose manuale rimasta senza il suo thread: a tempo scaduto
                    # la si chiude da qui.
                    if (_dose_run["on_ts"] is None and _dose_run["resume_at"] is None if _p
                            else elapsed_in_state() > _dose_total_sec()):
                        if (pump_status["ph_down"] or pump_status["nutrients"]) and stop_all_dosing():
                            raise RuntimeError("OFF pompe di dosaggio non confermato")
                        print(f"[FSM] DOSING: fine → MIXING ({_dose_on_sec():.1f}s di pompa su "
                              f"{_dose_total_sec()}s, sorgente={'PID' if _dose_pid_kind else 'soglia'})")
                        bridge.call("start_recirculation")
                        set_pump("recirculation", True)
                        last_dosing_ts = now_ts()
                        _dose_bill()
                        enter_state(State.MIXING)
                        lcd_show_status(3)

                elif state == State.MIXING:
                    # Ultimo minuto a ricircolo fermo: acceso sposta le letture (pH +0.035,
                    # EC -0.006 entro 1 min, misurato il 01/11/2026 su 44 fermate) e il
                    # "prima" è letto a pompa ferma. Col "dopo" a pompa accesa la pH Down
                    # sembrava alzare il pH: mediana +0.04 da sola, 0.00 in sequenza.
                    if pump_status["recirculation"] and elapsed_in_state() > MIXING_SEC - min(FLOW_SETTLE_SEC, MIXING_SEC / 3):
                        bridge.call("stop_recirculation")
                        set_pump("recirculation", False)
                    if elapsed_in_state() > MIXING_SEC:
                        if _dose_ph_before is not None:
                            try:
                                db.write_sample("dosing_ph_after", float(ph_value), ts)
                                db.write_sample("dosing_ec_after", float(ec_ms), ts)
                            except Exception as e:
                                print(f"[DB] dosing_after write fail: {e}")
                            # Fuori dal try del DB: un write fallito non deve
                            # perdere il ciclo dal log che serve /api/dosaggio.
                            print(f"[DOSING] ciclo: pH {_dose_ph_before:.2f}→{ph_value:.2f}, EC {_dose_ec_before:.3f}→{ec_ms:.3f}")
                            dose_log.record(ts, _dose_ph_before, ph_value,
                                            _dose_ec_before, ec_ms, source="auto",
                                            pump=_dose_done["pump"], ml=_dose_done["ml"])
                            # Fase 2: PID effectiveness supervisor (sezione G #11/#12).
                            # Gira anche per le dosi a soglia classica (_dose_pid_kind
                            # None): erano l'unico percorso senza alcun controllo di
                            # efficacia, ed è quello che ha dosato al buio il 28/07.
                            _sup_kind = _dose_pid_kind
                            if _sup_kind is None:
                                _sup_kind = {"pH": "ph", "EC": "ec"}.get(_dose_label)
                            if _sup_kind is not None:
                                try:
                                    if _sup_kind == "ph":
                                        err_before = _dose_ph_before - (PH_MIN + PH_MAX) / 2.0
                                        err_after  = ph_value         - (PH_MIN + PH_MAX) / 2.0
                                    else:
                                        err_before = (EC_MIN + EC_MAX) / 2.0 - _dose_ec_before
                                        err_after  = (EC_MIN + EC_MAX) / 2.0 - ec_ms
                                    supervisor = pid_controller.check_effectiveness(
                                        _sup_kind, err_before, err_after
                                    )
                                    if supervisor.get("lockout"):
                                        print(f"[PID][SUPERVISOR] {_sup_kind}: LOCKOUT "
                                              f"per {supervisor.get('ineffective')} cicli inefficaci")
                                        try:
                                            ui.send_message("pid_alert", {
                                                "kind": _sup_kind,
                                                "type": "ineffective_lockout",
                                                "message": "PID in lockout: correzioni inefficaci",
                                            })
                                        except Exception:
                                            pass
                                    # Push aggiornamento UI in ogni caso
                                    ui.send_message("pid_status",
                                                    pid_controller.status_snapshot())
                                except Exception as e:
                                    print(f"[PID] supervisor fail: {e}")
                            _dose_ph_before = None
                            _dose_ec_before = None
                        # Reset stato dose corrente
                        _dose_pid_kind = None
                        _dose_active_sec = None
                        _dose_active_ml = None

                        # --- SEQUENZA PID: se c'era un loop in coda, passa diretto a DOSING ---
                        if _pid_pending_queue:
                            kind = _pid_pending_queue.pop(0)
                            _save_pid_queue()  # BUG FIX #6: persisti dopo pop
                            # Ricalcola decisione con sensori freschi
                            if kind == "ph":
                                sigma = _sigma_of(_ph_recent_readings)
                                dec = pid_controller.compute("ph", ph_value, sigma=sigma)
                                flow = liquids_manager.get_pump_flow_ml_min("ph_down")
                            else:
                                sigma = _sigma_of(_ec_recent_readings)
                                dec = pid_controller.compute("ec", ec_ms, sigma=sigma)
                                flow = liquids_manager.get_pump_flow_ml_min("nutrients")
                            pid_controller.apply_pump_flow(dec, flow)

                            _last_pid_result[kind] = dec
                            try:
                                ui.send_message("pid_status", pid_controller.status_snapshot())
                            except Exception:
                                pass

                            if dec.get("allow_dose") and not dec.get("dry_run"):
                                _dose_ph_before = float(ph_value)
                                _dose_ec_before = float(ec_ms)
                                try:
                                    db.write_sample("dosing_ph_before", _dose_ph_before, ts)
                                    db.write_sample("dosing_ec_before", _dose_ec_before, ts)
                                    db.write_sample("dose_source", 0, ts)
                                except Exception as e:
                                    print(f"[DB] dosing_before write fail: {e}")
                                started = _start_pid_dose(kind, dec)
                                if started:
                                    print(f"[FSM] MIXING: sequenza PID → DOSING ({kind})")
                                    _dosing_attempts_since_irrigation += 1
                                    enter_state(State.DOSING)
                                    lcd_show_status(2)
                                    continue
                            # Se il pending non è partito, svuota coda residua e torna IDLE
                            _pid_pending_queue.clear()
                            _save_pid_queue()  # BUG FIX #6: persisti dopo clear residuo

                        print("[FSM] MIXING: fine → IDLE")
                        enter_state(State.IDLE)
                        lcd_show_status(0)

                elif state == State.RECIRCULATING:
                    if elapsed_in_state() > RECIRCULATION_SEC:
                        print("[FSM] RECIRCULATING: fine → IDLE")
                        bridge.call("stop_recirculation")
                        set_pump("recirculation", False)
                        enter_state(State.IDLE)
                        lcd_show_status(0)

                elif state == State.ERROR:
                    lcd_show_status(6)
                    # audit H3: finché si resta bloccati in ERROR (refill fallito,
                    # livello ancora basso → serve intervento) emetti un alert e
                    # ri-allertalo a cadenza ERROR_REALERT_SEC. enter_state(ERROR) ha
                    # già emesso state_changed una volta; questo dà a UI/notifier
                    # esterno un evento dedicato e ripetuto, non un badge passivo.
                    now_s = time.time()
                    if _error_last_alert_ts == 0 or (now_s - _error_last_alert_ts) >= ERROR_REALERT_SEC:
                        _error_last_alert_ts = now_s
                        try:
                            ui.send_message("alert", {
                                "kind": "fsm_error",
                                # Stesso testo del tooltip dell'header (motivo reale
                                # dell'ERROR), non una frase fissa sul rabbocco.
                                "message": _error_info["full"] or _error_info["short"]
                                           or "Impianto in ERROR: intervento richiesto",
                            })
                        except Exception:
                            pass
                    # Acqua dichiarata chiusa mentre si era già fermi per il rabbocco.
                    if _low_tolerated() and _low:
                        print("[FSM] ERROR → IDLE (acqua di rabbocco chiusa, si continua)")
                        _error_ok_count = 0
                        _error_last_alert_ts = 0
                        _error_info.update(short=None, full=None)
                        enter_state(State.IDLE)
                        lcd_show_status(0)
                    # Auto-recovery: se livello OK stabile per N cicli → torna IDLE
                    elif lvl_ok:
                        _error_ok_count += 1
                        required = max(1, ERROR_AUTO_RECOVER_SEC // max(1, interval))
                        print(f"[FSM] ERROR: livello OK ({_error_ok_count}/{required})")
                        if _error_ok_count >= required:
                            print("[FSM] ERROR → IDLE (recovery automatico)")
                            _error_ok_count = 0
                            _error_last_alert_ts = 0  # pronto per il prossimo ERROR
                            _error_info.update(short=None, full=None)
                            enter_state(State.IDLE)
                            lcd_show_status(0)
                    else:
                        _error_ok_count = 0
                        print("[FSM] ERROR: livello ancora LOW, attendo intervento")

            # Reset contatore errori consecutivi dopo un ciclo riuscito
            _consecutive_errors = 0

        except Exception as e:
            _consecutive_errors += 1
            # Watchdog software: se MCU silente oltre soglia, segnala UNHEALTHY
            silence = time.time() - _last_mcu_ok_ts
            if silence > MCU_HEALTH_TIMEOUT_SEC and _mcu_healthy:
                _mcu_healthy = False
                print(f"[MCU][CRITICO] Nessuna RPC ok da {silence:.0f}s. "
                      f"Possibile sketch bloccato/morto — controllare hardware/upload.")
                try:
                    ui.send_message("mcu_status", {"healthy": False, "silence_sec": round(silence)})
                except Exception:
                    pass
            # Una volta per serie di errori: a ciclo fermo la FSM non spegne più niente e il
            # failsafe MCU si rinnova quando la richiesta ARRIVA, quindi se si perdessero
            # solo le risposte non scatterebbe mai e una pompa resterebbe accesa fino al suo
            # tetto (1900 s). Una dose interrotta qui si chiude e si conta al primo ciclo buono.
            if _consecutive_errors == ERRORS_BEFORE_PUMPS_OFF:
                _on = [p for p, is_on in pump_status.items() if is_on]
                if _on:
                    print(f"[ERRORE] {_consecutive_errors} cicli falliti: spengo {', '.join(_on)}")
                    with _fsm_lock:
                        _failed = _pumps_off(*_on)
                    if _failed:
                        print(f"[ERRORE] OFF non confermato per {', '.join(_failed)}")
            wait_sec = min(5 * _consecutive_errors, 60)
            print(f"[ERRORE] Ciclo main fallito ({_consecutive_errors}x): {e} — riprovo tra {wait_sec}s")
            time.sleep(wait_sec)
            continue

        # 5. intervallo letture sensori (accorciato alla prossima scadenza FSM)
        time.sleep(_sleep_budget())

# =========================
# Entry point App Lab
# =========================

def app_main():
    litime_battery.start(sim=_SIM, config=CFG.get("battery", {}))
    main_loop()

print("Starting App...")
App.run(app_main)