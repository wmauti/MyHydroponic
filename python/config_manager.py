import copy
import json
import os
import threading
import time

_save_lock = threading.Lock()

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
        "ble_name": "L-12100BNNH19-C00235",
    },
    "timezone": "Europe/Rome",
}


def deep_merge(base, override):
    """Merge override dict into base dict (base has defaults, override fills holes)."""
    out = copy.deepcopy(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def set_aside(path, err):
    """File illeggibile: lo rinomina, così i valori di fabbrica non ci finiscono scritti
    sopra (calibrazioni e livelli perse per un refuso) e si recupera a mano. main.py
    segnala in UI i file .rotto-* finché restano nella cartella."""
    kept = f"{path}.rotto-{time.strftime('%Y%m%d-%H%M%S')}"
    try:
        os.replace(path, kept)
        print(f"[config] {path} illeggibile ({err}): messo da parte in {kept}")
    except OSError as e:
        print(f"[config] {path} illeggibile ({err}) e non spostabile ({e})")


def read_json(path):
    """Oggetto JSON da disco, {} se il file manca. Illeggibile → messo da parte e {}."""
    try:
        with open(path) as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError("atteso un oggetto JSON")
        return data
    except FileNotFoundError:
        return {}
    except (ValueError, OSError) as e:
        set_aside(path, e)
        return {}


def load_config(path, defaults=DEFAULT_CONFIG):
    """Config da disco sopra i default. Se il file manca lo crea."""
    cfg = deep_merge(defaults, read_json(path))
    if not os.path.exists(path):
        print(f"[config] {path} non esiste, creo con default")
        try:
            save_config(cfg, path)
        except OSError as e:
            print(f"[config] impossibile creare {path} ({e}), uso default in-memory")
    return cfg


def save_config(cfg, path, indent=2):
    """Atomic write: .tmp + os.replace. Un crash a metà scrittura lasciava il file rotto.
    Il lock serve ai salvataggi ravvicinati dalla UI: due thread sullo stesso .tmp, e il
    secondo falliva con "NON salvato su disco"."""
    tmp = path + ".tmp"
    with _save_lock:
        with open(tmp, "w") as f:
            json.dump(cfg, f, indent=indent)
        os.replace(tmp, path)


def _demo():
    """Self-check: `python3 config_manager.py`."""
    import tempfile
    d = tempfile.mkdtemp()
    p = os.path.join(d, "c.json")
    assert load_config(p, {"a": {"x": 1, "y": 2}}) == {"a": {"x": 1, "y": 2}} and os.path.exists(p)
    save_config({"a": {"x": 5}}, p)
    assert load_config(p, {"a": {"x": 1, "y": 2}}) == {"a": {"x": 5, "y": 2}}
    for bad in ('{"a": {"x": 5', '[1, 2]'):
        with open(p, "w") as f:
            f.write(bad)
        assert load_config(p, {"a": 1}) == {"a": 1}
        kept = [n for n in os.listdir(d) if ".rotto-" in n]
        assert len(kept) == 1
        with open(os.path.join(d, kept[0])) as f:
            assert f.read() == bad          # l'originale è intatto
        os.remove(os.path.join(d, kept[0]))
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(8) as pool:      # list(): rilancia l'eventuale errore di un thread
        list(pool.map(lambda i: save_config({"a": i}, p), range(200)))
    assert read_json(p).keys() == {"a"}
    print("config_manager self-check OK")


if __name__ == "__main__":
    _demo()
