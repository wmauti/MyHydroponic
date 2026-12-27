# Changelog

## [Non rilasciato] — 2026-12-27 — Pagina rifatta come postazione di controllo

- **Cinque pagine** al posto di sei schede di grafici più Dosing e System: Controllo, Analisi dosi, Liquidi, Taratura, Configurazione. Stato, comandi e Ferma tutto sempre a schermo, testi in italiano.
- **Segnali e pompe**: pH, EC, temperatura, accensioni e livello basso su un solo asse del tempo, con un cursore che legge tutto nello stesso istante. Le ore del registro spostano il cursore.
- **Regolatori**: per pH ed EC il motivo per cui non si sta dosando, ognuno il suo (`regulators` in `/api/system_status`). Prima l'acqua bassa copriva il motivo dell'EC, e con la bottiglia vuota si leggeva sempre "tra N min".
- **Soglia d'intervento**: con l'altro valore fuori fascia il PID corregge già oltre la zona morta (pH sopra 6,00, non 6,30): la pagina ora lo dice.
- **Dose manuale con acqua chiusa**: la pagina la bloccava per livello basso anche quando il server l'accettava.
- **Dopo un salvataggio** si rileggono solo i campi salvati: prima si perdeva ciò che si stava scrivendo negli altri riquadri.
- **Previsione dei consumi**: i giorni senza dosi contano zero. Saltandoli prevedeva 700 ml al giorno di nutrienti.
- **Export CSV**: a ogni dose risultavano dosati sia acido sia nutrienti, senza ml. Ora ci sono ml per pompa e pH ed EC prima e dopo; `is_refilling` segna il rabbocco d'acqua, `bottle_refill` la ricarica di una bottiglia. Il registro delle dosi tiene 400 giorni (erano 60).
- **Telefono**: il grafico si apre a richiesta e solo allora si scarica lo storico.
- **Colori**: fondo neutro (Grafite) e un codice fisso in ogni pagina: viola pH e acido, turchese EC e nutrienti, azzurro acqua. Verde, ambra e rosso dicono solo come va.
- **Buchi nello storico** visibili come buchi. Tolto il plugin annotation di Chart.js.

## [Non rilasciato] — 2026-12-27 — Correzioni dopo l'audit

- **Risposte perse dal bridge**: una pompa accesa la cui risposta va in timeout restava "spenta" per il Python: ml non contati e dose rifatta. Ora è creduta accesa finché l'MCU non conferma lo spegnimento.
- **Irrigazione ripetuta dopo un riavvio** nella stessa ora: `irrigated_today` si ricostruisce dal registro.
- **Dose manuale** sullo stesso percorso di quella automatica (bottiglia, tetto orario, MIXING). Con l'intervallo lungo il ricircolo si ferma comunque prima della lettura finale.
- **Rabbocco dalla scheda della bottiglia**: la composizione nuova non arrivava al server. Un solo comando, `/api/liquids/refill/{id}`; tolti `/api/refill`, `/api/tank_irrigated` e `/api/liquids/pump_test`.
- **Orario senza ore**: salvarlo vuoto lasciava le ore di prima.
- **File di configurazione illeggibili** messi da parte (`.rotto-<data>`) e segnalati in UI, prima venivano persi al primo salvataggio.
- **Comandi solo dalla pagina dell'impianto** (`python/command_guard.py`).
- **Database fermo all'avvio**: l'impianto non irrigava e il watchdog riavviava la board, scambiandolo per un bridge muto. Ora irriga, avvisa e riaggancia il database da solo.
- **Letture impossibili di pH o EC** (es. sonda a 0 V): si leggevano pH 15,45 ed EC 0 e partivano acido e nutrienti. Ora la dose è sospesa e arriva un avviso, in pagina e su Telegram.
- **Calibrazione pompa** dopo un test fermato da STOP ALL: rifiutata, prima falsava la portata di tutte le dosi seguenti.
- **Salvataggio della scheda bottiglia**: manda solo i campi cambiati, prima riportava indietro il livello.
- **Consumi giornalieri** datati al giorno dopo sul database vero.
- **`deploy.sh`**: il codice arriva sulla board prima dello stop; stop, scambio e riavvio finiscono anche se cade la connessione; file nuovi non aggiunti a git rifiutati.
- **Galleggiante**: `FLOAT_CLOSED_IS_OK` nello sketch, per leggere un cavo staccato come livello basso. Resta 0 finché non si gira il contatto sull'impianto.
- **Avvio del firmware**: pompe spente e supervisore attivo prima di aspettare il bridge, che non ha timeout.
- **Taglio di sicurezza dell'MCU**: ripetuto finché Python non lo conferma (`cut_ack`), prima si perdeva con la risposta. Sketch e Python vanno caricati insieme, come fa `deploy.sh`.
- **Orologio**: l'app seguiva l'RTC, avanti di 2 minuti, anche con la rete. Ora lo corregge oltre i 30 secondi di scarto.
- **Tentativi di dose**: con la bottiglia dei nutrienti vuota si esaurivano a vuoto e bloccavano anche l'acido. Contano solo le dosi vere; tolto il messaggio "Irrigazione FORZATA", che era sempre un'irrigazione programmata.
- **Database fermo ad app avviata**: il watchdog della board lo riavvia e avvisa.
- **Letture**: pH ed EC sono la media di 16 campioni; temperatura più precisa (prima fino a 0,6 °C di errore); ora dell'RTC riletta se scatta il minuto.
- **Leggibilità**: testi e pulsanti della pagina a contrasto WCAG AA (4,5) in chiaro e in scuro.
- **Tabella dosaggi**: una riga senza pH non la blocca più. **Test pompa** dalla scheda bottiglia: STOP ALL lo annulla anche a schermo.

## [0.8.2] — 2026-05-31 — Stati FSM disallineati nella UI

### Header / barra pompe / pannello dosing mostravano stati diversi (bug)

- Sintomo: header **IDLE**, barra pompe **Irrigazione** attiva e pannello dosing **MIXING** nello stesso istante.
- Causa: i tre indicatori derivavano da canali socket separati (`state_changed`, `pump_status`) senza alcuna riconciliazione periodica. La **barra pompe non veniva mai riconciliata** (solo socket); l'header solo ogni 60s e solo sul tab System. Un evento socket perso (reconnect, blip) lasciava un indicatore congelato su uno stato vecchio.
- Fix (`assets/app.js`):
  - Nuova `reconcileSystemState()`: ogni **7s su tutte le tab** ri-allinea header FSM, barra pompe, pulsanti azione e timer dall'**unica fonte autorevole** `/api/system_status` (stessa `state` e `pump_status` del backend).
  - `loadSystemStatus()` ora riconcilia anche la **barra pompe** (`updatePumpStatus(data.pumps)`).
  - **Risync al reconnect** del socket: gli eventi emessi mentre il client era offline non vengono ritrasmessi.
  - Fetch FSM history limitata al tab System (refresh leggero altrove).

### "INTERVAL MEDIO: NaN min" (bug)

- `updateDosaggiKPI()` sottraeva timestamp direttamente: con timestamp ISO-8601 (InfluxDB reale, vs interi ms del simulatore) la sottrazione di stringhe dava `NaN`. Ora i ts sono normalizzati a ms con `Date.getTime()` e l'output ripiega su `--` se non calcolabile.

## [0.8.1] — 2026-05-31 — Fix pagina Dosing

### Paginazione "infinita" (bug)

- `renderPagination()` (`assets/app.js`) generava **un bottone per ogni pagina**: con uno storico ampio di cicli di dosaggio (es. 500 cicli → 50 pagine) la barra esplodeva in decine/centinaia di bottoni, appesantendo e rallentando la pagina. Ora mostra una **finestra** (prima, ultima, corrente ±1) con ellissi → max ~5 bottoni numerati. Vale per le tabelle Dosing, Refill e FSM.
- Aggiunto guard su `container` null e su `totalPages` non finito.
- CSS: `.pagination` ora `flex-wrap: wrap`; nuovo stile `.page-ellipsis`.

### Auto-refresh tabella Dosing — pagina preservata

- `loadDosaggiTab()` forzava `dosingPage = 0`/`refillPage = 0` ad ogni refresh (60s), riportando l'utente in cima. Ora la pagina corrente viene **preservata** (con clamp al massimo valido).

### Livello liquidi non tracciato dal vivo (bug)

- L'handler socket `liquids_update` ricaricava i livelli bottiglie **solo se la tab Dosing era attiva**: durante il dosaggio automatico, guardando un'altra tab, il livello non si aggiornava più. Ora si aggiorna sempre (se le card esistono).

### Pulsanti dose "che non rispondono" — feedback

- I pulsanti dose manuale sono disabilitati per sicurezza fuori da IDLE / con sensori fuori range; l'unico segnale era il `title` (tooltip). Aggiunto messaggio **sempre visibile** sotto i pulsanti che spiega il motivo (stato FSM, cooldown, livello acqua). Nuovo elemento `#dose-gate-hint` + stile `.dose-gate-hint`.

## [0.8.0] — 2026-05-21 16:48:37 CEST

### System Tab — Riorganizzazione layout

- **Status strip** rinominata e riordinata: label in inglese (State, In state for, Next irrigation, Uptime, Sensor interval, Connection), griglia 6 colonne fisse (`repeat(6, 1fr)` + gap 12px).
- **Config grid** passata da 3 a 2 colonne con `align-items: stretch` per altezza uniforme delle card:
  - Colonna 1: soglie pH/EC + intervallo sensore
  - Colonna 2: tempi ciclo (Irrigation, Mixing, Dosing, Recirculation)
- **Irrigation schedule** e **Data export** abbassati allo stesso livello delle card config (rimossa classe `.settings-section-wide`), usano `.settings-section` standard con `border-left` accent e `min-height: 260px`.
|- **FSM history** spostata dalla tab Dosaggi alla tab System come card separata con stesso stile delle altre sezioni.
|- **FSM history** inserita dentro la griglia di configurazione (`grid-column: 1 / -1`) per occupare l'intera larghezza (doppia colonna), direttamente sotto le quattro card config.

### FSM History — Tabella allargata

- Rimosso wrapper `.table-scroll` → tabella `.fsm-table` full-width fluida (`width: 100%`, `min-width: 600px`), allineata alla struttura della tabella Dosing cycles.
- Aggiunta classe `.fsm-table` con stile dedicato: padding `10px 14px`, font Roboto Mono, header maiuscolo con `letter-spacing`, badge stato dimensionati.
- Header "Duration (min)" → "Duration".

### Internazionalizzazione (Italiano → Inglese)

- Tutti i label della System tab tradotti in inglese coerente (State, In state for, Next irrigation, Uptime, Sensor interval, Connection, Save, Schedule, Export, FSM history).
- FSM names già in inglese, nessuna mappa di traduzione aggiuntiva.

### `alert()` → `showToast()`

- `alert('Export fallito: …')` → `showToast('…', true)` (~riga 1342).
- `alert('Error reset PID: …')` → `showToast('…', true)` (~riga 1802).
- Verificato: zero `alert()` residui in `app.js`.

### Connection Badge

- `style="color:#2ecc71"` inline rimosso, sostituito con classe `.sysinfo-conn` + variabile CSS semantica.

### Save Schedule Button

- `style="margin-top:12px"` inline rimosso, gestito da `.settings-section .btn-save { margin-top: 12px; }` in CSS.

### Bug Fix Sintassi

- **`buildDosaggiHTML()` (riga ~454)**: template literal chiuso da `}` invece di `` `} `` — causava `SyntaxError` bloccante. Fix: aggiunto `` ` `` prima della `}`.
- **`buildSettingsHTML()` (riga ~1123)**: template literal non chiuso, blocchi Export e FSM history fuori dal `div.settings-grid`. Fix: backtick ripristinato, blocchi rientrati nella griglia.

---

### assets/app.js — Modifiche riepilogative
| Cosa | Dove |
|---|---|
| Fix template literal `buildDosaggiHTML` | riga ~454 |
| Fix template literal `buildSettingsHTML` | riga ~1123 |
| Riorganizzazione `buildSettingsHTML` | riga ~1049+ |
| FSM history in `loadSystemStatus` | riga ~1202+ |
| `alert` → `showToast` | riga ~1342, ~1802 |
| Connection badge classe CSS | riga ~1058 |
| Save schedule inline rimosso | riga ~1090 |

### assets/style.css — Modifiche riepilogative
| Selettore | Cosa |
|---|---|
| `.sysinfo-grid` | 6 colonne fisse, gap 12px |
| `.settings-grid` | `align-items: stretch` |
| `.settings-section` | flexbox, `min-height: 260px`, `border-left` accent |
| `.settings-section-wide` | Rimossa regola e classe |
| `.settings-section .btn-save` | `margin-top: 12px` |
| `.hour-chip` | Rimosso `transform: scale(1.1)` hover |
| `.hour-chip.hour-done` | Colori → `var(--state-neutral)` |
| `.cfg-toast-error` | `#e74c3c` → `var(--state-danger)` |
| `.export-actions` | Bottone stilizzato accent |
| `.settings-history-header` | `border-bottom` aggiunto |
| `.fsm-table` | Nuovo blocco: `width: 100%`, `min-width: 600px`, padding, font, badge |
| Responsive `@media (max-width: 768px)` | `.settings-grid` → 1 colonna |