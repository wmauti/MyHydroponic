"""
liquids_manager.py — Gestione bottiglie correttori (pH down + nutrienti EC).

Responsabilità:
  - Persistenza configurazione bottiglie su `liquids_config.json`
  - Stima livello residuo (ml) decrementando per ogni dosaggio
  - Storico rabbocchi (ricariche) con metadati di composizione
  - Calibrazione empirica portata pompe (ml/min) e concentrazione bottiglie
  - Stima concentrazione (g/L o ml/L) di partenza, segnalando se è teorica o misurata
  - Snapshot per la UI, con l'autonomia residua di predictive_model

Tutte le operazioni di scrittura sono protette da un Lock interno per evitare
race condition tra main_loop (auto-dose) e thread HTTP (manual dose, refill, test).
"""

import copy
import datetime
import math
import threading

import config_manager
import predictive_model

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

def init(path="liquids_config.json", db=None):
    """Carica config dal disco (o crea con default). Salva istanza DB per logging."""
    global _state, _path, _db
    with _lock:
        _path = path
        _db   = db
        _state = config_manager.load_config(path, DEFAULT_LIQUIDS_CONFIG)
        _refresh_concentrations_unlocked()


def _save_unlocked():
    """ASSUME _lock acquisito."""
    if _path is not None and _state is not None:
        config_manager.save_config(_state, _path)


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


_NUMERIC = {"bottle_volume_ml", "pure_amount", "scoop_volume_ml", "scoop_grams",
            "density_g_ml", "water_added_ml", "current_level_ml", "pump_flow_ml_min"}
# Non possono diventare None: il resto del codice ci fa float() sopra.
_NOT_NULL = {"pump_flow_ml_min", "bottle_volume_ml", "current_level_ml"}

# Un rabbocco cambia composizione e metadati, non pompa/portata/livello (il
# livello lo fissa record_refill stesso). Il frontend manda l'intera card.
_REFILL_FIELDS = ALLOWED_BOTTLE_FIELDS - {"pump_name", "pump_flow_ml_min", "current_level_ml"}


def _apply_fields(b, fields, allowed):
    """Copia in b i campi ammessi. I numeri non validi si saltano; portata e volume ≤ 0 anche,
    rompono le divisioni a valle."""
    for k, v in fields.items():
        if k not in allowed:
            continue
        if k in _NUMERIC:
            try:
                v = float(v) if v not in (None, "", "null") else None
            except (TypeError, ValueError):
                continue
            if v is None and k in _NOT_NULL or v is not None and not math.isfinite(v):
                continue
            if k in ("pump_flow_ml_min", "bottle_volume_ml") and v <= 0:
                continue
        b[k] = v


def _write_samples(samples, ts_ms):
    """{measure: valore} sul time-series DB, se c'è."""
    if _db is None:
        return
    try:
        for name, value in samples.items():
            _db.write_sample(name, value, ts_ms)
    except Exception as e:  # noqa: BLE001
        print(f"[LIQUIDS] DB write fail ({', '.join(samples)}): {e}")


def _now_ms():
    return int(datetime.datetime.now().timestamp() * 1000)


def _find_by_pump(pump_name):
    """(id, bottiglia) della pompa, (None, None) se non c'è."""
    for bid, b in (_state["bottles"] if _state else {}).items():
        if b.get("pump_name") == pump_name:
            return bid, b
    return None, None


def update_bottle(bottle_id, fields):
    """Aggiorna i campi configurabili di una bottiglia. Whitelist: solo campi noti.
    Ritorna lo stato post-update o None se bottle_id sconosciuto."""
    with _lock:
        if _state is None or bottle_id not in _state["bottles"]:
            return None
        b = _state["bottles"][bottle_id]
        _apply_fields(b, fields or {}, ALLOWED_BOTTLE_FIELDS)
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
        _apply_fields(b, fields or {}, _REFILL_FIELDS)
        # Riempi al volume bottiglia
        b["current_level_ml"] = float(b.get("bottle_volume_ml", 0) or 0)
        ts_ms = _now_ms()
        b["last_refill_ts"] = ts_ms
        _refresh_concentrations_unlocked()
        _save_unlocked()
        _write_samples({f"refill_{bottle_id}": 1,
                        f"bottle_level_{bottle_id}": float(b["current_level_ml"])}, ts_ms)
        return copy.deepcopy(b)


def register_dose(pump_name, duration_sec, source="auto"):
    """Decrementa il livello bottiglia in base a portata × durata.
    source: 'auto' (FSM) | 'manual' (UI) | 'test' (calibrazione).
    Per 'test' NON viene decrementato (il liquido va in cilindro, non in vasca)."""
    with _lock:
        bid, b = _find_by_pump(pump_name)
        if b is None:
            return None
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
        ts_ms = _now_ms()
        # Log consumo cumulativo per bottiglia (anche se test, per audit)
        _write_samples({f"dispense_ml_{bid}": float(ml_effective),
                        f"bottle_level_{bid}": float(b["current_level_ml"])}, ts_ms)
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
        bid, b = _find_by_pump(pump_name)
        if b is None:
            return None
        try:
            dur = float(duration_sec)
            ml  = float(measured_ml)
        except (TypeError, ValueError):
            return None
        if dur <= 0 or ml <= 0:   # 0 ml → portata 0 → dosi "gratis" ma pompa accesa
            return None
        ml_min = ml * 60.0 / dur
        ts_ms = _now_ms()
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
        _write_samples({f"pump_flow_calib_{bid}": float(ml_min)}, ts_ms)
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
    for bid, b in out["bottles"].items():
        b["autonomy"] = predictive_model.estimate_autonomy(bid, b.get("current_level_ml"))
    return out
