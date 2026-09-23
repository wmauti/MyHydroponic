#!/usr/bin/env python3
"""Lettore one-shot batteria LiTime via BLE — gira SULL'HOST (non nel container).

Il container dell'app non ha D-Bus, quindi il BLE va fatto qui sull'host (dove
BlueZ è raggiungibile) e il risultato passato all'app via file condiviso.
Si collega alla batteria, legge un frame, scrive config/battery_state.json, esce.

Va lanciato da cron, come utente `arduino`. Trova da solo il `bleak` nel venv
dell'app (vedi requirements.txt), quindi la riga crontab (`crontab -e`) è banale:

  */5 * * * * /usr/bin/python3 /home/arduino/ArduinoApps/idroponica/python/litime_host_read.py >> /home/arduino/ArduinoApps/idroponica/config/battery_read.log 2>&1

(ogni 5 minuti: è la cadenza che board/install-board-fixes.sh imposta, e su cui
la UI tara la soglia "offline")

In caso di lettura fallita NON tocca il file: l'ultimo dato buono resta e l'app
lo marca "offline" quando invecchia. Niente sudo, niente daemon, niente PYTHONPATH.
"""

import asyncio
import glob
import os
import sys
import time

# Trova da solo il venv dell'app (dove App Lab ha messo bleak) relativo a questo
# file, così il cron può lanciarlo col python3 di sistema senza PYTHONPATH.
_venv = glob.glob(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                               ".cache", ".venv", "lib", "python3.*", "site-packages"))
if _venv and _venv[0] not in sys.path:
    sys.path.insert(0, _venv[0])

import litime_battery as L


async def _read_once(name):
    from bleak import BleakClient, BleakScanner
    dev = await BleakScanner.find_device_by_name(name, timeout=12)
    if dev is None:
        raise RuntimeError(f"batteria '{name}' non trovata in scan")
    buf = bytearray()

    def cb(_char, data):
        buf.extend(bytes(data))

    async with BleakClient(dev, timeout=20) as c:
        await c.start_notify(L.NOTIFY_UUID, cb)
        for _ in range(6):
            try:
                await c.write_gatt_char(L.WRITE_UUID, L.QUERY_CMD, response=False)
            except Exception:
                try:
                    await c.write_gatt_char(L.WRITE_UUID, L.QUERY_CMD, response=True)
                except Exception:
                    pass
            await asyncio.sleep(1.5)
            frame = L.find_frame(buf)
            if frame:
                return frame
    return L.find_frame(buf)


def main():
    name = L.configured_name()
    try:
        frame = asyncio.run(_read_once(name))
    except Exception as e:
        print(f"{time.strftime('%H:%M:%S')} BLE error: {e}", file=sys.stderr)
        return 1
    if not frame:
        print(f"{time.strftime('%H:%M:%S')} nessun frame valido ricevuto", file=sys.stderr)
        return 1
    data = L._parse(frame)
    if not data:
        print(f"{time.strftime('%H:%M:%S')} parse fallito", file=sys.stderr)
        return 1
    data.update(available=True, connected=True, error=None, name=name, ts=time.time())
    L.write_state(data)
    print(f"{time.strftime('%H:%M:%S')} OK soc={data['soc']}% v={data['voltage']} i={data['current']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
