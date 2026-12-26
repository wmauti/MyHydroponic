import json
import os
import copy

DEFAULT_CONFIG = {
    "thresholds": {
        "ph_min": 5.5,
        "ph_max": 6.5,
        "ec_min": 1.0,
        "ec_max": 2.0,
    },
    "timings": {
        "interval": 30,
        "startup_settling_sec": 10,
        # Budget TOTALE di valvola aperta per un rabbocco, sommato su tutti gli impulsi.
        # È il tetto di sicurezza contro il galleggiante bloccato, non la durata di un
        # singolo tentativo: quella è refill_pulse_sec. Non deve stimare "quanta acqua
        # serve" — a quello pensa il galleggiante, che chiude appena il livello è OK.
        # Tarato sullo storico della board (52 rabbocchi, lug-ago 2026): mediana 30s,
        # massimo riuscito 143s. 200s sta appena sopra quel massimo: prudente finché non
        # si misura sul posto quanta acqua serve davvero dopo un fermo lungo (allora si
        # alza — il galleggiante chiude comunque appena il livello è OK).
        "refill_timeout_sec": 200,
        "refill_pulse_sec": 60,    # quanto resta aperta la valvola per impulso
        "refill_settle_sec": 90,   # pausa a valvola chiusa per far assestare il livello
        "irrigation_sec": 180,
        "drain_wait_sec": 300,
        "recirculation_sec": 120,
        "dosing_sec": 10,
        # Pompa nutrienti a impulsi: oltre nutrient_pulse_sec di pompa la dose si spezza,
        # con nutrient_pause_sec di riposo tra un impulso e l'altro (la pompa fatica).
        "nutrient_pulse_sec": 30,
        "nutrient_pause_sec": 30,
        "mixing_sec": 300,
        "dosing_cooldown_sec": 900,
        "max_dosing_before_irrigation": 3,
        "error_auto_recover_sec": 300,
        "float_debounce_samples": 5,
        "mcu_health_timeout_sec": 60,
        "manual_dose_sec": 5,
        "manual_dose_cooldown": 60,
    },
    "schedule": {
        "watering_hours": [7, 8, 9, 10, 11, 12, 13, 15, 16, 17, 18, 19, 21],
    },
    # Sensore livello a ultrasuoni (SEAFRONT, UART su D0/D1 lato MCU).
    # Misura la DISTANZA dalla superficie dell'acqua: distanza grande = vasca vuota.
    # Logica scelta: ultrasuoni primario (start/stop refill con isteresi) +
    # galleggiante come safety. Se la lettura ultrasuoni non è valida → fallback
    # al solo galleggiante (comportamento storico).
    "level_sensor": {
        "enabled": True,
        "refill_distance_cm": 25.0,   # distanza >= questa → livello basso → avvia refill
        "full_distance_cm": 10.0,     # distanza <= questa → vasca piena → ferma refill
        "tank_empty_cm": 30.0,        # distanza con vasca vuota  (solo per % livello UI)
        "tank_full_cm": 8.0,          # distanza con vasca piena  (solo per % livello UI)
        "median_samples": 3,          # finestra mediana anti-spike sulle letture valide
    },
    # Acqua di rabbocco chiusa a mano (inverno): col livello basso la FSM non apre la
    # valvola e continua a irrigare, invece di finire in ERROR dopo refill_timeout_sec.
    # Dopo low_max_hours di livello basso di fila torna al comportamento normale (prova
    # il rabbocco, poi ERROR): sotto il galleggiante non c'è altra misura, ed è l'unica
    # protezione delle pompe dal girare a secco.
    "refill": {
        "water_off": False,
        "low_max_hours": 72,
    },
    # Calibrazione EC: conversione lineare a 2 punti
    #   (voltage_zero → 0 mS/cm) e (voltage_ref → ec_ref_ms).
    # Analogo a phdata.txt per il pH. Calibrare misurando la tensione del
    # sensore in soluzioni a EC nota. Prima era cablata in ec_from_voltage().
    "ec_calibration": {
        "voltage_zero": 0.0,   # V letti a 0 mS/cm
        "voltage_ref": 2.5,    # V letti a ec_ref_ms
        "ec_ref_ms": 1.5,      # mS/cm corrispondenti a voltage_ref
        # Compensazione termica: EC25 = EC_letta / (1 + temp_coeff*(T-25)).
        # ~0.02/°C è il valore standard per soluzioni nutritive. Metterlo a 0
        # disattiva la compensazione (comportamento storico, pre 12/09/2026).
        # Va tarato sul posto: è una proprietà della soluzione, non del sensore.
        "temp_coeff": 0.020,
    },
    # Batteria LiTime via BLE (lato MPU/Linux; vedi litime_battery.py).
    # ble_name è specifico del singolo BMS — tararlo sul nome avvistato in scan.
    "battery": {
        "enabled": True,
        "ble_name": "L-12100BNNH19-C00235",
        "poll_sec": 3,
    },
    "timezone": "Europe/Rome",
}


def _deep_merge(base, override):
    """Merge override dict into base dict (base has defaults, override fills holes)."""
    out = copy.deepcopy(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def load_config(path="config.json"):
    """Load config from path. If missing, writes defaults. If corrupt, returns defaults in-memory."""
    if not os.path.exists(path):
        print(f"[config] {path} non esiste, creo con default")
        try:
            save_config(DEFAULT_CONFIG, path)
        except (PermissionError, OSError) as e:
            print(f"[config] impossibile creare {path} ({e}), uso default in-memory")
        return copy.deepcopy(DEFAULT_CONFIG)
    try:
        with open(path, "r") as f:
            loaded = json.load(f)
        merged = _deep_merge(DEFAULT_CONFIG, loaded)
        return merged
    except (json.JSONDecodeError, ValueError, OSError) as e:
        print(f"[config] {path} corrotto ({e}), uso default in-memory")
        return copy.deepcopy(DEFAULT_CONFIG)


def save_config(cfg, path="config.json"):
    """Atomic write: .tmp + os.replace."""
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(cfg, f, indent=2)
    os.replace(tmp, path)


def get(cfg, dotted_path, default=None):
    """Safe nested lookup: get(cfg, 'thresholds.ph_min')."""
    parts = dotted_path.split(".")
    cur = cfg
    for p in parts:
        if not isinstance(cur, dict) or p not in cur:
            return default
        cur = cur[p]
    return cur
