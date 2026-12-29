# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

**MYHydroponic** — a closed-loop hydroponic controller for the **Arduino UNO Q**. Two processors, one board:

- **MCU (STM32U585, C++ / Zephyr)** — `sketch/`. Real-time: reads sensors (temp NTC, pH, EC, float/ultrasonic level), drives 5 actuators (4 pumps + refill valve), OLED, RTC. Hardware-only, no business logic.
- **MPU (Qualcomm QRB2210, Debian Linux, Python)** — `python/`. The brain: 8-state FSM, dosing/PID logic, time-series DB, REST + Socket.IO web UI.

They talk over **Arduino Bridge RPC** (`Arduino_RouterBridge`). Python calls named functions registered with `Bridge.provide_safe(...)` in `sketch.ino` (e.g. `nutrients_on`, `start_irrigation`, `rtc_get_datetime`). That list of `provide_safe` calls (around `sketch/sketch.ino:459`) is the entire MCU↔Python contract — keep both sides in sync when changing it. `get_sensor_data` returns 6 floats: `temp_c, ec_v, ph_mv, float_ok, level_cm, cut_mask` (Python also accepts the old 5-element firmware, mask = 0).

UI copy is Italian, FSM states included (`STATES` in `app.js`); `pH Down` and `PID` stay. Code names (`IDLE`, `DOSING`) are for logs, API and tooltips. See `PRODUCT.md` for the design bar — instrument-grade, Grafana-like, no decorative animation.

## Running it

**Local simulation (no hardware)** — the only way to develop/verify the Python + UI locally:

```bash
cd python
SIM_MODE=1 SIM_PORT=5001 python3 main.py   # UI at http://localhost:5001
```

`SIM_MODE=1` swaps the `arduino.app_bricks` / `arduino.app_utils` imports for the mocks in `python/sim/` (`MockBridge`, `MockTimeSeriesStore`, `MockWebUI`, `MockApp`). The mock bridge simulates sensor drift and actuator effects so the FSM runs a realistic loop. The Claude Code preview config for this lives in `.claude/launch.json` (the `sim` configuration). SIM deps: `pip install -r python/requirements_sim.txt --break-system-packages` (Flask, flask-socketio, requests).

**On real hardware**: the Python app is launched by Arduino App Lab via `App.run(app_main)` (last line of `main.py`); bricks (`dbstorage_tsstore`, `web_ui`, declared in `app.yaml`) and `arduino.*` libs come from the UNO Q environment. There is no `pip install` step on-device.

**Sketch**: only compiles inside App Lab — `arduino-cli` locally is blocked by the RouterBridge stub. Profile/libs in `sketch/sketch.yaml` (`fqbn: arduino:zephyr:unoq`). Inline driver headers (`ds1302.h`, `ntc_temp.h`, `ssd1306_i2c_min.h`, `ultrasonic_level.h`) are vendored — no external libs beyond MsgPack/DebugLog/ArxContainer.

**Tests**: no framework. `evals/sim_eval.py` (`--fast` = static checks only, `evals/ui_check.js` for the page included) runs the FSM in SIM through ten scenarios, lost bridge replies and a stopped database included; several modules have a self-check (`python3 <file>`). UI changes: run SIM mode and click through the affected tab.

## Architecture notes that span files

**The FSM is the spine.** `main_loop()` (bottom of `main.py`) runs every `interval` seconds: read sensors → log to DB → evaluate state → emit Socket.IO. Timed states (DOSING, MIXING, refill pulses…) are only checked on wake-up, so the loop sleeps `_sleep_budget()` = `interval` shortened to the next FSM deadline — a flat `sleep(interval)` kept a 10s dose pump on for 30s. States: `IDLE · REFILLING · IRRIGATING · DRAINING · DOSING · MIXING · RECIRCULATING · ERROR`. All transitions go through `enter_state()`, which is the single place that: writes `fsm_state` to the DB, records to `fsm_log`, pushes `state_changed` over socket, and invalidates the analytics cache. Touch state through it, never by assigning `state` directly.

**Dosing is counted in pump seconds, not state seconds.** Nutrient doses longer than `timings.nutrient_pulse_sec` (30) are split into pulses with `nutrient_pause_sec` (30) of rest, all inside `DOSING`. `_dose_run` holds the running dose, automatic or manual (`source`): `set_pump(p, False)` stops its clock whoever switched the pump off (FSM, STOP ALL, MCU cut-off, failed cycles), and `_dose_bill()` charges bottle and hourly cap once, manual doses included. A pump found off with no `resume_at` means the dose is over: never switch it back on. A manual dose starts from its HTTP handler, then follows the same `DOSING→MIXING→IDLE` path in `main_loop()`; only its switch-off is timed by the `_off_after()` thread, shared with the pump test.

**Top-up water off (winter).** `refill.water_off` makes the FSM skip `REFILLING` on low level and keep irrigating and dosing. After `refill.low_max_hours` (72) of continuous low level it goes back to the normal path (tries the refill, then `ERROR`): with the ultrasonic sensor disabled nothing measures the water below the float, so this is the only dry-run protection. The low-level start time is on disk (`config/low_since.txt`) because the board reboots on its own.

**Concurrency**: HTTP handlers (manual dose, config saves) run on a different thread from `main_loop()`. `_fsm_lock` guards every state transition and pump activation; it is acquired only around critical sections, **never held during `sleep`**. The lock is not reentrant and `_read_sensor_data()` takes it: never read sensors while holding it. A handler that changes state sets `_wake` so `main_loop()` re-plans its sleep at once.

**MCU failsafe ↔ Python heartbeat contract.** A supervisor on the Zephyr system workqueue (cooperative priority, runs every 1 s even if `loop()` is stuck) enforces two rules: if no `get_sensor_data` arrives for `FAILSAFE_TIMEOUT_MS` (180s) it kills all actuators — only that RPC refreshes the heartbeat, the others don't; and each actuator has a max *continuous* ON time (130 s for the dosing pumps, 1900 s for irrigation, recirculation and refill valve). Python's sensor `interval` (config `timings.interval`, max 120s) is the heartbeat. **Never let the effective Python loop interval approach 180s** or the MCU will trip mid-operation, and **keep Python's durations under the MCU caps** (dose ≤120 s, the others ≤1800 s) or the MCU cuts them short. All actuator pin writes go through `actuatorSet()`. Supervisor cut-offs reach Python as `cut_mask` (bit i = `ACT_*` order: ph_down, nutrients, recirculation, irrigation, refill; `0x80` = cause heartbeat failsafe, else max ON time). The MCU repeats it on every call until Python confirms with `cut_ack(mask)` (a lost reply used to lose the cut), in a mask separate from the `_capTrippedMask` that `loop()` consumes, so every Python read goes through `_read_sensor_data()` → `_on_mcu_cutoff()`: real OFF, `pump_status` → False, ml billed with the real pump time (≤130 s), `mcu_cutoff` banner in the UI. OLED messages hold 150 s (`_OLED_MSG_HOLD_MS`) instead of being redrawn away by the slides. The heartbeat refreshes when a request reaches the MCU, not when Python gets the reply, so after `ERRORS_BEFORE_PUMPS_OFF` failed cycles `main_loop()` turns off whatever it believes is on, and retries every cycle until the MCU confirms. **A timeout does not mean the command was not executed**: `_pump_on()` marks the pump on *before* the RPC, tries twice, then switches it off, and a state changes only after its pump is confirmed on. Never write `pump_status` False without a confirmed off, or ml go unbilled and the dose is repeated. The hardware IWDG is unavailable (no watchdog driver in the Zephyr build) — this supervisor is the only one. Sketch logging is off (`MCU_LOG 0`): every `Monitor` print is a bridge RPC with no timeout.

**Time is hardware and unreliable.** `time_manager.py` layers internet (timeapi.io) → RTC (DS1302) → extrapolation → system clock. Network sync is **blocking up to ~5s**, so HTTP handlers must call `time_manager.get_cached_time()` (no I/O), never `get_current_time()`. After a failed net sync it backs off `NET_RETRY_AFTER_FAIL_SEC`. Between net syncs the RTC is the clock, so `MAX_RTC_DRIFT_SEC` (30) is how wrong the FSM can be: at 5 min it irrigated 2 minutes early. If the RTC battery (CR2032) dies, year reads < 2025 and the FSM pauses showing "ORA NON VALIDA" — fix via `/api/set_time/...`.

**Time-series store has two timestamp formats.** `db.read_samples()` returns int-ms timestamps in SIM but ISO-8601 strings on the real InfluxDB-backed store. Normalize before arithmetic (Python: `predictive_model.ts_to_ms()`; JS: `Date.getTime()`). Subtracting raw values silently yields `NaN`. `aggr_func` must be `mean`, `max`, `min` or `sum`: the real brick raises on anything else (`last` broke the CSV export on the 09/11/2026 deploy), and the SIM mock now raises too. `limit` counts empty windows as well, and there is no end bound: read long ranges in chunks of `start_from`.

**Event-logs vs. DB.** `/api/fsm`, `/api/refills` and `/api/dosaggio` are served from in-memory JSON event-logs (`fsm_log.py`, `refill_log.py`, `dose_log.py`, persisted to `config/*.json`), not from DB scans — the old per-request `aggregateWindow` over days of 1s/1m buckets was the app's most expensive recurring query, and for the dosaggi the bucket pairing also produced phantom cycles (blocked attempts paired with next-day afters). These endpoints never touch the DB. The CSV export takes readings and old states from the DB, doses and bottle refills from the logs: only `dose_log` knows pump and ml. `irrigated_today` is refilled at boot from the FSM log, otherwise a reboot repeated the hour's irrigation.

**Analytics cache.** Derived endpoints (`/api/dosaggio`, `/api/refills`, `/api/liquids_consumption`) go through `_analytics_cached()` (60s TTL), invalidated on every FSM transition and every manual dose/refill. Underlying data only changes on those events.

**Dosing gains are measured, not designed (01/11/2026, 60 L tank, bottles as in `liquids_config.json`).** pH Down moves about 0.008–0.010 pH per ml at the probe and 0.006–0.007 after the next irrigation (two manual doses), nutrients about 0.0013 mS/cm per ml (one 37 ml dose, matches the theoretical stock strength). The recirculation mixes the tank, but the Dutch buckets keep a bottom of older water that each irrigation swaps with it (about 6% of the difference, read from EC): after the tank was remade on 31/10 every irrigation raised pH (+1.26, +0.39, +0.21, +0.12) and lowered EC by about 0.05, while with the same water in both, before that day, irrigations moved nothing. A reading at the end of `MIXING` therefore describes the tank, not all the water in the system. Below pH 6 the only data point is that same day: a hand-poured 20–30 cc of pure 85% acid (the bottle is about 1:11, so 220–330 ml at bottle strength) took the tank from 6.1 to 4.1, about 0.006–0.009 pH per bottle ml on average, in line with the slope above pH 6. There is no pH-up pump, so raise the acid cap only after real cycles show the expected change. On 28/07 pH sat at 6.2–6.5 through 19 dosing cycles, then fell 6.39 → 3.84 from 03:07: cause unproven (the log had no pump field, and acid poured by hand is never logged). Running the recirculation shifts both readings within a minute (pH +0.035, EC -0.006, reversible), so `MIXING` stops the pump for its last minute: compare readings only with the pump in the same state.

**Upstream faults must not look like something else.** The watchdog reads bridge health from the age of the `[SENSOR]` log line, so nothing that can raise may run between `_read_sensor_data()` and that print, except inside a `try`: with InfluxDB down at boot (`App.run()` swallows a brick's failed `start()`, then every write raises) the FSM never ran and the board was rebooted for a healthy bridge. A probe input at 0 V reads as a number (pH 15.45, EC 0; open NTC = -14 °C); a floating input may still look believable: `pid_controller.plausible()` gates both automatic dosing paths. Faults that need a person go into `_system_alerts()` → `alerts` → page banner and Telegram. InfluxDB dying while the app runs raises nothing (writes are batched in the background) and the container has no restart policy: the board watchdog checks its health and restarts it on the second tick, never the first, because the backup stops it for a few seconds. Not covered: the float cable, which reads "level OK" when cut until the contact is reversed on site and `FLOAT_CLOSED_IS_OK` set to 1 in the same visit (`deploy.sh` flashes the sketch too: never change one without the other).

## Config & persistence

All runtime config + logs live in `<repo>/config/` (anchored to `main.py`'s location, **not** CWD — App Lab launches from varying directories). The dir is gitignored except `.gitkeep`; files are auto-generated. `config_manager.py` holds `DEFAULT_CONFIG` and deep-merges the on-disk `config.json` over it, so adding a default there is enough — old config files keep working. Calibration: `phdata.txt` (pH 2-point), `ec_calibration` block in config (EC 2-point). When the config dir is read-only, UI edits stay in memory and are lost on restart (logged at boot). A file that cannot be parsed is never overwritten: `config_manager.set_aside()` renames it to `.rotto-<date>`, defaults run, and `/api/system_status` reports it in `alerts.files` until the file is deleted.

**Who can send commands.** `command_guard.py` (ASGI middleware, same rule in the SIM mock) wants the `X-Idro` header on every non-GET `/api/` call and on the GETs that act; a new GET that acts must be added to its `_GET_ACTIONS`. In the page all requests go through `api()` / `apiData()` / `apiSave()`, which add it. The brick passes path and query parameters only, never a JSON body.

**InfluxDB retention: 7 giorni di default, e li cancella davvero.** Il brick
`dbstorage_tsstore` crea il bucket `arduinostorage` con `Retention 168h0m0s`, quindi
tutto lo storico delle measure sparisce dopo una settimana — silenziosamente, e i
backup non aiutano perché è il DB stesso a scadere gli shard. Verificato il 03/09/2026:
sopravvivevano solo gli shard 25 e 26, e `/api/liquids/consumption` rispondeva su 8
punti. Il reset a 168h a ogni avvio (visto il 23/09/2026 dopo il deploy) non lo faceva
App Lab ma il nostro `TimeSeriesStore()`: il brick in `start()` riscrive la retention
del bucket col suo default `retention_days=7` a ogni avvio dell'app — reboot, restart
del watchdog, deploy, restart da App Lab. `main.py` ora passa `retention_days=365`
(= 8760h); `deploy.sh` e `board/install-board-fixes.sh` restano come controllo
idempotente. **Prima di progettare qualsiasi analisi storica,
controllare quanto storico esiste davvero**, non quanto ne chiede l'endpoint.

Corollario: `on_export_csv`/`read_samples` usano `limit=20000` per measure e tagliano
dai più vecchi in avanti, **perdendo i dati recenti senza errore**. Finestre sicure
misurate: ≤14 giorni a `1m`, ≤60 giorni a `5m`; oltre, l'endpoint torna solo l'header.
Chi legge storico lungo deve spezzare in chunk temporali.

## Reference docs

- `README.md` — presentazione, sicurezza, architettura, pinout, SIM, installazione. API in `docs/API.md`, taratura del dosaggio in `docs/TARATURA.md`.
- `PRODUCT.md` — user, design principles, accessibility (WCAG AA, `prefers-reduced-motion`).
- `DESIGN.md` — visual system: read it before touching `assets/`.
- `assets/CLAUDE.md` — frontend rules (hidden pages, config inputs, signals chart, phone view): read it before touching `assets/`.
- `LIQUIDI_DESIGN.md` / `LIQUIDI_FASE2_TEST.md` — liquids area + PID/predictive model design and test plan.
- `wiki/` + `WIKI.md` — local UNO Q knowledge base (datasheet, chips, Bridge RPC). Grep here before searching online for board specifics. Solo locale: gitignored, mai nel repo (copie della documentazione Arduino).

## Project map (file index)

Use this as the lookup table when locating a file to answer a request. Dirs
marked *generated* are tooling/build caches — never project code; their
contents are intentionally not enumerated.

**Keep this map in sync.** Whenever a file or directory is added, removed,
renamed, or changes purpose, update the tree below in the *same* change so it
always reflects the current state of the repo. New top-level *generated*
caches: add the folder line; don't enumerate inside.

```
.
├── CLAUDE.md                 — this file: project guide + the file index below
├── README.md                 — presentazione GitHub (modello WLED): hero con screenshot, funzioni, galleria, sicurezza, architettura; FSM, pinout e config in <details>
├── README.en.md              — traduzione inglese del README, stessa struttura (link di lingua in cima a entrambi: tenerli allineati)
├── PRODUCT.md                — target user, design principles, accessibility (WCAG AA)
├── DESIGN.md                 — design system: pagine, segnali, colori, regole visive (North Star: The Chartplotter)
├── LIQUIDI_DESIGN.md         — liquids area + PID/predictive model design
├── LIQUIDI_FASE2_TEST.md     — PID/predictive phase-2 test plan
├── changelog.md              — past UI/FSM bugs + fixes (read before touching dosing/FSM display)
├── WIKI.md                   — local only (gitignored): entry index for the wiki/ UNO Q knowledge base
├── LICENSE                   — PolyForm Noncommercial 1.0.0 (solo usi non commerciali); terzi con le loro licenze
├── app.yaml                  — App Lab manifest (name IDROPONICA; bricks dbstorage_tsstore, web_ui)
├── deploy.sh                 — build dello zip per l'import App Lab: git archive + config vivi via ssh dalla board
├── .gitattributes            — export-ignore: cosa resta fuori dallo zip di deploy (md, docs/, python/sim/, deploy.sh, board/, evals/)
├── .gitignore                — VCS ignore rules (config/ except .gitkeep, caches, venv)
├── .mcp.json                 — MCP server config for Claude Code
├── claude-flow.config.json   — claude-flow tooling config
├── content.md                — generated, local only (gitignored): UNO Q User Manual dump (wiki vault source cache)
├── hot.md                    — generated, local only (gitignored): "hot cache" summary of the UNO Q wiki vault
├── index.md                  — generated, local only (gitignored): index of the UNO Q wiki vault
│
├── backups/                  — generated: archivi di backup manuali della board (gitignored); qui gli unici con lo storico pre-05/10/2026, li ruotano solo i backup manuali (dopo altri 60). Gli automatici vanno in ~/idro-backups sul Mac
│
├── board/                    — script di sistema della board (fuori dallo zip di deploy, si installano a mano)
│   ├── backup-restore.sh     — backup/ripristino di config+InfluxDB+credenziali (KEEP=60); `install-agent` = agente launchd sul Mac, backup ogni giorno in ~/idro-backups
│   ├── idro-watchdog.sh      — watchdog bridge MCU: cron 5 min, fotografia del guasto in /var/log/idro-bridge, restart app → reboot (1h tra i reboot, max 6 in 24h); batteria ferma da 30 min con hci0 DOWN → ricarica hci_uart (max 1/h); Wi-Fi scollegata (NetworkManager non riprova dopo un "no-secrets") → `nmcli device connect wlan0` a ogni giro; InfluxDB fermo ad app avviata → lo riavvia al secondo giro; app non partita al boot (arduino-app-cli non riprova) → la avvia subito, diagnosi in /var/log/idro-bridge/boot-*.txt; avvisi Telegram una volta al giorno (`alert`: ritardo, ripetizione, rientro) per backup dal Mac fermo da 3 giorni, acqua bassa a rabbocco chiuso, bottiglie ≤15%, batteria ≤20%, pH/EC fuori soglia da 3 ore, guasti che l'app sa di avere (`alerts`)
│   ├── install-board-fixes.sh — installer idempotente (watchdog + journald 200M + tailscaled quiet + cron batteria)
│   └── test-watchdog.sh      — self-check dell'escalation del watchdog con docker/systemctl/journalctl/hciconfig/nmcli/modprobe finti
│
├── forecast/                 — analisi previsionale TimesFM, gira sul SERVER GPU (fuori dallo zip di deploy)
│   ├── model.py              — Forecaster: SeasonalNaive / Persistence / TimesFM (3.0 o 2.5), stessa firma
│   ├── run.py                — fetch+store sqlite, backtest a origine scorrevole, compare, check anomalie, alert Telegram
│   ├── Dockerfile            — base pytorch/CUDA + timesfm[torch], cache HF su volume
│   ├── compose.yml           — servizio `forecast` (GPU) + `collector` (raccolta ogni 30 min)
│   ├── README.md             — avvio, comandi, baseline misurate, licenza dei pesi
│   └── history.db            — generated: store locale (gitignored)
│
├── evals/                    — valutazione della FSM in SIM (fuori dallo zip di deploy)
│   ├── ui_check.js           — pagina senza browser (Node): id e funzioni citati, chiamate presenti in main.py, periodi ≤500 intervalli, testi di stato, blocco dose, corsie; lo lancia `--fast`
│   └── sim_eval.py           — controlli statici (--fast) + 10 scenari SIM: dosaggio, rabbocco ok/fallito, inverno ad acqua chiusa con dose a impulsi, limite di livello basso (--winter = solo questi due), risposte perse dal bridge, riavvio + dose manuale + STOP ALL, comandi/file rovinati/rabbocco bottiglia/orario, database fermo + sonda staccata + test pompa interrotto, nutrienti vuoti; serve un Python con requirements_sim.txt
│
├── python/                   — MPU brain (Debian Linux): FSM, dosing/PID, REST + Socket.IO
│   ├── main.py               — entry; FSM main_loop(), REST/Socket.IO handlers, enter_state()
│   ├── config_manager.py     — DEFAULT_CONFIG + deep-merge of config/config.json; load/save/set_aside comuni a tutti i JSON di config/ (`python3 config_manager.py` = self-check)
│   ├── command_guard.py      — middleware ASGI: comandi accettati solo dalla pagina dell'impianto (`python3 command_guard.py` = self-check)
│   ├── time_manager.py       — layered time: internet → RTC → extrapolation → system clock
│   ├── liquids_manager.py    — liquids/nutrient inventory + consumption tracking
│   ├── pid_controller.py     — PID dosing controller (integrale per ciclo; `python3 pid_controller.py` = self-check)
│   ├── predictive_model.py   — predictive dosing model; consumi giornalieri con i giorni senza dosi a zero (`python3 predictive_model.py` = self-check)
│   ├── fsm_log.py            — in-memory FSM event log (persists to config/fsm_history.json); i DOSING portano la correzione (pH|EC) → pompa dei marcatori sui grafici; dosing_state() ridà pausa e tentativi al boot (`python3 fsm_log.py` = self-check)
│   ├── refill_log.py         — in-memory refill event log (persists to config/refill_history.json)
│   ├── dose_log.py           — in-memory dosing-cycle event log (persists to config/dose_history.json); pump + ml per ciclo → fonte di predictive_model.dose_efficacy(); pair_to_dosing() abbina ciclo ↔ DOSING (`python3 dose_log.py` = self-check)
│   ├── static_cache.py       — middleware ASGI sulla FastAPI del brick web_ui (`ui.app`): gzip + Cache-Control sugli asset (il brick li serve no-store); no-op in SIM
│   ├── litime_battery.py     — LiTime battery state: snapshot() reads config/battery_state.json (+ frame parser, SIM writer) → /api/system_status battery card
│   ├── litime_host_read.py   — one-shot BLE reader run ON THE HOST via cron (container has no D-Bus); writes config/battery_state.json
│   ├── DFRobot_PH.py         — vendored pH sensor driver (da DFRobot/DFRobot_PH, MIT)
│   ├── requirements.txt      — pip deps App Lab installs in the on-device container venv (bleak)
│   ├── requirements_sim.txt  — SIM-only pip deps (Flask, flask-socketio, requests)
│   ├── sim/                  — SIM_MODE mocks for arduino.* libs (no hardware)
│   │   ├── __init__.py
│   │   ├── app.py            — MockApp (App.run shim)
│   │   ├── bridge.py         — MockBridge (sensor drift + actuator effects; SIM_PH = pH iniziale della vasca; SIM_CUTOFF_MASK/SIM_CUTOFF_AT_SEC fingono un taglio del supervisore MCU, SIM_BRIDGE_MUTE_AT_SEC/SIM_BRIDGE_MUTE_FOR_SEC un bridge muto, SIM_LOST_REPLY="rpc:n,..." comandi eseguiti la cui risposta si perde)
│   │   ├── tsstore.py        — MockTimeSeriesStore (int-ms timestamps; SIM_DB_DOWN_FOR_SEC = InfluxDB fermo all'avvio)
│   │   └── webui.py          — MockWebUI
│   ├── .venv/                — generated: local SIM virtualenv
│   ├── __pycache__/          — generated: Python bytecode cache
│   └── .claude-flow/         — generated: claude-flow per-dir artifacts
│
├── sketch/                   — MCU firmware (STM32U585, C++/Zephyr), hardware only
│   ├── sketch.ino            — main firmware; Bridge.provide_safe() contract (~line 459), supervisore attuatori, MCU_LOG, OLED_ENABLED (0 = niente I2C, display guasto), FLOAT_CLOSED_IS_OK (verso del contatto del galleggiante)
│   ├── sketch.yaml           — App Lab profile/libs (fqbn arduino:zephyr:unoq)
│   ├── ds1302.h              — vendored DS1302 RTC driver
│   ├── ntc_temp.h            — vendored NTC temperature driver
│   ├── ssd1306_i2c_min.h     — vendored SSD1306 OLED driver (minimal)
│   ├── oled_display.h        — OLED display helpers (slide + messaggi che restano 150 s)
│   ├── ultrasonic_level.h    — vendored ultrasonic level driver (ULTRASONIC_DEBUG=1 per diagnosi RX)
│   └── .claude-flow/         — generated: claude-flow per-dir artifacts
│
├── assets/                   — web UI served by the web_ui brick
│   ├── CLAUDE.md             — regole del frontend, caricate solo lavorando in assets/ (fuori dallo zip di deploy)
│   ├── index.html            — le cinque pagine (Controllo, Analisi dosi, Liquidi, Taratura, Configurazione), tutte nel DOM
│   ├── app.js                — entire frontend (single file): dati, grafico dei segnali, comandi, socket
│   ├── style.css             — UI styles
│   ├── fonts/                — Open Sans + Roboto Mono (ttf/woff2 + OFL) + fonts.css
│   ├── img/                  — icon.svg (icona, sorgente dei PNG e del bot Telegram), favicon, apple-touch-icon (icona Home iPhone, 180x180 opaca), nodata.svg, Arduino logo (+ .license)
│   ├── libs/                 — vendored JS: Chart.js 4.5.1, socket.io
│   └── .claude-flow/         — generated: claude-flow per-dir artifacts
│
├── config/                   — runtime config + logs (gitignored except .gitkeep; auto-generated)
│   ├── .gitkeep
│   ├── config.json           — main config (merged over DEFAULT_CONFIG)
│   ├── liquids_config.json   — liquids inventory config
│   ├── pid_config.json       — PID params
│   ├── fsm_history.json      — persisted FSM event log
│   ├── refill_history.json   — persisted refill event log
│   ├── dose_history.json     — persisted dosing-cycle event log
│   ├── low_since.txt         — da quando il livello è basso di fila (0 = ok), per il limite con l'acqua di rabbocco chiusa
│   ├── battery_state.json    — latest LiTime reading (written by host cron / SIM, read by litime_battery.snapshot())
│   └── phdata.txt            — pH 2-point calibration data
│
├── docs/                     — documentazione di dettaglio + screenshot
│   ├── API.md                — tabella di tutti gli endpoint REST (tenerla allineata a main.py)
│   ├── TARATURA.md           — parametri PID in uso ed effetti misurati su questo impianto
│   └── assets/               — dashboard.png, phone.png, dosing.png, system.png: Controllo, telefono, Analisi dosi, Taratura in SIM (dati simulati), usati dal README
│
├── data/                     — generated: time-series data store
│   ├── sim_tsdata.db         — SIM SQLite time-series DB
│   └── influx-data/          — InfluxDB data dir
│
├── wiki/                     — local only (gitignored) UNO Q knowledge base; grep before web (full index: WIKI.md / wiki/index.md)
│   ├── index.md              — wiki index
│   ├── concepts/             — concept pages (Bridge-RPC, Bricks, Power-Management, ...)
│   ├── domains/              — domain pages (Hardware, Software, Communication, Power, ...)
│   ├── entities/             — entity pages (QRB2210, STM32U585, ANX7625, JANALOG, ...)
│   ├── sources/              — source docs (datasheets, App Lab guides, Bridge API, ...)
│   └── meta/                 — wiki meta (placeholder)
│
└── (generated tooling caches — not project code, contents not tracked here)
    ├── .claude/              — Claude Code: settings(.local).json, launch.json (sim preview), agents/, skills/, disabled/ (kit claude-flow messo da parte), helpers/, memory.db
    ├── .agents/              — ruflo agent skills cache
    ├── .claude-flow/         — claude-flow sessions/ + data/
    ├── .codex/               — codex config.toml + hooks.json
    ├── .trunk/               — Trunk linter cache
    └── .DS_Store             — macOS Finder metadata (also nested in some dirs)
```

<!-- headroom:learn:start -->
## Headroom Learned Patterns
*Auto-generated by `headroom learn` on 2026-06-26 — do not edit manually*

### Project Structure
*~30,000 tokens/session saved*
- `main.py` is the #1 token sink: a single edit session re-Read it 20+ times in 0.3–7KB slices (~18M input tokens). When doing a multi-edit pass, Read one large contiguous range covering all edit sites, then Edit against it — don't re-Read per edit. Use `ctx_execute_file`/`grep -n main.py` to map line ranges first.

### Environment
*~4,000 tokens/session saved*
- HTTP testing against the local controller: both `curl`/`wget` (intercepted, times out) AND inline `python3 - <<PY` urllib POST calls fail against localhost — use `mcp__plugin_context-mode_context-mode__ctx_execute(language, code)` to make the request and print only the result.
- Runtime is `python3` (Homebrew Python 3.14); validate edits with `python3 -m py_compile main.py`. Before unit-testing a log module, check its constructor with `grep -n 'def __init__' fsm_log.py` — signatures (e.g. no `db=` kwarg) bite otherwise.
<!-- headroom:learn:end -->
