# Endpoint API

Tutte le rotte esposte da `python/main.py` via `ui.expose_api(...)`. Tenere questa tabella allineata quando si aggiunge o si rimuove una rotta.

Sulla board la UI e le API rispondono sulla porta `7000`, in simulazione su `SIM_PORT`.

## Stato e sensori

| Metodo | Path | Descrizione |
|---|---|---|
| GET | `/api/system_status` | Stato FSM, pompe, prossima irrigazione, uptime, batteria, salute MCU |
| GET | `/api/current_sensors` | Letture attuali + soglie |
| GET | `/get_samples/{resource}/{start}/{aggr_window}` | Serie storiche dal time-series store (usato dai grafici) |
| GET | `/api/debug/time` | Diagnostica orologio: sorgente attiva, età sync rete, RTC vs system time |

## Controllo FSM e attuatori

| Metodo | Path | Descrizione |
|---|---|---|
| GET | `/api/command/{cmd}` | Comandi manuali (`start_irrigation`, `stop_all`, ecc.) |
| GET | `/api/manual_dose/{pump}` `/{duration?}` | Dosaggio manuale (safety + cooldown) |
| POST | `/api/pump_test/{pump}/{duration}` | Test di un attuatore (`irrigation`, `ph_down`, `nutrients`, `recirculation`, `refill`), 1–60 s, solo da IDLE, spegnimento automatico |
| GET | `/api/error_reset` | Forza uscita da `ERROR` → `IDLE` |

## Configurazione

| Metodo | Path | Descrizione |
|---|---|---|
| GET | `/api/config/update` | Aggiorna soglie pH/EC, intervallo, temporizzazioni, schedule, rabbocco chiuso (`water_off=1`, `low_max_hours`) |
| GET | `/api/set_time/{y}/{m}/{d}/{hh}/{mm}` `/{ss?}` | Imposta RTC manualmente (scenario offline) |

## Storico eventi e analytics

| Metodo | Path | Descrizione |
|---|---|---|
| GET | `/api/fsm` `/{days?}` | Storico transizioni FSM (event-log in memoria) |
| GET | `/api/chart_events/{days}` | Eventi per i marcatori sui grafici pH/EC: dosaggi (pompa, ml, sorgente), rabbocchi, irrigazioni (max 30 gg) |
| GET | `/api/dosaggio` `/{days?}` | Storico dosaggi con pH/EC before/after |
| GET | `/api/refills` `/{days?}` | Storico ricariche bottiglie (event-log) |
| POST | `/api/refill/{liquid_type}` | Ricarica rapida: riporta la bottiglia al volume pieno (composizione invariata) + logga evento. Per cambiare anche la composizione usare `/api/liquids/refill/{bottle_id}` |
| GET | `/api/export_csv` `/{days?}/{aggr?}` | Export CSV delle serie dal DB |

## Liquidi e PID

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
