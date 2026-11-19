# MYHydroponic

Controller a ciclo chiuso per un impianto idroponico, su **Arduino UNO Q**. Misura pH, EC, temperatura e livello della vasca, corregge da solo pH e nutrienti, irriga, rabbocca e ricircola. Lo seguo da una dashboard web, anche dal telefono.

<p>
  <img src="https://img.shields.io/badge/Hardware-Arduino_UNO_Q-00979D" alt="Arduino UNO Q" />
  <img src="https://img.shields.io/badge/MCU-C%2B%2B%20%2F%20Zephyr-555" alt="MCU C++ / Zephyr" />
  <img src="https://img.shields.io/badge/MPU-Python%20%2F%20Debian-3776AB" alt="MPU Python / Debian" />
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-PolyForm_Noncommercial-orange" alt="License PolyForm Noncommercial 1.0.0" /></a>
</p>

<p>
  <img src="docs/assets/dashboard.png" alt="Dashboard: stato della FSM, comandi, letture e grafici di pH ed EC" width="74%" />
  <img src="docs/assets/phone.png" alt="Vista telefono: stato e STOP ALL in alto, navigazione in basso" width="24%" />
</p>

<sub>La UI vera, in simulazione (`SIM_MODE=1`): i valori sono quelli del simulatore, non dell'impianto.</sub>

## Cosa fa

- **Dosaggio pH ed EC** con un PID per grandezza: prima l'EC, poi il pH. Ogni dose è seguita da un `MIXING` a ricircolo e da una lettura di controllo.
- **Irrigazione** nelle ore scelte da UI, **ricircolo** orario, **rabbocco** a impulsi con il galleggiante o un sensore a ultrasuoni.
- **Storico** di misure e stati su database time-series (1 anno), export CSV, marcatori di dosi, rabbocchi e irrigazioni sui grafici.
- **Inventario dei liquidi**: livello delle bottiglie, consumo, autonomia stimata, efficacia misurata di ogni dose.
- **Vista telefono**: stato e STOP ALL fissi in alto, navigazione in basso; si aggiunge alla schermata Home dell'iPhone.
- **Batteria LiTime** (opzionale), letta via Bluetooth e mostrata nella scheda System.
- **Funziona offline**: l'ora arriva da internet, poi dall'RTC con batteria tampone.

## Sicurezza

Un controller che accende pompe di acido deve fallire spento. Le protezioni sono a tre livelli, indipendenti:

1. **Supervisore sull'MCU.** Gira ogni secondo sulla workqueue di Zephyr, anche se `loop()` è bloccato. Spegne tutto se Python non chiede i sensori per 180 s e limita ogni attuatore a un tempo massimo di accensione continua (130 s per le pompe dosatrici, 1900 s per gli altri). I tagli arrivano a Python e compaiono in UI.
2. **Limiti del dosaggio in Python.** Dose massima per ciclo e all'ora, cooldown tra le dosi, massimo 3 tentativi tra due irrigazioni, blocco con bottiglia quasi vuota, lockout dopo cicli inefficaci o con sensore rumoroso. Il PID parte in dry-run: calcola ma non accende le pompe.
3. **Watchdog della board.** Uno script di sistema riavvia l'app o la board se il bridge verso l'MCU smette di rispondere e avvisa su Telegram.

Il watchdog hardware dell'STM32 non è disponibile in questa build di Zephyr, per questo il supervisore è software.

## Architettura

Due processori sulla stessa scheda, collegati dal **Bridge RPC** di Arduino:

- **MCU STM32U585** (`sketch/`, C++ su Zephyr): legge i sensori e comanda gli attuatori. Nessuna logica di processo.
- **MPU Qualcomm QRB2210** (`python/`, Debian): macchina a stati, PID, database, API REST e Socket.IO, UI web (`assets/`).

```mermaid
graph TD
    subgraph "Arduino UNO Q"
        subgraph "MCU STM32U585 — real-time"
            Sketch["Sketch C++"]
            Sensors["Sensori: NTC · pH · EC · galleggiante · ultrasuoni"]
            Actuators["Attuatori: 4 pompe · valvola"]
            Supervisor["Supervisore: failsafe e tempo max ON"]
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
            Reader["Lettore batteria (cron)"]
            Python --> DB
            Python --> WebUI
            Reader -->|"battery_state.json"| Python
        end

        Sketch <-->|"Bridge RPC"| Python
    end

    Browser["Browser / telefono"] -->|"HTTP / WebSocket"| WebUI
    Battery["Batteria LiTime"] -->|"Bluetooth"| Reader
```

La macchina a stati ha 8 stati:

| Stato | Cosa fa |
|---|---|
| `IDLE` | Attesa; controlla schedule di irrigazione, dosaggio e ricircolo |
| `REFILLING` | Rabbocco a impulsi: valvola aperta 60 s, pausa 90 s, rilettura del livello. Oltre 200 s di valvola aperta → `ERROR` |
| `IRRIGATING` | Irrigazione (3 min) |
| `DRAINING` | Attesa dello scolo prima del ricircolo (5 min) |
| `DOSING` | Pompa pH Down o nutrienti, per la durata calcolata dal PID (10 s fissi con le soglie classiche) |
| `MIXING` | Ricircolo dopo la dose (5 min). La pompa si ferma nell'ultimo minuto, così la lettura finale è confrontabile con quella iniziale |
| `RECIRCULATING` | Ricircolo orario (2 min) |
| `ERROR` | Blocco. Esce da solo se il livello resta OK per 5 min, oppure con `/api/error_reset` |

## Hardware

- **Arduino UNO Q** (SKU `ABX00162`)
- Sonda NTC 10k (+ resistenza 10k), sonda pH analogica (es. DFRobot SEN0161), sonda EC analogica
- Galleggiante; sensore di livello a ultrasuoni UART (opzionale)
- RTC DS1302 con quarzo 32,768 kHz e batteria CR2032
- 4 pompe (pH Down, nutrienti, ricircolo, irrigazione) e 1 elettrovalvola 12 V per il rabbocco, con driver relè o MOSFET
- Batteria LiTime LiFePO4 12 V con Bluetooth (opzionale)

| Sensore | Pin | Note |
|---|---|---|
| Temperatura (NTC 10k) | `A2` | Filtro esponenziale + media mobile, ADC 14 bit |
| pH | `A0` | mV → pH con compensazione di temperatura, calibrazione a 2 punti |
| EC | `A1` | Tensione → mS/cm, calibrazione lineare a 2 punti |
| Galleggiante | `13` | `INPUT_PULLUP`, HIGH = OK, debounce hardware e software |
| Ultrasuoni (opzionale) | `D0`/`D1` | `Serial1` a 9600 baud; se la lettura non è valida si torna al galleggiante |

| Attuatore | Pin | Logica |
|---|---|---|
| Pompa irrigazione | `8` | Attiva bassa |
| Pompa pH Down | `9` | Attiva bassa |
| Pompa nutrienti | `5` | Attiva bassa |
| Pompa ricircolo | `7` | Attiva bassa |
| Valvola rabbocco | `6` | Attiva bassa |

> `A0` e `A1` **non tollerano 5 V**: alimentare le sonde a 3,3 V. Il display OLED SSD1306 previsto dal firmware è disattivato (`OLED_ENABLED 0` in `sketch/sketch.ino`).

## Provarlo senza hardware

La simulazione sostituisce bridge, database e web server con dei mock (`python/sim/`) e fa girare la stessa FSM con sensori che derivano e attuatori che hanno effetto:

```bash
cd python
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements_sim.txt
SIM_MODE=1 SIM_PORT=5001 python3 main.py
```

La UI è su `http://localhost:5001`. Non c'è una suite di test: `pid_controller.py`, `dose_log.py`, `fsm_log.py` e `litime_battery.py` hanno un self-check che si lancia con `python3 <file>`.

## Installazione sulla board

Sketch e Python partono insieme da **Arduino App Lab**, che legge `app.yaml` e `sketch/sketch.yaml`. Sulla board non serve installare niente a mano; la UI risponde sulla porta `7000`.

Per aggiornare una board già installata:

```bash
./deploy.sh
```

Lo script richiede il repo pulito, rifiuta il deploy con un ciclo in corso (`FORCE=1` per forzarlo), sincronizza solo il codice, riavvia l'app e controlla API, MCU e retention del database. `config/` e `data/` sulla board non vengono toccati.

Fuori dall'app:

- `board/`: watchdog (si installa con `board/install-board-fixes.sh`), backup e ripristino;
- `forecast/`: analisi previsionale su un server GPU, vedi [forecast/README.md](forecast/README.md).

## Configurazione

Tutto si regola dalla UI. La configurazione finisce in `config/config.json`; i default stanno in `python/config_manager.py` e vengono uniti al file su disco, quindi una chiave nuova funziona anche con un file vecchio.

```jsonc
{
  "thresholds": { "ph_min": 5.5, "ph_max": 6.5, "ec_min": 1.0, "ec_max": 2.0 },
  "timings": {
    "interval": 30,                  // lettura sensori, secondi (massimo 120: è il battito che tiene vivo l'MCU)
    "irrigation_sec": 180,
    "mixing_sec": 300,
    "dosing_cooldown_sec": 900,
    "max_dosing_before_irrigation": 3,
    "refill_timeout_sec": 200
  },
  "schedule": { "watering_hours": [7, 8, 9, 10, 11, 12, 13, 15, 16, 17, 18, 19, 21] }
}
```

Nella stessa cartella stanno i parametri del PID (`pid_config.json`), le bottiglie (`liquids_config.json`), gli storici (`*_history.json`) e la calibrazione del pH (`phdata.txt`).

**Senza rete**: se l'ora non arriva da internet e l'RTC ha la batteria scarica, la FSM si ferma finché l'ora non è valida. Si imposta da `/api/set_time/{y}/{m}/{d}/{hh}/{mm}`.

## Documentazione

- [docs/API.md](docs/API.md): tutti gli endpoint REST
- [docs/TARATURA.md](docs/TARATURA.md): parametri PID ed effetti misurati su questo impianto
- [LIQUIDI_DESIGN.md](LIQUIDI_DESIGN.md): area liquidi, PID e modello predittivo
- [PRODUCT.md](PRODUCT.md) e [DESIGN.md](DESIGN.md): a chi serve la UI e come è fatta
- [changelog.md](changelog.md): bug passati di UI e FSM, con le correzioni
- [Documentazione Arduino UNO Q](https://docs.arduino.cc/hardware/uno-q): specifiche ufficiali della scheda

## Licenza

[PolyForm Noncommercial 1.0.0](LICENSE) © 2026 Walter Mauti.

Puoi usarlo, modificarlo e condividerlo per scopi non commerciali: uso personale, hobby, studio, ricerca, scuole ed enti no-profit. L'uso commerciale, compreso coltivare per vendere con questo controller, non è permesso senza un accordo a parte.

I componenti di terzi restano con le loro licenze: Chart.js, chartjs-plugin-annotation, socket.io e il driver `DFRobot_PH.py` (MIT), i font Open Sans e Roboto Mono (SIL OFL, in `assets/fonts/`), le immagini Arduino (MPL-2.0, con il file `.license` accanto).
