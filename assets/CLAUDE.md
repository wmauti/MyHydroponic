# Frontend (`assets/app.js`, single file)

Cinque pagine già tutte nel DOM di `index.html`; `showView(id)` ne mostra una. `VIEWS[id].enter` gira all'ingresso (riempie i campi), `refresh` ricarica i dati e può ripetersi mentre l'utente scrive. Regole che il codice rispetta:
- **Pagine nascoste ferme.** Niente richieste né ridisegni fuori dalla pagina aperta: gli eventi socket passano da `scheduleRefresh()`, che ricarica solo `_view`, e i `render*` escono subito se la loro pagina non è aperta.
- **I campi si riempiono solo entrando nella pagina o dopo un salvataggio** (`fillConfig`, `renderCards(..., rebuild=true)`). Il giro dei 7 s (`reconcile`) e i socket cambiano solo testi, altrimenti cancellano quello che si sta scrivendo.
- **Una fonte per lo stato**: `_status` è l'ultima `/api/system_status`. Il motivo per cui un regolatore non dosa lo scrive il server (`regulators`), qui non si indovina.

**Segnali** (`buildSignals`): un solo Chart.js con assi impilati e asse x in millisecondi; fasce, corsie e cursore li disegna `signalsPlugin`. `/get_samples` rende al più 500 intervalli **vuoti compresi**, e solo sulla board: un passo più fine in `PERIODS` in SIM funziona e lì perde i dati recenti. I buchi si spezzano con `withGaps`, non con `spanGaps` (con `segment` Chart.js li unisce).

**Codice colori**: `data-q="ph|ec|water"` su un elemento dà `--q` a chi sta dentro; per una pompa si usa `quantityOf(pump)`. Verde, ambra e rosso solo per lo stato.

**Telefono (≤600px, o orizzontale con altezza ≤480px)**: stesso DOM, solo CSS in fondo a `style.css`. Stato e Ferma tutto fissi in alto, pagine fisse in basso; comandi e fasi solo in Controllo. Il grafico è chiuso finché non lo si chiede (`toggleChart`): da chiuso `loadControl` non scarica lo storico.

Dopo una modifica: `node evals/ui_check.js` (id, chiamate, periodi, testi), poi SIM e giro nella pagina toccata. `changelog.md` documenta i bug passati della UI.
