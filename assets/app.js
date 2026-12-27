/* ================================================================
 *  MyHydroponic: pagina dell'impianto (app.js)
 *  index.html contiene le cinque pagine; qui i dati, i grafici, i comandi.
 * ================================================================ */

const socket = io();
const $ = (id) => document.getElementById(id);

/* ---------- Letture ---------- */
// key → serie nel database + evento socket. pH in mV e tensione EC servono solo a tarare.
const SENSORS = {
    ph:      { resource: 'ph_value', event: 'ph_value' },
    ec:      { resource: 'ec_ms',    event: 'ec_ms' },
    temp:    { resource: 'temp_c',   event: 'temp_c' },
    level:   { resource: 'float_ok', event: 'float_ok' },
    levelcm: { resource: 'level_pct', event: 'level_cm',
               // sensore spento o fuori portata: nessun valore
               transform: (m) => (m.valid && m.pct != null ? { value: m.pct, ts: m.ts } : null) },
    phmv:    { resource: 'ph_mv',    event: 'ph_mv' },
    ecv:     { event: 'ec_v' },
};
// key → {value, seenAt}. seenAt è l'orologio del browser: quello della scheda può differire.
const readings = {};

/* Fasce da system_status (soglie configurate) */
const LIMITS = { ph: { min: 5.5, max: 6.5 }, ec: { min: 1.0, max: 2.0 } };
const LOOPS = {
    ph: { label: 'pH', unit: '', digits: 2, bottle: 'ph_down' },
    ec: { label: 'EC', unit: 'mS/cm', digits: 2, bottle: 'nutrients' },
};
const PUMP_LABELS = { irrigation: 'Irrigazione', ph_down: 'pH Down', nutrients: 'Nutrienti',
                      recirculation: 'Ricircolo', refill: 'Rabbocco' };
/* Codice colori: ogni pompa ha quello della grandezza che muove (data-q nel DOM, --ph --ec --water nel CSS) */
const quantityOf = (pump) => ({ ph_down: 'ph', nutrients: 'ec' })[pump] || 'water';

/* Nomi in italiano degli stati della FSM; il nome interno (log, CSV) resta nel title. */
const STATES = {
    IDLE: 'Riposo', REFILLING: 'Rabbocco', IRRIGATING: 'Irrigazione', DRAINING: 'Scarico',
    RECIRCULATING: 'Ricircolo', DOSING: 'Dose', MIXING: 'Miscelazione', ERROR: 'Errore',
};
/* Le fasi mostrate dipendono dal percorso in corso; [stato, durata in timings] */
const CYCLES = [
    [['IDLE'], ['IRRIGATING', 'irrigation_sec'], ['DRAINING', 'drain_wait_sec'], ['RECIRCULATING', 'recirculation_sec']],
    [['IDLE'], ['DOSING'], ['MIXING', 'mixing_sec']],
    [['IDLE'], ['REFILLING', 'refill_timeout_sec']],
];

let _status = null;      // ultima risposta di /api/system_status
let _statusAt = 0;       // Date.now() di quando è arrivata
let _pid = null;         // /api/pid/status
let _liquids = null;     // /api/liquids
let _view = 'controllo';

/* ================================================================
 *  FORMATI
 * ================================================================ */

const num = (v, digits = 2) => v == null || !isFinite(v) ? '--'
    : Number(v).toLocaleString('it-IT', { minimumFractionDigits: digits, maximumFractionDigits: digits });
const signed = (v, digits = 2) => v == null ? '--' : (Number(v.toFixed(digits)) > 0 ? '+' : '') + num(Number(v.toFixed(digits)) || 0, digits).replace('-', '−');
const unit = (v, digits, u) => v == null ? '--' : `${num(v, digits)} ${u}`;
const pad2 = (n) => String(n).padStart(2, '0');
const mmss = (sec) => `${Math.floor(sec / 60)}:${pad2(Math.floor(sec % 60))}`;
const hhmm = (hours) => `${Math.floor(hours)}:${pad2(Math.floor(hours * 60 % 60))}`;
const toMs = (ts) => new Date(ts).getTime();   // ISO sulla scheda, int ms in SIM
const fmtTs = (ts, seconds) => new Date(ts).toLocaleString('it-IT', {
    day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit', ...(seconds && { second: '2-digit' }) });
const esc = (s) => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const comma = (text) => text.replace(/(\d)\.(\d)/g, '$1,$2');   // i testi del server hanno il punto
const token = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
function ago(sec) {
    if (sec < 60) return `${Math.floor(sec)} s fa`;
    return sec < 7200 ? `${Math.floor(sec / 60)} min fa` : `${Math.floor(sec / 3600)} ore fa`;
}

/* ================================================================
 *  SERVER
 * ================================================================ */

/* Tutte le chiamate al server passano di qui. X-Idro: il server lo pretende sui comandi,
   così una pagina di un altro sito aperta nello stesso browser non può accendere le pompe
   (python/command_guard.py). */
async function api(path, method = 'GET') {
    const resp = await fetch(path, { method, headers: { 'X-Idro': '1' } });
    if (!resp.ok) {
        const body = await resp.json().catch(() => ({}));
        throw new Error(body.message || `HTTP ${resp.status}`);
    }
    const data = await resp.json();
    // il server nomina gli stati col nome interno
    if (data.message) data.message = data.message.replace(/FSM (?:cambiata )?in (\w+), attendere IDLE/, (_, s) => `${(STATES[s] || s).toLowerCase()} in corso, aspetta il riposo`);
    return data;
}

/* Dati per tabelle e grafici: se non arrivano si resta con `fallback`. */
async function apiData(path, fallback) {
    try {
        const data = await api(path);
        if (!data.error) return data;
        console.log(`${path}: ${data.error}`);
    } catch (e) {
        console.log(`${path}: ${e.message}`);
    }
    return fallback;
}

/* Modifiche: la risposta se è andata a buon fine, altrimenti null e il motivo in un toast. */
async function apiSave(path, method = 'GET') {
    try {
        const data = await api(path, method);
        if (data.status === 'ok') return data;
        showToast(`Errore: ${data.message || 'sconosciuto'}`, true);
    } catch (e) {
        showToast(`Errore di connessione: ${e.message}`, true);
    }
    return null;
}

const listSamples = (key, period) =>
    apiData(`/get_samples/${SENSORS[key].resource}/${period.start}/${period.aggr}`, null);

/* ================================================================
 *  AVVIO E PAGINE
 * ================================================================ */

document.addEventListener('DOMContentLoaded', () => {
    applyTheme(localStorage.getItem('hydro-theme') || 'dark');
    document.querySelectorAll('.nav-items button').forEach(b => b.onclick = () => showView(b.dataset.view));
    document.querySelectorAll('.reg').forEach(el => { el.innerHTML = regulatorHTML(el.dataset.reg); });
    $('periods').innerHTML = PERIODS.map(p => `<button data-id="${p.id}">${p.label}</button>`).join('');
    bindSeg('periods', b => setPeriod(b.dataset.id));
    bindSeg('dose-days', b => { _doseDays = b.dataset.days; loadDoses(); });
    bindSeg('export-days');
    bindSeg('export-aggr');
    buildPumpTest();
    bindCursor();
    initSocket();
    // Finestra allargata oltre la misura del telefono: il grafico torna visibile e va riempito
    matchMedia('(max-width: 600px)').addEventListener('change', () => { if (_view === 'controllo') loadControl(); });
    prefetchReadings();
    setSeg('periods', b => b.dataset.id === _period.id);
    showView(VIEWS[location.hash.slice(1)] ? location.hash.slice(1) : 'controllo');

    // Ogni 7 s si riallinea tutto dall'unica fonte autorevole: un evento socket perso
    // (riconnessione, rete) lasciava un indicatore fermo sullo stato vecchio. Solo testi,
    // mai i campi di configurazione: cancellerebbe quello che si sta scrivendo.
    reconcile();
    setInterval(reconcile, 7000);
    setInterval(tick, 1000);
    setInterval(() => { if (!document.hidden) VIEWS[_view].refresh?.(); }, 300000);
    document.addEventListener('visibilitychange', () => {
        if (!document.hidden) { reconcile(); VIEWS[_view].refresh?.(); }
    });
});

/* enter: all'ingresso. refresh(true): rifà anche le card con i campi; refresh(): solo dati, si può
   ripetere mentre si scrive.
   Le pagine nascoste non chiedono e non ridisegnano nulla. */
const VIEWS = {
    controllo: { refresh: loadControl },
    dosi:      { refresh: loadDoses },
    liquidi:   { refresh: loadLiquidsView },
    taratura:  { enter: () => fillConfig(['ec_cal', 'level']), refresh: (rebuild) => { loadLiquids(rebuild); loadPid(rebuild); renderRaw(); } },
    config:    { enter: () => fillConfig(['thresholds', 'timings', 'schedule']) },
};

function showView(id) {
    _view = document.body.dataset.view = id;
    history.replaceState(null, '', `#${id}`);
    document.querySelectorAll('.view').forEach(v => { v.hidden = v.id !== `view-${id}`; });
    document.querySelectorAll('.nav-items button').forEach(b =>
        b.dataset.view === id ? b.setAttribute('aria-current', 'page') : b.removeAttribute('aria-current'));
    window.scrollTo(0, 0);
    VIEWS[id].enter?.();
    VIEWS[id].refresh?.(true);
    renderStatus();
}

let _refreshDebounce = null;
/* Un ciclo di dosaggio manda più eventi ravvicinati: una ricarica sola. */
function scheduleRefresh() {
    clearTimeout(_refreshDebounce);
    _refreshDebounce = setTimeout(() => { if (!document.hidden) VIEWS[_view].refresh?.(); }, 1500);
}

/* Gruppo di pulsanti a scelta unica: l'attivo ha aria-pressed */
const setSeg = (id, isOn) => $(id).querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', isOn(b)));
function bindSeg(id, onPick) {
    $(id).onclick = (e) => {
        const btn = e.target.closest('button');
        if (!btn) return;
        setSeg(id, b => b === btn);
        onPick?.(btn);
    };
}
const segValue = (id) => $(id).querySelector('[aria-pressed="true"]').dataset.v;

/* ================================================================
 *  SOCKET.IO
 * ================================================================ */

/* Avvisi persistenti sotto la testata, uno per tipo: text = null lo toglie. */
const _alerts = {};
function setAlert(kind, text) {
    if ((_alerts[kind] || null) === (text || null)) return;   // role=alert: non rileggere lo stesso
    if (text) _alerts[kind] = text; else delete _alerts[kind];
    $('error-container').replaceChildren(...Object.values(_alerts).map(t => {
        const d = document.createElement('div');
        d.textContent = t;
        return d;
    }));
    $('error-container').hidden = !Object.keys(_alerts).length;
}

function setHealth(id, ok, text) {
    $(id).textContent = text;
    $(id).classList.toggle('bad', !ok);
}

function setMcuHealth(healthy, silenceSec) {
    setHealth('health-mcu', healthy, healthy ? 'MCU ok' : `MCU muto da ${silenceSec ?? '?'} s`);
    setAlert('mcu', healthy ? null
        : 'L\'MCU non risponde: sensori e pompe non sono sotto controllo. '
          + 'Il watchdog della scheda prova a recuperare da solo (riavvio dell\'app, poi della scheda).');
}

function initSocket() {
    socket.on('connect', () => {
        setAlert('conn', null);
        reconcile();   // gli eventi emessi a pagina scollegata non vengono ritrasmessi
        if (_status) scheduleRefresh();
    });
    socket.on('disconnect', () =>
        setAlert('conn', 'Connessione con la scheda persa: i dati mostrati non si aggiornano.'));
    socket.on('mcu_status', (msg) => setMcuHealth(!!msg.healthy, msg.silence_sec));
    // Ri-emesso dal server ogni 5 min finché si resta in ERROR
    socket.on('alert', (msg) => setAlert(msg.kind || 'alert', msg.message));

    for (const [key, sensor] of Object.entries(SENSORS)) {
        socket.on(sensor.event, (raw) => {
            const msg = sensor.transform ? sensor.transform(raw) : raw;
            if (msg) onReading(key, msg.value, msg.ts);
        });
    }

    socket.on('state_changed', (msg) => {
        if (_status) {
            Object.assign(_status, { state: msg.state, state_detail: msg.detail || null,
                state_detail_full: msg.detail_full || null, state_duration_sec: msg.duration_sec ?? null });
            _statusAt = Date.now();
            _status.state_elapsed_sec = 0;
            renderStatus();
        }
        reconcile();
        scheduleRefresh();
    });
    socket.on('server_time', (msg) => { if (msg.time) $('server-clock').textContent = msg.time; });
    socket.on('pump_status', renderPumps);
    socket.on('liquids_update', scheduleRefresh);
    socket.on('pid_status', (msg) => { _pid = msg; renderPidCards(); renderRegulators(); });
    // Il motivo per cui un regolatore non dosa resta scritto nel suo riquadro
    socket.on('pid_alert', (msg) => {
        showToast(`${(msg.kind || '').toUpperCase()}: ${msg.message || msg.type}`, true);
        reconcile();
    });
}

/* Valori subito, senza aspettare la prossima lettura */
async function prefetchReadings() {
    const d = await apiData('/api/current_sensors', {});
    if (d.status !== 'ok') return;
    onReading('ph', d.ph);
    onReading('ec', d.ec);
    onReading('temp', d.temp);
    onReading('level', d.level ? 1 : 0);
    if (d.level_pct != null) onReading('levelcm', d.level_pct);
}

let _paintTimer = null;
function onReading(key, value, ts) {
    readings[key] = { value, seenAt: Date.now() };
    if (ts && _view === 'controllo') appendSample(key, value, toMs(ts));
    clearTimeout(_paintTimer);   // le letture di un giro arrivano insieme
    _paintTimer = setTimeout(() => { renderRegulators(); renderPlant(); renderRaw(); paintSignals(); renderDosePanel(); }, 150);
}

async function reconcile() {
    if (document.hidden) return;
    try {
        const data = await api('/api/system_status');
        _status = data;
        _statusAt = Date.now();
    } catch (_) {
        return;   // riprova al prossimo giro
    }
    const s = _status;
    LIMITS.ph = { min: s.thresholds.ph_min, max: s.thresholds.ph_max };
    LIMITS.ec = { min: s.thresholds.ec_min, max: s.thresholds.ec_max };
    setMcuHealth(s.mcu_healthy, s.mcu_last_ok_sec_ago);
    setHealth('health-db', !s.alerts.database, s.alerts.database ? 'database fermo' : 'database ok');
    for (const [kind, text] of Object.entries(s.alerts)) setAlert(kind, text);
    $('server-clock').textContent = s.time;
    renderPumps(s.pumps);
    renderStatus();
}

/* ================================================================
 *  STATO E COMANDI
 * ================================================================ */

const elapsedSec = () => _status.state_elapsed_sec + (Date.now() - _statusAt) / 1000;

function renderStatus() {
    if (!_status) return;
    setAlert('fsm_error', _status.state !== 'ERROR' ? null
        : _status.state_detail_full || _status.state_detail || 'Impianto in errore: serve un intervento.');
    renderPhases();
    renderRegulators();
    renderPlant();
    renderButtons();
    renderDosePanel();
    tick();
}

/* Testo accanto allo stato. `now` = ora della scheda in secondi dalla mezzanotte. */
function stateText(s, elapsed, now) {
    if (s.state === 'ERROR') return s.state_detail || 'serve un intervento';
    if (s.state === 'REFILLING') return 'finisce quando il livello risale';   // la durata è un tetto, non una previsione
    if (s.state !== 'IDLE') {
        const what = s.state === 'DOSING' ? { EC: 'nutrienti, ', pH: 'pH Down, ' }[s.state_detail] || '' : '';
        return s.state_duration_sec == null ? what.slice(0, -2) : `${what}finisce tra ${mmss(Math.max(0, s.state_duration_sec - elapsed))}`;
    }
    const since = ((now - elapsed) % 86400 + 86400) % 86400;
    const next = /^(\d\d):(\d\d)( \(domani\))?$/.exec(s.next_irrigation);
    let cycle = 'irrigazione automatica spenta';
    if (next) {
        const min = Math.ceil(((next[1] * 3600 + next[2] * 60) - now + (next[3] ? 86400 : 0)) / 60);
        cycle = `ciclo delle ${next[1]}:${next[2]} ` + (min > 90 ? `tra ${hhmm(min / 60)} ore` : `tra ${Math.max(0, min)} min`);
    }
    return `da ${pad2(Math.floor(since / 3600))}:${pad2(Math.floor(since % 3600 / 60))}, ${cycle}`;
}

function tick() {
    if (document.hidden || !_status) return;
    const s = _status, elapsed = elapsedSec();
    const [h, m, sec] = s.time.split(':').map(Number);
    const name = STATES[s.state] || s.state;
    if ($('state-name').textContent !== name) $('state-name').textContent = name;
    $('state').dataset.state = s.state;
    $('state').title = s.state;
    document.querySelector('.deck').dataset.q = { pH: 'ph', EC: 'ec' }[s.state === 'DOSING' && s.state_detail] || 'water';
    $('state-text').textContent = stateText(s, elapsed, h * 3600 + m * 60 + sec + (Date.now() - _statusAt) / 1000);
    const active = $('phases').querySelector('[aria-current]');
    if (active) active.style.setProperty('--done', s.state_duration_sec ? Math.min(1, elapsed / s.state_duration_sec) : 0);
    renderAge();
    if (!$('dose-panel').hidden) renderDosePanel();
}

function renderPhases() {
    const s = _status;
    const cycle = CYCLES.find(c => s.state !== 'IDLE' && c.some(([st]) => st === s.state)) || CYCLES[0];
    $('phases').innerHTML = cycle.map(([st, timing]) => {
        const sec = st === s.state ? s.state_duration_sec : s.timings[timing];
        return `<li${st === s.state ? ' aria-current="step"' : ''}>${STATES[st]}`
             + (sec ? ` <span class="num">${mmss(sec)}</span>` : '') + '</li>';
    }).join('');
}

/* Avvii solo a riposo, come sul server; Ferma tutto sempre. */
function renderButtons() {
    const idle = _status.state === 'IDLE';
    ['irrigate-btn', 'mix-btn', 'refill-btn'].forEach(id => {
        $(id).disabled = !idle;
        $(id).title = idle ? '' : `${STATES[_status.state]} in corso`;
    });
    $('refill-btn').hidden = _status.refill.water_off;   // l'acqua è dichiarata chiusa: non arriverebbe nulla
    setPumpTestButtons();
}

async function sendCommand(cmd) {
    if (cmd !== 'stop_all') ['irrigate-btn', 'mix-btn', 'refill-btn'].forEach(id => { $(id).disabled = true; });
    try {
        const data = await api(`/api/command/${cmd}`);
        if (data.status === 'error') showToast(data.message || 'Comando rifiutato', true);
        else if (cmd === 'refill_on' && readings.level?.value === 1 && !_status.level_sensor.enabled) showToast('Livello già sopra il minimo: il rabbocco si chiude subito');
        else if (cmd === 'stop_all') {
            showToast('Tutto fermo');
            endPumpTest('Prova interrotta da Ferma tutto.');
            if (_calibTest) {   // niente ml da inserire: la durata non è quella dichiarata
                clearTimeout(_calibTest.timer);
                setCalibStatus(_calibTest.bid, 'Prova interrotta da Ferma tutto: rifalla per tarare.', 'bad');
                _calibTest = null;
            }
        }
    } catch (e) {
        showToast(`Comando non riuscito: ${e.message}`, true);
    }
    reconcile();   // riaccende i pulsanti se il server ha rifiutato
}

/* ---------- Dose manuale ---------- */

function toggleDosePanel() {
    const open = $('dose-panel').hidden;
    $('dose-panel').hidden = !open;
    $('dose-btn').setAttribute('aria-expanded', open);
    if (open && !_liquids) loadLiquids();   // portata, per dire i ml
    renderDosePanel();
}

/* Livello basso tollerato: acqua di rabbocco dichiarata chiusa e limite di ore non passato
   (stessa regola di _low_tolerated() in main.py). */
const lowTolerated = (refill) => refill.water_off && (refill.low_hours ?? 0) < refill.low_max_hours;

/* Perché la dose manuale di `pump` non può partire, '' se può. Gli stessi controlli li rifà il server. */
function doseBlock(pump, s, r, cooldown) {
    if (!r.ph || !r.ec) return 'Aspetto la prima lettura delle sonde.';
    if (s.state !== 'IDLE') return `Solo a riposo: ${STATES[s.state].toLowerCase()} in corso.`;
    if (r.level?.value === 0 && !lowTolerated(s.refill)) return 'Livello acqua basso: dose bloccata per sicurezza.';
    if (cooldown > 0) return `Pausa dopo l'ultima dose: ancora ${cooldown} s.`;
    if (pump === 'ph_down' && r.ph.value <= LIMITS.ph.min) return `pH già basso (${num(r.ph.value)}).`;
    if (pump === 'nutrients' && r.ec.value >= LIMITS.ec.max) return `EC già alta (${num(r.ec.value)} mS/cm).`;
    return '';
}

let _dosing = false;
function renderDosePanel() {
    if ($('dose-panel').hidden || !_status) return;
    const sec = Number($('dose-duration').value);
    const cooldown = Math.ceil(_status.manual_cooldown_sec - (Date.now() - _statusAt) / 1000);
    $('dose-duration-label').textContent = `${sec} s`;
    ['ph_down', 'nutrients'].forEach(pump => {
        const why = _dosing ? 'Dose in corso.' : doseBlock(pump, _status, readings, cooldown);
        const flow = _liquids?.bottles[pump]?.pump_flow_ml_min;
        $(`btn-dose-${pump}`).disabled = !!why;
        $(`dose-gate-${pump}`).textContent = why || (flow ? `${sec} s = ${num(flow * sec / 60, 1)} ml` : '');
    });
}

async function manualDose(pump) {
    const say = (text, bad) => { $('dose-feedback').textContent = text; $('dose-feedback').classList.toggle('bad', !!bad); };
    _dosing = true;
    renderDosePanel();
    say('');
    try {
        const data = await api(`/api/manual_dose/${pump}/${$('dose-duration').value}`);
        if (data.status === 'ok') say(`${PUMP_LABELS[pump]} avviata per ${data.duration} s, poi miscelazione.`);
        else say(data.message, true);
    } catch (e) {
        say(`Dose non riuscita: ${e.message}`, true);
    }
    _dosing = false;
    reconcile();
}

/* ================================================================
 *  REGOLATORI
 * ================================================================ */

function regulatorHTML(kind) {
    return `
        <div class="panel-head"><h2>Regolatore ${LOOPS[kind].label}</h2><span class="badge" data-r="badge">--</span></div>
        <p class="reg-read"><b data-r="value">--</b> <span class="unit">${LOOPS[kind].unit}</span>
            <span class="reg-target" data-r="target"></span></p>
        <div class="scale" aria-hidden="true"><i class="scale-band"></i><i class="scale-target"></i><i class="scale-mark"></i>
            <span class="scale-min"></span><span class="scale-max"></span></div>
        <p class="why" data-r="why"></p>
        <dl class="rows">
            <div><dt>Scarto dall'obiettivo</dt><dd data-r="error">--</dd></div>
            <div><dt>Ultima dose</dt><dd data-r="last">--</dd></div>
            <div><dt>Dosati in un'ora</dt><dd data-r="hourly">--</dd></div>
            <div><dt>Scorta</dt><dd data-r="stock">--</dd></div>
        </dl>`;
}

/* [etichetta, classe, spiegazione]. Il motivo di una mancata correzione lo dice il server
   (regulators in system_status): qui si aggiunge solo cosa sta facendo l'impianto. */
function regulatorState(kind, s, stale) {
    const { label } = LOOPS[kind], lim = LIMITS[kind];
    const hint = s.regulators[kind];
    if (stale || !s.mcu_healthy) return ['Fermo', 'bad', 'Letture ferme: nessuna dose finché non tornano.'];
    if (s.state === 'ERROR') return ['Fermo', 'bad', 'Impianto in errore: nessuna dose.'];
    if (s.state === 'DOSING' && s.state_detail === label) return ['Sta dosando', 'active', 'Dose in corso, poi miscelazione e nuova lettura.'];
    if (!hint) {
        // Col PID, se l'altro valore è fuori fascia il ciclo di dosaggio corregge anche questo, fino alla zona morta
        const other = kind === 'ph' ? 'ec' : 'ph', ph = kind === 'ph';
        if (_pid?.enabled && s.regulators[other]) {
            const db = _pid[kind].params.deadband;
            return ['In fascia', 'ok', `Con ${ph ? "l'EC" : 'il pH'} fuori fascia interviene già ${ph ? 'sopra' : 'sotto'} ${num(_pid.setpoints[kind] + (ph ? db : -db))}.`];
        }
        return ['In fascia', 'ok', ph ? `Interviene quando supera ${num(lim.max)}.` : `Interviene quando scende sotto ${num(lim.min)}.`];
    }
    const [short, full] = hint.map(comma);
    return ['Fuori fascia', 'warn', s.state === 'IDLE' ? full : `${short[0].toUpperCase()}${short.slice(1)}. ${STATES[s.state]} in corso.`];
}

function renderRegulators() {
    if (_view !== 'controllo' || !_status) return;
    for (const kind of ['ph', 'ec']) {
        const { unit: u, digits, bottle } = LOOPS[kind], lim = LIMITS[kind];
        const el = document.querySelector(`[data-reg="${kind}"]`);
        const set = (key, text) => { el.querySelector(`[data-r="${key}"]`).textContent = text; };
        const v = readings[kind]?.value;
        const stale = isStale(readings[kind]);
        const target = _pid?.enabled ? _pid.setpoints[kind] : null;
        const loop = _pid?.[kind], b = _liquids?.bottles[bottle];
        const last = _events.doses.find(d => d.pump === bottle);

        const [badge, cls, why] = v == null ? ['--', '', 'Aspetto la prima lettura.'] : regulatorState(kind, _status, stale);
        set('badge', badge);
        el.querySelector('[data-r="badge"]').className = `badge ${cls}`;
        set('value', num(v, digits));
        el.classList.toggle('stale', stale);
        set('target', target != null ? `obiettivo ${num(target)}` : _pid ? 'PID spento, dose a tempo' : '');
        set('why', why);
        set('error', target != null && v != null ? `${signed(v - target, digits)} ${u}` : '--');
        set('last', last ? `${fmtTs(last.ts)}${last.ml != null ? `, ${num(last.ml, 1)} ml` : ''}` : 'nessuna in 7 giorni');
        set('hourly', loop ? `${num(loop.state.hourly_dispensed_ml, 1)} di ${num(loop.params.dose_max_per_hour_ml, 0)} ml` : '--');
        set('stock', b ? `${num(b.current_level_ml, 0)} ml (${num(b.level_pct, 0)}%)` : '--');

        // Scala: la fascia sta al centro, con mezza fascia di margine per lato
        const span = lim.max - lim.min, lo = lim.min - span / 2;
        const pos = (x) => `${Math.max(1, Math.min(99, (x - lo) / (2 * span) * 100))}%`;
        const mark = el.querySelector('.scale-mark'), tgt = el.querySelector('.scale-target');
        mark.hidden = v == null;
        mark.style.left = pos(v);
        tgt.hidden = target == null;
        tgt.style.left = pos(target);
        el.querySelector('.scale-min').textContent = num(lim.min, 1);
        el.querySelector('.scale-max').textContent = num(lim.max, 1);
    }
}

/* ================================================================
 *  IMPIANTO
 * ================================================================ */

/* Vecchia = più di 2,5 letture perse. Se il bridge si pianta la scheda risponde ancora,
   ma con l'ultimo pH: senza questo sembrava attuale. */
const isStale = (r) => !!r && Date.now() - r.seenAt > 2500 * (_status?.sensor_interval || 30);

function renderAge() {
    const r = readings.ph;
    if (!r) return;
    const stale = isStale(r), el = $('pl-age');
    el.textContent = (stale ? 'non aggiornata, ' : '') + ago((Date.now() - r.seenAt) / 1000);
    el.classList.toggle('bad', stale);
    if (stale) renderRegulators();
}

function renderPlant() {
    if (_view !== 'controllo' || !_status) return;
    const s = _status, low = readings.level?.value === 0 || s.refill.low_hours != null;
    const pct = readings.levelcm && s.level_sensor.enabled ? `, vasca al ${num(readings.levelcm.value, 0)}%` : '';
    const level = $('pl-level');
    level.textContent = !readings.level && !low ? '--'
        : (!low ? 'sopra il minimo' : s.refill.low_hours == null ? 'basso'
           : `basso da ${hhmm(s.refill.low_hours)}` + (s.refill.water_off ? ` su ${s.refill.low_max_hours}:00` : '')) + pct;
    level.classList.toggle('warn', low);
    $('pl-water').textContent = s.refill.water_off ? 'chiusa a mano' : 'aperta';
    $('pl-temp').textContent = unit(readings.temp?.value, 1, '°C');

    // Il motivo generale della testata, se non è già quello di un regolatore
    const full = s.state === 'IDLE' ? s.state_detail_full : null;
    const own = full && !Object.values(s.regulators).some(r => r && r[1] === full);
    $('plant-why').hidden = !own;
    $('plant-why').textContent = own ? comma(full) : '';

    const up = s.uptime_sec + (Date.now() - _statusAt) / 1000;
    $('sys-uptime').textContent = up > 172800 ? `${Math.floor(up / 86400)} giorni` : `${hhmm(up / 3600)} ore`;
    $('sys-interval').textContent = `${s.sensor_interval} s`;
    renderBattery(s.battery);
}

function renderBattery(b) {
    if (!b || b.available === false) {
        $('pl-batt').textContent = 'non disponibile';
        $('batt-updated').textContent = b?.error ? `errore: ${b.error}` : 'Bluetooth non disponibile';
        return;
    }
    // La scheda la legge ogni 5 minuti (cron) e ci mette fino a 40 s: sotto 11 min è fresca
    const online = b.connected && b.age_sec != null && b.age_sec <= 660;
    $('pl-batt').textContent = (b.soc != null ? `${b.soc}%` : '--') + (online ? '' : ', non collegata');
    $('pl-batt').className = b.soc != null && b.soc <= 20 ? 'bad' : online ? '' : 'warn';
    $('batt-voltage').textContent = unit(b.voltage, 2, 'V');
    $('batt-current').textContent = unit(b.current, 2, 'A');
    $('batt-power').textContent = unit(b.power, 1, 'W');
    $('batt-cap').textContent = b.cap_remaining_ah == null ? '--' : `${num(b.cap_remaining_ah, 1)} di ${num(b.cap_full_ah, 0)} Ah`;
    $('batt-soh').textContent = b.soh == null ? '--' : `${b.soh}%`;
    $('batt-cycles').textContent = b.cycles ?? '--';
    $('batt-updated').textContent = b.error ? `errore: ${b.error}` : b.age_sec != null ? ago(b.age_sec) : 'in attesa';
}

function renderPumps(pumps) {
    if (_status) _status.pumps = pumps;
    const on = Object.keys(PUMP_LABELS).filter(p => pumps[p]);
    $('pl-pumps').textContent = on.length ? on.map(p => PUMP_LABELS[p]).join(', ') : 'nessuna';
    $('pl-pumps').classList.toggle('active', !!on.length);
    Object.keys(PUMP_LABELS).forEach(p => {
        $(`ptest-${p}`).textContent = pumps[p] ? 'accesa' : 'spenta';
        $(`ptest-${p}`).classList.toggle('active', !!pumps[p]);
    });
}

function renderRaw() {
    if (_view !== 'taratura') return;
    $('raw-ph_mv').textContent = unit(readings.phmv?.value, 0, 'mV');
    $('raw-ph').textContent = num(readings.ph?.value);
    $('raw-ec_v').textContent = unit(readings.ecv?.value, 3, 'V');
    $('raw-ec').textContent = unit(readings.ec?.value, 3, 'mS/cm');
}

/* ================================================================
 *  SEGNALI E POMPE: un grafico solo, stesso asse del tempo
 * ================================================================ */

/* Massimo 500 intervalli per richiesta: /get_samples ne rende al più 500 e InfluxDB conta anche
   quelli vuoti, quindi un passo più fine perderebbe i dati recenti (controllato da sim_eval --fast).
   lanes: quali corsie si leggono a quella scala; il registro degli stati tiene 30 giorni. */
const HOUR = 3600000, DAY = 24 * HOUR;
const PERIODS = [
    { id: '1h',  label: '1 h',    ms: HOUR,      start: '-1h',   aggr: '1m',  step: 60000,    days: 1,  tick: HOUR / 6 },
    { id: '5h',  label: '5 h',    ms: 5 * HOUR,  start: '-5h',   aggr: '1m',  step: 60000,    days: 1,  tick: HOUR },
    { id: '24h', label: '24 h',   ms: DAY,       start: '-1d',   aggr: '5m',  step: 300000,   days: 1,  tick: 3 * HOUR },
    { id: '7g',  label: '7 g',    ms: 7 * DAY,   start: '-7d',   aggr: '30m', step: HOUR / 2, days: 7,  tick: DAY },
    { id: '30g', label: '30 g',   ms: 30 * DAY,  start: '-30d',  aggr: '2h',  step: 2 * HOUR, days: 30, tick: 5 * DAY, note: 'Irrigazione e ricircolo si leggono fino a 7 giorni.' },
    { id: '1a',  label: '1 anno', ms: 365 * DAY, start: '-365d', aggr: '1d',  step: DAY,      days: 0,  tick: 61 * DAY, note: 'Le accensioni delle pompe sono registrate per 30 giorni.' },
];
let _period = PERIODS[1];
let _signals = null;                 // Chart
let _marks = { segs: {}, lanes: [], traces: [] };    // accensioni, corsie e tracce mostrate
let _samples = {};                   // key → [{x, y}] del periodo
let _events = { fsm: [], doses: [], refills: [] };   // più recenti per primi
let _cursor = null;                  // istante (ms) sotto il cursore, null = adesso

/* Distanza vera tra due letture: le sonde possono andare più piano del passo chiesto */
const sampleStep = () => Math.max(_period.step, 1000 * (_status?.sensor_interval || 30));

const TRACES = [
    { key: 'ph',      q: 'ph',    label: 'pH',        digits: 2, weight: 3,   minSpan: 0.4 },
    { key: 'ec',      q: 'ec',    label: 'EC mS/cm',  digits: 2, weight: 3,   minSpan: 0.4 },
    { key: 'temp',    q: 'water', label: 'Acqua °C',  digits: 1, weight: 1.7, minSpan: 3 },
    { key: 'levelcm', q: 'water', label: 'Vasca %',   digits: 0, weight: 1.7, minSpan: 20 },
];
/* Corsie: `color` solo per quelle che sono un problema, le pompe seguono il codice colori */
const LANES = [
    { key: 'irrigation', label: 'Irrigazione', maxDays: 7 },
    { key: 'recirc',     label: 'Ricircolo',   maxDays: 7 },
    { key: 'ph_down',    label: 'pH Down' },
    { key: 'nutrients',  label: 'Nutrienti' },
    { key: 'refill',     label: 'Rabbocco',      optional: true },
    { key: 'low',        label: 'Livello basso', color: '--warn' },
    { key: 'error',      label: 'Errore',        color: '--danger', optional: true },
];

function setPeriod(id) {
    _period = PERIODS.find(p => p.id === id);
    _cursor = null;
    loadControl();
}

/* Sul telefono il grafico si apre a richiesta: finché è chiuso non si scarica e non si disegna */
const chartHidden = () => !$('signals-canvas').offsetParent;

function toggleChart() {
    const open = document.body.classList.toggle('chart-open');
    $('chart-btn').textContent = open ? 'Nascondi' : 'Mostra il grafico';
    $('chart-btn').setAttribute('aria-expanded', open);
    return loadControl();
}

let _controlLoad = 0;
async function loadControl() {
    const period = _period, load = ++_controlLoad;
    if (!Object.keys(_samples).length) $('signals-note').textContent = 'Carico…';
    loadPid();
    loadLiquids();
    const keys = chartHidden() ? [] : [...TRACES.map(t => t.key), 'level'];
    const days = Math.max(7, period.days);   // il registro mostra sempre 7 giorni
    const [fsm, marks, refills, ...series] = await Promise.all([
        apiData(`/api/fsm/${days}`, []), apiData(`/api/chart_events/${days}`, []), apiData('/api/refills/7', []),
        ...keys.map(k => listSamples(k, period)),
    ]);
    if (load !== _controlLoad) return;   // nel frattempo si è scelto un altro periodo
    _samples = {};
    keys.forEach((k, i) => {
        _samples[k] = (series[i] || []).filter(r => r.value != null).map(r => ({ x: toMs(r.ts), y: r.value }));
    });
    _events = { fsm, doses: marks.filter(e => e.kind === 'dose').reverse(), refills };
    if (keys.length) {
        $('signals-note').textContent = series.every(s => s === null) ? 'Storico non disponibile: il database non risponde.'
            : !_samples.ph.length ? 'Nessuna lettura in questo periodo.' : period.note || '';
        buildSignals();
    }
    renderLog();
    renderRegulators();
}

/* Letture in arrivo: in coda finché non si ricarica (ogni 5 minuti o a ogni cambio di stato) */
function appendSample(key, value, ts) {
    const arr = _samples[key];
    if (!arr || _period.ms > DAY) return;
    if (!arr.length || ts > arr[arr.length - 1].x) arr.push({ x: ts, y: value });
    while (arr.length && arr[0].x < ts - _period.ms) arr.shift();
}

/* Un punto vuoto dove manca lo storico: un buco resta un buco. Non con spanGaps di Chart.js,
   che insieme a `segment` (il tratto ambra) lo unisce lo stesso. */
function withGaps(arr) {
    const out = [];
    arr.forEach((p, i) => {
        if (i && p.x - arr[i - 1].x > 3 * sampleStep()) out.push({ x: p.x, y: null });
        out.push(p);
    });
    return out;
}

/* Accensioni [inizio, fine] per corsia. L'evento in corso arriva fino ad adesso. */
function laneSegments(fsm, level, state, now, step) {
    const out = Object.fromEntries(LANES.map(l => [l.key, []]));
    const lane = { IRRIGATING: 'irrigation', RECIRCULATING: 'recirc', MIXING: 'recirc', REFILLING: 'refill', ERROR: 'error' };
    fsm.forEach((e, i) => {
        const key = e.state === 'DOSING' ? { pH: 'ph_down', EC: 'nutrients' }[e.detail] : lane[e.state];
        if (!key) return;
        const open = i === 0 && e.state === state;
        // A fine miscelazione la pompa è ferma, per leggere a flusso fermo (_mixing_still_sec in main.py)
        const len = e.duration_min * 60000 - (e.state === 'MIXING' ? Math.min(60000, e.duration_min * 20000) : 0);
        out[key].push([e.ts, open ? now : e.ts + len]);
    });
    for (const p of level) {
        if (p.y >= 0.5) continue;
        const last = out.low[out.low.length - 1];
        if (last && p.x - last[1] <= 3 * step) last[1] = p.x;
        else out.low.push([p.x - step / 2, p.x]);
    }
    return out;
}

function nearestIndex(arr, t) {
    let lo = 0, hi = arr.length - 1;
    while (lo < hi) {
        const mid = (lo + hi) >> 1;
        if (arr[mid].x < t) lo = mid + 1; else hi = mid;
    }
    return (lo > 0 && t - arr[lo - 1].x < arr[lo].x - t) ? lo - 1 : lo;
}

/* Pochi valori tondi, lontani dai bordi: lì si sovrapporrebbero a quelli della traccia accanto */
function valueTicks(min, max) {
    const span = max - min, step = [0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50, 100].find(s => span / s <= 5) || span / 2;
    const out = [];
    for (let i = Math.ceil((min + span * 0.07) / step); i * step <= max - span * 0.07; i++) out.push(i * step);
    return out;
}

/* Tacche su ore o giorni tondi, nell'ora locale */
function timeTicks(min, max, step) {
    const out = [], t = new Date(min);
    t.setHours(0, 0, 0, 0);
    if (step >= DAY) for (; t <= max; t.setDate(t.getDate() + step / DAY)) out.push(+t);
    else for (let x = +t; x <= max; x += step) out.push(x);
    return out.filter(x => x >= min);
}
const tickLabel = (x, step) => {
    const d = new Date(x);
    return step >= DAY || (d.getHours() === 0 && d.getMinutes() === 0) ? `${pad2(d.getDate())}/${pad2(d.getMonth() + 1)}` : `${pad2(d.getHours())}:${pad2(d.getMinutes())}`;
};

/* Fasce, corsie, nomi e cursore: disegnati sul grafico, i dati restano a Chart.js */
const signalsPlugin = {
    id: 'signals',
    beforeDatasetsDraw(chart) {
        const { ctx, chartArea: a, scales } = chart;
        ctx.save();
        // Stacco tra una traccia e l'altra: senza, una linea che scende tocca quella che sale sotto
        for (const { key } of _marks.traces) {
            const gap = scales[`gap_${key}`];
            ctx.fillStyle = token('--panel');
            ctx.fillRect(a.left - 1, gap.top, a.right - a.left + 2, gap.bottom - gap.top);
            ctx.fillStyle = token('--edge');
            ctx.fillRect(a.left, Math.round(gap.top), a.right - a.left, 1);
        }
        for (const kind of ['ph', 'ec']) {
            const y = scales[kind];
            const top = Math.max(y.top, y.getPixelForValue(LIMITS[kind].max)), bottom = Math.min(y.bottom, y.getPixelForValue(LIMITS[kind].min));
            ctx.fillStyle = token(`--${kind}`);
            ctx.globalAlpha = 0.13;
            if (bottom > top) ctx.fillRect(a.left, top, a.right - a.left, bottom - top);
        }
        ctx.restore();
    },
    afterDatasetsDraw(chart) {
        const { ctx, chartArea: a, scales } = chart;
        ctx.save();
        ctx.beginPath();
        ctx.rect(a.left, a.top, a.right - a.left, a.bottom - a.top);
        ctx.clip();
        const rows = scales.lanes, { segs, lanes, traces } = _marks;
        lanes.forEach((lane, i) => {
            const y = rows.getPixelForValue(i + 0.5), h = Math.min(12, rows.height / lanes.length * 0.6);
            ctx.fillStyle = token('--line');
            ctx.fillRect(a.left, y + h / 2, a.right - a.left, 1);
            ctx.fillStyle = token(lane.color || `--${quantityOf(lane.key)}`);
            for (const [t0, t1] of segs[lane.key]) {
                if (t1 < scales.x.min) continue;
                const x = scales.x.getPixelForValue(t0);
                ctx.fillRect(x, y - h / 2, Math.max(2, scales.x.getPixelForValue(t1) - x), h);   // almeno 2 px: 2 minuti in 7 giorni
            }
        });
        ctx.font = `700 13px "Roboto Mono", monospace`;
        ctx.textBaseline = 'top';
        traces.forEach(t => {
            const w = ctx.measureText(t.label).width;
            ctx.fillStyle = token('--panel');
            ctx.fillRect(a.left + 4, scales[t.key].top + 4, w + 8, 18);
            ctx.fillStyle = token(`--${t.q}`);
            ctx.fillText(t.label, a.left + 8, scales[t.key].top + 7);
        });
        if (_cursor != null) {
            ctx.fillStyle = token('--text');
            ctx.fillRect(Math.round(scales.x.getPixelForValue(_cursor)), a.top, 1, a.bottom - a.top);
        }
        ctx.restore();
    },
};

function buildSignals() {
    const now = Date.now();
    const segs = laneSegments(_events.fsm, _samples.level, _status?.state, now, sampleStep());
    const traces = TRACES.filter(t => t.key !== 'levelcm' || _samples.levelcm.length);
    const lanes = _period.days ? LANES.filter(l => (l.maxDays ?? 30) >= _period.days
        && (!l.optional || segs[l.key].some(([, t1]) => t1 > now - _period.ms))) : [];
    const grid = token('--line'), ink = token('--text-2'), warn = token('--warn');
    const phone = matchMedia('(max-width: 600px)').matches;
    const font = { family: '"Roboto Mono", monospace', size: phone ? 11 : 12 };
    const gutter = (ax) => { ax.width = phone ? 102 : 108; };   // i nomi delle corsie, uguale per tutte le tracce
    const out = (key, v) => LIMITS[key] && (v < LIMITS[key].min || v > LIMITS[key].max);

    const scales = {
        x: { type: 'linear', min: now - _period.ms, max: now, grid: { color: grid },
             afterBuildTicks: (ax) => { ax.ticks = timeTicks(ax.min, ax.max, _period.tick).map(value => ({ value })); },
             ticks: { color: ink, font, maxRotation: 0, autoSkip: true, autoSkipPadding: 12, callback: (v) => tickLabel(v, _period.tick) } },
        // L'asse più in basso della pila è il primo dichiarato
        lanes: { type: 'linear', position: 'left', stack: 'y', stackWeight: Math.max(0.01, lanes.length * 0.55), min: 0, max: Math.max(1, lanes.length),
                 reverse: true, display: lanes.length > 0, afterFit: gutter, grid: { display: false }, border: { display: false },
                 afterBuildTicks: (ax) => { ax.ticks = lanes.map((_, i) => ({ value: i + 0.5 })); },
                 ticks: { color: ink, font, autoSkip: false, callback: (v) => lanes[v - 0.5]?.label } },
    };
    [...traces].reverse().forEach(t => {
        scales[`gap_${t.key}`] = { type: 'linear', axis: 'y', position: 'left', stack: 'y', stackWeight: 0.4, min: 0, max: 1, afterFit: gutter,
                                   grid: { display: false }, border: { display: false }, ticks: { display: false } };
        scales[t.key] = {
            type: 'linear', position: 'left', stack: 'y', stackWeight: t.weight, bounds: 'data', afterFit: gutter, grid: { color: grid }, border: { display: false },
            suggestedMin: LIMITS[t.key]?.min, suggestedMax: LIMITS[t.key]?.max,
            // Pochi centesimi di rumore non devono riempire la traccia
            afterDataLimits: (ax) => {
                const miss = t.minSpan - (ax.max - ax.min);
                const pad = Math.max(miss / 2, 0.06 * (ax.max - ax.min));
                ax.min -= pad;
                ax.max += pad;
            },
            afterBuildTicks: (ax) => { ax.ticks = valueTicks(ax.min, ax.max).map(value => ({ value })); },
            ticks: { color: ink, font, autoSkip: false, callback: (v) => num(v, t.digits === 2 ? 1 : 0) },
        };
    });

    const config = {
        type: 'line',
        data: { datasets: traces.map(t => ({
            yAxisID: t.key, data: withGaps(_samples[t.key]), borderColor: token(`--${t.q}`), borderWidth: 1.5, pointRadius: 0, pointHitRadius: 0,
            segment: { borderColor: (c) => out(t.key, c.p1.parsed.y) ? warn : undefined },
        })) },
        options: {
            responsive: true, maintainAspectRatio: false, animation: false, parsing: false, events: [],
            plugins: { legend: { display: false }, tooltip: { enabled: false } }, scales,
        },
        plugins: [signalsPlugin],
    };
    _marks = { segs, lanes, traces };
    _signals?.destroy();
    _signals = new Chart($('signals-canvas'), config);
    renderReadout();
}

/* Nuove letture sullo stesso grafico: la finestra scorre fino ad adesso */
function paintSignals() {
    if (!_signals || _view !== 'controllo' || document.hidden || !_samples.ph || chartHidden()) return;
    const now = Date.now();
    _marks.segs = laneSegments(_events.fsm, _samples.level, _status?.state, now, sampleStep());
    _marks.traces.forEach((t, i) => { _signals.data.datasets[i].data = withGaps(_samples[t.key]); });
    _signals.options.scales.x.min = now - _period.ms;
    _signals.options.scales.x.max = now;
    _signals.update();
    renderReadout();
}

/* Tutti i valori nello stesso istante: quello del cursore, altrimenti l'ultima lettura */
function renderReadout() {
    const t = _cursor;
    const cells = _marks.traces.map(tr => {
        const arr = _samples[tr.key];
        const p = !arr.length ? null : t == null ? arr[arr.length - 1] : arr[nearestIndex(arr, t)];
        const ok = p && (t == null || Math.abs(p.x - t) <= 3 * sampleStep());
        return [tr.label, ok ? num(p.y, tr.digits) : 'nessun dato', tr.q];
    });
    const at = t ?? _signals?.options.scales.x.max ?? Date.now();   // i tratti in corso finiscono all'ultimo disegno, non ad adesso
    // Col cursore un tocco vicino a un'accensione breve la prende; adesso il livello vale fino alla prossima lettura
    const slackOf = (l) => t != null ? _period.ms / 400 : l.key === 'low' ? sampleStep() : 0;
    const on = _marks.lanes.filter(l => _marks.segs[l.key].some(([a, b]) => at >= a - slackOf(l) && at <= b + slackOf(l))).map(l => {
        const dose = (l.key === 'ph_down' || l.key === 'nutrients') && _events.doses.find(d => d.pump === l.key && Math.abs(d.ts - at) < 10 * 60000 + slackOf(l));
        return l.label + (dose?.ml != null ? ` ${num(dose.ml, 1)} ml` : '');
    });
    if (_marks.lanes.length) cells.push(['In corso', on.join(', ') || 'nulla']);
    $('readout').innerHTML = [[t == null ? 'Adesso' : 'Al cursore', fmtTs(at, _period.ms === HOUR)], ...cells]
        .map(([k, v, q]) => `<div${q ? ` data-q="${q}"` : ''}><dt>${k}</dt><dd>${v}</dd></div>`).join('');
}

function setCursor(t) {
    if (!_signals) return;
    const { min, max } = _signals.scales.x;
    _cursor = t == null ? null : Math.max(min, Math.min(max, t));
    _signals.draw();
    renderReadout();
}

function bindCursor() {
    const cv = $('signals-canvas');
    const at = (e) => _signals && setCursor(_signals.scales.x.getValueForPixel(e.offsetX));
    cv.addEventListener('pointermove', at);
    cv.addEventListener('pointerdown', at);
    cv.addEventListener('pointerleave', (e) => { if (e.pointerType === 'mouse') setCursor(null); });   // col dito resta dov'è
    cv.addEventListener('keydown', (e) => {
        const dir = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
        if (e.key === 'Escape') setCursor(null);
        if (!dir) return;
        e.preventDefault();
        setCursor((_cursor ?? Date.now()) + dir * _period.ms / 100);
    });
}

/* CSV del periodo mostrato, con tutte le letture (pH in mV e livello compresi) */
async function exportPeriodCSV() {
    const cols = [['temp', 'temp_c'], ['ec', 'ec_ms'], ['ph', 'ph'], ['phmv', 'ph_mv'], ['level', 'level'], ['levelcm', 'level_pct']];
    const period = _period;
    const series = await Promise.all(cols.map(([k]) => listSamples(k, period)));
    const byTs = new Map();
    series.forEach((rows, i) => (rows || []).forEach(r => {
        const t = toMs(r.ts);
        if (!byTs.has(t)) byTs.set(t, []);
        byTs.get(t)[i] = r.value;
    }));
    if (!byTs.size) return showToast('Nessun dato da esportare in questo periodo', true);
    const lines = [...byTs].sort((a, b) => a[0] - b[0])
        .map(([t, v]) => [new Date(t).toISOString(), ...cols.map((_, i) => v[i] ?? '')].join(','));
    saveFile([['timestamp', ...cols.map(c => c[1])].join(','), ...lines].join('\n'), `idroponica_${period.id}`);
}

function saveFile(csv, name) {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }));
    a.download = `${name}_${new Date().toISOString().slice(0, 10)}.csv`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

/* ================================================================
 *  REGISTRO
 * ================================================================ */

const LOG_GROUP = { DOSING: 'dose', IRRIGATING: 'irrigation', DRAINING: 'irrigation', RECIRCULATING: 'mix',
                    MIXING: 'mix', REFILLING: 'water', ERROR: 'error' };

function logRows({ fsm, doses, refills }, state) {
    const doseAt = new Map(doses.map(d => [d.ts, d]));   // stesso ts del DOSING nel registro stati
    const rows = fsm.filter(e => LOG_GROUP[e.state]).map(e => {
        const d = doseAt.get(e.ts), kind = d?.pump && Object.keys(LOOPS).find(k => LOOPS[k].bottle === d.pump);
        const v = kind && [d[`${kind}_before`], d[`${kind}_after`]];
        const detail = !d ? '' : [d.ml != null && `${num(d.ml, 1)} ml`,
            v && v[0] != null && v[1] != null && `${LOOPS[kind].label} ${num(v[0])} → ${num(v[1])}`,
            d.source === 'manual' && 'manuale', d.ml == null && e !== fsm[1] /* sta ancora miscelando */ && 'ml non registrati'].filter(Boolean).join(', ');
        return { ts: e.ts, group: LOG_GROUP[e.state], state: e.state, q: e.state === 'ERROR' ? '' : quantityOf(d?.pump),
                 name: STATES[e.state] + (d?.pump ? ` ${PUMP_LABELS[d.pump]}` : ''),
                 len: Math.round(e.duration_min * 60), detail };
    });
    if (rows[0] && fsm[0].ts === rows[0].ts && rows[0].state === state) { rows[0].len = null; rows[0].detail = ''; }   // ancora in corso
    refills.forEach(r => rows.push({ ts: toMs(r.ts), group: 'water', q: quantityOf(r.type), name: `Bottiglia ${PUMP_LABELS[r.type]} ricaricata`, detail: '' }));
    return rows.sort((a, b) => b.ts - a.ts);
}

function renderLog() {
    const want = $('log-filter').value, since = Date.now() - 7 * DAY;
    const rows = logRows(_events, _status?.state).filter(r => r.ts > since && (!want || r.group === want));
    $('log-tbody').innerHTML = rows.map(r => `<tr${r.group === 'error' ? ' class="bad"' : ''} title="${r.state || ''}">
        <td><button class="link" data-ts="${r.ts}">${fmtTs(r.ts, true)}</button></td>
        <td data-q="${r.q}">${r.name}</td><td class="num">${r.len === null ? 'in corso' : r.len ? mmss(r.len) : ''}</td><td>${r.detail}</td></tr>`).join('')
        || '<tr><td colspan="4" class="empty">Nessun evento di questo tipo negli ultimi 7 giorni.</td></tr>';
    $('log-tbody').onclick = async (e) => {
        const ts = Number(e.target.dataset.ts);
        if (!ts) return;
        if (chartHidden()) await toggleChart();
        if (Date.now() - ts > _period.ms) {   // fuori dal grafico: si passa al periodo che lo contiene
            _period = PERIODS.find(p => Date.now() - ts < p.ms);
            setSeg('periods', b => b.dataset.id === _period.id);
            await loadControl();
        }
        setCursor(ts);
        document.querySelector('.signals').scrollIntoView({ block: 'nearest' });
    };
}

/* ================================================================
 *  ANALISI DOSI
 * ================================================================ */

let _doseDays = '30';
let _doses = [];
const _scatter = {};

/* Esito sul valore che la dose doveva correggere, contro le soglie di adesso. Le dosi
   registrate prima che il log salvasse la pompa si giudicano sul pH. */
function doseResult(d) {
    const kind = d.pump === 'nutrients' ? 'ec' : 'ph', v = d[`${kind}_after`];
    if (v == null) return ['--', ''];
    if (v > LIMITS[kind].max) return ['sopra', 'warn'];
    return v < LIMITS[kind].min ? ['sotto', 'warn'] : ['in fascia', 'ok'];
}

async function loadDoses() {
    const days = _doseDays;
    const [doses, ...eff] = await Promise.all([
        apiData(`/api/dosaggio/${days}`, []),
        apiData(`/api/liquids/efficacy/ph_down/${days}`, {}),
        apiData(`/api/liquids/efficacy/nutrients/${days}`, {}),
    ]);
    if (days !== _doseDays) return;
    _doses = doses;
    $('dose-summary').innerHTML = ['ph', 'ec'].map((kind, i) => {
        const { bottle, unit: u, label } = LOOPS[kind], e = eff[i], sign = kind === 'ph' ? -1 : 1;
        const rows = _doses.filter(d => d.pump === bottle), n = rows.length;
        const ml = rows.reduce((s, d) => s + (d.ml || 0), 0);
        const hit = rows.filter(d => doseResult(d)[1] === 'ok').length;
        const every = n > 1 ? (rows[0].ts - rows[n - 1].ts) / (n - 1) / HOUR : null;
        const per10 = e.k_per_ml == null ? '--'
            : `${signed(sign * e.k_per_ml * 10, 3)}${e.samples > 1 ? ` ± ${num(e.k_per_ml_sigma * 10, 3)}` : ''}`;
        return `<tr><td data-q="${quantityOf(bottle)}">${PUMP_LABELS[bottle]}</td><td class="num">${n}</td><td class="num">${num(ml, 0)}</td>
            <td class="num">${n ? num(ml / n, 1) : '--'}</td><td class="num">${e.delta_avg == null ? '--' : `${signed(e.delta_avg, 3)} ${u || label}`}</td>
            <td class="num">${per10}</td><td class="num">${n ? `${hit} di ${n}` : '--'}</td>
            <td class="num">${every == null ? '--' : every < 48 ? `${num(every, 1)} ore` : `${num(every / 24, 1)} giorni`}</td></tr>`;
    }).join('');
    drawScatter('ph_down', 'delta_ph', 'Δ pH');
    drawScatter('nutrients', 'delta_ec', 'Δ EC (mS/cm)');
    renderDosingTable();
}

const chartFont = () => ({ family: '"Roboto Mono", monospace', size: 12 });
const axis = (text, extra = {}) => ({ title: { display: true, text, color: token('--text-2'), font: chartFont() },
    grid: { color: token('--line') }, ticks: { color: token('--text-2'), font: chartFont() }, ...extra });

function drawScatter(pump, field, label) {
    const pts = _doses.filter(d => d.pump === pump && d.ml && d[field] != null).map(d => ({ x: d.ml, y: d[field], ts: d.ts }));
    _scatter[pump]?.destroy();
    _scatter[pump] = new Chart($(`scatter-${pump}`), {
        type: 'scatter',
        data: { datasets: [{ data: pts, backgroundColor: token(`--${quantityOf(pump)}`), pointRadius: 4, pointHoverRadius: 6 }] },
        options: { responsive: true, maintainAspectRatio: false, animation: false,
            scales: { x: axis('ml', { beginAtZero: true }), y: axis(label) },
            plugins: { legend: { display: false }, tooltip: { displayColors: false, callbacks: {
                label: (c) => `${fmtTs(c.raw.ts)}: ${num(c.raw.x, 1)} ml, ${signed(c.raw.y, 3)}` } } } },
    });
}

function renderDosingTable() {
    const want = $('dose-filter').value;
    $('dosing-tbody').innerHTML = _doses.filter(d => !want || d.pump === want).map(d => {
        const [text, cls] = doseResult(d);
        return `<tr><td>${fmtTs(d.ts)}</td><td data-q="${d.pump ? quantityOf(d.pump) : ''}">${PUMP_LABELS[d.pump] || 'non registrata'}</td><td class="num">${num(d.ml, 1)}</td>
            <td class="num">${num(d.ph_before)}</td><td class="num">${num(d.ph_after)}</td><td class="num">${signed(d.delta_ph)}</td>
            <td class="num">${num(d.ec_before)}</td><td class="num">${num(d.ec_after)}</td><td class="num">${signed(d.delta_ec)}</td>
            <td><span class="badge ${cls}">${text}</span></td><td>${d.source === 'manual' ? 'manuale' : 'automatica'}</td></tr>`;
    }).join('') || '<tr><td colspan="11" class="empty">Nessuna dose completata in questo periodo.</td></tr>';
}

/* ================================================================
 *  LIQUIDI
 * ================================================================ */

/* Card con campi da compilare: si costruiscono una volta, poi si aggiornano solo i testi
   (data-v), perché rifarle cancellerebbe quello che si sta scrivendo. `rebuild` dopo un
   salvataggio o entrando nella pagina: i campi tornano quelli del server. */
function renderCards(rootId, ids, html, values, rebuild) {
    const root = $(rootId);
    if (rebuild || !root.children.length) root.innerHTML = ids.map(html).join('');
    ids.forEach(id => {
        for (const [key, text] of Object.entries(values(id))) {
            const el = root.querySelector(`[data-card="${id}"] [data-v="${key}"]`);
            el.textContent = text;
        }
    });
}

const field = (label, name, value, step, min = 0) =>
    `<label class="field"><span>${label}</span><input type="number" step="${step}" min="${min}" data-fld="${name}" value="${value ?? ''}"></label>`;

async function loadLiquids(rebuild = false) {
    const data = await apiData('/api/liquids', null);
    if (!data) return;
    _liquids = data;
    const ids = ['ph_down', 'nutrients'];
    if (_view === 'liquidi') {
        renderCards('liquids-cards', ids, bottleHTML, bottleValues, rebuild);
        ids.forEach(id => {
            const fill = document.querySelector(`#liquids-cards [data-card="${id}"] .tank-fill`), pct = data.bottles[id].level_pct ?? 0;
            fill.style.width = `${pct}%`;
            fill.className = `tank-fill ${pct < 15 ? 'bad' : pct < 35 ? 'warn' : ''}`;
        });
        if (rebuild) $('liq-tank-volume').value = data.tank_volume_l;
        $('liq-tank-hint').textContent = data.tank_calibrated_l
            ? `Misurato: ${num(data.tank_calibrated_l, 1)} L` : 'Valore nominale: per misurarlo, riempi con un secchio graduato.';
    }
    if (_view === 'taratura') renderCards('pump-cards', ids, pumpHTML, pumpValues, rebuild);
    renderRegulators();
    renderDosePanel();
}

const SOURCES = { theoretical: 'calcolata', measured: 'misurata', empirical: 'stimata' };

function bottleValues(id) {
    const b = _liquids.bottles[id], a = b.autonomy;
    return {
        pct: `${num(b.level_pct, 1)}%`,
        ml: `${num(b.current_level_ml, 0)} di ${num(b.bottle_volume_ml, 0)} ml`,
        autonomy: a ? `${num(a.days_remaining, a.days_remaining < 10 ? 1 : 0)} giorni` : 'consumi insufficienti',
        use: a ? `${num(a.avg_ml_per_day, 1)} ml al giorno` : '--',
        conc: b.concentration_g_l_estimated != null
            ? `${num(b.concentration_g_l_estimated, 0)} g/L, ${SOURCES[b.concentration_source] || 'stimata'}` : '--',
        refill: b.last_refill_ts ? fmtTs(b.last_refill_ts) : 'mai registrata',
    };
}

function bottleHTML(id) {
    const b = _liquids.bottles[id];
    return `<section class="panel" data-card="${id}" data-q="${quantityOf(id)}">
        <div class="panel-head"><h2>${PUMP_LABELS[id]}</h2><span class="hint">${esc(b.product)}</span></div>
        <p class="tank-read"><b data-v="pct"></b> <span data-v="ml"></span></p>
        <div class="tank" aria-hidden="true"><div class="tank-fill"></div></div>
        <dl class="rows">
            <div><dt>Autonomia</dt><dd data-v="autonomy"></dd></div>
            <div><dt>Consumo medio</dt><dd data-v="use"></dd></div>
            <div><dt>Concentrazione</dt><dd data-v="conc"></dd></div>
            <div><dt>Ultima ricarica</dt><dd data-v="refill"></dd></div>
        </dl>
        <button class="btn btn-save" onclick="recordRefill(this)">Bottiglia ricaricata, è piena</button>
        <details>
            <summary>Composizione e livello</summary>
            <div class="fields">
                ${field('Volume bottiglia (ml)', 'bottle_volume_ml', b.bottle_volume_ml, 1)}
                ${field('Livello attuale (ml)', 'current_level_ml', Math.round(b.current_level_ml ?? 0), 1)}
                ${field('Prodotto puro', 'pure_amount', b.pure_amount, 0.1)}
                <label class="field"><span>Unità</span><select data-fld="pure_unit" data-was="${b.pure_unit}">
                    ${['ml', 'g', 'cc', 'misurini'].map(u => `<option${b.pure_unit === u ? ' selected' : ''}>${u}</option>`).join('')}</select></label>
                ${field('Acqua aggiunta (ml)', 'water_added_ml', b.water_added_ml, 1)}
                ${field('Densità dei liquidi (g/ml)', 'density_g_ml', b.density_g_ml, 0.001)}
                ${field('Peso di un misurino (g)', 'scoop_grams', b.scoop_grams, 0.01)}
            </div>
            <button class="btn btn-save" onclick="saveBottleConfig(this)">Salva composizione</button>
        </details>
    </section>`;
}

/* Campi cambiati della card del pulsante, come query string (il brick non passa il corpo JSON).
   Solo quelli cambiati: il livello è di quando si è aperta la pagina, e rimandarlo cancellava le
   dosi fatte da allora; la portata rimandata uguale risultava "calibrata". */
function changedFields(card) {
    const params = new URLSearchParams();
    card.querySelectorAll('[data-fld]').forEach(el => {
        if (el.value !== '' && el.value !== (el.dataset.was ?? el.defaultValue)) params.append(el.dataset.fld, el.value);
    });
    return params;
}

async function saveBottleConfig(btn) {
    const card = btn.closest('[data-card]');
    if (await apiSave(`/api/liquids/config/${card.dataset.card}?${changedFields(card)}`, 'POST')) {
        await loadLiquids(true);
        showToast('Bottiglia salvata');
    }
}

async function recordRefill(btn) {
    const card = btn.closest('[data-card]'), id = card.dataset.card;
    if (!confirm(`${PUMP_LABELS[id]}: il livello torna al volume pieno della bottiglia. Confermi la ricarica?`)) return;
    if (await apiSave(`/api/liquids/refill/${id}?${changedFields(card)}`, 'POST')) {
        await loadLiquidsView(true);
        showToast('Ricarica registrata');
    }
}

async function saveTankVolume() {
    const v = parseFloat($('liq-tank-volume').value);
    if (!(v > 0)) return showToast('Volume non valido', true);
    if (await apiSave(`/api/liquids/tank?volume_l=${v}`)) {
        await loadLiquids(true);
        showToast('Volume salvato');
    }
}

const _consumption = {};
async function loadLiquidsView(rebuild) {
    loadLiquids(rebuild);
    const ids = ['ph_down', 'nutrients'];
    const [refills, ...series] = await Promise.all([
        apiData('/api/refills/30', []), ...ids.map(id => apiData(`/api/liquids/consumption/${id}/30`, null))]);
    $('refill-tbody').innerHTML = refills.map(r => `<tr><td>${fmtTs(r.ts)}</td><td data-q="${quantityOf(r.type)}">${PUMP_LABELS[r.type]}</td></tr>`).join('')
        || '<tr><td colspan="2" class="empty">Nessuna ricarica registrata negli ultimi 30 giorni.</td></tr>';
    const notes = [];
    series.forEach((d, i) => {
        if (!d) return;
        drawConsumption(ids[i], d);
        const label = PUMP_LABELS[ids[i]];
        if (d.anomaly?.anomaly) notes.push(`${label}: consumo anomalo, oggi ${num(d.anomaly.today_ml, 1)} ml contro una media di ${num(d.anomaly.mu_baseline, 1)}. Controlla sonde e perdite.`);
        if (d.autonomy?.days_remaining < 3) notes.push(`${label}: restano circa ${num(d.autonomy.days_remaining, 1)} giorni, ricarica a breve.`);
    });
    $('consumption-alerts').innerHTML = notes.map(n => `<p class="why">${n}</p>`).join('');
}

function drawConsumption(id, data) {
    const day = (ts) => `${pad2(new Date(ts).getDate())}/${pad2(new Date(ts).getMonth() + 1)}`;
    const last = data.history.length ? data.history[data.history.length - 1].ts : Date.now();
    const pts = [...data.history.map(h => ({ x: day(h.ts), y: h.ml })),
                 ...data.forecast.map(f => ({ x: day(toMs(last) + f.day_offset * DAY), y: f.ml, range: `, tra ${num(f.ml_low, 0)} e ${num(f.ml_high, 0)}` }))];
    _consumption[id]?.destroy();
    _consumption[id] = new Chart($(`cons-chart-${id}`), {
        type: 'bar',
        // Previsione: solo contorno
        data: { labels: pts.map(p => p.x), datasets: [{ data: pts.map(p => p.y), borderColor: token(`--${quantityOf(id)}`), borderWidth: 1,
            backgroundColor: pts.map(p => p.range ? 'transparent' : token(`--${quantityOf(id)}`)) }] },
        options: { responsive: true, maintainAspectRatio: false, animation: false,
            scales: { x: { grid: { display: false }, ticks: { color: token('--text-2'), font: chartFont(), maxRotation: 0, autoSkipPadding: 12 } },
                      y: axis('ml al giorno', { beginAtZero: true }) },
            plugins: { legend: { display: false }, tooltip: { displayColors: false, callbacks: {
                label: (c) => `${pts[c.dataIndex].range ? 'previsti ' : ''}${num(c.raw, 1)} ml${pts[c.dataIndex].range || ''}` } } } },
    });
}

/* ================================================================
 *  TARATURA: portata delle pompe
 * ================================================================ */

function pumpValues(id) {
    const b = _liquids.bottles[id];
    return { flow: `${num(b.pump_flow_ml_min)} ml/min`, source: b.pump_flow_source === 'calibrated' ? 'misurata' : 'di fabbrica, da misurare' };
}

function pumpHTML(id) {
    return `<section class="panel" data-card="${id}" data-q="${quantityOf(id)}">
        <div class="panel-head"><h2>Pompa ${PUMP_LABELS[id]}</h2><span class="hint" data-v="source"></span></div>
        <p class="tank-read"><b data-v="flow"></b></p>
        <p class="hint">Metti un cilindro graduato sotto il tubo, avvia la prova e scrivi quanti ml sono usciti.</p>
        <div class="btns">${[5, 10, 30].map(s => `<button class="btn" onclick="pumpTest('${id}', ${s})">Prova ${s} s</button>`).join('')}</div>
        <p class="hint" id="calib-${id}-status" role="status"></p>
        <div class="calib" id="calib-${id}" hidden>
            <label class="field"><span>ml raccolti</span><input type="number" step="0.1" min="0" id="calib-${id}-ml"></label>
            <button class="btn btn-save" onclick="submitPumpCalib('${id}')">Salva portata</button>
            <button class="btn" onclick="cancelPumpCalib('${id}')">Annulla</button>
        </div>
        <details>
            <summary>Scrivi la portata a mano</summary>
            <div class="fields">${field('Portata (ml/min)', 'pump_flow_ml_min', _liquids.bottles[id].pump_flow_ml_min, 0.01)}</div>
            <button class="btn btn-save" onclick="saveBottleConfig(this)">Salva portata</button>
        </details>
    </section>`;
}

let _calibTest = null;   // {bid, timer} della prova in corso

// Cerca l'elemento a ogni scrittura: durante la prova la card può essere rifatta.
function setCalibStatus(bid, text, cls = '') {
    const el = $(`calib-${bid}-status`);
    if (el) { el.textContent = text; el.className = `hint ${cls}`; }
}

async function pumpTest(bid, sec) {
    cancelPumpCalib(bid);   // i ml di una prova precedente non valgono per questa
    setCalibStatus(bid, `Pompa accesa per ${sec} s.`);
    try {
        const data = await api(`/api/pump_test/${bid}/${sec}`, 'POST');
        if (data.status !== 'ok') return setCalibStatus(bid, `Prova rifiutata: ${data.message}`, 'bad');
        const timer = setTimeout(() => {
            _calibTest = null;
            setCalibStatus(bid, `Prova di ${sec} s finita: scrivi i ml raccolti.`);
            const el = $(`calib-${bid}`);
            if (el) { el.hidden = false; el.dataset.duration = sec; }
        }, (sec + 1) * 1000);
        _calibTest = { bid, timer };
    } catch (e) {
        setCalibStatus(bid, `Errore di connessione: ${e.message}`, 'bad');
    }
}

async function submitPumpCalib(bid) {
    const ml = parseFloat($(`calib-${bid}-ml`).value);
    if (!(ml > 0)) return showToast('Scrivi i ml raccolti (più di 0)', true);
    if (await apiSave(`/api/liquids/pump_calibrate/${bid}/${$(`calib-${bid}`).dataset.duration}/${ml}`, 'POST')) {
        await loadLiquids(true);
        showToast('Portata salvata');
    }
}

function cancelPumpCalib(bid) {
    const el = $(`calib-${bid}`);
    if (!el) return;
    el.hidden = true;
    $(`calib-${bid}-ml`).value = '';
    setCalibStatus(bid, '');
}

/* ================================================================
 *  TARATURA: PID
 * ================================================================ */

async function loadPid(rebuild = false) {
    const data = await apiData('/api/pid/status', {});
    if (data.status !== 'ok') return;
    _pid = data.pid;
    renderPidCards(rebuild);
    renderRegulators();
}

function pidValues(kind) {
    const { params, raw_params: raw, state: st } = _pid[kind], u = LOOPS[kind].unit;
    return {
        state: st.in_lockout ? 'in blocco' : st.ineffective_count > 0 ? `${st.ineffective_count} dosi senza effetto`
             : st.noisy_count > 0 ? `lettura rumorosa (${st.noisy_count})` : 'regolare',
        setpoint: `${num(_pid.setpoints[kind])} ${u}`,
        err: num(st.last_error, 3), u: unit(st.last_u_ml, 2, 'ml'), integral: num(st.integral, 3),
        hourly: `${num(st.hourly_dispensed_ml, 1)} di ${num(params.dose_max_per_hour_ml, 0)} ml`,
        sigma: num(st.last_sigma, 3),
        effective: raw.kp === params.kp ? '' : `In uso, dimezzati: Kp ${num(params.kp)}, Ki ${num(params.ki, 3)}, dose massima ${num(params.dose_max_per_cycle_ml, 1)} ml.`,
    };
}

function renderPidCards(rebuild) {
    if (_view !== 'taratura' || !_pid) return;
    $('pid-master-badge').textContent = _pid.enabled ? 'PID attivo' : 'PID spento, dose a tempo';
    $('pid-master-badge').className = `badge ${_pid.enabled ? 'ok' : 'warn'}`;
    $('pid-enabled-cb').checked = !!_pid.enabled;
    $('pid-ultra-cb').checked = !!_pid.ultra_conservative;
    renderCards('pid-cards', ['ph', 'ec'], pidHTML, pidValues, rebuild);
}

function pidHTML(kind) {
    const raw = _pid[kind].raw_params, { label, unit: u } = LOOPS[kind];
    return `<section class="panel" data-card="${kind}" data-q="${kind}">
        <div class="panel-head"><h2>Regolatore ${label}</h2><span class="hint" data-v="state"></span></div>
        <dl class="rows two">
            <div><dt>Obiettivo</dt><dd data-v="setpoint"></dd></div>
            <div><dt>Ultimo scarto</dt><dd data-v="err"></dd></div>
            <div><dt>Ultima dose calcolata</dt><dd data-v="u"></dd></div>
            <div><dt>Integrale</dt><dd data-v="integral"></dd></div>
            <div><dt>Dosati in un'ora</dt><dd data-v="hourly"></dd></div>
            <div><dt>Rumore della lettura (σ)</dt><dd data-v="sigma"></dd></div>
        </dl>
        <div class="fields">
            ${field('Kp', 'kp', raw.kp, 0.01)}
            ${field('Ki', 'ki', raw.ki, 0.001)}
            ${field('Kd', 'kd', raw.kd, 0.01)}
            ${field(`Zona morta${u && ` (${u})`}`, 'deadband', raw.deadband, 0.01)}
            ${field('Dose massima per ciclo (ml)', 'dose_max_per_cycle_ml', raw.dose_max_per_cycle_ml, 0.1)}
            ${field("Dose massima in un'ora (ml)", 'dose_max_per_hour_ml', raw.dose_max_per_hour_ml, 0.5)}
            ${field('Dose minima (s)', 'dose_min_sec', raw.dose_min_sec, 1, 1)}
            ${field('Dose massima (s)', 'dose_max_sec', raw.dose_max_sec, 1, 1)}
        </div>
        <p class="hint" data-v="effective"></p>
        <button class="btn btn-save" onclick="savePidParams('${kind}')">Salva regolatore ${label}</button>
    </section>`;
}

/* I parametri vanno in query string; quelli di un regolatore col prefisso: ph_kp, ec_ki... */
async function postPidConfig(params) {
    const ok = await apiSave(`/api/pid/config?${new URLSearchParams(params)}`, 'POST');
    await loadPid(!!ok);   // se rifiutato rimette le spunte com'erano
    if (ok) showToast('Regolatore salvato');
}

async function togglePidEnabled() {
    const on = $('pid-enabled-cb').checked;
    if (on && !confirm('Con il PID attivo la dose è calcolata dalla portata delle pompe.\n\nHai misurato la portata di entrambe (qui sotto)?')) {
        $('pid-enabled-cb').checked = false;
        return;
    }
    postPidConfig({ pid_enabled: on });
}

const toggleUltraConservative = () => postPidConfig({ ultra_conservative: $('pid-ultra-cb').checked });

function savePidParams(kind) {
    const params = {};
    document.querySelectorAll(`#pid-cards [data-card="${kind}"] [data-fld]`).forEach(el => {
        if (el.value !== '') params[`${kind}_${el.dataset.fld}`] = parseFloat(el.value);
    });
    postPidConfig(params);
}

async function resetPidLockouts() {
    if (await apiSave('/api/pid/reset')) {
        await loadPid();
        reconcile();
        showToast('Blocchi tolti');
    }
}

/* ================================================================
 *  CONFIGURAZIONE
 * ================================================================ */

/* gruppo → [nome, {parametro del server: [campo, valore da system_status]}] */
const CONFIG = {
    thresholds: ['Soglie', {
        ph_min: ['cfg-ph-min', s => s.thresholds.ph_min],
        ph_max: ['cfg-ph-max', s => s.thresholds.ph_max],
        ec_min: ['cfg-ec-min', s => s.thresholds.ec_min],
        ec_max: ['cfg-ec-max', s => s.thresholds.ec_max],
        sensor_interval: ['cfg-interval', s => s.sensor_interval],
    }],
    timings: ['Durate', {
        irrigation_sec: ['cfg-irrigation-sec', s => s.timings.irrigation_sec],
        drain_wait_sec: ['cfg-drain-wait-sec', s => s.timings.drain_wait_sec],
        recirculation_sec: ['cfg-recirculation-sec', s => s.timings.recirculation_sec],
        dosing_sec: ['cfg-dosing-sec', s => s.timings.dosing_sec],
        mixing_sec: ['cfg-mixing-sec', s => s.timings.mixing_sec],
        refill_timeout_sec: ['cfg-refill-timeout-sec', s => s.timings.refill_timeout_sec],
        water_off: ['cfg-water-off', s => s.refill.water_off],
    }],
    ec_cal: ['Taratura EC', {
        ec_cal_v0: ['cfg-ec-cal-v0', s => s.ec_calibration.voltage_zero],
        ec_cal_vref: ['cfg-ec-cal-vref', s => s.ec_calibration.voltage_ref],
        ec_cal_ref_ms: ['cfg-ec-cal-ref', s => s.ec_calibration.ec_ref_ms],
        ec_cal_tcoef: ['cfg-ec-cal-tcoef', s => s.ec_calibration.temp_coeff],
    }],
    level: ['Livello vasca', {
        level_enabled: ['cfg-level-enabled', s => s.level_sensor.enabled],
        refill_distance_cm: ['cfg-refill-distance', s => s.level_sensor.refill_distance_cm],
        full_distance_cm: ['cfg-full-distance', s => s.level_sensor.full_distance_cm],
        tank_empty_cm: ['cfg-tank-empty', s => s.level_sensor.tank_empty_cm],
        tank_full_cm: ['cfg-tank-full', s => s.level_sensor.tank_full_cm],
        level_median_samples: ['cfg-level-median', s => s.level_sensor.median_samples],
    }],
};

/* Entrando nella pagina o dopo un salvataggio, mai dal giro dei 7 s. Dopo un salvataggio solo
   il gruppo salvato: gli altri possono avere modifiche a metà. */
async function fillConfig(groups = [...Object.keys(CONFIG), 'schedule']) {
    await reconcile();
    if (!_status) return;
    groups.forEach(g => Object.values(CONFIG[g]?.[1] || {}).forEach(([id, get]) => {
        const el = $(id), v = get(_status);
        if (el.type === 'checkbox') el.checked = !!v; else el.value = v ?? '';
    }));
    $('cfg-low-max').textContent = _status.refill.low_max_hours;
    if (groups.includes('schedule')) renderSchedule(_status.watering_hours);
}

/* Un campo vuoto per il server vuol dire "non cambiare". */
async function saveConfig(group) {
    const [label, fields] = CONFIG[group];
    postConfig(group, label, Object.fromEntries(Object.entries(fields).map(([param, [id]]) =>
        [param, $(id).type === 'checkbox' ? Number($(id).checked) : $(id).value])));
}

async function postConfig(group, label, params) {
    if (!await apiSave(`/api/config/update?${new URLSearchParams(params)}`)) return;
    showToast(`${label}: salvato`);
    fillConfig([group]);
}

function renderSchedule(active) {
    $('schedule-hours').innerHTML = Array.from({ length: 24 }, (_, h) =>
        `<button data-h="${h}" aria-pressed="${active.includes(h)}" aria-label="Irrigazione alle ${h}">${pad2(h)}</button>`).join('');
    $('schedule-hours').onclick = (e) => {
        const b = e.target.closest('button');
        if (b) b.setAttribute('aria-pressed', b.getAttribute('aria-pressed') !== 'true');
    };
}

function saveSchedule() {
    const hours = [...document.querySelectorAll('#schedule-hours [aria-pressed="true"]')].map(b => b.dataset.h).join(',');
    postConfig('schedule', 'Orari', { watering_hours: hours || '-' });   // '-' = nessuna ora
}

/* ---------- Prova delle pompe ---------- */

let _pumpTestTimer = null;   // prova in corso: una alla volta, come sul server

function buildPumpTest() {
    $('test-durations').innerHTML = [5, 10, 30].map(s => `<button data-v="${s}" aria-pressed="${s === 5}">${s} s</button>`).join('');
    bindSeg('test-durations');
    $('pump-test-list').innerHTML = Object.entries(PUMP_LABELS).map(([p, label]) => `<div class="ptest">
        <span>${label}</span><span class="hint" id="ptest-${p}">spenta</span>
        <button class="btn" data-pump="${p}" onclick="runPumpTest('${p}')">Prova</button></div>`).join('');
}

function setPumpTestButtons() {
    const why = _pumpTestTimer ? 'Prova in corso' : _status?.state !== 'IDLE' ? 'Solo a riposo' : '';
    document.querySelectorAll('#pump-test-list button').forEach(b => { b.disabled = !!why; b.title = why; });
}

async function runPumpTest(pump) {
    const label = PUMP_LABELS[pump], say = (text) => { $('ptest-status').textContent = `${label}: ${text}`; };
    // Le dosatrici mandano acido e nutrienti veri: in vasca, se il tubo è lì.
    if ((pump === 'ph_down' || pump === 'nutrients') &&
        !confirm(`${label}: il liquido esce davvero dalla bottiglia (in vasca, o nel cilindro se l'hai messo sotto il tubo). Continuare?`)) return;
    try {
        const data = await api(`/api/pump_test/${pump}/${segValue('test-durations')}`, 'POST');
        if (data.status !== 'ok') return say(data.message);
        say(`accesa per ${data.duration} s.`);
        _pumpTestTimer = setTimeout(() => endPumpTest(`${label}: prova di ${data.duration} s finita.`), (data.duration + 1) * 1000);
        setPumpTestButtons();
    } catch (e) {
        say(`errore di connessione (${e.message})`);
    }
}

function endPumpTest(msg) {
    if (!_pumpTestTimer) return;
    clearTimeout(_pumpTestTimer);
    _pumpTestTimer = null;
    setPumpTestButtons();
    $('ptest-status').textContent = msg;
}

/* ---------- Esportazione completa ---------- */

async function exportFullCSV() {
    const btn = $('export-btn'), days = segValue('export-days');
    btn.disabled = true;
    btn.textContent = 'Preparo il file…';
    try {
        const resp = await fetch(`/api/export_csv/${days}/${segValue('export-aggr')}`);
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        let csv = await resp.text();
        if (csv.startsWith('"')) csv = JSON.parse(csv);   // il brick serializza la stringa come JSON
        if (csv.startsWith('error,')) throw new Error(csv.slice(6));
        saveFile(csv, `idroponica_completo_${days}g`);
    } catch (e) {
        showToast(`Esportazione non riuscita: ${e.message}`, true);
    }
    btn.disabled = false;
    btn.textContent = 'Scarica CSV';
}

/* ================================================================
 *  AVVISI BREVI E TEMA
 * ================================================================ */

let _toastTimer = null;
function showToast(msg, isError = false) {
    let t = $('toast');
    if (!t) {
        t = Object.assign(document.createElement('div'), { id: 'toast' });
        t.setAttribute('role', 'status');
        document.body.append(t);
    }
    t.textContent = msg;
    t.className = `toast show${isError ? ' bad' : ''}`;
    clearTimeout(_toastTimer);
    _toastTimer = setTimeout(() => t.classList.remove('show'), isError ? 6000 : 2500);
}

function applyTheme(theme) {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem('hydro-theme', theme);
    $('theme-toggle').textContent = theme === 'dark' ? 'Chiaro' : 'Scuro';
    $('theme-toggle').title = `Passa al tema ${theme === 'dark' ? 'chiaro' : 'scuro'}`;
}

function toggleTheme() {
    applyTheme(document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark');
    VIEWS[_view].refresh?.();   // i grafici prendono i colori quando si disegnano
}
