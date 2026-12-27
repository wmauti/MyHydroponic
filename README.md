<div align="center">

<img src="assets/img/apple-touch-icon.png" alt="" width="88" />

# MYHydroponic

**Un controller a ciclo chiuso che tiene in equilibrio pH e nutrienti di un impianto idroponico, su Arduino UNO Q.**

<img src="https://img.shields.io/badge/Hardware-Arduino_UNO_Q-00979D" alt="Arduino UNO Q" />
<img src="https://img.shields.io/badge/MCU-C%2B%2B%20%2F%20Zephyr-555" alt="MCU C++ / Zephyr" />
<img src="https://img.shields.io/badge/MPU-Python%20%2F%20Debian-3776AB" alt="MPU Python / Debian" />
<a href="LICENSE"><img src="https://img.shields.io/badge/License-PolyForm_Noncommercial-orange" alt="License PolyForm Noncommercial 1.0.0" /></a>

**Italiano** · [English](README.en.md)

[Cosa fa](#cosa-fa) · [Interfaccia](#interfaccia) · [Sicurezza](#sicurezza) · [Come funziona](#come-funziona) · [Hardware](#hardware) · [Provalo](#provalo-senza-hardware) · [Documentazione](#documentazione)

<img src="docs/assets/dashboard.png" alt="Pagina Controllo: stato e comandi, pH, EC e temperatura allineati alle accensioni delle pompe, regolatori con il motivo di ogni mancata dose" width="100%" />

</div>

Misura pH, EC, temperatura e livello della vasca, corregge da solo pH e nutrienti, irriga, rabbocca e ricircola. Lo segui e lo comandi da una dashboard web, anche dal telefono.

Gira su un impianto vero: una vasca da 60 litri che alimenta vasi olandesi, con le pompe a batteria (LiFePO4 12 V). I parametri di dosaggio sono tarati su misure fatte lì, e sono documentati in [docs/TARATURA.md](docs/TARATURA.md).

## Cosa fa

**Controllo della soluzione**
- **pH ed EC** corretti in automatico, con un PID per grandezza: prima l'EC, poi il pH. Dopo ogni dose c'è un `MIXING` a ricircolo e una lettura di controllo.
- **Irrigazione** nelle ore scelte, **ricircolo** orario, **rabbocco** a impulsi con galleggiante o sensore a ultrasuoni. Se d'inverno chiudi l'acqua, con l'opzione **Acqua di rabbocco chiusa** (Configurazione) il livello basso non blocca più l'impianto.

**Monitoraggio**
- **Postazione di controllo in tempo reale**: pH, EC, temperatura e pompe sulla stessa linea del tempo, da un'ora a un anno, e il motivo per cui una dose non parte; export CSV.
- **Storico di un anno** su database time-series.
- **Inventario dei liquidi**: livello delle bottiglie, consumo, autonomia stimata, effetto misurato di ogni dose.

**Sul campo**
- **Vista telefono** da usare con una mano: stato e Ferma tutto sempre in alto. Si aggiunge alla schermata Home dell'iPhone.
- **Batteria LiTime** letta via Bluetooth (opzionale).
- **Anche senza rete**: l'ora arriva dall'RTC con batteria tampone.

## Interfaccia

<table>
  <tr>
    <td width="26%" valign="top"><img src="docs/assets/phone.png" alt="Vista telefono: stato e Ferma tutto in alto, comandi e regolatori" /></td>
    <td valign="top"><img src="docs/assets/dosing.png" alt="Analisi dosi: ml, effetto misurato e valori prima e dopo ogni dose" /><br /><br /><img src="docs/assets/system.png" alt="Taratura: parametri dei due regolatori PID e portata delle pompe" /></td>
  </tr>
  <tr>
    <td align="center"><sub>Telefono</sub></td>
    <td align="center"><sub>Analisi dosi e Taratura</sub></td>
  </tr>
</table>

<sub>Tutte le schermate vengono dalla simulazione (`SIM_MODE=1`): la UI è quella vera, i valori sono del simulatore.</sub>

## Sicurezza

Un controller che accende pompe di acido deve fallire spento. Le protezioni sono tre, indipendenti tra loro:

1. **Supervisore sull'MCU.** Gira ogni secondo sulla workqueue di Zephyr, anche se `loop()` è bloccato. Spegne tutto se Python non chiede i sensori per 180 s e limita ogni attuatore a un tempo massimo di accensione continua (130 s le pompe dosatrici, 1900 s le altre). I tagli arrivano a Python e compaiono in UI.
2. **Limiti del dosaggio in Python.** Dose massima per ciclo e all'ora, cooldown tra le dosi, al massimo 3 tentativi tra due irrigazioni, blocco con bottiglia quasi vuota, lockout dopo cicli inefficaci o con sensore rumoroso. Il PID parte in dry-run: calcola, ma non accende le pompe.
3. **Watchdog della board.** Uno script di sistema riavvia l'app o la board se il bridge verso l'MCU smette di rispondere. Avvisa su Telegram di questi guasti, dell'acqua bassa, delle bottiglie quasi finite, della batteria scarica e di pH o EC fuori soglia da ore.
4. **Comandi solo dalla pagina dell'impianto.** Un altro sito aperto nello stesso browser non può accendere le pompe. **Non c'è una password**: chi è nella tua rete può comandare l'impianto, quindi non esporre la porta `7000` su internet; da fuori usa una VPN come Tailscale.

Il watchdog hardware dell'STM32 non è disponibile in questa build di Zephyr: per questo il supervisore è software.

## Come funziona

L'UNO Q ha due processori sulla stessa scheda, collegati dal **Bridge RPC** di Arduino:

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

<details>
<summary><b>Gli 8 stati della macchina a stati</b></summary>

| Stato | Cosa fa |
|---|---|
| `IDLE` | Attesa; controlla schedule di irrigazione, dosaggio e ricircolo |
| `REFILLING` | Rabbocco a impulsi: valvola aperta 60 s, pausa 90 s, rilettura del livello. Oltre 200 s di valvola aperta → `ERROR`. Con l'acqua dichiarata chiusa si salta, finché il livello non resta basso per 72 ore di fila |
| `IRRIGATING` | Irrigazione (3 min) |
| `DRAINING` | Attesa dello scolo prima del ricircolo (5 min) |
| `DOSING` | Pompa pH Down o nutrienti, per la durata calcolata dal PID (10 s fissi con le soglie classiche) |
| `MIXING` | Ricircolo dopo la dose (5 min). La pompa si ferma nell'ultimo minuto, così la lettura finale è confrontabile con quella iniziale |
| `RECIRCULATING` | Ricircolo orario (2 min) |
| `ERROR` | Blocco. Esce da solo se il livello resta OK per 5 min, oppure con `/api/error_reset` |

</details>

## Hardware

- **Arduino UNO Q** (SKU `ABX00162`)
- Sonde analogiche di pH (es. DFRobot SEN0161) ed EC, sonda di temperatura NTC 10k
- Galleggiante; sensore di livello a ultrasuoni UART (opzionale)
- RTC DS1302 con quarzo 32,768 kHz e batteria CR2032
- 4 pompe (pH Down, nutrienti, ricircolo, irrigazione) e un'elettrovalvola 12 V per il rabbocco, con driver a relè o MOSFET
- Batteria LiTime LiFePO4 12 V con Bluetooth (opzionale)

> [!WARNING]
> `A0` e `A1` **non tollerano 5 V**: alimenta le sonde a 3,3 V.

<details>
<summary><b>Collegamenti</b></summary>

| Sensore | Pin | Note |
|---|---|---|
| Temperatura (NTC 10k) | `A2` | Filtro esponenziale + media mobile, ADC 14 bit |
| pH | `A0` | mV → pH, calibrazione a 2 punti |
| EC | `A1` | Tensione → mS/cm, calibrazione lineare a 2 punti |
| Galleggiante | `13` | `INPUT_PULLUP`, aperto = OK, debounce hardware e software. Con `FLOAT_CLOSED_IS_OK 1` nello sketch, chiuso = OK: un cavo staccato si legge "livello basso" |
| Ultrasuoni (opzionale) | `D0`/`D1` | `Serial1` a 9600 baud; se la lettura non è valida si torna al galleggiante |

| Attuatore | Pin | Logica |
|---|---|---|
| Pompa irrigazione | `8` | Attiva bassa |
| Pompa pH Down | `9` | Attiva bassa |
| Pompa nutrienti | `5` | Attiva bassa |
| Pompa ricircolo | `7` | Attiva bassa |
| Valvola rabbocco | `6` | Attiva bassa |

Il display OLED SSD1306 previsto dal firmware è disattivato (`OLED_ENABLED 0` in `sketch/sketch.ino`).

</details>

## Provalo senza hardware

La simulazione sostituisce bridge, database e web server con dei mock (`python/sim/`) e fa girare la stessa macchina a stati, con sensori che derivano e attuatori che hanno effetto:

```bash
cd python
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements_sim.txt
SIM_MODE=1 SIM_PORT=5001 python3 main.py
```

La UI è su `http://localhost:5001`. `python3 evals/sim_eval.py` prova la macchina a stati in dieci scenari, guasti del bridge compresi (`--fast` per i soli controlli statici). `config_manager.py`, `command_guard.py`, `pid_controller.py`, `dose_log.py`, `fsm_log.py` e `litime_battery.py` hanno un self-check che si lancia con `python3 <file>`.

## Installazione sulla board

Sketch e Python partono insieme da **Arduino App Lab**, che legge `app.yaml` e `sketch/sketch.yaml`. Sulla board non serve installare niente a mano; la UI risponde sulla porta `7000`.

Per aggiornare una board già installata:

```bash
./deploy.sh
```

Lo script vuole il repo pulito, rifiuta il deploy con un ciclo in corso (`FORCE=1` per forzarlo), sincronizza solo il codice, riavvia l'app e controlla API, MCU e retention del database. `config/` e `data/` sulla board non vengono toccati.

Fuori dall'app ci sono `board/`, con watchdog (si installa con `board/install-board-fixes.sh`), backup e ripristino, e `forecast/`, un'analisi previsionale che gira su un server GPU ([forecast/README.md](forecast/README.md)).

<details>
<summary><b>Configurazione</b></summary>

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

Nella stessa cartella stanno i parametri del PID (`pid_config.json`), le bottiglie (`liquids_config.json`), gli storici (`*_history.json`) e la calibrazione del pH (`phdata.txt`). Un file illeggibile non viene sovrascritto: è rinominato in `.rotto-<data>`, partono i valori di fabbrica e la UI lo segnala.

**Senza rete**: se l'ora non arriva da internet e l'RTC ha la batteria scarica, la macchina a stati si ferma finché l'ora non è valida. Si imposta da `/api/set_time/{y}/{m}/{d}/{hh}/{mm}`.

</details>

## Documentazione

- [docs/API.md](docs/API.md): tutti gli endpoint REST
- [docs/TARATURA.md](docs/TARATURA.md): parametri PID ed effetti misurati su questo impianto
- [LIQUIDI_DESIGN.md](LIQUIDI_DESIGN.md): area liquidi, PID e modello predittivo
- [PRODUCT.md](PRODUCT.md) e [DESIGN.md](DESIGN.md): a chi serve la UI e come è fatta
- [changelog.md](changelog.md): bug passati di UI e FSM, con le correzioni
- [Documentazione Arduino UNO Q](https://docs.arduino.cc/hardware/uno-q): specifiche ufficiali della scheda

## Ringraziamenti

Arduino per l'UNO Q, App Lab e il Bridge RPC; DFRobot per il driver del sensore pH; i progetti [Chart.js](https://www.chartjs.org/) e [Socket.IO](https://socket.io/), su cui si regge la dashboard.

## Licenza

[PolyForm Noncommercial 1.0.0](LICENSE) © 2026 Walter Mauti.

Puoi usarlo, modificarlo e condividerlo per scopi non commerciali: uso personale, hobby, studio, ricerca, scuole ed enti no-profit. L'uso commerciale, compreso coltivare per vendere con questo controller, non è permesso senza un accordo a parte.

I componenti di terzi restano con le loro licenze: Chart.js, socket.io e il driver `DFRobot_PH.py` (MIT), i font Open Sans e Roboto Mono (SIL OFL, in `assets/fonts/`), le immagini Arduino (MPL-2.0, con il file `.license` accanto).
