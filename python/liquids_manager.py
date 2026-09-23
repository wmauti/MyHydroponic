"""
liquids_manager.py — Gestione bottiglie correttori (pH down + nutrienti EC).

Responsabilità:
  - Persistenza configurazione bottiglie su `liquids_config.json`
  - Stima livello residuo (ml) decrementando per ogni dosaggio
  - Storico rabbocchi (ricariche) con metadati di composizione
  - Calibrazione empirica portata pompe (ml/min) e concentrazione bottiglie
  - Stima concentrazione (g/L o ml/L) di partenza, segnalando se è teorica o misurata
  - Stima consumo medio giornaliero e autonomia residua (Fase 2: regressione)

Non implementato in Fase 1 (rimandato a Fase 2):
  - Controllo PID dei dosaggi (questa fase usa ancora soglie min/max)
  - Modello predittivo avanzato (regressione lineare sui consumi)
  - Auto-tuning dei coefficienti correttivi (effetto reale dose → ΔpH/ΔEC)

Tutte le operazioni di scrittura sono protette da un Lock interno per evitare
race condition tra main_loop (auto-dose) e thread HTTP (manual dose, refill, test).
"""

import copy
import datetime
import json
import os
import threading

# ============================================================================
# Costanti & default
# ============================================================================

# Bottiglia 1: pH down (acido ortofosforico Haifa P, 85%, densità 1.685 kg/L)
# Calcolo teorico: 3 misurini × 30 ml = 90 ml prodotto puro
#                  90 ml × 1.685 g/ml = 151.65 g
# Diluito in bottiglia da 750 ml totali → concentrazione ~202.2 g/L
#
# Bottiglia 2: nutrienti (Poly-Feed Haifa 20-20-20+Me, polvere)
# 3 misurini × 30 cc = 90 cc come VOLUME di polvere. Massa reale ignota (no bilancia).
# Diluito in bottiglia da 1000 ml totali. Concentrazione iniziale = "empirica"
# finché non viene pesato un misurino.
#
# Vasca: 60 L (riferimento per stima dose-effetto Fase 2).

DEFAULT_LIQUIDS_CONFIG = {
    "tank_volume_l": 60.0,        # volume nominale vasca
    "tank_calibrated_l": None,    # volume reale misurato, se mai (lascia None)
    "version": 1,
    "bottles": {
        "ph_down": {
            "name": "pH Down",
            "product": "Haifa P (acido ortofosforico 85%)",
            "bottle_volume_ml": 750.0,
            # Quantità prodotto puro versato a inizio bottiglia
            "pure_amount": 90.0,          # 3 misurini × 30 ml
            "pure_unit": "ml",            # ml | g | cc | misurini
            "scoop_volume_ml": 30.0,      # 1 misurino in ml
            "scoop_grams": None,          # pesato in futuro (None = sconosciuto)
            "density_g_ml": 1.685,        # densità prodotto puro (da scheda)
            # Acqua aggiunta per arrivare a bottle_volume_ml (~660 ml ideali)
            "water_added_ml": 660.0,
            # Concentrazione stimata (g/L del soluto attivo nella bottiglia diluita)
            "concentration_g_l_estimated": None,   # calcolato live se possibile
            "concentration_source": "theoretical", # theoretical | measured | empirical
            # Livello residuo correntemente in bottiglia
            "current_level_ml": 750.0,
            "last_refill_ts": None,       # ms epoch dell'ultimo rabbocco
            # Pompa associata + portata calibrata
            "pump_name": "ph_down",
            "pump_flow_ml_min": 30.0,     # default conservativo, calibrare
            "pump_flow_source": "default",  # default | calibrated
            # Storico calibrazioni pompa (ultime N)
            "pump_calibrations": [],      # [{ts, duration_sec, measured_ml, ml_min}]
            # Coefficienti correttivi appresi (Fase 2)
            "k_ph_per_ml": None,          # ΔpH atteso per 1 ml dosato in 60L vasca
            "notes": "Acido ortofosforico. Manipolare con guanti.",
        },
        "nutrients": {
            "name": "Nutrienti EC",
            "product": "Poly-Feed Haifa 20-20-20+Me",
            "bottle_volume_ml": 1000.0,
            "pure_amount": 3.0,
            "pure_unit": "misurini",      # unità empirica
            "scoop_volume_ml": 30.0,      # 1 misurino = 30 cc come volume
            "scoop_grams": None,          # ignoto al momento (manca bilancia)
            "density_g_ml": None,         # polvere → densità apparente, non rilevante
            "water_added_ml": 910.0,      # ~1000 - 90 cc volume polvere
            "concentration_g_l_estimated": None,
            "concentration_source": "empirical",
            "current_level_ml": 1000.0,
            "last_refill_ts": None,
            "pump_name": "nutrients",
            "pump_flow_ml_min": 30.0,
            "pump_flow_source": "default",
            "pump_calibrations": [],
            "k_ec_per_ml": None,          # ΔEC (mS/cm) atteso per 1 ml dosato
            "notes": "Polvere idrosolubile. Sciogliere bene prima dell'uso.",
        },
    },
}

MAX_CALIBRATIONS_RETAINED = 10  # storico calibrazioni pompa per bottiglia

# ============================================================================
# Lock per scritture concorrenti
# ============================================================================

_lock = threading.RLock()
_state = None        # cache in-memory della config
_path  = None        # percorso file
_db    = None        # istanza TimeSeriesStore (opzionale, per logging consumi)

# ============================================================================
# Persistenza
# ============================================================================

def _deep_merge(base, override):
    out = copy.deepcopy(base)
    if not isinstance(override, dict):
        return out
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def init(path="liquids_config.json", db=None):
    """Carica config dal disco (o crea con default). Salva istanza DB per logging."""
    global _state, _path, _db
    with _lock:
        _path = path
        _db   = db
        if not os.path.exists(path):
            print(f"[LIQUIDS] {path} non esiste, creo con default")
            _state = copy.deepcopy(DEFAULT_LIQUIDS_CONFIG)
            # Calcola concentrazioni teoriche su default (Haifa P ha densità → calcolabile)
            _refresh_concentrations_unlocked()
            try:
                _save_unlocked()
            except (PermissionError, OSError) as e:
                print(f"[LIQUIDS] impossibile creare {path} ({e}), uso default in-memory")
        else:
            try:
                with open(path, "r") as f:
                    loaded = json.load(f)
                _state = _deep_merge(DEFAULT_LIQUIDS_CONFIG, loaded)
                # Ricalcola concentrazioni teoriche (le scriviamo anche in cache)
                _refresh_concentrations_unlocked()
            except (json.JSONDecodeError, ValueError, OSError) as e:
                print(f"[LIQUIDS] {path} corrotto ({e}), uso default in-memory")
                _state = copy.deepcopy(DEFAULT_LIQUIDS_CONFIG)
        return copy.deepcopy(_state)


def _save_unlocked():
    """ASSUME _lock acquisito. Scrive atomico .tmp + os.replace."""
    if _path is None or _state is None:
        return
    tmp = _path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(_state, f, indent=2)
    os.replace(tmp, _path)


def save():
    with _lock:
        try:
            _save_unlocked()
            return True
        except (PermissionError, OSError) as e:
            print(f"[LIQUIDS] persist fail: {e}")
            return False


# ============================================================================
# Calcolo concentrazione iniziale (teorica o empirica)
# ============================================================================

def _theoretical_grams(bottle):
    """Ritorna massa grammi del prodotto puro nella bottiglia, se calcolabile.
    None se manca un dato (es. polvere senza peso misurino)."""
    unit = bottle.get("pure_unit", "ml")
    amount = float(bottle.get("pure_amount", 0))
    density = bottle.get("density_g_ml")
    scoop_g = bottle.get("scoop_grams")
    scoop_v = bottle.get("scoop_volume_ml", 30.0)

    if unit == "g":
        return amount
    if unit == "ml" and density is not None:
        return amount * float(density)
    if unit == "cc" and density is not None:
        return amount * float(density)   # cc ≈ ml per liquidi
    if unit == "misurini":
        if scoop_g is not None:
            return amount * float(scoop_g)
        # Polvere senza peso noto → ignoto
        if density is not None:
            return amount * float(scoop_v) * float(density)
        return None
    return None


def _refresh_concentrations_unlocked():
    """ASSUME _lock acquisito. Ricalcola concentrazione iniziale per ogni bottiglia."""
    for b in _state["bottles"].values():
        grams = _theoretical_grams(b)
        vol_ml = float(b.get("bottle_volume_ml", 0))
        if grams is not None and vol_ml > 0:
            b["concentration_g_l_estimated"] = round(grams / (vol_ml / 1000.0), 3)
            if b.get("concentration_source") == "empirical":
                b["concentration_source"] = "theoretical"
        else:
            b["concentration_g_l_estimated"] = None
            b["concentration_source"] = "empirical"


# ============================================================================
# Accessor pubblici (snapshot deep-copied, sicuro per uso esterno)
# ============================================================================

def get_state():
    with _lock:
        return copy.deepcopy(_state) if _state else None


def get_bottle(bottle_id):
    with _lock:
        if _state is None:
            return None
        b = _state["bottles"].get(bottle_id)
        return copy.deepcopy(b) if b else None


def get_pump_flow_ml_min(bottle_id):
    """Portata calibrata della pompa in ml/min, o default se non calibrata."""
    with _lock:
        if _state is None:
            return 30.0
        b = _state["bottles"].get(bottle_id)
        return float(b.get("pump_flow_ml_min", 30.0)) if b else 30.0


def get_pump_flow_for_pump_name(pump_name):
    """Portata pompa cercando per nome pompa (ph_down / nutrients)."""
    with _lock:
        if _state is None:
            return 30.0
        for b in _state["bottles"].values():
            if b.get("pump_name") == pump_name:
                return float(b.get("pump_flow_ml_min", 30.0))
        return 30.0


def get_bottle_id_for_pump(pump_name):
    """Ritorna l'ID bottiglia associata a una pompa, o None."""
    with _lock:
        if _state is None:
            return None
        for bid, b in _state["bottles"].items():
            if b.get("pump_name") == pump_name:
                return bid
    return None


# ============================================================================
# Update configurazione
# ============================================================================

# Campi modificabili dall'API config update (whitelist).
ALLOWED_BOTTLE_FIELDS = {
    "name", "product", "bottle_volume_ml",
    "pure_amount", "pure_unit", "scoop_volume_ml", "scoop_grams", "density_g_ml",
    "water_added_ml", "current_level_ml",
    "pump_name", "pump_flow_ml_min", "notes",
}


# Non possono diventare None: il resto del codice ci fa float() sopra.
_NOT_NULL = {"pump_flow_ml_min", "bottle_volume_ml", "current_level_ml"}

# Un rabbocco cambia composizione e metadati, non pompa/portata/livello (il
# livello lo fissa record_refill stesso). Il frontend manda l'intera card.
_REFILL_FIELDS = ALLOWED_BOTTLE_FIELDS - {"pump_name", "pump_flow_ml_min", "current_level_ml"}


def update_bottle(bottle_id, fields):
    """Aggiorna i campi configurabili di una bottiglia. Whitelist: solo campi noti.
    Ritorna lo stato post-update o None se bottle_id sconosciuto."""
    with _lock:
        if _state is None or bottle_id not in _state["bottles"]:
            return None
        b = _state["bottles"][bottle_id]
        for k, v in (fields or {}).items():
            if k not in ALLOWED_BOTTLE_FIELDS:
                continue
            # Cast numerico dove serve
            if k in {"bottle_volume_ml", "pure_amount", "scoop_volume_ml",
                     "scoop_grams", "density_g_ml", "water_added_ml",
                     "current_level_ml", "pump_flow_ml_min"}:
                try:
                    val = float(v) if v not in (None, "", "null") else None
                except (TypeError, ValueError):
                    continue
                # Campo svuotato in UI → None: su questi tre ogni ciclo di
                # dosaggio andava poi in eccezione su float(None). Portata o
                # volume ≤ 0 rompono le divisioni a valle.
                if k in _NOT_NULL and val is None:
                    continue
                if k in ("pump_flow_ml_min", "bottle_volume_ml") and val <= 0:
                    continue
                b[k] = val
            else:
                b[k] = v
        # Clamp livello
        if b.get("current_level_ml") is not None:
            b["current_level_ml"] = max(0.0, min(
                float(b["current_level_ml"]),
                float(b.get("bottle_volume_ml", 0) or 0)
            ))
        # Se pump_flow_ml_min modificato manualmente → flagga come "calibrated"
        if "pump_flow_ml_min" in (fields or {}):
            b["pump_flow_source"] = "calibrated"
        _refresh_concentrations_unlocked()
        _save_unlocked()
        return copy.deepcopy(b)


def update_tank_volume(tank_volume_l=None, tank_calibrated_l=None):
    with _lock:
        if _state is None:
            return None
        if tank_volume_l is not None:
            _state["tank_volume_l"] = float(tank_volume_l)
        if tank_calibrated_l is not None:
            _state["tank_calibrated_l"] = (
                float(tank_calibrated_l) if tank_calibrated_l not in (0, "", None) else None
            )
        _save_unlocked()
        return {"tank_volume_l": _state["tank_volume_l"],
                "tank_calibrated_l": _state["tank_calibrated_l"]}


# ============================================================================
# Eventi: refill + dosaggi + test pompa
# ============================================================================

def record_refill(bottle_id, fields=None):
    """Registra un rabbocco. Aggiorna config (composizione nuova) e azzera livello.
    fields può contenere: bottle_volume_ml, pure_amount, pure_unit, scoop_grams,
    water_added_ml. Se omessi, mantiene i valori precedenti."""
    with _lock:
        if _state is None or bottle_id not in _state["bottles"]:
            return None
        b = _state["bottles"][bottle_id]
        # Aggiorna composizione se fornita
        if fields:
            for k, v in fields.items():
                # Prima qui passavano anche pompa/portata/livello: il frontend
                # manda tutta la card e pump_flow_ml_min vuoto diventava None.
                if k not in _REFILL_FIELDS:
                    continue
                if k in {"bottle_volume_ml", "pure_amount", "scoop_volume_ml",
                         "scoop_grams", "density_g_ml", "water_added_ml"}:
                    try:
                        val = float(v) if v not in (None, "", "null") else None
                    except (TypeError, ValueError):
                        continue
                    if k == "bottle_volume_ml" and (val is None or val <= 0):
                        continue
                    b[k] = val
                else:
                    b[k] = v
        # Riempi al volume bottiglia
        b["current_level_ml"] = float(b.get("bottle_volume_ml", 0) or 0)
        ts_ms = int(datetime.datetime.now().timestamp() * 1000)
        b["last_refill_ts"] = ts_ms
        _refresh_concentrations_unlocked()
        _save_unlocked()
        # Log su time-series DB (compat con measure storico refill_<bottle_id>)
        if _db is not None:
            try:
                _db.write_sample(f"refill_{bottle_id}", 1, ts_ms)
                _db.write_sample(f"bottle_level_{bottle_id}",
                                 float(b["current_level_ml"]), ts_ms)
            except Exception as e:  # noqa: BLE001
                print(f"[LIQUIDS] DB write refill fail: {e}")
        return copy.deepcopy(b)


def register_dose(pump_name, duration_sec, source="auto"):
    """Decrementa il livello bottiglia in base a portata × durata.
    source: 'auto' (FSM) | 'manual' (UI) | 'test' (calibrazione).
    Per 'test' NON viene decrementato (il liquido va in cilindro, non in vasca)."""
    with _lock:
        if _state is None:
            return None
        bid = None
        for k, b in _state["bottles"].items():
            if b.get("pump_name") == pump_name:
                bid = k
                break
        if bid is None:
            return None
        b = _state["bottles"][bid]
        flow_ml_min = float(b.get("pump_flow_ml_min", 30.0))
        ml_dispensed = flow_ml_min * float(duration_sec) / 60.0
        # ml effettivi = decremento reale del livello. Con bottiglia quasi/del
        # tutto vuota la pompa gira a secco: i ml teorici (portata × durata)
        # NON escono dalla bottiglia, e loggarli gonfiava consumi e stime di
        # autonomia (media 7gg falsata dai giorni a livello 0). Per 'test' il
        # liquido esce davvero (in cilindro): si logga il teorico come prima.
        ml_effective = ml_dispensed
        if source != "test":
            level_before = float(b.get("current_level_ml", 0))
            new_level = max(0.0, level_before - ml_dispensed)
            b["current_level_ml"] = new_level
            ml_effective = level_before - new_level
            # La dose è già avvenuta: un config/ non scrivibile non deve far
            # saltare log DB, cap orario PID e notifica UI (prima l'eccezione
            # usciva da qui e il chiamante perdeva tutto il resto).
            try:
                _save_unlocked()
            except OSError as e:
                print(f"[LIQUIDS] persist livello fallito: {e}")
        ts_ms = int(datetime.datetime.now().timestamp() * 1000)
        # Log consumo cumulativo per bottiglia (anche se test, per audit)
        if _db is not None:
            try:
                _db.write_sample(f"dispense_ml_{bid}", float(ml_effective), ts_ms)
                _db.write_sample(f"bottle_level_{bid}",
                                 float(b["current_level_ml"]), ts_ms)
            except Exception as e:  # noqa: BLE001
                print(f"[LIQUIDS] DB write dispense fail: {e}")
        return {
            "bottle_id": bid,
            "ml_dispensed": round(ml_dispensed, 3),
            "current_level_ml": round(float(b["current_level_ml"]), 2),
            "level_pct": round(_level_pct_unlocked(b), 1),
            "source": source,
            "ts": ts_ms,
        }


def record_pump_calibration(pump_name, duration_sec, measured_ml):
    """Registra una misura empirica di portata pompa: utente fa girare la pompa
    per `duration_sec` secondi, raccoglie l'output e inserisce i ml misurati.
    Aggiorna `pump_flow_ml_min` come media mobile delle ultime calibrazioni."""
    with _lock:
        if _state is None:
            return None
        bid = None
        for k, b in _state["bottles"].items():
            if b.get("pump_name") == pump_name:
                bid = k
                break
        if bid is None:
            return None
        b = _state["bottles"][bid]
        try:
            dur = float(duration_sec)
            ml  = float(measured_ml)
        except (TypeError, ValueError):
            return None
        if dur <= 0 or ml <= 0:   # 0 ml → portata 0 → dosi "gratis" ma pompa accesa
            return None
        ml_min = ml * 60.0 / dur
        ts_ms = int(datetime.datetime.now().timestamp() * 1000)
        cals = b.setdefault("pump_calibrations", [])
        cals.append({
            "ts": ts_ms,
            "duration_sec": round(dur, 2),
            "measured_ml": round(ml, 2),
            "ml_min": round(ml_min, 3),
        })
        # Tieni solo le ultime N
        if len(cals) > MAX_CALIBRATIONS_RETAINED:
            del cals[: len(cals) - MAX_CALIBRATIONS_RETAINED]
        # Media mobile sulle ultime 3 calibrazioni (esclude outlier semplice)
        recent = [c["ml_min"] for c in cals[-3:]]
        avg = sum(recent) / len(recent)
        b["pump_flow_ml_min"]   = round(avg, 3)
        b["pump_flow_source"]   = "calibrated"
        _save_unlocked()
        if _db is not None:
            try:
                _db.write_sample(f"pump_flow_calib_{bid}", float(ml_min), ts_ms)
            except Exception as e:  # noqa: BLE001
                print(f"[LIQUIDS] DB write calib fail: {e}")
        return {
            "bottle_id": bid,
            "duration_sec": dur,
            "measured_ml": ml,
            "ml_min": round(ml_min, 3),
            "new_pump_flow_ml_min": b["pump_flow_ml_min"],
            "calibrations_count": len(cals),
        }


# ============================================================================
# Stime: livello %, autonomia residua, consumo medio
# ============================================================================

def _level_pct_unlocked(bottle):
    total = float(bottle.get("bottle_volume_ml", 0) or 0)
    if total <= 0:
        return 0.0
    return max(0.0, min(100.0, float(bottle.get("current_level_ml", 0)) / total * 100.0))


def estimate_autonomy_days(bottle_id, days_window=7):
    """Stima giorni residui in base al consumo medio degli ultimi `days_window`.
    Calcola dal time-series DB se disponibile, altrimenti usa fallback semplice:
    None se non ci sono dati a sufficienza.

    Algoritmo Fase 1:
      consumo_giorno = sum(dispense_ml_<bid>, last N days) / N
      giorni_residui = current_level_ml / consumo_giorno
    """
    with _lock:
        if _state is None or bottle_id not in _state["bottles"]:
            return None
        b = _state["bottles"][bottle_id]
        level = float(b.get("current_level_ml", 0) or 0)
        if _db is None or level <= 0:
            return None
    # Lettura senza lock (chiamata esterna a DB)
    try:
        start = f"-{int(days_window)}d"
        samples = _db.read_samples(
            measure=f"dispense_ml_{bottle_id}",
            start_from=start,
            aggr_window="1d",
            aggr_func="sum",
            limit=int(days_window) + 5,
        ) or []
    except Exception as e:  # noqa: BLE001
        print(f"[LIQUIDS] estimate read fail: {e}")
        return None
    daily = [s[2] for s in samples if s[2] is not None and s[2] > 0]
    if not daily:
        return None
    # Media sull'INTERA finestra, non solo sui giorni con dosaggi: i giorni
    # tranquilli sono consumo reale ~zero e prima venivano esclusi dalla media,
    # così una settimana stabile con un solo giorno di correzioni risultava
    # come consumo alto costante → autonomia pessimista e falsi "rabbocco a
    # breve". ponytail: nella prima settimana di vita del sistema la stima è
    # leggermente ottimista (finestra non ancora coperta tutta dai dati).
    avg_per_day = sum(daily) / float(days_window)
    if avg_per_day <= 0:
        return None
    days = level / avg_per_day
    return {
        "avg_ml_per_day": round(avg_per_day, 2),
        "days_remaining": round(days, 1),
        "samples_used": len(daily),
        "window_days": int(days_window),
    }


def summary():
    """Snapshot completo per UI: stato bottiglie + stime autonomia."""
    with _lock:
        if _state is None:
            return None
        out = {
            "tank_volume_l": _state["tank_volume_l"],
            "tank_calibrated_l": _state.get("tank_calibrated_l"),
            "bottles": {},
        }
        bottles_snapshot = copy.deepcopy(_state["bottles"])
        for bid, b in bottles_snapshot.items():
            b["level_pct"] = round(_level_pct_unlocked(b), 1)
            out["bottles"][bid] = b
    # Fuori lock: aggiungi autonomia stimata
    for bid in out["bottles"]:
        out["bottles"][bid]["autonomy"] = estimate_autonomy_days(bid)
    return out
