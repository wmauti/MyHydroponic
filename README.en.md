<div align="center">

<img src="assets/img/apple-touch-icon.png" alt="" width="88" />

# MYHydroponic

**A closed-loop controller that keeps pH and nutrients balanced in a hydroponic system, on Arduino UNO Q.**

<img src="https://img.shields.io/badge/Hardware-Arduino_UNO_Q-00979D" alt="Arduino UNO Q" />
<img src="https://img.shields.io/badge/MCU-C%2B%2B%20%2F%20Zephyr-555" alt="MCU C++ / Zephyr" />
<img src="https://img.shields.io/badge/MPU-Python%20%2F%20Debian-3776AB" alt="MPU Python / Debian" />
<a href="LICENSE"><img src="https://img.shields.io/badge/License-PolyForm_Noncommercial-orange" alt="License PolyForm Noncommercial 1.0.0" /></a>

[Italiano](README.md) · **English**

[What it does](#what-it-does) · [Interface](#interface) · [Safety](#safety) · [How it works](#how-it-works) · [Hardware](#hardware) · [Try it](#try-it-without-hardware) · [Documentation](#documentation)

<img src="docs/assets/dashboard.png" alt="Controllo page: status and controls, pH, EC and temperature aligned with pump runs, loops with the reason for every dose not given" width="100%" />

</div>

It measures pH, EC, temperature and tank level, corrects pH and nutrients on its own, irrigates, tops up and recirculates. You follow and control it from a web dashboard, phone included.

It runs a real system: a 60-litre tank feeding Dutch buckets, with the pumps on a battery (LiFePO4 12 V). The dosing parameters are tuned on measurements taken there and documented in [docs/TARATURA.md](docs/TARATURA.md) (Italian).

## What it does

**Solution control**
- **pH and EC** corrected automatically, one PID per quantity: EC first, then pH. Every dose is followed by a recirculating `MIXING` and a check reading.
- **Irrigation** at the hours you choose, hourly **recirculation**, pulsed **top-up** with a float switch or an ultrasonic sensor. If you shut the water off in winter, the **Acqua di rabbocco chiusa** (top-up water off) option in Configurazione keeps a low level from stopping the plant.

**Monitoring**
- **Real-time control console**: pH, EC, temperature and pumps on one timeline, from one hour to one year, and the reason why a dose does not start; CSV export.
- **One year of history** in a time-series database.
- **Liquids inventory**: bottle levels, consumption, estimated autonomy, measured effect of every dose.

**In the field**
- **Phone view** made for one hand: status and Ferma tutto (stop all) always on top. It can be added to the iPhone Home Screen.
- **LiTime battery** read over Bluetooth (optional).
- **Works offline too**: time comes from the RTC with its backup battery.

## Interface

<table>
  <tr>
    <td width="26%" valign="top"><img src="docs/assets/phone.png" alt="Phone view: status and stop button on top, controls and loops" /></td>
    <td valign="top"><img src="docs/assets/dosing.png" alt="Dose analysis: ml, measured effect, values before and after each dose" /><br /><br /><img src="docs/assets/system.png" alt="Tuning: parameters of the two PID loops and pump flow" /></td>
  </tr>
  <tr>
    <td align="center"><sub>Phone</sub></td>
    <td align="center"><sub>Dose analysis and tuning</sub></td>
  </tr>
</table>

<sub>All screenshots come from the simulation (`SIM_MODE=1`): the UI is the real one, the values come from the simulator. The UI text is in Italian.</sub>

## Safety

A controller that switches acid pumps on must fail in the off state. There are three protections, independent of each other:

1. **Supervisor on the MCU.** It runs every second on the Zephyr workqueue, even when `loop()` is stuck. It turns everything off if Python stops asking for sensor data for 180 s, and caps each actuator's continuous ON time (130 s for the dosing pumps, 1900 s for the others). The cut-offs reach Python and show up in the UI.
2. **Dosing limits in Python.** Maximum dose per cycle and per hour, cooldown between doses, at most 3 attempts between two irrigations, block when a bottle is nearly empty, lockout after ineffective cycles or with a noisy sensor. The PID starts in dry-run: it computes, but does not switch the pumps on.
3. **Board watchdog.** A system script restarts the app or the board if the bridge to the MCU stops answering. It sends Telegram alerts for these faults, low water, bottles running out, a low battery, and pH or EC out of range for hours.
4. **Commands only from the controller's own page.** Another site open in the same browser cannot switch the pumps on. **There is no password**: anyone on your network can control the system, so never expose port `7000` to the internet; from outside use a VPN such as Tailscale.

The STM32 hardware watchdog is not available in this Zephyr build: that is why the supervisor is software.

## How it works

The UNO Q has two processors on the same board, linked by Arduino's **Bridge RPC**:

- **MCU STM32U585** (`sketch/`, C++ on Zephyr): reads the sensors and drives the actuators. No process logic.
- **MPU Qualcomm QRB2210** (`python/`, Debian): state machine, PID, database, REST and Socket.IO API, web UI (`assets/`).

```mermaid
graph TD
    subgraph "Arduino UNO Q"
        subgraph "MCU STM32U585 — real-time"
            Sketch["C++ sketch"]
            Sensors["Sensors: NTC · pH · EC · float · ultrasonic"]
            Actuators["Actuators: 4 pumps · valve"]
            Supervisor["Supervisor: failsafe and max ON time"]
            RTC["RTC DS1302"]
            Sketch --> Sensors
            Sketch --> Actuators
            Supervisor --> Actuators
            Sketch --> RTC
        end

        subgraph "MPU Linux"
            Python["Python: FSM + PID + API"]
            DB["Time-series DB (InfluxDB)"]
            WebUI["Web UI: REST + Socket.IO"]
            Reader["Battery reader (cron)"]
            Python --> DB
            Python --> WebUI
            Reader -->|"battery_state.json"| Python
        end

        Sketch <-->|"Bridge RPC"| Python
    end

    Browser["Browser / phone"] -->|"HTTP / WebSocket"| WebUI
    Battery["LiTime battery"] -->|"Bluetooth"| Reader
```

<details>
<summary><b>The 8 states of the state machine</b></summary>

| State | What it does |
|---|---|
| `IDLE` | Waiting; checks the irrigation, dosing and recirculation schedules |
| `REFILLING` | Pulsed top-up: valve open 60 s, pause 90 s, level re-read. More than 200 s of open valve → `ERROR`. Skipped while the water is declared off, until the level has been low for 72 hours in a row |
| `IRRIGATING` | Irrigation (3 min) |
| `DRAINING` | Waits for the runoff before recirculating (5 min) |
| `DOSING` | pH Down or nutrient pump, for the time computed by the PID (a fixed 10 s with the classic thresholds) |
| `MIXING` | Recirculation after the dose (5 min). The pump stops for the last minute, so the final reading is comparable with the initial one |
| `RECIRCULATING` | Hourly recirculation (2 min) |
| `ERROR` | Halt. Clears by itself if the level stays OK for 5 min, or with `/api/error_reset` |

</details>

## Hardware

- **Arduino UNO Q** (SKU `ABX00162`)
- Analog pH (e.g. DFRobot SEN0161) and EC probes, NTC 10k temperature probe
- Float switch; UART ultrasonic level sensor (optional)
- DS1302 RTC with a 32.768 kHz crystal and a CR2032 battery
- 4 pumps (pH Down, nutrients, recirculation, irrigation) and a 12 V solenoid valve for the top-up, with relay or MOSFET drivers
- LiTime LiFePO4 12 V battery with Bluetooth (optional)

> [!WARNING]
> `A0` and `A1` are **not 5 V tolerant**: power the probes at 3.3 V.

<details>
<summary><b>Wiring</b></summary>

| Sensor | Pin | Notes |
|---|---|---|
| Temperature (NTC 10k) | `A2` | Exponential filter + moving average, 14-bit ADC |
| pH | `A0` | mV → pH, 2-point calibration |
| EC | `A1` | Voltage → mS/cm, linear 2-point calibration |
| Float switch | `13` | `INPUT_PULLUP`, open = OK, hardware and software debounce. With `FLOAT_CLOSED_IS_OK 1` in the sketch, closed = OK: a disconnected cable reads as "level low" |
| Ultrasonic (optional) | `D0`/`D1` | `Serial1` at 9600 baud; on an invalid reading it falls back to the float switch |

| Actuator | Pin | Logic |
|---|---|---|
| Irrigation pump | `8` | Active low |
| pH Down pump | `9` | Active low |
| Nutrient pump | `5` | Active low |
| Recirculation pump | `7` | Active low |
| Top-up valve | `6` | Active low |

The SSD1306 OLED display supported by the firmware is disabled (`OLED_ENABLED 0` in `sketch/sketch.ino`).

</details>

## Try it without hardware

The simulation replaces the bridge, database and web server with mocks (`python/sim/`) and runs the same state machine, with drifting sensors and actuators that have an effect:

```bash
cd python
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements_sim.txt
SIM_MODE=1 SIM_PORT=5001 python3 main.py
```

The UI is at `http://localhost:5001`. `python3 evals/sim_eval.py` runs the state machine through ten scenarios, bridge faults included (`--fast` for the static checks only). `config_manager.py`, `command_guard.py`, `pid_controller.py`, `dose_log.py`, `fsm_log.py` and `litime_battery.py` have a self-check you run with `python3 <file>`.

## Installing on the board

Sketch and Python start together from **Arduino App Lab**, which reads `app.yaml` and `sketch/sketch.yaml`. Nothing needs installing by hand on the board; the UI answers on port `7000`.

To update a board that is already set up:

```bash
./deploy.sh
```

The script needs a clean repo, refuses to deploy while a cycle is running (`FORCE=1` to force it), syncs only the code, restarts the app and checks the API, the MCU and the database retention. `config/` and `data/` on the board are left untouched.

Outside the app there are `board/`, with the watchdog (installed with `board/install-board-fixes.sh`), backup and restore, and `forecast/`, a forecasting analysis that runs on a GPU server ([forecast/README.md](forecast/README.md), Italian).

<details>
<summary><b>Configuration</b></summary>

Everything is set from the UI. The configuration ends up in `config/config.json`; the defaults live in `python/config_manager.py` and are merged with the file on disk, so a new key works with an old file too.

```jsonc
{
  "thresholds": { "ph_min": 5.5, "ph_max": 6.5, "ec_min": 1.0, "ec_max": 2.0 },
  "timings": {
    "interval": 30,                  // sensor read, seconds (max 120: it is the heartbeat that keeps the MCU alive)
    "irrigation_sec": 180,
    "mixing_sec": 300,
    "dosing_cooldown_sec": 900,
    "max_dosing_before_irrigation": 3,
    "refill_timeout_sec": 200
  },
  "schedule": { "watering_hours": [7, 8, 9, 10, 11, 12, 13, 15, 16, 17, 18, 19, 21] }
}
```

The same folder holds the PID parameters (`pid_config.json`), the bottles (`liquids_config.json`), the histories (`*_history.json`) and the pH calibration (`phdata.txt`). An unreadable file is never overwritten: it is renamed to `.rotto-<date>`, factory values take over and the UI says so.

**Offline**: if the time can't be fetched from the internet and the RTC battery is flat, the state machine pauses until the time is valid. Set it with `/api/set_time/{y}/{m}/{d}/{hh}/{mm}`.

</details>

## Documentation

The detailed documents are in Italian.

- [docs/API.md](docs/API.md): every REST endpoint
- [docs/TARATURA.md](docs/TARATURA.md): PID parameters and the effects measured on this system
- [LIQUIDI_DESIGN.md](LIQUIDI_DESIGN.md): liquids area, PID and predictive model
- [PRODUCT.md](PRODUCT.md) and [DESIGN.md](DESIGN.md): who the UI is for and how it is built
- [changelog.md](changelog.md): past UI and FSM bugs, with their fixes
- [Arduino UNO Q documentation](https://docs.arduino.cc/hardware/uno-q): the board's official specs

## Acknowledgements

Arduino for the UNO Q, App Lab and the Bridge RPC; DFRobot for the pH sensor driver; the [Chart.js](https://www.chartjs.org/) and [Socket.IO](https://socket.io/) projects, which the dashboard is built on.

## License

[PolyForm Noncommercial 1.0.0](LICENSE) © 2026 Walter Mauti.

You can use, modify and share it for noncommercial purposes: personal use, hobby, study, research, schools and nonprofit organisations. Commercial use, including growing produce for sale with this controller, is not permitted without a separate agreement.

Third-party components keep their own licenses: Chart.js, socket.io and the `DFRobot_PH.py` driver (MIT), the Open Sans and Roboto Mono fonts (SIL OFL, in `assets/fonts/`), the Arduino images (MPL-2.0, with the `.license` file next to them).
