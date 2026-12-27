# Endpoint API

Tutte le rotte esposte da `python/main.py` via `ui.expose_api(...)`. Tenere questa tabella allineata quando si aggiunge o si rimuove una rotta.

Sulla board la UI e le API rispondono sulla porta `7000`, in simulazione su `SIM_PORT`.

I parametri viaggiano nel path o in query string: il brick non passa il corpo JSON.

**Comandi.** Tutto ciò che non è GET, più `command`, `manual_dose`, `config/update`, `pid/reset` e `liquids/tank`, vuole l'intestazione `X-Idro` (la mette la pagina) e risponde 403 a chi arriva da un altro sito. Restano sempre aperti `command/stop_all`, `error_reset` e `set_time`. A mano:

```bash
curl -H 'X-Idro: 1' http://<board>:7000/api/command/start_irrigation
```

Non è una password: chi è nella tua rete può comunque comandare l'impianto. La regola sta in `python/command_guard.py`.

## Stato e sensori

| Metodo | Path | Descrizione |
|---|---|---|
| GET | `/api/system_status` | Stato FSM, pompe, prossima irrigazione, uptime, batteria, salute MCU, guasti da riparare a mano: file di configurazione messi da parte, database fermo, letture impossibili (`alerts`); perché ogni regolatore non sta correggendo (`regulators`: `[breve, esteso]` o `null` se il valore è in fascia); ora della scheda (`time`) |
| GET | `/api/current_sensors` | Letture attuali + soglie |
| GET | `/get_samples/{resource}/{start}/{aggr_window}` | Serie storiche dal time-series store (usato dai grafici) |
| GET | `/api/debug/time` | Diagnostica orologio: sorgente attiva, età sync rete, RTC vs system time |

## Controllo FSM e attuatori

| Metodo | Path | Descrizione |
|---|---|---|
| GET | `/api/command/{cmd}` | Comandi manuali (`start_irrigation`, `stop_all`, ecc.) |
| GET | `/api/manual_dose/{pump}` `/{duration?}` | Dosaggio manuale (safety + cooldown) |
| POST | `/api/pump_test/{pump}/{duration}` | Test di un attuatore (`irrigation`, `ph_down`, `nutrients`, `recirculation`, `refill`), 1–60 s, solo da IDLE, spegnimento automatico. Serve anche a calibrare la portata delle dosatrici |
| GET | `/api/error_reset` | Forza uscita da `ERROR` → `IDLE` |

## Configurazione

| Metodo | Path | Descrizione |
|---|---|---|
| GET | `/api/config/update` | Aggiorna soglie pH/EC, intervallo, temporizzazioni, schedule, rabbocco chiuso (`water_off=1`) |
| GET | `/api/set_time/{y}/{m}/{d}/{hh}/{mm}` `/{ss?}` | Imposta RTC manualmente (scenario offline) |

## Storico eventi e analytics

| Metodo | Path | Descrizione |
|---|---|---|
| GET | `/api/fsm` `/{days?}` | Storico transizioni FSM (event-log in memoria) |
| GET | `/api/chart_events/{days}` | Eventi per il registro e i grafici: dosaggi (pompa, ml, sorgente, pH ed EC prima e dopo), rabbocchi, irrigazioni (max 30 gg) |
| GET | `/api/dosaggio` `/{days?}` | Storico dosaggi con pH/EC before/after |
| GET | `/api/refills` `/{days?}` | Storico ricariche bottiglie (event-log) |
| GET | `/api/export_csv` `/{days?}/{aggr?}` | Export CSV: letture e stato dal DB, dosi e ricariche dai registri (colonne sotto) |

Colonne del CSV, una riga per finestra, orari in UTC:

| Colonna | Significato |
|---|---|
| `temp_c`, `ec_ms`, `ph_value`, `ph_mv`, `level`, `level_cm` | Media della finestra. `level`: 1 = sopra il galleggiante |
| `fsm_state`, `fsm_entered` | Stato a fine finestra e stati in cui è entrato durante la finestra |
| `ph_down_ml`, `nutrients_ml` | ml dosati, nella riga in cui si chiude il ciclo (dose + mescolamento). Una dose interrotta da STOP ALL non compare |
| `ph_before`, `ph_after`, `ec_before`, `ec_after` | Letture prima e dopo quella dose. Con più dosi nella finestra: prima della prima, dopo dell'ultima |
| `dose_source`, `is_dosing_ph`, `is_dosing_ec`, `is_manual` | Origine e tipo della dose |
| `is_refilling` | Rabbocco d'acqua in vasca |
| `bottle_refill` | Bottiglia ricaricata (`ph_down`, `nutrients`) |

## Liquidi e PID

| Metodo | Path | Descrizione |
|---|---|---|
| GET | `/api/liquids` | Snapshot bottiglie: composizione, livello, autonomia stimata |
| POST | `/api/liquids/config/{bottle_id}` | Configura bottiglia (volume, prodotto, diluizione) |
| POST | `/api/liquids/refill/{bottle_id}` | Rabbocco: livello al volume pieno + evento nel registro. In query string la composizione nuova, se è cambiata |
| POST | `/api/liquids/pump_calibrate/{pump}/{duration}/{measured_ml}` | Calibrazione portata pompa; accettata solo se l'ultimo test di quella pompa è arrivato in fondo con quella durata |
| GET | `/api/liquids/tank` | Stato vasca (volume, calibrazione) |
| GET | `/api/liquids/consumption/{bottle_id}` `/{days?}` | Consumo liquido per bottiglia |
| GET | `/api/liquids/efficacy/{bottle_id}` `/{days?}` | Efficacia dosaggi (delta pH/EC per ml) |
| POST | `/api/pid/config` | Parametri PID (enable, dry-run, soglia protezione dry-run) |
| GET | `/api/pid/status` | Stato PID + ultima decisione |
| GET | `/api/pid/reset` | Reset stato interno PID |
