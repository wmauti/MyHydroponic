# Sezione "Liquidi" — Design e roadmap

> **Stato**: Fase 1 implementata (configurazione bottiglie, livelli, calibrazione pompe, UI). Fase 2 (PID + modello predittivo) progettata, non ancora codificata.

Documento di riferimento per la nuova area **Liquidi** nella pagina **Dosaggi** della Web UI dell'impianto idroponico Arduino UNO Q.

---

## A. Analisi del problema

L'impianto controlla pH ed EC della soluzione nutritiva dosando da due bottiglie di concentrato tramite pompe peristaltiche. Oggi il sistema fa dosaggi **on/off a soglie**: quando un sensore esce dall'intervallo target, attiva la pompa per `DOSING_SEC` (default 10 s) e poi attende `DOSING_COOLDOWN_SEC` (default 900 s) prima del ciclo successivo. Tutto è in `main.py` → `FSM` → stato `DOSING`.

Problemi attuali:

1. **Nessuna stima del consumo**. Non sappiamo quando le bottiglie si esauriranno. L'utente le rabbocca a occhio.
2. **Concentrazione delle bottiglie non rigorosa**. Per Haifa P (pH down) la densità è nota (1.685 g/ml) ma volumi e diluizioni reali variano. Per Poly-Feed (nutrienti) la massa per misurino non è misurata.
3. **Effetto dose → ΔpH/ΔEC non calibrato**. Non sappiamo quanti ml dare per portare pH da 7.0 a 6.0 in 60 L.
4. **Dosaggio fisso non adattivo**. `DOSING_SEC` è uguale per tutti i cicli — porta a overshoot quando l'errore è piccolo e a sotto-correzione quando è grande.
5. **Nessuna autonomia residua visualizzata**.

### Vincolo critico: niente bilancia

L'utente al momento **non può pesare i misurini** di Poly-Feed. Il sistema deve quindi:

- usare la densità per il prodotto liquido (Haifa P) → stima teorica della concentrazione;
- considerare il numero di misurini come **unità empirica** per il prodotto in polvere;
- permettere a regime di apprendere i coefficienti effettivi dai log reali (Fase 2);
- consentire in futuro l'inserimento manuale del peso del misurino quando l'utente avrà una bilancia.

---

## B. Ipotesi minime di lavoro

| Voce | Valore di partenza | Origine |
|---|---|---|
| Volume vasca | 60 L | dato utente (configurabile da UI) |
| Bottiglia pH | 750 ml totali, 90 ml acido + ~660 ml acqua | dato utente |
| Bottiglia EC | 1000 ml totali, 90 cc polvere + ~910 ml acqua | dato utente |
| Densità Haifa P | 1.685 g/ml | scheda tecnica |
| Massa polvere Poly-Feed | **ignota** | manca bilancia |
| Portata pompe peristaltiche | range tipico 10–90 ml/min | spec hardware |
| Portata default in config | 30 ml/min (entrambe) | calibrabile empiricamente |
| Setpoint pH | `[5.5 – 6.5]` | letto da `config.json` |
| Setpoint EC | `[1.0 – 2.0] mS/cm` | letto da `config.json` |

---

## C. Architettura

Tre livelli, separati come nel resto del progetto:

```
+---------------------+        +-----------------------+        +------------------------+
|  MCU (Arduino UNO Q |  RPC   |  MPU Python           |  HTTP  |  Web UI                |
|  STM32U585 / Zephyr |<------>|  - main.py FSM        |<------>|  pagina Dosaggi →      |
|                     | Bridge |  - liquids_manager.py |  WS    |  sezione Liquidi       |
|  - pompe peristalt. |        |  - TimeSeriesStore    |        |  - card pH / EC        |
|  - sensori pH/EC    |        |  - config_manager     |        |  - test pompa          |
|  - safety hardware  |        |                       |        |  - rabbocco            |
+---------------------+        +-----------------------+        +------------------------+
       Bridge.provide              ui.expose_api / send_message
       (active-low pumps)          (Socket.IO per livelli realtime)
```

### Cosa sta dove

**Su Arduino (MCU)** — niente di nuovo per Fase 1. Le RPC pompe (`ph_down_on/off`, `nutrients_on/off`) esistono già e sono sufficienti. Il microcontrollore non conosce la concentrazione delle bottiglie; espone solo l'azionamento. Per Fase 2 (PID) basterà sostituire i `set_pump` con pulse-width sub-secondo opzionale, **gestito comunque lato Python** (timer Python su MCU pin).

**Sul backend Python (MPU)**:

- `liquids_manager.py` (nuovo) — modulo dedicato. Persistenza JSON, livelli, calibrazione, stime.
- `main.py` — hook negli stati `DOSING → MIXING` (auto-dose) e nel callback `_stop_manual_dose` (manual dose) per chiamare `liquids_manager.register_dose(...)` e decrementare i ml in bottiglia.
- `TimeSeriesStore` (InfluxDB già presente) — nuove measures: `dispense_ml_<bottle_id>`, `bottle_level_<bottle_id>`, `pump_flow_calib_<bottle_id>`. Servono al modello predittivo (Fase 2).

**Sulla Web UI**:

- Nuova sezione **"Liquidi"** dentro la tab **Dosaggi** (non una tab a parte: integrata col contesto esistente).
- Una **card per bottiglia** con livello %, ml residui, ml/min pompa, ultimo rabbocco, autonomia stimata, badge "teorico / empirico / misurato".
- Form di configurazione collassabile (`<details>`) per editare composizione e portata.
- Pulsanti **test pompa 5/10/30 s** + form per inserire ml raccolti → aggiorna la calibrazione.

---

## D. Sezione UI "Liquidi" — design

Layout: due card affiancate (responsive `auto-fit, minmax(360px, 1fr)`).

```
┌─────────────────────────────────────┐  ┌─────────────────────────────────────┐
│ pH Down                pompa: ph_down│  │ Nutrienti EC      pompa: nutrients  │
│ Haifa P (acido ortofosforico 85%)    │  │ Poly-Feed Haifa 20-20-20+Me         │
│                                      │  │                                     │
│ ████████████████░░░░░░░  73.2%       │  │ █████████░░░░░░░░░░░░░░  41.5%      │
│                  549 / 750 ml        │  │                415 / 1000 ml        │
│                                      │  │                                     │
│ Concentrazione   202.2 g/L  [teorico]│  │ Concentrazione  —     [empirico]    │
│ Portata pompa    30.0 ml/min [default]│  │ Portata pompa  32.8 ml/min [calib.] │
│ Ultimo rabbocco  10/05/2026 14:32    │  │ Ultimo rabbocco 12/05/2026 09:10    │
│ Autonomia stim.  6.2 gg (~12.3 ml/d) │  │ Autonomia stim. 4.1 gg (~22.5 ml/d) │
│                                      │  │                                     │
│ ▼ Configurazione                     │  │ ▼ Configurazione                    │
│   [volume] [puro+unità] [acqua]      │  │   [volume] [puro+unità] [acqua]     │
│   [densità] [g/misurino] [ml/min]    │  │   [densità] [g/misurino] [ml/min]   │
│   [Salva] [Registra rabbocco]        │  │   [Salva] [Registra rabbocco]       │
│                                      │  │                                     │
│ Test pompa: [5s] [10s] [30s]         │  │ Test pompa: [5s] [10s] [30s]        │
│ → ml raccolti: [___] [Salva calib.]  │  │ → ml raccolti: [___] [Salva calib.] │
└─────────────────────────────────────┘  └─────────────────────────────────────┘
                          Volume vasca: [60.0] L  [Salva]
```

**Stati visivi del livello**:

- ≥ 35% → verde
- 15–35% → giallo (avviso "bottiglia da rabboccare")
- < 15% → rosso (critico)

**Badge concentrazione**:

- `teorico` (ciano) — calcolato da densità o massa nota
- `misurato` (verde) — l'utente ha pesato un misurino e l'ha inserito
- `empirico` (giallo) — composizione approssimata, non rigorosa

**Badge pompa**:

- `default` (ciano) — valore nominale (30 ml/min)
- `calibrato` (verde) — media delle ultime 3 misurazioni reali

I grafici di consumo a 7/30 giorni e gli avvisi "sensore instabile" sono previsti per **Fase 2** (richiedono i log accumulati e il PID per generare metriche di efficacia).

---

## E. Modello predittivo (Fase 2)

Algoritmo deliberatamente **semplice e spiegabile**, niente ML pesante.

### Stima autonomia residua (già attiva in Fase 1)

```
dispense_ml_<bottle>  →  InfluxDB measure (log per ogni dose, aggr 1d)
consumo_giornaliero    = sum(ultimi N giorni) / N         (N = 7 default)
giorni_residui         = current_level_ml / consumo_giornaliero
```

Implementato in `liquids_manager.estimate_autonomy_days(bottle_id, days_window)`.

### Previsioni 24h / 7gg (Fase 2)

Regressione lineare semplice sui consumi giornalieri:

```
y = a + b * x        (x = giorni dall'inizio finestra, y = ml/giorno)
```

Stima per i prossimi `k` giorni: `Σ (a + b*(x_i)) per i in [N+1..N+k]`. Banda di incertezza = ±2σ residui.

### Detection consumo anomalo (Fase 2)

```
z_score(consumo_oggi) = (consumo_oggi - μ_7d) / σ_7d
se |z| > 2.5 → alert "consumo anomalo, controlla sensori / perdite"
```

### Consumo per litro d'acqua trattato (Fase 2)

Quando si traccia il volume di irrigazione totale (`L_irrigati`):

```
ml_per_L_acqua = dispense_totali / L_irrigati
```

Permette di confrontare lotti diversi di nutrienti tra loro.

### Struttura dati richiesta

Già presente (Fase 1):

- InfluxDB measures: `dispense_ml_<bid>`, `bottle_level_<bid>`, `pump_flow_calib_<bid>`, `refill_<bid>`
- JSON config: `liquids_config.json` con tutta la composizione e gli storici calibrazioni

Da aggiungere in Fase 2:

- Measure `tank_irrigated_L` (volume cumulato irrigato per ciclo)
- Tabella in-memory `consumption_forecast_cache` aggiornata ogni ora

---

## F. Controllo PID (Fase 2)

Sostituisce l'attuale on/off a soglia. Due loop PID indipendenti, uno per pH e uno per EC.

### Variabili

| Loop | y (controllata) | r (setpoint) | u (output) | unità u |
|---|---|---|---|---|
| pH | pH letto | (PH_MIN + PH_MAX) / 2 = 6.0 | ml di pH down | ml |
| EC | EC letto (mS/cm) | (EC_MIN + EC_MAX) / 2 = 1.5 | ml di nutrienti | ml |

Errore: `e_pH = pH_misurato - setpoint` (positivo → serve acido). `e_EC = setpoint - EC_misurato` (positivo → servono nutrienti).

### Formula PID discreta

```
u(t) = Kp*e(t) + Ki*Σ e(τ)*Δt  +  Kd*(e(t) - e(t-1))/Δt
clip:  u(t) ← clamp(u(t), 0, DOSE_MAX_PER_CYCLE_ML)
```

**Anti-windup**: l'integratore si congela quando `u` è già saturato:

```
if u_pre_clip > DOSE_MAX o u_pre_clip < 0:
    integral_term -= Ki * e(t) * Δt    # back-calc
```

**Deadband**: se `|e| < deadband` (es. 0.1 pH, 0.05 mS/cm), `u = 0`. Evita oscillazioni vicino al target.

**Output discretizzato**: `u_ml` → `t_on_sec = u_ml / pump_flow_ml_min * 60`, clamp `[1, DOSE_SEC_MAX]`.

### Valori iniziali consigliati (tuning conservativo)

| Parametro | pH | EC | Note |
|---|---|---|---|
| Kp | 1.5 | 8.0 | start basso |
| Ki | 0.05 | 0.3 | molto basso (mixing è lento) |
| Kd | 0.0 | 0.0 | spesso non serve, attiva solo se overshoot |
| Δt | DOSING_COOLDOWN + MIXING_SEC ≈ 1200 s | uguale | un "tick" = un ciclo completo |
| Deadband | 0.1 | 0.05 | mezzo della tolleranza setpoint |
| DOSE_MAX_PER_CYCLE_ML | 3 | 8 | safety hard cap |
| DOSE_MAX_PER_HOUR_ML | 9 | 24 | safety hard cap (Sezione G) |

### Strategia anti-overshoot

Non far mai eseguire al PID una dose grande in un colpo solo. Sequenza obbligatoria:

```
loop:
    leggi sensori
    calcola u
    se |e| < deadband: break
    dose = min(u, DOSE_MAX_PER_CYCLE_ML, residuo orario)
    attiva pompa per dose / pump_flow_ml_min * 60 sec
    bridge.call("start_recirculation")
    sleep(MIXING_SEC)  # tipicamente 5 min
    bridge.call("stop_recirculation")
    leggi sensori → torna al loop
```

### Fallback sensore instabile

Prima di ogni iterazione PID, leggi N=3 campioni a distanza di 5 s ciascuno:

```
σ_letture < SENSOR_NOISE_MAX:
    procedi
else:
    salta il ciclo, log "sensore rumoroso", incrementa lockout_counter
```

Dopo `MAX_LOCKOUT` cicli rumorosi consecutivi → FSM → `ERROR` con messaggio dedicato.

---

## G. Sicurezza — check-list

| # | Controllo | Dove vive | Stato |
|---|---|---|---|
| 1 | Pre-check FSM = IDLE | `main.py` `on_manual_dose`, `on_liquids_pump_test` | ✅ Fase 1 |
| 2 | Pre-check livello vasca OK | `_get_latest_sensors()` | ✅ esistente |
| 3 | Cooldown tra dosaggi (15 min default) | `DOSING_COOLDOWN_SEC` | ✅ esistente |
| 4 | Lock FSM su attivazione pompa | `_fsm_lock` | ✅ esistente |
| 5 | Max N dosaggi consecutivi → forza irrigazione | `MAX_DOSING_BEFORE_IRRIGATION = 3` | ✅ esistente |
| 6 | Watchdog software MCU (60 s silence → unhealthy) | `_mcu_healthy` | ✅ esistente |
| 7 | Clock invalido (anno < 2025) → FSM halt | `main_loop` | ✅ esistente |
| 8 | Dose massima per ciclo (ml hard cap) | PID config | ⏳ Fase 2 |
| 9 | Dose massima per ora (somma rolling) | PID config | ⏳ Fase 2 |
| 10 | Blocco se sensore rumoroso (σ_3letture > soglia) | PID guard | ⏳ Fase 2 |
| 11 | Blocco se errore peggiora dopo dose (segno cambiato) | PID supervisor | ⏳ Fase 2 |
| 12 | Lockout dopo N correzioni inefficaci | PID supervisor | ⏳ Fase 2 |
| 13 | Modalità manuale di emergenza (override UI) | `/api/manual_dose`, `/api/command/stop_all` | ✅ esistente |
| 14 | Livello bottiglia 0 → blocca pompa | `liquids_manager.register_dose` ritorna level=0 → futura guard | ⏳ Fase 2 |
| 15 | Pump dry-run protection (livello bottiglia < soglia) | nuova guard pre-dose | ⏳ Fase 2 |

Punti 14 e 15 sono **alti-rischio**: una pompa peristaltica che gira a secco si rovina. **Aggiungere subito** quando si abilita il PID in Fase 2.

---

## H. Schema dati

### File JSON: `python/liquids_config.json`

Creato automaticamente al primo avvio con i default di `liquids_manager.DEFAULT_LIQUIDS_CONFIG`. Schema:

```json
{
  "tank_volume_l": 60.0,
  "tank_calibrated_l": null,
  "version": 1,
  "bottles": {
    "ph_down": {
      "name": "pH Down",
      "product": "Haifa P (acido ortofosforico 85%)",
      "bottle_volume_ml": 750.0,
      "pure_amount": 90.0,
      "pure_unit": "ml",
      "scoop_volume_ml": 30.0,
      "scoop_grams": null,
      "density_g_ml": 1.685,
      "water_added_ml": 660.0,
      "concentration_g_l_estimated": 202.2,
      "concentration_source": "theoretical",
      "current_level_ml": 750.0,
      "last_refill_ts": null,
      "pump_name": "ph_down",
      "pump_flow_ml_min": 30.0,
      "pump_flow_source": "default",
      "pump_calibrations": [],
      "k_ph_per_ml": null,
      "notes": "Acido ortofosforico. Manipolare con guanti."
    },
    "nutrients": { "...analogo, in g/L empirico..." }
  }
}
```

### Measures su InfluxDB (TimeSeriesStore)

Nuove series introdotte in Fase 1:

| Measure | Tipo | Quando scritta | Uso |
|---|---|---|---|
| `dispense_ml_<bid>` | float (ml) | ogni `register_dose()` | consumo cumulato, autonomia, predittivo |
| `bottle_level_<bid>` | float (ml) | dopo ogni dose + dopo refill | grafico livello nel tempo |
| `pump_flow_calib_<bid>` | float (ml/min) | ogni calibrazione utente | storico portata pompa |
| `refill_<bid>` | bool=1 | ogni rabbocco (compat legacy) | conta rabbocchi, grafico |

Le measure legacy (`refill_ph_down`, `refill_nutrients`) restano scritte da `on_refill()` (endpoint legacy) per non rompere la tabella già esistente in UI.

---

## I. API JSON (Fase 1, già implementate)

| Metodo | Path | Body / Param | Risposta |
|---|---|---|---|
| GET  | `/api/liquids` | — | snapshot completo: vasca + bottiglie + autonomia |
| POST | `/api/liquids/config/{bottle_id}` | JSON: campi composizione + pompa | `{status: ok, bottle: {...}}` |
| POST | `/api/liquids/refill/{bottle_id}` | JSON opzionale: nuova composizione | `{status: ok, bottle: {...}}` (livello reset al max) |
| POST | `/api/liquids/pump_test/{pump}/{duration}` | path params | `{status: ok, pump, duration, next_step}` |
| POST | `/api/liquids/pump_calibrate/{pump}/{duration}/{measured_ml}` | path params | `{status: ok, calibration: {..., new_pump_flow_ml_min}}` |
| GET  | `/api/liquids/tank?volume_l=60&calibrated_l=...` | query params | `{status: ok, tank: {...}}` |

Whitelist campi modificabili in `update_bottle`:
`name, product, bottle_volume_ml, pure_amount, pure_unit, scoop_volume_ml, scoop_grams, density_g_ml, water_added_ml, current_level_ml, pump_name, pump_flow_ml_min, notes`.

### API previste in Fase 2

| Metodo | Path | Scopo |
|---|---|---|
| GET  | `/api/liquids/consumption/{bid}/{days}` | serie temporale consumo giornaliero + forecast lineare |
| GET  | `/api/liquids/efficacy/{bid}/{days}` | ΔpH (o ΔEC) medio per ml dosato — coefficiente correttivo appreso |
| POST | `/api/pid/config` | aggiorna Kp/Ki/Kd, deadband, dose_max |
| GET  | `/api/pid/status` | stato corrente PID (e, u, integrator, lockout) |

---

## J. Procedura di calibrazione (zero-bilancia)

L'intera procedura è progettata per essere fatta in **un pomeriggio**, senza bilancia, con un cilindro graduato da cucina (o tazza misurino).

### Step 0 — preparazione bottiglie (una sola volta o ad ogni rabbocco)

1. Bottiglia **pH down**: versa 3 misurini (90 ml) di Haifa P in bottiglia vuota, completa con acqua a 750 ml. Annota volume reale raggiunto.
2. Bottiglia **nutrienti**: versa 3 misurini (90 cc) di Poly-Feed, completa con acqua a 1000 ml. Mescola fino a dissoluzione totale.
3. Apri UI → tab **Dosaggi** → sezione **Liquidi** → su ogni card apri "Configurazione", verifica i valori, premi **Salva**.

### Step 1 — calibrazione portata pompe

Scollega i tubi delle pompe dalla vasca e posiziona l'uscita in un **cilindro graduato** (anche un misurino da 100 ml va bene). Per ogni pompa:

1. Premi **Test pompa → 30s** sulla card della bottiglia.
2. La pompa gira esattamente 30 secondi (il sistema NON decrementa il livello bottiglia perché è in modalità test).
3. Leggi i ml raccolti, inseriscili nel campo "ml raccolti", premi **Salva calibrazione**.
4. Ripeti due volte più (per le 3 calibrazioni che fanno la media mobile).
5. Verifica che la card mostri **portata pompa** ≈ valore stabile e badge **calibrato**.

Suggerimento: ripeti la prova a 5 s e 10 s per bottiglie diverse — se la portata risulta non lineare (es. molto più alta a 30 s), c'è dell'aria nel tubo o la pompa ha priming lungo. Riavvia il priming prima di calibrare.

### Step 2 — primo dosaggio reale + apprendimento empirico (Fase 2, automatico)

In Fase 1 non si apprende il coefficiente `k_ph_per_ml`. Quando attiveremo il PID:

1. Imposta vasca a 60 L noti, riempi con acqua "tipica" del tuo impianto.
2. Lascia che il FSM faccia un dosaggio di prova con `DOSE_MAX_PER_CYCLE_ML` ridotto (es. 1 ml).
3. Misura ΔpH dopo mixing → `k_ph_per_ml = ΔpH_misurato / 1 ml`.
4. Ripeti 3 volte, salva la media in `bottles.ph_down.k_ph_per_ml`.
5. Stesso flow per `k_ec_per_ml`.

Questi due coefficienti diventano il guadagno di base del PID, tarato sul tuo impianto specifico (alcalinità acqua + concentrazione bottiglie + volume vasca tutto incluso).

### Step 3 — futuro, con bilancia

Quando pesi un misurino di Poly-Feed:

1. Apri UI → Configurazione bottiglia nutrienti.
2. Inserisci il valore in **Peso 1 misurino (g)** (es. 35.2 g).
3. Salva. La concentrazione si ricalcola automaticamente: `pure_amount × scoop_grams / bottle_volume_ml * 1000` g/L. Badge passa da `empirico` a `teorico`.

---

## K. Roadmap Fase 2

In ordine consigliato:

1. **Logging volume irrigato** — measure `tank_irrigated_L`. Necessario per "ml per litro acqua trattato".
2. **Grafico consumo 7/30 gg** + forecast lineare. UI: chart sotto le card.
3. **Apprendimento coefficienti correttivi** `k_ph_per_ml`, `k_ec_per_ml` da log dosing_*_before/after esistenti.
4. **PID** — implementa `python/pid_controller.py`, integra in FSM stato DOSING. Mantieni soglie attuali come fallback fino a tuning completato.
5. **Safety hard caps** dose massima per ciclo/ora — punto critico (sezione G).
6. **Dry-run protection** — blocca pompa se `current_level_ml < threshold` (default 50 ml).
7. **Alert UI** — toast/badge "consumo anomalo", "bottiglia quasi vuota", "PID lockout".
8. **Endpoint efficacia dose** + visualizzazione storico ΔpH per ml.

---

## L. Errori pratici da evitare (lessons learned anticipate)

- **Non spegnere il PID e farlo riprendere "da capo"**: l'integratore va resettato esplicitamente (`integral = 0`) altrimenti accumula errori vecchi.
- **Non leggere il sensore subito dopo aver fermato il dosaggio**: lascia almeno `MIXING_SEC` (5 min default) di ricircolo, altrimenti misuri uno strato non miscelato.
- **Non confondere `pure_unit = ml` (volume) con `g` (massa)**: per Haifa P i ml e i grammi differiscono di 1.685×. Il sistema usa `density_g_ml` per convertire, ma solo se l'unità è `ml`/`cc`.
- **Non testare la pompa a secco**: il rotore peristaltico va in attrito senza liquido. Per i test, immergi sempre la pescante nel concentrato.
- **Non lasciare il cilindro di test scollegato dopo la calibrazione**: il prossimo dosaggio automatico finirà sul pavimento. La modalità test non blocca la FSM successiva.
- **Non aggiornare la portata pompa con un singolo test**: la media mobile su 3 misure (già implementata) protegge da outlier. Fai sempre 3 calibrazioni di seguito.
- **Non disabilitare il cooldown tra dosaggi per "andare più veloci"**: serve per dare tempo al mixing. Velocizzando rischi cicli di overshoot.

---

## M. File toccati / aggiunti in Fase 1

| File | Tipo | Cosa |
|---|---|---|
| `python/liquids_manager.py` | **nuovo** | Modulo gestione bottiglie, persistenza, livelli, calibrazione |
| `python/main.py` | modifica | Import + init manager + hook `_stop_manual_dose` + hook `State.DOSING → MIXING` + 6 nuovi endpoint API |
| `python/liquids_config.json` | **auto-creato al primo avvio** | Persistenza configurazione bottiglie |
| `assets/app.js` | modifica | Nuova sezione UI Liquidi, fetch/render card, gestione form, test pompa, calibrazione, socket listener `liquids_update` |
| `assets/style.css` | modifica | Stili sezione Liquidi (~250 righe in fondo, prima della sezione Settings) |
| `LIQUIDI_DESIGN.md` | **nuovo** | Questo documento |

Nessuna modifica a `sketch/sketch.ino` (la FSM è già lato Python). Fase 2 manterrà l'MCU inalterato finché serve solo PID, perché tutta la logica resta in `main.py`.
