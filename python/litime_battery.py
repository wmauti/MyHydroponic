"""Stato batteria LiTime per l'app — lettura via FILE, non BLE diretto.

Perché file e non BLE qui: l'app gira in un container Docker che NON ha accesso
al D-Bus di sistema (e app.yaml non può concederlo), quindi `bleak` dentro al
container è un vicolo cieco. Il BLE lo fa `litime_host_read.py` SULL'HOST (dove
BlueZ è raggiungibile), che scrive `config/battery_state.json`; qui lo leggiamo.
Il file vive nell'app-dir, bind-mountata host↔container, quindi entrambi lo vedono.

Questo modulo tiene anche il parser del frame (`_parse`, `find_frame`) — porta gli
offset del prototipo `litime_reader.ino`, validati sulla batteria reale — così
host-reader e self-check condividono la stessa logica.

In SIM (sviluppo locale) non c'è host-reader: `start()` avvia un thread che
scrive lo stesso JSON con dati simulati, così la UI è verificabile in locale.
"""

import json
import os
import threading
import time
import random

DEFAULT_NAME = "L-12100BNNH19-C00235"
NOTIFY_UUID = "0000ffe1-0000-1000-8000-00805f9b34fb"
WRITE_UUID = "0000ffe2-0000-1000-8000-00805f9b34fb"
QUERY_CMD = bytes([0x00, 0x00, 0x04, 0x01, 0x13, 0x55, 0xAA, 0x17])

# config/ ancorata alla posizione di QUESTO file (come main.py), non alla CWD.
_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
_CONFIG_DIR = os.path.join(os.path.dirname(_BASE_DIR), "config")
STATE_PATH = os.path.join(_CONFIG_DIR, "battery_state.json")

_EMPTY = {
    "available": True, "connected": False,
    "soc": None, "voltage": None, "current": None, "power": None,
    "cap_remaining_ah": None, "cap_full_ah": None,
    "soh": None, "cycles": None, "temps": None,
    "error": None, "name": DEFAULT_NAME,
}


def configured_name():
    """Nome BLE dalla config (battery.ble_name), con fallback al default."""
    try:
        with open(os.path.join(_CONFIG_DIR, "config.json")) as f:
            return (json.load(f).get("battery") or {}).get("ble_name") or DEFAULT_NAME
    except Exception:
        return DEFAULT_NAME


def write_state(d):
    """Scrittura atomica di battery_state.json (.tmp + replace)."""
    tmp = STATE_PATH + ".tmp"
    with open(tmp, "w") as f:
        json.dump(d, f)
    os.replace(tmp, STATE_PATH)


def snapshot():
    """Ultimo stato dal file + età in secondi. Nessun I/O BLE: ok da un handler HTTP."""
    try:
        with open(STATE_PATH) as f:
            s = json.load(f)
    except (FileNotFoundError, ValueError, OSError):
        return dict(_EMPTY, age_sec=None)
    ts = s.pop("ts", None)
    s["age_sec"] = round(time.time() - ts, 1) if ts else None
    return s


def _parse(p):
    """Decodifica un frame BMS (105 byte). Ritorna dict o None se corto/checksum KO.

    Offset identici a parsePacket() in litime_reader.ino, validati sulla batteria reale.
    """
    if len(p) < 105:
        return None
    if (sum(p[:104]) & 0xFF) != p[104]:   # checksum: somma 0..103 == byte 104
        return None
    le32 = lambda i: int.from_bytes(p[i:i + 4], "little", signed=True)
    le16 = lambda i: int.from_bytes(p[i:i + 2], "little", signed=False)
    total_v = le32(8) / 1000.0
    # + carica, - scarica. Il raw è negativo a pompe accese: col segno invertito
    # irrigazione e MIXING risultavano in carica mentre il SOC scendeva. In
    # battery_read.log le righe fino al 01/11/2026 hanno il segno opposto.
    current = le32(48) / 1000.0
    return {
        "voltage": round(total_v, 3),
        "current": round(current, 3),
        "power": round(total_v * current, 1),
        "soc": p[90],
        "soh": p[92],
        "cycles": le16(100),
        "cap_remaining_ah": le16(62) / 100.0,   # 87.7 / 105 Ah = 83.5% con SOC 83
        "cap_full_ah": le16(64) / 100.0,
        "temps": [le16(52), le16(54)],    # scala incerta (come nel .ino)
    }


def find_frame(b):
    """Cerca un frame valido (105 byte, checksum ok) in un buffer di notifiche BLE,
    tollerando frammentazione/garbage iniziale. Ritorna i 105 byte o None."""
    for i in range(0, max(0, len(b) - 104)):
        if (sum(b[i:i + 104]) & 0xFF) == b[i + 104]:
            return bytes(b[i:i + 105])
    return None


def _run_sim():
    """Batteria LiFePO4 12V/100Ah simulata (solo SIM): drift lento, scrive il file."""
    soc = 78.0
    while True:
        soc = max(8.0, min(100.0, soc + random.uniform(-0.4, 0.3)))
        current = round(random.uniform(-6.0, 2.0), 2)
        voltage = round(12.8 + (soc - 50) / 50 * 0.6 + random.uniform(-0.02, 0.02), 3)
        try:
            write_state({
                "available": True, "connected": True, "error": None,
                "soc": int(soc), "voltage": voltage, "current": current,
                "power": round(voltage * current, 1),
                "cap_full_ah": 100.0, "cap_remaining_ah": round(soc, 2),
                "soh": 99, "cycles": 42, "temps": [23, 24],
                "name": DEFAULT_NAME, "ts": time.time(),
            })
        except OSError:
            pass
        time.sleep(3)


def start(sim=False, config=None):
    """SIM: avvia il writer simulato. Reale: no-op (il BLE lo fa litime_host_read.py via cron)."""
    if sim:
        threading.Thread(target=_run_sim, daemon=True, name="litime-battery-sim").start()


def _demo():
    # frame sintetico con campi noti → verifica checksum + offset + find_frame
    p = bytearray(105)
    p[8:12] = (13200).to_bytes(4, "little", signed=True)    # 13.2 V
    p[48:52] = (-5000).to_bytes(4, "little", signed=True)   # -5.0 A, scarica
    p[62:64] = (7800).to_bytes(2, "little")                 # 78.00 Ah rimasti
    p[64:66] = (10000).to_bytes(2, "little")                # 100.00 Ah a pieno
    p[90] = 78
    p[92] = 99
    p[100:102] = (42).to_bytes(2, "little")
    p[104] = sum(p[:104]) & 0xFF
    r = _parse(bytes(p))
    assert r and r["soc"] == 78 and r["soh"] == 99 and r["cycles"] == 42
    assert r["voltage"] == 13.2 and r["current"] == -5.0 and r["power"] == -66.0
    assert r["cap_full_ah"] == 100.0 and r["cap_remaining_ah"] == 78.0
    # find_frame: deve ritrovare il frame anche con garbage davanti
    assert find_frame(b"\xAB\xCD" + bytes(p)) == bytes(p)
    p[104] ^= 0xFF
    assert _parse(bytes(p)) is None and find_frame(bytes(p)) is None
    assert _parse(bytes(50)) is None
    print("litime_battery._demo OK")


if __name__ == "__main__":
    _demo()
