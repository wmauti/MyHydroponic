# Fase 2 — Test funzionali e modalità super-conservativa

Documento operativo per validare l'implementazione del PID + modello predittivo
descritti in `LIQUIDI_DESIGN.md` (sezioni E, F, G, H, I, K). Tutto il codice è
già in `pid_controller.py`, `predictive_model.py` e nelle patch a `main.py` /
`assets/app.js` / `assets/style.css`.

**Punto di partenza obbligato**: il PID parte **in dry-run** (`pid_enabled =
false`). Il modulo calcola errore, output, durata pompa, allarmi e forecast,
ma **non aziona fisicamente le pompe** finché l'utente non ha completato la
calibrazione volumetrica e flagga il consenso esplicito da UI.

---

## 0. Pre-flight (prima di toccare l'impianto)

1. **Backup**: copia `liquids_config.json` e (se esiste) `pid_config.json`.
2. Avvia il backend Python e apri la UI → tab **Dosaggi**.
3. Verifica che nella sezione **Controllo PID (Fase 2)** appaia il badge
   `DRY-RUN`. Se vedi `ATTIVO` → spuntare via la checkbox "Abilita PID" e
   ricontrolla.
4. Verifica che `modalità ultra-conservativa` sia attiva (default).

---

## 1. Avvio in modalità super-conservativa

Sequenza pensata per **non danneggiare l'impianto e non avere overshoot** sui
sensori pH/EC durante i primi cicli.

### 1.1 Calibrazione pompe (Step 1 sezione J)

Con il PID ancora `DRY-RUN`:

1. Scollega i tubi dalle bottiglie e mettili in un cilindro graduato.
2. Per ognuna delle due pompe (pH down, nutrienti):
   - Premi **Test pompa → 30s** sulla card della bottiglia.
   - Inserisci i ml raccolti, premi **Salva calibrazione**.
   - Ripeti **3 volte** (la portata viene mediata sulle ultime 3 misure).
3. Verifica che entrambe le card mostrino badge **calibrato**.
4. Ricollega i tubi alle bottiglie.

> Se questo step non è completato, **non attivare il PID**: la durata pompa
> calcolata sarà calibrata su 30 ml/min nominali invece che sulla portata reale,
> e dosaggi anche piccoli possono finire fuori range.

### 1.2 Parametri ultra-conservativi (override automatico)

Quando "Modalità ultra-conservativa" è attiva (`ultra_conservative = true` in
`pid_config.json`, default), il PID applica automaticamente:

- `kp` → `kp / 2`
- `ki` → `ki / 2`
- `dose_max_per_cycle_ml` → `dose_max_per_cycle_ml / 2`

In numeri (rispetto ai default sezione F):

| Parametro | Nominale | Ultra-cons. effettivo |
|---|---|---|
| pH kp | 1.5 | 0.75 |
| pH ki | 0.05 | 0.025 |
| pH dose_max/ciclo | 3.0 ml | 1.5 ml |
| EC kp | 8.0 | 4.0 |
| EC ki | 0.30 | 0.15 |
| EC dose_max/ciclo | 8.0 ml | 4.0 ml |

I cap orari, la deadband, il MIXING_SEC e i lockout NON vengono ridotti — sono
limiti di sicurezza superiore (mixing serve perché la soluzione si omogenizzi
prima della prossima lettura).

### 1.3 Mixing prolungato

Il design (sezione F → "Strategia anti-overshoot") fissa `MIXING_SEC = 300`
(5 min). Per il primo uso lascia questo valore o **alza a 480 s** (8 min) se
l'impianto è grande e la circolazione è debole. Si edita in `config.json` →
`timings.mixing_sec`.

### 1.4 Attivazione progressiva

1. Lascia girare il sistema in dry-run per **almeno 24-48 h** così il PID
   accumula log e forecast.
2. Verifica nella UI: in **Consumi e autonomia** dovresti vedere i primi punti
   storici; nelle card PID dovresti vedere `last_error`, `last_u_ml`,
   `integratore` aggiornati a ogni potenziale ciclo (anche se non si è dosato
   nulla, le decisioni vengono comunque calcolate).
3. Quando tutto sembra ragionevole (errori coerenti col senso fisico, nessun
   lockout su rumore), apri sezione PID → seleziona **Abilita PID** → conferma
   il dialog di sicurezza.

---

## 2. Check-list test funzionali minimi

Spunta un punto solo dopo averlo verificato sul campo o tramite test mirato.

### 2.1 Dry-run (no pompe attive)

- [ ] T-01: avvio fresco crea `pid_config.json` con `pid_enabled = false`.
- [ ] T-02: GET `/api/pid/status` ritorna `enabled: false, dry_run: true,
      ultra_conservative: true`.
- [ ] T-03: quando il PID DOVREBBE dosare (pH > setpoint + deadband), il log
      stampa `[PID][DRY-RUN] pH: avrebbe dosato X.XX ml`; nessuna pompa si
      accende; la FSM va comunque in DOSING/MIXING usando le soglie classiche.
- [ ] T-04: la card UI mostra `Output (u) = N ml` aggiornato anche in dry-run.
- [ ] T-05: switch UI "Abilita PID" mostra il dialog di conferma prima di
      attivarlo.

### 2.2 Algoritmo PID

- [ ] T-10: con `|error| < deadband` (es. pH 6.05 e setpoint 6.0,
      deadband 0.10) → `in_deadband: true`, `dose_ml: 0`, integratore
      NON aggiornato.
- [ ] T-11: con `error > 0` (pH 7.0, setpoint 6.0) → `u_ml > 0`, clip a
      `dose_max_per_cycle_ml` se la P di Kp·e già supera il cap (verifica
      anti-windup: integratore non cresce illimitato).
- [ ] T-12: con `error < 0` (pH 5.0, setpoint 6.0) → `allow_dose: false`,
      reason "errore di segno opposto" (non abbiamo pH-up disponibile).
- [ ] T-13: il `duration_sec` ricalcolato via `apply_pump_flow` con la portata
      calibrata della bottiglia risulta `1 <= t_on <= dose_max_sec`.

### 2.3 Safety guards (sezione G)

- [ ] T-20: dose_max_per_cycle_ml hard cap rispettato anche se Kp·e esplode
      (test artificiale: setta Kp=100 da `/api/pid/config`, e=1 → u_pre molto
      grande, ma `dose_ml ≤ cap`).
- [ ] T-21: dose_max_per_hour_ml: dopo aver eseguito dosi che sommano al cap
      orario, il prossimo `compute()` ritorna `allow_dose: false`, reason
      "hourly cap raggiunto".
- [ ] T-22: σ rumoroso: iniettando 3 letture con σ > sensor_noise_max →
      `noisy: true`, `noisy_count` incrementato. Dopo `max_lockout_noisy`
      consecutivi → `lockout: true`, `in_lockout: true` per 30 min.
- [ ] T-23: effectiveness supervisor: se dopo dose+mixing l'errore peggiora
      per `max_ineffective_cycles` volte consecutive → lockout 1h.
- [ ] T-24: dry-run protection: con `current_level_ml < DRY_RUN_PROTECT_ML`
      (50 ml), `_start_pid_dose` rifiuta e invia `pid_alert` di tipo
      `bottle_low`. La FSM ricade sul fallback soglie Fase 1 (che ha già
      i suoi pre-check).
- [ ] T-25: cooldown FSM rispettato (`DOSING_COOLDOWN_SEC = 900s`): due cicli
      DOSING consecutivi distano almeno 900 s, indipendentemente da
      cosa decide il PID.

### 2.4 Forecast & anomalie (sezione E)

- [ ] T-30: GET `/api/liquids/consumption/ph_down/30` ritorna `history`,
      `regression{a,b,sigma,r2}`, `forecast` con 7 punti `{day_offset, ml,
      ml_low, ml_high}`, `autonomy{days_remaining, days_low, days_high}`,
      `anomaly{anomaly, z_score, today_ml, mu_baseline}`.
- [ ] T-31: con dati insufficienti (< 3 giorni) → `regression: null`,
      `forecast: []`. Niente errore HTTP.
- [ ] T-32: detection anomalia: forza un consumo molto alto in un giorno
      (simulazione tramite `db.write_sample("dispense_ml_ph_down", 9999, ts)`)
      → `anomaly.anomaly: true, direction: "high"`.
- [ ] T-33: GET `/api/liquids/efficacy/ph_down/30` ritorna `samples`,
      `delta_avg`, `k_per_ml`, `k_per_ml_sigma`. Con bottiglia "ph_down" il
      `k_per_ml` deve essere **positivo** dopo il segno (signed = delta · -1
      per pH down).

### 2.5 UI

- [ ] T-40: la sezione "Controllo PID (Fase 2)" appare nella tab Dosaggi.
- [ ] T-41: le card pH/EC mostrano setpoint, errore, output, integratore,
      dispensato 1h, σ.
- [ ] T-42: editando Kp/Ki/Kd/deadband/dose_max e cliccando "Salva PH" →
      `POST /api/pid/config` con il patch. La card si aggiorna senza reload.
- [ ] T-43: switch master "Abilita PID" senza calibrazione → annulla via
      dialog → resta su DRY-RUN.
- [ ] T-44: la sezione "Consumi e autonomia" mostra due grafici (pH, EC) con
      storico + forecast tratteggiato + banda ±2σ.
- [ ] T-45: alert UI: un pid_alert socket message appare come banner colorato
      in alto nella sezione consumi (auto-dismiss dopo 30 s).
- [ ] T-46: cambio soglie da Settings → `pid_controller.update_setpoints`
      aggiorna i setpoint visibili nella UI senza riavvio.

### 2.6 Backward compat (Fase 1 intatta)

- [ ] T-50: con PID disabilitato, il comportamento osservabile dell'impianto
      è identico a Fase 1 (soglie min/max, DOSING_SEC fisso, MIXING_SEC,
      cooldown).
- [ ] T-51: tutte le API Fase 1 (`/api/liquids`, `/api/liquids/config/...`,
      `/api/liquids/refill/...`, `/api/pump_test/...`,
      `/api/liquids/pump_calibrate/...`, `/api/liquids/tank`) ritornano lo
      stesso schema di prima.
- [ ] T-52: `manual_dose` continua a funzionare (passa per il proprio path,
      non tocca il PID).

---

## 3. Procedura "ground truth" per calibrare k_pH_per_ml (sezione J, Step 2)

Necessaria per affinare i parametri PID al tuo impianto reale.

1. PID in dry-run, ultra-conservativo. Vasca riempita a 60 L noti.
2. Da UI, edita `dose_max_per_cycle_ml` per pH down a **1 ml** (valore basso,
   sicuro per il primo test). Salva.
3. Forza un dosaggio manuale di 1 ml usando `GET /api/manual_dose/ph_down/2` (con `X-Idro: 1`)
   (2 s × portata reale ≈ 1 ml, conferma con la card LIQUIDI).
4. Aspetta `MIXING_SEC` (5 min) + ulteriori 2 min di assestamento.
5. Leggi pH prima/dopo dal log `/api/dosaggio` → calcola
   `k_ph_per_ml = ΔpH / 1 ml`.
6. Ripeti **3 volte**, prendi la media. Esempio realistico: `k_ph_per_ml ≈ -0.18`.
7. Annota il valore in `docs/TARATURA.md` (`/api/liquids/efficacy` lo ricalcola da solo).
8. Stesso procedimento per `k_ec_per_ml` su nutrients con dose 2 ml.

> Una volta noti i k, si potranno ritarare Kp (regola di pollice: `Kp ≈ 1 /
> k_per_ml` come guadagno proporzionale di partenza, poi scalare 0.5–0.7 per
> sicurezza). Fino ad allora **lascia i default ultra-conservativi**.

---

## 4. Cosa NON deve mai succedere (red flags)

Se uno di questi accade, **disattiva subito il PID** (UI → toggle off, o
`curl -X POST -H 'X-Idro: 1' 'http://<board>:7000/api/pid/config?pid_enabled=false'`) e riapri l'indagine:

- **Overshoot grave** (pH passa < 5.5 o > 7.0 in un singolo ciclo) → riduci
  `dose_max_per_cycle_ml` o `kp`, aumenta `mixing_sec`.
- **Oscillazioni continue** attorno al setpoint senza convergere → aumenta
  deadband, riduci `ki`.
- **Pompa che gira a secco** (livello bottiglia < 50 ml e ancora pompa) →
  `DRY_RUN_PROTECT_ML` non funziona, controlla `_has_enough_in_bottle()`.
- **Lockout immediato** al primo ciclo → soglia rumore troppo bassa, alza
  `sensor_noise_max_ph` (default 0.15).
- **Dosaggi a raffica** (più di uno per ora oltre il cap) → verifica che
  `register_executed_dose` venga chiamato in MIXING e che `hourly_sum_ml`
  cresca davvero.

---

## 5. File toccati / aggiunti in Fase 2

| File | Tipo | Cosa |
|---|---|---|
| `python/pid_controller.py` | **nuovo** | Loop PID pH/EC con anti-windup, dose cap, lockout, dry-run |
| `python/predictive_model.py` | **nuovo** | Forecast lineare, autonomia, z-score anomalie, efficacia dose |
| `python/pid_config.json` | **auto-creato** | Persistenza parametri PID (default: pid_enabled = false) |
| `python/main.py` | modifica | Init PID + predictive, hook FSM DOSING→MIXING, 8 nuove API Fase 2 |
| `assets/app.js` | modifica | Sezione PID card + grafici consumi + socket listener `pid_status`/`pid_alert` |
| `assets/style.css` | modifica | Stili `.pid-*`, `.consumption-*` (~200 righe in fondo, prima di Settings) |
| `LIQUIDI_FASE2_TEST.md` | **nuovo** | Questo documento |

Nessuna modifica a `sketch/sketch.ino`: l'MCU resta inalterato (le RPC pompe
esistenti sono sufficienti, come previsto in sezione C).

---

## 6. Pulsanti rapidi di emergenza

| Cosa | Come |
|---|---|
| Disattiva PID immediatamente | UI: toggle "Abilita PID" off, oppure `curl -X POST -H 'X-Idro: 1' 'http://<board>:7000/api/pid/config?pid_enabled=false'` |
| Stop tutte le pompe + reset FSM | `GET /api/command/stop_all` |
| Reset lockout PID | UI: bottone "Reset lockout", oppure `GET /api/pid/reset` |
| Reset FSM da ERROR | `GET /api/error_reset` |
| Forza calibrazione completa | UI Liquidi → 3× test 30s per pompa → salva calibrazioni |
