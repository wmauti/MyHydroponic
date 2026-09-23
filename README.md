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
  <img src="https://img.shields.io/badge/Arduino_IDE-2.0+-00979D?logo=arduino" alt="Arduino IDE" />
  <a href="LICENSE">
    <img src="https://img.shields.io/badge/License-PolyForm_Noncommercial-orange" alt="License PolyForm Noncommercial 1.0.0" />
  </a>
</p>

---

**MYHydroponic** unisce il controllo hardware real-time del microcontrollore **STM32U585** (Cortex-M33 @ 160 MHz, 2 MB Flash, 786 kB SRAM, core Arduino su Zephyr) con la logica applicativa Python che gira sul MPU **Qualcomm Dragonwing™ QRB2210** (Debian Linux, 4× Cortex-A53). Comunicazione via **Arduino Bridge** (RPC).

Tutto è automatizzato: **irrigazione schedulata**, **dosaggio pH/EC**, **rabbocco**, **ricircolo** e **monitoraggio sensori**. I dati vengono registrati su un database time-series e visualizzati su una dashboard web real-time.

<img src="docs/assets/dashboard_mockup.png" alt="MYHydroponic Dashboard" width="100%" />

---

## Sommario

- [Funzionalità](#funzionalità)
- [Architettura](#architettura)
- [Hardware richiesto](#hardware-richiesto)
- [Installazione](#installazione)
- [Configurazione](#configurazione)
- [Licenza](#licenza)

---

## Funzionalità

### FSM a 8 stati

| Stato | Descrizione |
|---|---|
| `IDLE` | Attesa; verifica schedule irrigazione, dosaggio e ricircolo |
| `REFILLING` | Rabbocco vaschetta (timeout 2 min → `ERROR`) |
| `IRRIGATING` | Irrigazione automatica (3 min) |
| `DRAINING` | Attesa scolo prima del ricircolo (5 min) |
| `DOSING` | Attivazione pompa pH-down o nutrienti (10 s) |
| `MIXING` | Ricircolo post-dosaggio per omogeneizzare (5 min) |
| `RECIRCULATING` | Ricircolo orario (2 min) |
| `ERROR` | Blocco (es. timeout rabbocco). Auto-recovery se livello OK stabile per 5 min, oppure reset manuale via API. |

### Sensori

| Sensore | Pin | Note |
|---|---|---|
| Temperatura (NTC 10k) | `A2` | Filtro esponenziale α=0.1, media mobile 20 campioni, ADC 14 bit |
| pH | `A0` | Tensione in mV → libreria `DFRobot_PH` con compensazione temperatura |
| EC | `A1` | Tensione 0–1.5 V → 0–1.5 mS/cm |
| Livello acqua (float switch) | `13` | `INPUT_PULLUP`, HIGH = OK. Debounce 5 letture hardware + 5 software |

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

- **Irrigazione schedulata**: ore `7–13`, `15–19`, `21` — una volta per ora per giorno.
- **Ricircolo orario**: ogni ora al minuto 0 (±30 s).
- **Dosaggio sicuro**: cooldown 15 min, irrigazione forzata dopo 3 dosaggi infruttuosi (`MAX_DOSING_BEFORE_IRRIGATION`). Snapshot pH/EC pre e post salvati su DB.
- **OLED SSD1306 128×64 I2C** (driver locale `sketch/ssd1306_i2c_min.h`): header con ora RTC, zona stato FSM, slide rotanti (temp/pH/EC/livello). Health check I2C ogni 5 min con auto-recovery del bus.
- **RTC DS1302**: sincronizzato da Python via `timeapi.io`; fallback a system time se offline. Endpoint `/api/set_time` per impostare manualmente l'orario quando la rete non è disponibile.
- **Software watchdog (Python)**: rileva non-responsività dell'MCU tramite timeout bridge RPC, logga avvisi e segnala stato degradato via `/api/system_status`.
- **Debounce float switch**: 5 letture hardware (2 ms intervallo) + finestra di 5 campioni lato Python → rigetta rumore elettrico su cavi lunghi.
- **Auto-recovery ERROR**: se il livello torna OK stabile per 5 min, la FSM esce da `ERROR` automaticamente. Reset manuale via `/api/error_reset`.
- **Dashboard web**: grafici storici (Chart.js + Socket.IO), comandi manuali, indicatori di stato.
- **Time-series DB**: tutte le misure e gli stati FSM vengono registrati per analisi storica.

---

## Architettura

Il meccanismo **Bridge RPC** (`Arduino_RouterBridge`) gestisce la comunicazione tra lo sketch C++ e Python.

```mermaid
graph TD
    subgraph "Arduino UNO Q"
        subgraph "Cortex-M33 MCU — Real-Time"
            Sketch["Sketch (C++)"]
            Sensors["Sensori: NTC · pH · EC · Float"]
            Actuators["Attuatori: 4 Pompe · Valvola"]
            LCD["OLED SSD1306 I2C"]
            RTC["RTC DS1302"]
            Sketch --> Sensors
            Sketch --> Actuators
            Sketch --> LCD
            Sketch --> RTC
        end

        subgraph "Linux MPU — Host"
            Python["Python (FSM + API)"]
            DB["TimeSeriesStore"]
            WebUI["Web Server Flask/Socket.IO"]
            Python --> DB
            Python --> WebUI
        end

        Sketch <-->|"RPC Bridge"| Python
    end

    Browser["Browser (Dashboard)"] -->|HTTP / WebSocket| WebUI
```

---

## Hardware richiesto

- **Arduino UNO Q** (SKU `ABX00162`, 2 GB LPDDR4X / 16 GB eMMC)
- Sensore NTC 10k (+ resistenza 10k per partitore)
- Sensore pH analogico (es. DFRobot SEN0161)
- Sensore EC analogico
- Float switch digitale (NC o NO da configurare)
- Display **OLED SSD1306 128×64 I2C** (indirizzo `0x3C`)
- RTC DS1302 (+ cristallo 32.768 kHz e batteria CR2032 carica — critico in ambienti offline)
- 4 pompe peristaltiche / mini-pompe (pH-down, nutrienti, ricircolo, irrigazione)
- 1 elettrovalvola 12V (rabbocco)
- Driver relay/MOSFET per gli attuatori

---

## Installazione

### 1. Firmware Arduino

1. Apri `sketch/sketch.ino` in **Arduino IDE 2.0+** con supporto per UNO Q.
2. Installa le librerie richieste (Library Manager):
   - `Arduino_RouterBridge`
3. Driver inline nel repo (nessuna lib esterna):
   - `sketch/ds1302.h` — RTC DS1302 3-wire
   - `sketch/ntc_temp.h` — NTC 10k con lookup + EMA
   - `sketch/ssd1306_i2c_min.h` — SSD1306 I2C minimale compatibile con UNO Q/Zephyr

> **Nota watchdog**: su Arduino UNO Q lo sketch gira come task Zephyr, che riserva i peripheral hardware (IWDG incluso). L'accesso diretto ai registri IWDG causa hard fault. Il watchdog è implementato lato Python come *software watchdog*: Python monitora il bridge RPC e, se l'MCU non risponde oltre `MCU_HEALTH_TIMEOUT_SEC`, entra in stato degradato e logga un avviso critico.
4. Seleziona board: **Arduino UNO Q**.
5. Carica lo sketch.

### 2. Controller Python

Il controller Python gira sull'ambiente Linux integrato nell'UNO Q (o su un host esterno collegato alla board).

```bash
cd python

# Avvia il controller
python main.py
```

> **Dipendenze**: le librerie principali (`arduino.app_bricks`, `arduino.app_utils`) sono fornite dall'ambiente Arduino UNO Q. Il file `DFRobot_PH.py` e `time_manager.py` sono inclusi nella cartella `python/`.

---

## Configurazione
```python
# Schedule irrigazione automatica (ore del giorno)
WATERING_HOURS = [7, 8, 9, 10, 11, 12, 13, 15, 16, 17, 18, 19, 21]

# Intervallo lettura sensori
interval = 30  # secondi

# Temporizzazioni FSM
STARTUP_SETTLING_SEC         = 10    # 10 s assestamento sensori al boot
IRRIGATION_SEC               = 180   # 3 min
DRAIN_WAIT_SEC               = 300   # 5 min
DOSING_SEC                   = 10    # 10 s
MIXING_SEC                   = 300   # 5 min
RECIRCULATION_SEC            = 120   # 2 min
REFILL_TIMEOUT_SEC           = 120   # 2 min (timeout → ERROR)
DOSING_COOLDOWN_SEC          = 900   # 15 min
MAX_DOSING_BEFORE_IRRIGATION = 3     # dopo N dosaggi infruttuosi, irriga comunque
ERROR_AUTO_RECOVER_SEC       = 300   # 5 min di livello OK stabile → esce da ERROR
FLOAT_DEBOUNCE_SAMPLES       = 5     # letture consecutive per validare float switch

# Soglie dosaggio pH/EC (modificabili da UI)
PH_MIN = 5.5   PH_MAX = 6.5
EC_MIN = 1.0   EC_MAX = 2.0
```

La calibrazione del sensore pH si gestisce tramite `python/phdata.txt` (creato automaticamente al primo avvio con valori di default).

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

- **[Guida Bridge RPC](GUIDA_BRIDGE.md)** — documentazione del meccanismo di comunicazione MCU↔Python
- **[Documentazione Arduino UNO Q](https://docs.arduino.cc/hardware/uno-q)** — specifiche hardware ufficiali

---

## Licenza

Distribuito sotto licenza **PolyForm Noncommercial 1.0.0** (solo usi non commerciali) — vedi [LICENSE](LICENSE) per i dettagli.

Copyright © 2026 Walter Mauti
