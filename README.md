<p align="center">
  <img src="https://upload.wikimedia.org/wikipedia/commons/8/87/Arduino_Logo.svg" alt="Arduino Logo" width="80"/>
  <h1 align="center">MYHydroponic</h1>
  <p align="center">Controller automatico per sistemi idroponici su <b>Arduino UNO Q</b></p>
</p>

<p align="center">
  <a href="https://docs.arduino.cc/hardware/uno-q">
    <img src="https://img.shields.io/badge/Hardware-Arduino_UNO_Q-00979D?logo=arduino" alt="Arduino UNO Q" />
  </a>
  <a href="https://www.python.org/downloads/">
    <img src="https://img.shields.io/badge/Python-3.9+-3776AB?logo=python&logoColor=white" alt="Python" />
  </a>
  <img src="https://img.shields.io/badge/Arduino_App_Lab-UNO_Q-00979D?logo=arduino" alt="Arduino App Lab" />
  <a href="LICENSE">
    <img src="https://img.shields.io/badge/License-PolyForm_Noncommercial-orange" alt="License PolyForm Noncommercial 1.0.0" />
  </a>
</p>

---

**MYHydroponic** unisce il controllo hardware real-time del microcontrollore **STM32U585** (Cortex-M33 @ 160 MHz, 2 MB Flash, 786 kB SRAM, core Arduino su Zephyr) con la logica applicativa Python che gira sul MPU **Qualcomm Dragonwing™ QRB2210** (Debian Linux, 4× Cortex-A53). Comunicazione via **Arduino Bridge** (RPC).

Tutto è automatizzato: **irrigazione schedulata**, **dosaggio pH/EC con PID**, **rabbocco**, **ricircolo** e **monitoraggio sensori**. I dati vengono registrati su un database time-series e visualizzati su una dashboard web real-time, con una vista dedicata per il telefono.

<img src="docs/assets/dashboard_mockup.png" alt="MYHydroponic Dashboard" width="100%" />

---

## Sommario

- [Funzionalità](#funzionalità)
- [Dosaggio PID](#dosaggio-pid)
- [Architettura](#architettura)
- [Hardware richiesto](#hardware-richiesto)
- [Installazione](#installazione)
- [Configurazione](#configurazione)
- [Risorse](#risorse)
- [Licenza](#licenza)

---

## Funzionalità

### FSM a 8 stati

| Stato | Descrizione |
|---|---|
| `IDLE` | Attesa; verifica schedule irrigazione, dosaggio e ricircolo |
| `REFILLING` | Rabbocco a impulsi: valvola aperta 60 s, pausa 90 s, rilettura del livello. Oltre 200 s totali di valvola aperta → `ERROR` |
| `IRRIGATING` | Irrigazione automatica (3 min) |
| `DRAINING` | Attesa scolo prima del ricircolo (5 min) |
| `DOSING` | Attivazione pompa pH-down o nutrienti: durata calcolata dal PID, oppure 10 s con le soglie classiche |
| `MIXING` | Ricircolo post-dosaggio per omogeneizzare (5 min). La pompa si ferma nell'ultimo minuto, così la lettura finale è confrontabile con quella iniziale |
| `RECIRCULATING` | Ricircolo orario (2 min) |
| `ERROR` | Blocco (es. timeout rabbocco). Auto-recovery se livello OK stabile per 5 min, oppure reset manuale via API. |

### Sensori

| Sensore | Pin | Note |
|---|---|---|
| Temperatura (NTC 10k) | `A2` | Filtro esponenziale α=0.1, media mobile 20 campioni, ADC 14 bit |
| pH | `A0` | Tensione in mV → libreria `DFRobot_PH` con compensazione temperatura |
| EC | `A1` | Tensione → mS/cm con calibrazione lineare a 2 punti (`ec_calibration`) |
| Livello acqua (float switch) | `13` | `INPUT_PULLUP`, HIGH = OK. Debounce 5 letture hardware + 5 software |
| Livello a ultrasuoni (opzionale) | `D0`/`D1` | UART 9600 baud (`Serial1`). Se attivo comanda il rabbocco; con lettura non valida si torna al float switch |

> **Note hardware UNO Q**:
> - `LED_BUILTIN` tradizionale non esiste: la board ha invece 2 LED RGB controllati dall'MCU (`D27401`, `D27402`) + matrice 8×13. Il LED che resta acceso visibilmente è il Power LED (`D27201`) che indica solo la presenza del rail 3.3 V.
> - Pin analogici `A0` e `A1` (pH, EC) **non sono 5V-tolerant**: alimenta i sensori a 3.3 V per evitare danni al MCU STM32U585.
> - Range temperatura operativa: **-10 °C … +60 °C**. Box esterno richiede ombreggiatura/ventilazione in estate.

### Attuatori

| Attuatore | Pin | Logica |
|---|---|---|
| Pompa irrigazione | `8` | Attiva bassa |
| Pompa pH-down | `9` | Attiva bassa |
| Pompa nutrienti | `5` | Attiva bassa |
| Pompa ricircolo | `7` | Attiva bassa |
| Valvola rabbocco | `6` | Attiva bassa |

### Altre funzionalità

- **Irrigazione schedulata**: una volta per ora, nelle ore scelte da UI (default `7–13`, `15–19`, `21`).
- **Ricircolo orario**: ogni ora al minuto 0 (±30 s).
- **Dosaggio sicuro**: cooldown 15 min, massimo 3 tentativi prima della prossima irrigazione (`max_dosing_before_irrigation`), anche di notte. Snapshot pH/EC pre e post salvati su DB. Dettagli in [Dosaggio PID](#dosaggio-pid).
- **OLED SSD1306 128×64 I2C** (driver locale `sketch/ssd1306_i2c_min.h`): header con ora RTC, zona stato FSM, slide rotanti (temp/pH/EC/livello). Health check I2C ogni 5 min con auto-recovery del bus. Dal 02/11/2026 è spento nel firmware (`OLED_ENABLED 0` in `sketch/sketch.ino`): il display è guasto e il recupero del bus è sospettato dei blocchi del bridge.
- **RTC DS1302**: sincronizzato da Python via `timeapi.io`; fallback a system time se offline. Endpoint `/api/set_time` per impostare manualmente l'orario quando la rete non è disponibile.
- **Supervisore MCU**: gira ogni secondo sulla workqueue di sistema di Zephyr, anche se `loop()` è bloccato. Spegne tutti gli attuatori se `get_sensor_data` non arriva da 180 s e limita il tempo di accensione continua (130 s per le pompe dosatrici, 1900 s per irrigazione, ricircolo e valvola). I tagli arrivano a Python come `cut_mask` e compaiono in UI.
- **Controllo salute MCU (Python)**: rileva la non-responsività tramite timeout del bridge RPC, logga avvisi e segnala stato degradato via `/api/system_status`.
- **Debounce float switch**: 5 letture hardware (2 ms intervallo) + finestra di 5 campioni lato Python → rigetta rumore elettrico su cavi lunghi.
- **Auto-recovery ERROR**: se il livello torna OK stabile per 5 min, la FSM esce da `ERROR` automaticamente. Reset manuale via `/api/error_reset`.
- **Dashboard web**: grafici storici (Chart.js + Socket.IO) con marcatori di dosaggi, rabbocchi e irrigazioni, comandi manuali, indicatori di stato.
- **Vista telefono**: fino a 600 px di larghezza (o 480 px di altezza in orizzontale) stato e STOP ALL restano fissi in alto e la navigazione in basso. Su iPhone si apre da Safari e si aggiunge con *Condividi → Aggiungi alla schermata Home*. La taratura resta sul laptop.
- **Time-series DB**: tutte le misure e gli stati FSM vengono registrati per analisi storica, con retention di 1 anno.
- **Batteria LiTime (opzionale)**: un cron sull'host legge la batteria via Bluetooth ogni 5 minuti e scrive `config/battery_state.json`, mostrato nella scheda System. Corrente e potenza: `+` carica, `-` scarica. La board legge soltanto: non comanda la carica.

### Dosaggio PID

Due loop indipendenti, EC prima e pH dopo. Il PID nasce in dry-run (`pid_enabled: false`): calcola tutto ma non accende le pompe e la FSM usa le soglie classiche.

Protezioni attive:

- dose massima per ciclo e all'ora, durata minima e massima della dose;
- blocco del dosaggio con bottiglia sotto 50 ml;
- lockout di 30 min dopo 5 cicli con sensore rumoroso;
- lockout dopo 3 cicli inefficaci: la correzione deve spostare il valore di almeno 0,03 pH o 0,02 mS/cm, oppure portarlo nella banda morta.

Valori in uso sulla board, per vasca da 60 L e bottiglie diluite (pH Down circa 1:11):

| Parametro | pH | EC |
|---|---|---|
| Kp | 20 ml per unità di pH | 100 ml per mS/cm |
| Dose massima per ciclo | 8 ml | 37 ml |
| Dose massima all'ora | 24 ml | 110 ml |
| Durata minima della dose | 4 s | 15 s |
| Lockout per cicli inefficaci | 6 h | 6 h |

Stanno in `config/pid_config.json` e si cambiano dalla scheda Dosing, tranne `lockout_ineffective_sec`, che richiede di modificare il file e riavviare l'app. I default nel codice sono molto più bassi: con questo impianto davano dosi troppo piccole per essere misurate.

Effetto misurato il 01/11/2026 su questo impianto:

| Dose | Effetto per ml |
|---|---|
| pH Down, a fine `MIXING` | 0,008–0,010 pH |
| pH Down, dopo l'irrigazione successiva | 0,006–0,007 pH |
| Nutrienti | circa 0,0013 mS/cm |

Da tenere presente quando si tara:

- **Vasi olandesi**: ogni irrigazione mescola la vasca con l'acqua rimasta sul fondo dei vasi. Dopo un cambio soluzione, per un po' ogni irrigazione alza il pH e abbassa l'EC.
- **Ricircolo acceso**: sposta le letture entro un minuto (pH +0,035, EC −0,006). Vanno confrontate solo letture con la pompa nello stesso stato.
- **Acido puro versato a mano**: 1 cc vale circa 11 ml della bottiglia. 20–30 cc hanno portato la vasca da pH 6,1 a 4,1, e sotto pH 6 non c'è una pompa per rialzarlo.
- **Batteria**: ogni `MIXING` tiene il ricircolo acceso 5 minuti a 3–5 A. Il 01/11/2026, con 36 cicli, la carica è scesa dal 92% all'83%.

---

## Architettura

Il meccanismo **Bridge RPC** (`Arduino_RouterBridge`) gestisce la comunicazione tra lo sketch C++ e Python.

```mermaid
graph TD
    subgraph "Arduino UNO Q"
        subgraph "Cortex-M33 MCU — Real-Time"
            Sketch["Sketch (C++)"]
            Sensors["Sensori: NTC · pH · EC · Float · Ultrasuoni"]
            Actuators["Attuatori: 4 Pompe · Valvola"]
            Supervisor["Supervisore: failsafe e tempo max ON"]
            LCD["OLED SSD1306 I2C"]
            RTC["RTC DS1302"]
            Sketch --> Sensors
            Sketch --> Actuators
            Supervisor --> Actuators
            Sketch --> LCD
            Sketch --> RTC
        end

        subgraph "Linux MPU — Host"
            Python["Python (FSM + PID + API)"]
            DB["TimeSeriesStore (InfluxDB)"]
            WebUI["Brick web_ui (REST + Socket.IO)"]
            Reader["Lettore batteria (cron host)"]
            Python --> DB
            Python --> WebUI
            Reader -->|"battery_state.json"| Python
        end

        Sketch <-->|"RPC Bridge"| Python
    end

    Browser["Browser (Dashboard)"] -->|HTTP / WebSocket| WebUI
    Battery["Batteria LiTime"] -->|Bluetooth| Reader
```

---

## Hardware richiesto

- **Arduino UNO Q** (SKU `ABX00162`, 2 GB LPDDR4X / 16 GB eMMC)
- Sensore NTC 10k (+ resistenza 10k per partitore)
- Sensore pH analogico (es. DFRobot SEN0161)
- Sensore EC analogico
- Float switch digitale (NC o NO da configurare)
- Sensore di livello a ultrasuoni UART (opzionale)
- Batteria LiTime LiFePO4 12 V con Bluetooth (opzionale)
- Display **OLED SSD1306 128×64 I2C** (indirizzo `0x3C`)
- RTC DS1302 (+ cristallo 32.768 kHz e batteria CR2032 carica — critico in ambienti offline)
- 4 pompe peristaltiche / mini-pompe (pH-down, nutrienti, ricircolo, irrigazione)
- 1 elettrovalvola 12V (rabbocco)
- Driver relay/MOSFET per gli attuatori

---

## Installazione

### 1. App sulla board

Sketch e controller Python si avviano insieme da **Arduino App Lab**, che legge `app.yaml` (brick `dbstorage_tsstore` e `web_ui`) e `sketch/sketch.yaml` (board `arduino:zephyr:unoq` e librerie). Sulla board non serve nessun `pip install` a mano. La UI risponde sulla porta `7000`.

I driver sono inclusi nel repo: `sketch/ds1302.h`, `sketch/ntc_temp.h`, `sketch/ssd1306_i2c_min.h`, `sketch/oled_display.h`, `sketch/ultrasonic_level.h`.

> **Nota watchdog**: su UNO Q il watchdog hardware (IWDG) non è disponibile: la build Zephyr non ha il driver, lo sketch gira come task Zephyr e l'accesso diretto ai registri IWDG causa hard fault. La sicurezza degli attuatori sta nel supervisore MCU. Python deve tenere `interval` ben sotto 180 s (massimo 120 s) e le durate sotto i limiti dell'MCU (dose ≤120 s, le altre ≤1800 s).

### 2. Simulazione locale

Senza hardware, con i mock in `python/sim/`:

```bash
cd python
pip install -r requirements_sim.txt --break-system-packages
SIM_MODE=1 SIM_PORT=5001 python3 main.py
```

La UI è su `http://localhost:5001`. Il progetto non ha una suite di test: `litime_battery.py`, `pid_controller.py`, `dose_log.py` e `fsm_log.py` hanno un self-check che si lancia con `python3 <file>` e che `deploy.sh` esegue da solo.

### 3. Aggiornare la board

```bash
./deploy.sh
```

Lo script richiede il repo pulito e rifiuta il deploy con un ciclo in corso (`FORCE=1 ./deploy.sh` per forzarlo). Sincronizza solo il codice, riavvia l'app e controlla API, MCU e retention. `config/` e `data/` sulla board non vengono toccati. Pausa tra le dosi e tentativi sopravvivono al riavvio, i lockout del PID no.

Il resto vive fuori dall'app:

- `board/`: watchdog di sistema, backup e ripristino, da installare a mano;
- `forecast/`: analisi previsionale che gira su un server GPU, vedi [forecast/README.md](forecast/README.md).

---

## Configurazione

La configurazione sta in `config/config.json`, generato al primo avvio e modificabile da UI. I default sono in `python/config_manager.py` e vengono uniti al file su disco, quindi una nuova chiave funziona anche con un file vecchio.

```jsonc
{
  "thresholds": { "ph_min": 5.5, "ph_max": 6.5, "ec_min": 1.0, "ec_max": 2.0 },
  "timings": {
    "interval": 30,                     // lettura sensori, secondi (massimo 120)
    "startup_settling_sec": 10,         // assestamento sensori al boot
    "refill_timeout_sec": 200,          // tetto totale di valvola aperta per rabbocco
    "refill_pulse_sec": 60,             // apertura valvola per impulso
    "refill_settle_sec": 90,            // pausa tra gli impulsi
    "irrigation_sec": 180,
    "drain_wait_sec": 300,
    "recirculation_sec": 120,
    "dosing_sec": 10,                   // solo con le soglie classiche
    "mixing_sec": 300,
    "dosing_cooldown_sec": 900,
    "max_dosing_before_irrigation": 3,
    "error_auto_recover_sec": 300,      // livello OK stabile per uscire da ERROR
    "float_debounce_samples": 5,
    "mcu_health_timeout_sec": 60,
    "manual_dose_sec": 5,
    "manual_dose_cooldown": 60
  },
  "schedule": { "watering_hours": [7, 8, 9, 10, 11, 12, 13, 15, 16, 17, 18, 19, 21] }
}
```

Nella stessa cartella ci sono gli altri file di runtime, ignorati da git: `pid_config.json`, `liquids_config.json` e gli storici in `*_history.json`.

La calibrazione del sensore pH si gestisce tramite `config/phdata.txt`, quella dell'EC con il blocco `ec_calibration` di `config.json`.

### Endpoint API

Tutte le rotte esposte da `python/main.py` via `ui.expose_api(...)`. Tenere questa tabella allineata quando si aggiunge/rimuove una rotta.

**Stato e sensori**

| Metodo | Path | Descrizione |
|---|---|---|
| GET | `/api/system_status` | Stato FSM, pompe, prossima irrigazione, uptime, batteria, salute MCU |
| GET | `/api/current_sensors` | Letture attuali + soglie |
| GET | `/get_samples/{resource}/{start}/{aggr_window}` | Serie storiche dal time-series store (usato dai grafici) |
| GET | `/api/debug/time` | Diagnostica orologio: sorgente attiva, età sync rete, RTC vs system time |

**Controllo FSM e attuatori**

| Metodo | Path | Descrizione |
|---|---|---|
| GET | `/api/command/{cmd}` | Comandi manuali (`start_irrigation`, `stop_all`, ecc.) |
| GET | `/api/manual_dose/{pump}` `/{duration?}` | Dosaggio manuale (safety + cooldown) |
| POST | `/api/pump_test/{pump}/{duration}` | Test di un attuatore (`irrigation`, `ph_down`, `nutrients`, `recirculation`, `refill`), 1–60 s, solo da IDLE, spegnimento automatico |
| GET | `/api/error_reset` | Forza uscita da `ERROR` → `IDLE` |

**Configurazione**

| Metodo | Path | Descrizione |
|---|---|---|
| GET | `/api/config/update` | Aggiorna soglie pH/EC, intervallo, temporizzazioni, schedule |
| GET | `/api/set_time/{y}/{m}/{d}/{hh}/{mm}` `/{ss?}` | Imposta RTC manualmente (scenario offline) |

**Storico eventi e analytics**

| Metodo | Path | Descrizione |
|---|---|---|
| GET | `/api/fsm` `/{days?}` | Storico transizioni FSM (event-log in memoria) |
| GET | `/api/chart_events/{days}` | Eventi per i marcatori sui grafici pH/EC: dosaggi (pompa, ml, sorgente), rabbocchi, irrigazioni (max 30 gg) |
| GET | `/api/dosaggio` `/{days?}` | Storico dosaggi con pH/EC before/after |
| GET | `/api/refills` `/{days?}` | Storico ricariche bottiglie (event-log) |
| POST | `/api/refill/{liquid_type}` | Ricarica rapida: riporta la bottiglia al volume pieno (composizione invariata) + logga evento. Per cambiare anche la composizione usare `/api/liquids/refill/{bottle_id}` |
| GET | `/api/export_csv` `/{days?}/{aggr?}` | Export CSV delle serie dal DB |

**Liquidi e PID**

| Metodo | Path | Descrizione |
|---|---|---|
| GET | `/api/liquids` | Snapshot bottiglie: composizione, livello, autonomia stimata |
| POST | `/api/liquids/config/{bottle_id}` | Configura bottiglia (volume, prodotto, diluizione) |
| POST | `/api/liquids/refill/{bottle_id}` | Ricarica bottiglia: aggiorna livello inventario + logga evento |
| POST | `/api/liquids/pump_test/{pump}/{duration}` | Alias di `/api/pump_test` (calibrazione portata pompe dosatrici) |
| POST | `/api/liquids/pump_calibrate/{pump}/{duration}/{measured_ml}` | Calibrazione portata pompa |
| GET | `/api/liquids/tank` | Stato vasca (volume, calibrazione) |
| POST | `/api/tank_irrigated/{liters}` | Registra litri irrigati (consumo vasca) |
| GET | `/api/liquids/consumption/{bottle_id}` `/{days?}` | Consumo liquido per bottiglia |
| GET | `/api/liquids/efficacy/{bottle_id}` `/{days?}` | Efficacia dosaggi (delta pH/EC per ml) |
| POST | `/api/pid/config` | Parametri PID (enable, dry-run, soglia protezione dry-run) |
| GET | `/api/pid/status` | Stato PID + ultima decisione |
| GET | `/api/pid/reset` | Reset stato interno PID |

### Scenario offline (senza WiFi)

Senza internet `timeapi.io` fallisce e il system time Linux potrebbe essere errato. La FSM rileva `year < 2025` e si mette in pausa mostrando `"ORA NON VALIDA / imposta RTC da UI"` sull'OLED. Per procedere:

1. Usa `/api/set_time/2026/4/19/8/0` per impostare l'RTC manualmente, oppure
2. Tieni una batteria CR2032 carica nel DS1302 — l'orario persiste tra reboot.

---

## Risorse

- **[Wiki UNO Q](WIKI.md)** — base di conoscenza locale: datasheet, chip, Bridge RPC
- **[PRODUCT.md](PRODUCT.md)** e **[DESIGN.md](DESIGN.md)** — utente, principi e sistema visivo della UI
- **[LIQUIDI_DESIGN.md](LIQUIDI_DESIGN.md)** — area liquidi, PID e modello predittivo
- **[changelog.md](changelog.md)** — bug passati di UI e FSM con le relative correzioni
- **[Documentazione Arduino UNO Q](https://docs.arduino.cc/hardware/uno-q)** — specifiche hardware ufficiali

---

## Licenza

Distribuito sotto licenza **PolyForm Noncommercial 1.0.0** (solo usi non commerciali) — vedi [LICENSE](LICENSE) per i dettagli.

Copyright © 2026 Walter Mauti
