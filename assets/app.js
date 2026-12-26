/* ================================================================
 *  MyHydroponic — Web UI  (app.js)
 *  Registry-driven: sensors, tabs, charts, KPI, dosaggi, CSV export
 * ================================================================ */

const socket = io(`http://${window.location.host}`);

/* ---------- SENSOR REGISTRY ---------- */
const SENSORS = {
    temp:  { resource: 'temp_c',   wsEvent: 'temp_c',   label: 'Temp soluzione (\u00b0C)', unit: '\u00b0C',    color: '#ff9800', fill: 'rgba(255,152,0,0.12)' },
    ec:    { resource: 'ec_ms',    wsEvent: 'ec_ms',     label: 'EC (mS/cm)',          unit: 'mS/cm', color: '#00bcd4', fill: 'rgba(0,188,212,0.10)' },
    ph:    { resource: 'ph_value', wsEvent: 'ph_value',  label: 'pH',                  unit: '',      color: '#4caf50', fill: 'rgba(76,175,80,0.10)' },
    phmv:  { resource: 'ph_mv',    wsEvent: 'ph_mv',     label: 'pH (mV)',             unit: 'mV',    color: '#f44336', fill: 'rgba(244,67,54,0.10)' },
    // Livello vasca continuo (sensore ultrasuoni): mostra il riempimento %.
    // L'evento socket `level_cm` porta {value: cm, pct, valid, ts}: il transform
    // seleziona la % e scarta le letture non valide (sensore assente/timeout).
    levelcm: { resource: 'level_pct', wsEvent: 'level_cm', label: 'Livello vasca', unit: '%', color: '#26a69a', fill: 'rgba(38,166,154,0.10)',
               transform: (msg) => (msg && msg.valid && msg.pct != null ? { value: msg.pct, ts: msg.ts } : null) },
    // Galleggiante: indicatore binario di sicurezza (OK/LOW).
    level: { resource: 'float_ok', wsEvent: 'float_ok',  label: 'Galleggiante',        unit: '',      color: '#ab47bc', fill: 'rgba(171,71,188,0.10)' },
};

// pH ed EC affiancati in alto; sotto la griglia a 2 colonne mette pH mV sotto
// pH e la temperatura sotto EC (l'ordine qui è l'ordine di riempimento).
const TOP_ROW_SENSORS    = ['ph', 'ec'];
const BOTTOM_ROW_SENSORS = ['phmv', 'temp', 'levelcm', 'level'];
const KPI_SENSORS        = ['temp', 'ec', 'ph', 'levelcm', 'level'];

/* ---------- RANGE BANDS (chartjs-plugin-annotation) ---------- */
const RANGE_BANDS = {
    ph:   { min: 5.5, max: 6.5, color: 'rgba(76,175,80,0.13)' },
    ec:   { min: 1.0, max: 2.0, color: 'rgba(0,188,212,0.13)' },
    temp: { min: 18,  max: 26,  color: 'rgba(255,152,0,0.13)' },
};

/* ---------- KPI ALERT THRESHOLDS ---------- */
const KPI_ALERTS = {
    ph:   { min: 5.5, max: 6.5 },
    ec:   { min: 1.0, max: 2.0 },
    temp: { min: 18,  max: 26  },
    levelcm: { min: 25, max: 1000 },   // riempimento basso → evidenzia (refill imminente)
};

/* ---------- PUMP NAMES ---------- */
const PUMP_NAMES = ['irrigation', 'ph_down', 'nutrients', 'recirculation', 'refill'];
// Stesse etichette della barra pompe in index.html
const PUMP_LABELS = { irrigation: 'Irrigazione', ph_down: 'pH Down', nutrients: 'Nutrienti',
                      recirculation: 'Ricircolo', refill: 'Refill' };

/* ---------- TAB CONFIG ---------- */
const TABS = [
    { id: '1y',  label: '1 year', start: '-365d', aggr: '1d',  maxPts: 400, showMin: false, showSec: false },
    { id: '1m',  label: '1 month', start: '-30d',  aggr: '6h',  maxPts: 200, showMin: false, showSec: false },
    { id: '14d', label: '14 days',  start: '-14d',  aggr: '2h',  maxPts: 200, showMin: false, showSec: false },
    { id: '7d',  label: '7 days',   start: '-7d',   aggr: '1h',  maxPts: 200, showMin: false, showSec: false },
    { id: '1d',  label: '1 day',    start: '-1d',   aggr: '1h',  maxPts: 24,  showMin: true,  showSec: false },
    { id: '1h',  label: '1 hour',    start: '-1h',   aggr: '5m',  maxPts: 12,  showMin: true,  showSec: true  },
    { id: 'live',     label: 'Live',     isLive: true },
    { id: 'dosaggi',  label: 'Dosing',  isDosaggi: true },
    { id: 'settings', label: 'System',  isSettings: true },
];
let _lastPeriodTab = TABS.find(t => t.id === '1d');  // periodo aperto da "Grafici" (telefono)

/* ---------- FSM STATE MAP ----------
   Color is intentionally absent here: state styling lives in style.css
   via the .state-badge.state-<NAME> selectors, sourced from the
   four semantic tokens (--state-neutral / accent / warn / danger).
   Keeping the JS out of the color decision prevents the two layers
   from drifting (the prior code had REFILLING declared in two places
   with different hexes). */
const FSM_STATES = {
    0: { name: 'IDLE'          },
    1: { name: 'REFILLING'     },
    2: { name: 'IRRIGATING'    },
    3: { name: 'DOSING'        },
    4: { name: 'MIXING'        },
    5: { name: 'RECIRCULATING' },
    6: { name: 'ERROR'         },
    7: { name: 'DRAINING'      },
};

/* Reverse lookup: state name → FSM_STATES entry */
const FSM_STATES_BY_NAME = {};
Object.values(FSM_STATES).forEach(v => { FSM_STATES_BY_NAME[v.name] = v; });

/* ---------- CHART STORE ---------- */
// charts[tabId][sensorKey] = { canvas, chart, data }
const charts = {};

/* ---------- KPI STATE ---------- */
// seenAt: Date.now() all'arrivo del valore (orologio del browser, non il ts della
// board: i due orologi possono differire).
const kpiState = {};
KPI_SENSORS.forEach(k => { kpiState[k] = { current: null, prev: null, history: [], seenAt: null }; });
let _sensorInterval = 30;   // s, da system_status: soglia "dato vecchio" sulle KPI

/* ---------- STATE TIMER ---------- */
let _stateStartTs    = null;   // Date.now() al momento dell'ingresso nello stato
let _stateDurSec     = null;   // durata totale (null = nessun timer)
let _stateTimerIval  = null;   // handle setInterval

/* ---------- FSM HISTORY REAL-TIME TRACKING ---------- */
// Traccia lo stato precedente per calcolare la durata quando arriva il prossimo state_changed
let _fsmPrevState    = null;   // nome stato precedente (string)
let _fsmPrevTs       = null;   // timestamp (ms) ingresso nello stato precedente

const STATE_COLORS = {
    IDLE: '#2ecc71', IRRIGATING: '#3498db', DRAINING: '#f39c12',
    RECIRCULATING: '#9b59b6', REFILLING: '#1abc9c',
    DOSING: '#e67e22', MIXING: '#f39c12', ERROR: '#e74c3c',
};

function initStateTimer(state, durationSec, elapsedSec) {
    _stateDurSec    = durationSec || null;
    _stateStartTs   = (durationSec != null) ? Date.now() - (elapsedSec || 0) * 1000 : null;
    if (_stateTimerIval) { clearInterval(_stateTimerIval); _stateTimerIval = null; }
    _tickStateTimer(state);
    if (_stateDurSec != null) {
        _stateTimerIval = setInterval(() => _tickStateTimer(state), 1000);
    }
}

function _tickStateTimer(state) {
    const timerEl = document.getElementById('state-timer');
    const barEl   = document.getElementById('state-progress-bar');
    const wrapEl  = document.getElementById('state-progress-wrap');
    if (!timerEl) return;

    if (_stateDurSec == null || _stateStartTs == null) {
        timerEl.textContent = '';
        timerEl.className   = 'state-timer';
        if (wrapEl) wrapEl.style.display = 'none';
        return;
    }

    const elapsed   = (Date.now() - _stateStartTs) / 1000;
    const remaining = Math.max(0, _stateDurSec - elapsed);
    const progress  = Math.min(1, elapsed / _stateDurSec);

    // Testo countdown
    if (remaining >= 60) {
        const m = Math.floor(remaining / 60);
        const s = Math.floor(remaining % 60);
        timerEl.textContent = `${m}m ${String(s).padStart(2,'0')}s`;
    } else {
        timerEl.textContent = `${Math.ceil(remaining)}s`;
    }
    timerEl.className = 'state-timer' + (remaining < 10 ? ' urgent' : '');

    // Barra progresso
    const color = STATE_COLORS[state] || 'var(--text-muted)';
    if (wrapEl) wrapEl.style.display = 'block';
    if (barEl)  { barEl.style.width = `${progress * 100}%`; barEl.style.background = color; }
}

let liveCircleTimeout = null;
let errorContainer;

/* ================================================================
 *  DOM GENERATION
 * ================================================================ */

document.addEventListener('DOMContentLoaded', () => {
    errorContainer = document.getElementById('error-container');
    initTheme();
    buildKPICards();
    buildTabs();
    buildTabContents();
    bindPumpTest();
    initSocketIO();
    initSystemInfo();
    prefetchCurrentSensors();   // popola le KPI subito, senza aspettare il primo Socket.IO
    prefillLiveCharts();
});

/**
 * pH ed EC partono con l'ultima ora: all'apertura il grafico Live diceva
 * "No data" fino alla prima lettura (fino a un intervallo intero), e su
 * telefono è la prima cosa a schermo. Se una lettura arriva prima, non si tocca.
 */
function prefillLiveCharts() {
    TOP_ROW_SENSORS.forEach(async key => {
        const rows = await listSamples(SENSORS[key].resource, '-1h', '5m');
        const obj = charts.live[key];
        if (rows && !obj.ts?.length) renderChartData(obj, rows.filter(r => r.value != null), undefined, true, true);
    });
}

/**
 * Legge i sensori correnti via REST al caricamento della pagina.
 * Evita che le KPI card restino a '--' per un intero ciclo (fino a 30s).
 */
async function prefetchCurrentSensors() {
    try {
        const resp = await fetch(`http://${window.location.host}/api/current_sensors`);
        if (!resp.ok) return;
        const d = await resp.json();
        if (d.status !== 'ok') return;
        const now = Date.now();
        // Inietta i valori come se fossero arrivati via Socket.IO
        if (d.temp  != null) updateKPI('temp',  { value: d.temp,  ts: now });
        if (d.ec    != null) updateKPI('ec',    { value: d.ec,    ts: now });
        if (d.ph    != null) updateKPI('ph',    { value: d.ph,    ts: now });
        if (d.level != null) updateKPI('level', { value: d.level ? 1 : 0, ts: now });
        if (d.level_pct != null) updateKPI('levelcm', { value: d.level_pct, ts: now });
        // Aggiorna badge stato FSM
        const el = document.getElementById('system-status');
        if (el && d.fsm_state) { el.textContent = d.fsm_state; el.className = 'status-value ' + d.fsm_state; }
    } catch (_) { /* silenzioso: se fallisce arriva comunque via Socket.IO */ }
}

/* ---------- KPI CARDS ---------- */
function buildKPICards() {
    const row = document.getElementById('kpi-row');
    KPI_SENSORS.forEach(key => {
        const s = SENSORS[key];
        const card = document.createElement('div');
        card.id = `kpi-${key}`;
        if (key === 'level') {
            // FIX 04 — stato binario (galleggiante): pill con LED + testo,
            // niente valore gigante che finge di essere una misura
            card.className = 'kpi-card kpi-card-bool';
            card.innerHTML = `
                <div class="kpi-label">${s.label}</div>
                <div class="kpi-value-row">
                    <span class="kpi-bool-pill" id="kpi-${key}-pill"><span class="pump-led"></span><span id="kpi-${key}-value">--</span></span>
                </div>
                <div class="kpi-range" id="kpi-${key}-range">sicurezza livello minimo</div>
                <div class="kpi-age" id="kpi-${key}-age"></div>
            `;
        } else {
            card.className = 'kpi-card';
            card.innerHTML = `
                <div class="kpi-label">${s.label}</div>
                <div class="kpi-value-row">
                    <span class="kpi-value" id="kpi-${key}-value">--</span>
                    <span class="kpi-unit">${s.unit}</span>
                    <span class="kpi-trend" id="kpi-${key}-trend"></span>
                </div>
                <div class="kpi-range" id="kpi-${key}-range">min -- / max --</div>
                <div class="kpi-age" id="kpi-${key}-age"></div>
            `;
        }
        row.appendChild(card);
    });
}

/* ---------- TAB BUTTONS ---------- */
function buildTabs() {
    const bar = document.getElementById('tabs-bar');
    TABS.forEach(tab => {
        // FIX 10 — divisore tra gli intervalli temporali e le viste funzionali
        if (tab.isDosaggi) {
            // Solo telefono (CSS): i periodi stanno sotto un'unica voce
            const graphs = document.createElement('button');
            graphs.className = 'tab tab-graph';
            graphs.textContent = 'Grafici';
            graphs.addEventListener('click', () => switchTab(_lastPeriodTab));
            bar.appendChild(graphs);
            const div = document.createElement('div');
            div.className = 'tabs-divider';
            bar.appendChild(div);
        }
        const btn = document.createElement('button');
        btn.dataset.tab = tab.id;
        if (tab.isLive) {
            btn.className = 'tab-with-circle tab active';
            btn.innerHTML = `<span id="live-circle"></span>${tab.label}`;
        } else {
            btn.className = tab.start ? 'tab tab-period' : 'tab';
            btn.textContent = tab.label;
        }
        btn.addEventListener('click', () => switchTab(tab));
        bar.appendChild(btn);
    });
}

function switchTab(tab) {
    document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
    document.querySelectorAll('.tab-content').forEach(tc => tc.classList.remove('active'));
    document.querySelector(`.tab[data-tab="${tab.id}"]`).classList.add('active');
    document.getElementById(`tab-${tab.id}`).classList.add('active');

    // Su telefono decide cosa resta a schermo (style.css); la barra è fissa,
    // quindi ogni vista riparte dall'alto.
    document.body.dataset.view = tab.isLive ? 'live' : tab.isDosaggi ? 'dosing' : tab.isSettings ? 'system' : 'charts';
    if (tab.start) _lastPeriodTab = tab;
    if (matchMedia('(max-width: 600px), (max-height: 480px) and (orientation: landscape)').matches) window.scrollTo(0, 0);

    // Stop dose refresh when leaving dosaggi tab
    stopDoseRefresh();

    // Chart.js rilegge la taglia del contenitore solo su resize(): update()
    // no. Un tab nascosto durante una rotazione restava alla taglia vecchia
    // (canvas stirato e sfocato). resize() qui vale per Live e per gli
    // storici; il flush dei ridisegni rimandati segue subito dopo.
    Object.values(charts[tab.id] || {}).forEach(o => {
        if (!o.chart) return;
        o.chart.resize();
        if (o._pendingUpdate) {
            o.chart.update();
            o._pendingUpdate = false;
        }
    });

    if (!tab.isLive && !tab.isDosaggi && !tab.isSettings) {
        loadHistoricalTab(tab);
    } else if (tab.isDosaggi) {
        _liquidsCardsStale = true;   // all'ingresso ri-sincronizza anche gli input
        _pidCardsStale = true;
        loadDosaggiTab();
        startDoseRefresh();
    } else if (tab.isSettings) {
        loadSystemStatus();
        loadFsmHistory();
    }
}

/* ---------- TAB CONTENT PANELS ---------- */
function buildTabContents() {
    const root = document.getElementById('charts-root');

    TABS.forEach(tab => {
        const div = document.createElement('div');
        div.id = `tab-${tab.id}`;
        div.className = 'tab-content' + (tab.isLive ? ' active' : '');

        if (tab.isDosaggi) {
            div.innerHTML = buildDosaggiHTML();
        } else if (tab.isSettings) {
            div.innerHTML = buildSettingsHTML();
        } else {
            div.innerHTML = buildChartTabHTML(tab);
            initChartsForTab(tab, div);
        }
        root.appendChild(div);
    });
}

function buildChartTabHTML(tab) {
    const topCharts = TOP_ROW_SENSORS.map(k => chartContainerHTML(k, tab.id)).join('');
    const bottomCharts = BOTTOM_ROW_SENSORS.map(k => chartContainerHTML(k, tab.id, true)).join('');

    const exportBtn = (!tab.isLive)
        ? `<div class="export-row"><button class="btn btn-export" onclick="exportCSV('${tab.id}')">CSV Export</button></div>`
        : '';

    return `${exportBtn}<div class="top-row">${topCharts}</div><div class="derived-row">${bottomCharts}</div>`;
}

function chartContainerHTML(sensorKey, tabId, isDerived) {
    const s = SENSORS[sensorKey];
    const cid = `${sensorKey}-${tabId}-chart`;
    return `
        <div class="container${isDerived ? ' derived-container' : ''}">
            <div class="graph-header">
                <span>${s.label}</span>
                ${eventLegendHTML(sensorKey, tabId)}
            </div>
            <div class="chart-box"><canvas id="${cid}"></canvas></div>
            <div id="${cid}-nodata" class="nodata-container">
                <img src="./img/nodata.svg" class="nodata-img">
                <span class="no-data">No data</span>
            </div>
        </div>`;
}

function initChartsForTab(tab, parentEl) {
    charts[tab.id] = {};
    const allKeys = [...TOP_ROW_SENSORS, ...BOTTOM_ROW_SENSORS];
    allKeys.forEach(key => {
        const s = SENSORS[key];
        const canvas = parentEl.querySelector(`#${key}-${tab.id}-chart`);
        charts[tab.id][key] = {
            canvas: canvas,
            chart: null,
            data: newChartData(s.color, s.fill),
            unit: s.unit,
            sensorKey: key,
            // marcatori eventi solo su pH/EC e solo nei tab dove hanno senso
            events: (EVENT_TABS[tab.id] && (key === 'ph' || key === 'ec')) ? [] : null,
        };
    });
}

/* ================================================================
 *  DOSAGGI TAB
 * ================================================================ */

function buildDosaggiHTML() {
    return `
        <div class="dosaggi-kpi-row">
            <div class="kpi-card kpi-card-sm"><div class="kpi-label">Dosing (7gg)</div><div class="kpi-value" id="dos-count">--</div></div>
            <div class="kpi-card kpi-card-sm"><div class="kpi-label">Duration media</div><div class="kpi-value" id="dos-avg-dur">--</div></div>
            <div class="kpi-card kpi-card-sm"><div class="kpi-label">Interval medio</div><div class="kpi-value" id="dos-avg-int">--</div></div>
            <div class="kpi-card kpi-card-sm"><div class="kpi-label">Effectiveness</div><div class="kpi-value" id="dos-eff">--%</div></div>
        </div>

        <!-- DOSAGGIO MANUALE -->
        <div class="container dosaggi-table-container manual-dose-panel">
            <div class="graph-header"><span>Manual dosing</span></div>
            <div class="manual-dose-status" id="manual-dose-status">
                <div class="dose-sensor-row">
                    <div class="dose-sensor-item">
                        <span class="dose-sensor-label">Current pH</span>
                        <span class="dose-sensor-value" id="dose-ph-current">--</span>
                        <span class="dose-sensor-range" id="dose-ph-range">range --</span>
                    </div>
                    <div class="dose-sensor-item">
                        <span class="dose-sensor-label">Current EC</span>
                        <span class="dose-sensor-value" id="dose-ec-current">--</span>
                        <span class="dose-sensor-range" id="dose-ec-range">range --</span>
                    </div>
                    <div class="dose-sensor-item">
                        <span class="dose-sensor-label">State</span>
                        <span class="dose-sensor-value" id="dose-fsm-state">--</span>
                    </div>
                    <div class="dose-sensor-item">
                        <span class="dose-sensor-label">Cooldown</span>
                        <span class="dose-sensor-value" id="dose-cooldown">--</span>
                    </div>
                </div>
            </div>
            <div class="manual-dose-controls">
                <div class="dose-control-group">
                    <label class="dose-control-label">Duration (s)</label>
                    <input type="range" id="dose-duration" min="1" max="30" value="5" oninput="updateDoseDurationLabel()">
                    <span class="dose-duration-value" id="dose-duration-label">5s</span>
                </div>
                <div class="dose-buttons">
                    <button class="btn btn-dose btn-dose-ph" id="btn-dose-ph" onclick="manualDose('ph_down')">
                        <span class="dose-btn-icon">&#9878;</span>
                        pH DOWN
                    </button>
                    <button class="btn btn-dose btn-dose-ec" id="btn-dose-ec" onclick="manualDose('nutrients')">
                        <span class="dose-btn-icon">&#9883;</span>
                        NUTRIENTI
                    </button>
                </div>
            </div>
            <div class="dose-gate-hint" id="dose-gate-hint" style="display:none"></div>
            <div class="dose-feedback" id="dose-feedback" style="display:none"></div>
        </div>

        <!-- SEZIONE LIQUIDI (Fase 1: configurazione bottiglie, livelli, test pompe) -->
        <div class="container dosaggi-table-container liquids-section">
            <div class="graph-header">
                <span>Liquids</span>
                <span class="liquids-hint">Configuration bottiglie, livelli e calibrazione pompe</span>
            </div>
            <div class="liquids-cards" id="liquids-cards">
                <!-- popolato da renderLiquidsCards() -->
            </div>
            <div class="liquids-tank-row">
                <label class="liquids-tank-label">Tank volume (L)</label>
                <input type="number" step="0.1" min="1" id="liq-tank-volume" value="60" class="liquids-input liquids-input-sm">
                <button class="btn btn-save liquids-btn-sm" onclick="saveTankVolume()">Save</button>
                <span class="liquids-tank-hint" id="liq-tank-hint"></span>
            </div>
        </div>

        <!-- SEZIONE PID (Fase 2: controllo adattivo pH/EC, parametri, stato, lockout) -->
        <div class="container dosaggi-table-container pid-section">
            <div class="graph-header">
                <span>Controllo PID (Fase 2)</span>
                <span class="pid-header-status" id="pid-master-status">
                    <span class="badge badge-warn" id="pid-master-badge">DRY-RUN</span>
                </span>
            </div>
            <div class="pid-master-row">
                <label class="pid-master-toggle">
                    <input type="checkbox" id="pid-enabled-cb" onchange="togglePidEnabled()">
                    <span>Enable PID (attiva fisicamente le pompe)</span>
                </label>
                <label class="pid-master-toggle">
                    <input type="checkbox" id="pid-ultra-cb" onchange="toggleUltraConservative()" checked>
                    <span>Modalit&agrave; ultra-conservativa (micro-dosi, kp/ki dimezzati)</span>
                </label>
                <button class="btn liquids-btn-sm" onclick="resetPidLockouts()">Reset lockout</button>
            </div>
            <div class="pid-cards" id="pid-cards">
                <!-- popolato da renderPidCards() -->
            </div>
        </div>

        <!-- SEZIONE Consumi & Anomalie (Fase 2: grafico, autonomia stimata, alert) -->
        <div class="container dosaggi-table-container consumption-section">
            <div class="graph-header">
                <span>Consumi e autonomia (Fase 2)</span>
                <span class="liquids-hint">Storico 30 gg + forecast lineare</span>
            </div>
            <div id="consumption-alerts" class="consumption-alerts"></div>
            <div class="consumption-charts">
                <div class="consumption-chart-wrap">
                    <div class="consumption-chart-title">pH Down</div>
                    <canvas id="cons-chart-ph_down"></canvas>
                </div>
                <div class="consumption-chart-wrap">
                    <div class="consumption-chart-title">Nutrients EC</div>
                    <canvas id="cons-chart-nutrients"></canvas>
                </div>
            </div>
        </div>

        <!-- REGISTRO RICARICHE -->
        <div class="container dosaggi-table-container">
            <div class="graph-header"><span>Refill log liquidi</span></div>
            <div class="refill-buttons">
                <button class="btn btn-dose btn-dose-ph" id="btn-refill-ph" onclick="recordRefill('ph_down')">
                    <span class="dose-btn-icon">&#9878;</span>
                    pH Down ricaricato
                </button>
                <button class="btn btn-dose btn-dose-ec" id="btn-refill-nu" onclick="recordRefill('nutrients')">
                    <span class="dose-btn-icon">&#9883;</span>
                    Nutrients ricaricati
                </button>
            </div>
            <div class="table-scroll" style="margin-top:12px">
                <table class="data-table">
                    <thead><tr>
                        <th>Timestamp</th><th>Liquido</th>
                    </tr></thead>
                    <tbody id="refill-tbody"></tbody>
                </table>
            </div>
            <div class="pagination" id="refill-pagination"></div>
        </div>

        <div class="container dosaggi-table-container">
            <div class="graph-header"><span>Dosing cycles (7 giorni)</span></div>
            <div class="table-scroll">
                <table class="data-table">
                    <thead><tr>
                        <th>Timestamp</th><th>pH before</th><th>pH after</th><th>\u0394 pH</th>
                        <th>EC before</th><th>EC after</th><th>\u0394 EC</th><th>Result</th>
                    </tr></thead>
                    <tbody id="dosing-tbody"></tbody>
                </table>
            </div>
            <div class="pagination" id="dosing-pagination"></div>
        </div>
`;}

let dosingData = [];
let fsmData = [];
let refillData = [];
let dosingPage = 0;
let fsmPage = 0;
let refillPage = 0;
const PAGE_SIZE = 10;

/* Fetch dosing cycles from dedicated SQLite API */
async function fetchDosaggi(days) {
    try {
        const resp = await fetch(`http://${window.location.host}/api/dosaggio/${days}`);
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        const data = await resp.json();
        if (data.error) return [];
        return data;
    } catch (e) {
        console.log('Dosing fetch error:', e.message);
        return [];
    }
}

async function fetchRefills(days) {
    try {
        const resp = await fetch(`http://${window.location.host}/api/refills/${days}`);
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        const data = await resp.json();
        if (data.error) return [];
        return data;
    } catch (e) {
        console.log('Refills fetch error:', e.message);
        return [];
    }
}

async function recordRefill(type) {
    const btnId = type === 'ph_down' ? 'btn-refill-ph' : 'btn-refill-nu';
    const btn = document.getElementById(btnId);
    const origText = btn.innerHTML;
    try {
        btn.disabled = true;
        const resp = await fetch(`http://${window.location.host}/api/refill/${type}`, { method: 'POST' });
        const data = await resp.json();
        if (data.ok) {
            btn.innerHTML = '<span class="dose-btn-icon">&#10003;</span> Saved';
            setTimeout(() => { btn.innerHTML = origText; btn.disabled = false; }, 2000);
            loadDosaggiTab();
        } else {
            btn.innerHTML = '<span class="dose-btn-icon">&#10007;</span> Error';
            setTimeout(() => { btn.innerHTML = origText; btn.disabled = false; }, 2000);
        }
    } catch (e) {
        btn.innerHTML = '<span class="dose-btn-icon">&#10007;</span> Error';
        setTimeout(() => { btn.innerHTML = origText; btn.disabled = false; }, 2000);
    }
}

function renderRefillTable() {
    const tbody = document.getElementById('refill-tbody');
    if (!tbody) return;
    if (refillData.length === 0) {
        tbody.innerHTML = '<tr><td colspan="2" style="text-align:center;color:#888;padding:12px">Nessuna ricarica registrata negli ultimi 7 giorni</td></tr>';
        document.getElementById('refill-pagination').innerHTML = '';
        return;
    }
    const REFILL_LABELS = { ph_down: 'pH Down', nutrients: 'Nutrients' };
    const page = refillData.slice(refillPage * PAGE_SIZE, (refillPage + 1) * PAGE_SIZE);
    tbody.innerHTML = page.map(r => `<tr>
        <td>${fmtTs(r.ts)}</td>
        <td><span class="state-badge refill-${r.type}">${REFILL_LABELS[r.type] || r.type}</span></td>
    </tr>`).join('');
    renderPagination('refill-pagination', refillData.length, refillPage, p => { refillPage = p; renderRefillTable(); });
}

/* Fetch FSM history from dedicated SQLite API */
async function fetchFsmHistory(days) {
    try {
        const resp = await fetch(`http://${window.location.host}/api/fsm/${days}`);
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        const data = await resp.json();
        if (data.error) return [];
        return data;
    } catch (e) {
        console.log('FSM history fetch error:', e.message);
        return [];
    }
}

async function loadDosaggiTab() {
    const [dosaggiRaw, refillRaw] = await Promise.all([
        fetchDosaggi(7),
        fetchRefills(7),
        loadLiquids(),
        loadPidStatus(),
        loadConsumptionCharts(),
    ]);

    // Transform API response to internal format used by render functions
    dosingData = (dosaggiRaw || []).map(r => ({
        ts:       r.ts,
        phBefore: r.ph_before,
        phAfter:  r.ph_after,
        deltaPh:  r.delta_ph,
        ecBefore: r.ec_before,
        ecAfter:  r.ec_after,
        deltaEc:  r.delta_ec,
        source:   r.source,
        pump:     r.pump,
    }));
    // Preserva la pagina corrente durante l'auto-refresh (ogni 60s): prima veniva
    // forzata a 0, riportando l'utente in cima ad ogni aggiornamento. Clamp al
    // massimo valido nel caso il numero di righe sia diminuito.
    const _dosingPages = Math.max(1, Math.ceil(dosingData.length / PAGE_SIZE));
    if (dosingPage >= _dosingPages) dosingPage = _dosingPages - 1;
    renderDosingTable();

    refillData = refillRaw || [];
    const _refillPages = Math.max(1, Math.ceil(refillData.length / PAGE_SIZE));
    if (refillPage >= _refillPages) refillPage = _refillPages - 1;
    renderRefillTable();

    updateDosaggiKPI();
}

function getDosingResult(cycle) {
    // Esito sul parametro che il ciclo ha corretto, contro le soglie configurate
    // (prima: sempre pH, sempre 5.5-6.5 cablati). I cicli registrati prima che il
    // log salvasse la pompa si giudicano sul pH come prima.
    const isEc = cycle.pump === 'nutrients';
    const v = isEc ? cycle.ecAfter : cycle.phAfter;
    const r = isEc ? KPI_ALERTS.ec : KPI_ALERTS.ph;
    if (v == null) return { text: '--', cls: '' };
    if (v >= r.min && v <= r.max) return { text: 'Target', cls: 'badge-ok' };
    if (v > r.max) return { text: 'Eccesso', cls: 'badge-warn' };
    return { text: 'Difetto', cls: 'badge-err' };
}

function renderDosingTable() {
    const tbody = document.getElementById('dosing-tbody');
    if (dosingData.length === 0) {
        tbody.innerHTML = '<tr><td colspan="8" style="text-align:center;color:#888;padding:12px">Nessun ciclo di dosaggio registrato negli ultimi 7 giorni</td></tr>';
        document.getElementById('dosing-pagination').innerHTML = '';
        return;
    }
    const page = dosingData.slice(dosingPage * PAGE_SIZE, (dosingPage + 1) * PAGE_SIZE);
    tbody.innerHTML = page.map(c => {
        const r = getDosingResult(c);
        return `<tr>
            <td>${fmtTs(c.ts)}</td>
            <td>${c.phBefore.toFixed(2)}</td><td>${c.phAfter.toFixed(2)}</td>
            <td class="${c.deltaPh < 0 ? 'delta-neg' : 'delta-pos'}">${c.deltaPh > 0 ? '+' : ''}${c.deltaPh.toFixed(2)}</td>
            <td>${c.ecBefore !== null ? c.ecBefore.toFixed(2) : '--'}</td>
            <td>${c.ecAfter !== null ? c.ecAfter.toFixed(2) : '--'}</td>
            <td>${c.deltaEc !== null ? ((c.deltaEc > 0 ? '+' : '') + c.deltaEc.toFixed(2)) : '--'}</td>
            <td><span class="badge ${r.cls}">${r.text}</span> ${c.source === 'manual' ? '<span class="badge badge-manual">M</span>' : ''}</td>
        </tr>`;
    }).join('');
    renderPagination('dosing-pagination', dosingData.length, dosingPage, p => { dosingPage = p; renderDosingTable(); });
}

function renderFSMTable() {
    const tbody = document.getElementById('fsm-tbody');
    if (fsmData.length === 0) {
        tbody.innerHTML = '<tr><td colspan="3" style="text-align:center;color:#888;padding:12px">Nessun cambio di stato registrato negli ultimi 7 giorni</td></tr>';
        document.getElementById('fsm-pagination').innerHTML = '';
        return;
    }
    const page = fsmData.slice(fsmPage * PAGE_SIZE, (fsmPage + 1) * PAGE_SIZE);
    tbody.innerHTML = page.map(e => `<tr>
        <td>${fmtTs(e.ts)}</td>
        <td><span class="state-badge state-${e.state.name}">${e.state.name}</span></td>
        <td>${e.duration}</td>
        </tr>`).join('');
    renderPagination('fsm-pagination', fsmData.length, fsmPage, p => { fsmPage = p; renderFSMTable(); });
}

function updateDosaggiKPI() {
    const el = (id) => document.getElementById(id);
    el('dos-count').textContent = dosingData.length;

    if (dosingData.length > 0) {
        const onTarget = dosingData.filter(c => getDosingResult(c).text === 'Target').length;
        el('dos-eff').textContent = Math.round(onTarget / dosingData.length * 100) + '%';
    }

    if (dosingData.length >= 2) {
        // FIX "NaN min": i timestamp possono arrivare come interi ms (simulatore) o
        // come stringhe ISO-8601 (InfluxDB reale). La sottrazione diretta di stringhe
        // dà NaN. Normalizziamo a ms con Date.getTime() e scartiamo coppie non valide.
        const toMs = (t) => (typeof t === 'number' ? t : new Date(t).getTime());
        const intervals = [];
        for (let i = 0; i < dosingData.length - 1; i++) {
            const a = toMs(dosingData[i].ts), b = toMs(dosingData[i + 1].ts);
            if (isFinite(a) && isFinite(b)) intervals.push(Math.abs(a - b) / 60000);
        }
        const avg = intervals.length ? intervals.reduce((a, b) => a + b, 0) / intervals.length : NaN;
        el('dos-avg-int').textContent = isFinite(avg) ? Math.round(avg) + ' min' : '--';
    }

    // avg duration not available from before/after only; show "--"
    el('dos-avg-dur').textContent = '--';
}

function renderPagination(containerId, totalItems, currentPage, onPageChange) {
    const container = document.getElementById(containerId);
    if (!container) return;
    const totalPages = Math.ceil(totalItems / PAGE_SIZE);
    if (!isFinite(totalPages) || totalPages <= 1) { container.innerHTML = ''; return; }

    // FIX "paginazione infinita": mostra solo una finestra di pagine attorno alla
    // corrente (prima, ultima, corrente ±1) con ellissi. Prima venivano resi TUTTI
    // i numeri di pagina: con centinaia di cicli di dosaggio la barra esplodeva in
    // decine/centinaia di bottoni, appesantendo la pagina e rendendola lenta.
    const WINDOW = 1;
    const pages = new Set([0, totalPages - 1, currentPage]);
    for (let d = 1; d <= WINDOW; d++) {
        if (currentPage - d >= 0)            pages.add(currentPage - d);
        if (currentPage + d <= totalPages - 1) pages.add(currentPage + d);
    }
    const ordered = Array.from(pages).sort((a, b) => a - b);

    let html = '';
    if (currentPage > 0) html += `<button class="btn btn-page" data-p="${currentPage - 1}">&laquo;</button>`;
    let prev = null;
    for (const i of ordered) {
        if (prev !== null && i - prev > 1) html += `<span class="page-ellipsis">&hellip;</span>`;
        html += `<button class="btn btn-page${i === currentPage ? ' active' : ''}" data-p="${i}">${i + 1}</button>`;
        prev = i;
    }
    if (currentPage < totalPages - 1) html += `<button class="btn btn-page" data-p="${currentPage + 1}">&raquo;</button>`;
    container.innerHTML = html;
    container.querySelectorAll('[data-p]').forEach(btn => {
        btn.addEventListener('click', () => onPageChange(parseInt(btn.dataset.p)));
    });
}

/* ================================================================
 *  HISTORICAL DATA LOADING (parallel fetch + spinner)
 * ================================================================ */

async function loadHistoricalTab(tabCfg) {
    const tabEl = document.getElementById(`tab-${tabCfg.id}`);
    showSpinners(tabEl);

    try {
        const sensorKeys = [...TOP_ROW_SENSORS, ...BOTTOM_ROW_SENSORS];
        const evCfg = EVENT_TABS[tabCfg.id];
        const [events, ...results] = await Promise.all([
            evCfg ? fetchChartEvents(evCfg.days) : Promise.resolve(null),
            ...sensorKeys.map(k => listSamples(SENSORS[k].resource, tabCfg.start, tabCfg.aggr)),
        ]);
        if (evCfg) setChartEvents(tabCfg.id, events);
        sensorKeys.forEach((key, i) => {
            renderChartData(charts[tabCfg.id][key], results[i], tabCfg.maxPts, tabCfg.showMin, tabCfg.showSec);
        });
    } finally {
        hideSpinners(tabEl);
    }
}

function showSpinners(tabEl) {
    tabEl.querySelectorAll('.container').forEach(c => {
        if (c.querySelector('.chart-spinner')) return;
        const sp = document.createElement('div');
        sp.className = 'chart-spinner';
        c.appendChild(sp);
    });
}

function hideSpinners(tabEl) {
    tabEl.querySelectorAll('.chart-spinner').forEach(s => s.remove());
}

/* ================================================================
 *  CSV EXPORT
 * ================================================================ */

async function exportCSV(tabId) {
    const tabCfg = TABS.find(t => t.id === tabId);
    if (!tabCfg || tabCfg.isLive || tabCfg.isDosaggi) return;

    const sensorKeys = [...TOP_ROW_SENSORS, ...BOTTOM_ROW_SENSORS];
    const results = await Promise.all(
        sensorKeys.map(k => listSamples(SENSORS[k].resource, tabCfg.start, tabCfg.aggr))
    );

    const tsMap = new Map();
    sensorKeys.forEach((key, i) => {
        if (!results[i]) return;
        for (const row of results[i]) {
            if (!tsMap.has(row.ts)) tsMap.set(row.ts, {});
            tsMap.get(row.ts)[key] = row.value;
        }
    });

    // ts: int ms in SIM, stringa ISO sulla board — "a - b" tra stringhe è NaN
    const sorted = [...tsMap.entries()].sort((a, b) => new Date(a[0]) - new Date(b[0]));
    const header = 'timestamp,temp_c,ec_ms,ph,ph_mv,level,level_pct\n';
    const rows = sorted.map(([ts, vals]) => {
        const d = new Date(ts).toISOString();
        return `${d},${vals.temp ?? ''},${vals.ec ?? ''},${vals.ph ?? ''},${vals.phmv ?? ''},${vals.level ?? ''},${vals.levelcm ?? ''}`;
    }).join('\n');

    const blob = new Blob([header + rows], { type: 'text/csv' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    const today = new Date().toISOString().slice(0, 10);
    a.href = url;
    a.download = `idroponica_${tabId}_${today}.csv`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
}

/* ================================================================
 *  SOCKET.IO
 * ================================================================ */

/* Avvisi persistenti nel banner sotto l'header, uno per tipo ('conn', 'mcu',
   'fsm_error'): text = null lo toglie. Restano finché la condizione non rientra. */
const _alerts = {};
function setAlert(kind, text) {
    if (text) _alerts[kind] = text; else delete _alerts[kind];
    if (!errorContainer) return;
    errorContainer.replaceChildren(...Object.values(_alerts).map(t => {
        const d = document.createElement('div');
        d.textContent = t;
        return d;
    }));
    errorContainer.style.display = Object.keys(_alerts).length ? 'block' : 'none';
}

/* Salute del bridge MCU: striscia "Connection" del tab System + banner. */
function setMcuHealth(healthy, silenceSec) {
    const el = document.getElementById('sys-conn');
    if (el) {
        el.textContent = healthy ? 'MCU OK' : `MCU muto da ${silenceSec ?? '?'}s`;
        el.classList.toggle('sysinfo-conn-bad', !healthy);
    }
    setAlert('mcu', healthy ? null
        : `L'MCU non risponde da ${silenceSec ?? '?'}s: sensori e pompe non sono sotto controllo. `
          + `Il watchdog della board prova a recuperare da solo (restart, poi reboot).`);
}

/* ERROR della FSM: il banner resta finché lo stato non cambia. */
function syncFsmErrorAlert(state, detail) {
    setAlert('fsm_error', state === 'ERROR' ? (detail || 'Impianto in ERROR: intervento richiesto') : null);
}

function initSocketIO() {
    socket.on('connect', () => {
        setAlert('conn', null);
        // Dopo ogni (ri)connessione risincronizza stato + pompe dalla fonte autorevole:
        // gli eventi emessi mentre il client era disconnesso NON vengono ritrasmessi da
        // Socket.IO, quindi senza questo recupero gli indicatori resterebbero sfasati.
        reconcileSystemState();
    });

    socket.on('disconnect', () => {
        setAlert('conn', 'Connessione con la board persa: i dati mostrati non si aggiornano.');
    });

    socket.on('mcu_status', (msg) => setMcuHealth(!!msg.healthy, msg.silence_sec));

    // Ri-emesso dal backend ogni 5 min finché si resta in ERROR
    socket.on('alert', (msg) => {
        if (msg.kind === 'fsm_error') syncFsmErrorAlert('ERROR', msg.message);
        else setAlert(msg.kind || 'alert', msg.message);
    });

    // Live chart data
    for (const [key, sensor] of Object.entries(SENSORS)) {
        socket.on(sensor.wsEvent, (raw) => {
            // Alcuni sensori (es. livello ultrasuoni) normalizzano il payload e
            // possono scartare letture non valide ritornando null.
            const msg = sensor.transform ? sensor.transform(raw) : raw;
            if (msg == null) return;
            if (charts['live'] && charts['live'][key]) {
                // Live: ogni punto è "adesso" → etichette HH:MM:SS. Senza
                // questi flag si cadeva sul ramo data+ora e tutte le etichette
                // uscivano identiche ("23/08, 09"), inutili e ruotate a 45°.
                renderChartData(charts['live'][key], [msg], undefined, true, true);
            }
            updateKPI(key, msg);
        });
    }

    // FSM state
    socket.on('state_changed', (msg) => {
        const statusEl = document.getElementById('system-status');
        if (statusEl && msg.state) {
            // detail = "pH" | "EC": durante DOSING mostra cosa sta correggendo
            statusEl.textContent = msg.detail ? `${msg.state} · ${msg.detail}` : msg.state;
            statusEl.className = 'status-value ' + msg.state;
            statusEl.title = msg.detail_full || '';
        }
        syncFsmErrorAlert(msg.state, msg.detail_full || msg.detail);
        addLiveEvent(msg);
        // Avvia timer dal punto zero (transizione appena avvenuta)
        initStateTimer(msg.state, msg.duration_sec ?? null, 0);

        // Aggiorna FSM history table in real-time (fix: la tabella non si aggiornava
        // durante la simulazione perché caricava solo da DB storico ogni 60s)
        const nowTs = Date.now();
        if (_fsmPrevState !== null && _fsmPrevTs !== null) {
            const durationMin = Math.round((nowTs - _fsmPrevTs) / 6000) / 10; // 1 dec
            // Filtra IDLE molto lunghi (non informativi, come fa il server)
            if (!(_fsmPrevState === 'IDLE' && durationMin > 60)) {
                const newEntry = {
                    ts:       _fsmPrevTs,
                    state:    FSM_STATES_BY_NAME[_fsmPrevState] || { name: _fsmPrevState },
                    duration: String(durationMin),
                };
                fsmData.unshift(newEntry);            // newest first
                if (fsmData.length > 300) fsmData.pop(); // cap memoria
                // Ri-renderizza solo se siamo a pagina 0 (per non spostare la view)
                if (fsmPage === 0) renderFSMTable();
            }
        }
        _fsmPrevState = msg.state;
        _fsmPrevTs    = nowTs;

        // Aggiorna stato pulsanti in base al nuovo stato FSM
        updateActionButtons(msg.state);
    });

    // Server clock
    socket.on('server_time', (msg) => {
        const el = document.getElementById('server-clock');
        if (el && msg.time) el.textContent = msg.time;
    });

    // Pump status
    socket.on('pump_status', (msg) => {
        updatePumpStatus(msg);
    });

    // Liquids realtime updates (snapshot completo o singolo dispense)
    socket.on('liquids_update', (msg) => {
        // Refetch solo con il tab Dosing visibile. Il guard precedente
        // (#liquids-cards presente nel DOM) era SEMPRE vero perché tutte le
        // tab sono pre-costruite all'avvio: ogni dosaggio faceva partire un
        // fetch /api/liquids anche da client fermi su altre tab. Rientrando
        // nel tab i dati vengono comunque ricaricati (switchTab → loadDosaggiTab),
        // quindi fuori tab non serve fare nulla.
        const dosTab = document.getElementById('tab-dosaggi');
        if (dosTab && dosTab.classList.contains('active')) {
            scheduleDosaggiRefresh();
        }
    });

    // Fase 2: aggiornamenti PID realtime
    socket.on('pid_status', (msg) => {
        _pidStatus = msg;
        renderPidCards();
    });

    socket.on('pid_alert', (msg) => {
        showPidAlert(msg);
    });
}

/* Fetch system status on first load for pump bar + next irrigation */
function initSystemInfo() {
    loadSystemStatus();
    // Riconciliazione di stato su TUTTE le tab (fix: stati disallineati).
    // Header, barra pompe e pulsanti azione derivavano da canali socket separati
    // (state_changed / pump_status): se un evento si perdeva (reconnect, blip di
    // rete) un indicatore restava "congelato" su uno stato vecchio mentre gli altri
    // avanzavano — es. header IDLE, barra "Irrigazione" attiva, pannello MIXING.
    // Ogni 7s ri-allineiamo tutto dall'unica fonte autorevole /api/system_status.
    // Sempre e solo il refresh LEGGERO: il precedente loadSystemStatus() completo
    // sul tab System riscriveva ogni 7s anche i valori degli input di
    // configurazione, cancellando quello che l'utente stava digitando. Gli input
    // vengono popolati solo all'ingresso del tab (switchTab → loadSystemStatus);
    // la striscia di stato (uptime, elapsed, ...) è aggiornata da reconcile.
    setInterval(reconcileSystemState, 7000);
    setInterval(tickKpiAge, 1000);
    // Rientrando nella scheda: riallinea subito invece di aspettare il prossimo tick
    document.addEventListener('visibilitychange', () => {
        if (!document.hidden) { reconcileSystemState(); tickKpiAge(); }
    });
}

/* Refresh leggero della sola sezione "stato": header FSM, barra pompe, pulsanti
   azione e timer. Unica fonte = /api/system_status (stessa variabile `state` e
   stesso `pump_status` del backend), così i tre indicatori non divergono mai. */
async function reconcileSystemState() {
    if (document.hidden) return;   // scheda in background: si riallinea al rientro
    try {
        const resp = await fetch(`http://${window.location.host}/api/system_status`);
        if (!resp.ok) return;
        const data = await resp.json();
        if (data.manual_cooldown_sec != null) _manualCooldownUntil = Date.now() + data.manual_cooldown_sec * 1000;
        if (data.sensor_interval) _sensorInterval = data.sensor_interval;
        if (data.state) {
            const statusEl = document.getElementById('system-status');
            if (statusEl) {
                statusEl.textContent = data.state_detail ? `${data.state} · ${data.state_detail}` : data.state;
                statusEl.className = 'status-value ' + data.state;
                // Tooltip nativo: in ERROR spiega causa e cosa controllare, senza
                // allungare l'header. Vuoto negli altri stati così non resta appeso.
                statusEl.title = data.state_detail_full || '';
            }
            initStateTimer(data.state, data.state_duration_sec ?? null, data.state_elapsed_sec ?? 0);
            updateActionButtons(data.state);
            syncFsmErrorAlert(data.state, data.state_detail_full || data.state_detail);
        }
        if (data.mcu_healthy != null) setMcuHealth(data.mcu_healthy, data.mcu_last_ok_sec_ago);
        if (data.pumps) updatePumpStatus(data.pumps);
        const nextEl = document.getElementById('next-irrig-text');
        if (nextEl && data.next_irrigation) nextEl.textContent = data.next_irrigation;

        // Striscia di stato del tab System (uptime, elapsed, ...): da quando il
        // tick dei 7s non chiama più loadSystemStatus completo, è reconcile a
        // tenerla aggiornata. Solo testo, mai gli input di configurazione.
        const el = (id) => document.getElementById(id);
        if (el('sys-state')) el('sys-state').textContent = data.state;
        if (el('sys-uptime') && data.uptime_sec != null) {
            const hrs = Math.floor(data.uptime_sec / 3600);
            const mins = Math.floor((data.uptime_sec % 3600) / 60);
            el('sys-uptime').textContent = `${hrs}h ${mins}m`;
        }
        if (el('sys-state-elapsed') && data.state_elapsed_sec != null) {
            const eSec = data.state_elapsed_sec;
            el('sys-state-elapsed').textContent = eSec > 60 ? `${Math.floor(eSec / 60)}m ${eSec % 60}s` : `${eSec}s`;
        }
        if (el('sys-next-irrig')) el('sys-next-irrig').textContent = data.next_irrigation;
        if (el('sys-interval') && data.sensor_interval != null) el('sys-interval').textContent = `${data.sensor_interval}s`;
        // Batteria: solo display, mai input → ok aggiornarla nel tick dei 7s.
        updateBatteryCard(data.battery);
    } catch (e) {
        /* silenzioso: la prossima iterazione riproverà */
    }
}

/* Aggiorna la card batteria del tab System. No-op se la card non è ancora
   nel DOM (tab non costruito) o i dati mancano. */
function updateBatteryCard(b) {
    const el = (id) => document.getElementById(id);
    if (!el('batt-soc')) return;
    const conn = el('batt-conn');
    if (!b || b.available === false) {
        if (conn) { conn.textContent = 'non disponibile'; conn.className = 'battery-conn off'; }
        if (el('batt-updated')) el('batt-updated').textContent = b && b.error ? `Errore: ${b.error}` : 'BLE non disponibile';
        return;
    }
    // host-reader via cron ogni 5 min (install-board-fixes.sh) + fino a ~40s di
    // lettura BLE: sotto 11 min è fresca. Con la vecchia soglia (150s, cron a 1 min)
    // la card risultava "offline" per più di metà del tempo.
    const stale = b.age_sec == null || b.age_sec > 660;
    const online = !!b.connected && !stale;
    if (conn) { conn.textContent = online ? 'connessa' : 'offline'; conn.className = 'battery-conn ' + (online ? 'on' : 'off'); }

    const soc = b.soc;
    if (el('batt-soc')) el('batt-soc').textContent = soc != null ? `${soc}%` : '--%';
    const fill = el('batt-soc-fill');
    if (fill) {
        const pct = soc != null ? Math.max(0, Math.min(100, soc)) : 0;
        fill.style.width = pct + '%';
        fill.className = 'battery-soc-fill' + (soc != null && soc <= 20 ? ' low' : (soc != null && soc <= 40 ? ' mid' : ''));
    }
    const f = (v, u, d) => v == null ? '--' : `${Number(v).toFixed(d)} ${u}`;
    if (el('batt-voltage')) el('batt-voltage').textContent = f(b.voltage, 'V', 2);
    if (el('batt-current')) el('batt-current').textContent = f(b.current, 'A', 2);
    if (el('batt-power'))   el('batt-power').textContent   = f(b.power, 'W', 1);
    if (el('batt-cap'))     el('batt-cap').textContent =
        b.cap_remaining_ah == null ? '--'
        : `${Number(b.cap_remaining_ah).toFixed(1)} / ${b.cap_full_ah != null ? Number(b.cap_full_ah).toFixed(0) : '--'} Ah`;
    if (el('batt-soh'))     el('batt-soh').textContent    = b.soh == null ? '--' : `${b.soh}%`;
    if (el('batt-cycles'))  el('batt-cycles').textContent = b.cycles == null ? '--' : b.cycles;
    if (el('batt-updated')) el('batt-updated').textContent =
        b.error ? `Errore: ${b.error}`
        : (b.age_sec != null ? `Aggiornato ${Math.round(b.age_sec)}s fa` : 'In attesa di dati…');
}

/* ================================================================
 *  KPI UPDATES
 * ================================================================ */

function updateKPI(key, msg) {
    if (!KPI_SENSORS.includes(key)) return;
    const state = kpiState[key];
    state.prev = state.current;
    state.current = msg.value;
    state.seenAt = Date.now();
    state.history.push({ value: msg.value, ts: msg.ts });

    // Keep only last 60 min
    const cutoff = Date.now() - 3600000;
    state.history = state.history.filter(h => h.ts > cutoff);

    const valEl = document.getElementById(`kpi-${key}-value`);
    const trendEl = document.getElementById(`kpi-${key}-trend`);
    const rangeEl = document.getElementById(`kpi-${key}-range`);

    if (!valEl) return;

    const card = document.getElementById(`kpi-${key}`);

    if (key === 'level') {
        const ok = state.current >= 1;
        valEl.textContent = ok ? 'OK' : 'LOW';
        // FIX 04 — la pill porta colore + LED; il testo resta comunque OK/LOW
        const pill = document.getElementById(`kpi-${key}-pill`);
        if (pill) pill.className = 'kpi-bool-pill ' + (ok ? 'kpi-bool-ok' : 'kpi-bool-low');
        // Alert for low water
        if (card) card.classList.toggle('kpi-alert', !ok);
    } else {
        valEl.textContent = state.current.toFixed(key === 'levelcm' ? 0 : 2);
        if (trendEl && state.prev !== null) {
            const diff = state.current - state.prev;
            trendEl.textContent = diff > 0.01 ? '\u25b2' : (diff < -0.01 ? '\u25bc' : '\u25cf');
            trendEl.className = 'kpi-trend ' + (diff > 0.01 ? 'trend-up' : (diff < -0.01 ? 'trend-down' : 'trend-stable'));
        }
        if (rangeEl && state.history.length > 0) {
            const vals = state.history.map(h => h.value);
            rangeEl.textContent = `min ${Math.min(...vals).toFixed(1)} / max ${Math.max(...vals).toFixed(1)}`;
        }
        // Alert if out of range
        const alert = KPI_ALERTS[key];
        if (card && alert) {
            const outOfRange = state.current < alert.min || state.current > alert.max;
            card.classList.toggle('kpi-alert', outOfRange);
        }
    }
}

/* Freschezza dei valori KPI (PRODUCT.md: ogni numero porta la sua freschezza).
   Se il bridge si pianta la board continua a rispondere ma le letture si
   fermano: senza questo le card mostravano l'ultimo pH come se fosse attuale.
   Vecchio = più di 2,5 letture perse. */
function tickKpiAge() {
    if (document.hidden) return;
    const now = Date.now();
    KPI_SENSORS.forEach(key => {
        const seen = kpiState[key].seenAt;
        const ageEl = document.getElementById(`kpi-${key}-age`);
        const card  = document.getElementById(`kpi-${key}`);
        if (!ageEl || seen == null) return;
        const s = (now - seen) / 1000;
        const txt = s < 60 ? `${Math.floor(s)} s fa` : `${Math.floor(s / 60)} min fa`;
        const stale = s > 2.5 * _sensorInterval;
        ageEl.textContent = stale ? `⚠ non aggiornato · ${txt}` : `aggiornato ${txt}`;
        ageEl.classList.toggle('kpi-age-stale', stale);
        if (card) card.classList.toggle('kpi-stale', stale);
    });
}

/* ================================================================
 *  CHART RENDERING
 * ================================================================ */

async function listSamples(resource, start, aggr_window) {
    try {
        const response = await fetch(`http://${window.location.host}/get_samples/${resource}/${start}/${aggr_window}`);
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const data = await response.json();
        if (data.error) { console.log(`Samples error ${resource}: ${data.error}`); return null; }
        return data;
    } catch (error) {
        console.log(`Fetch error ${resource}: ${error.message}`);
        return null;
    }
}

function renderChartData(obj, messages, maxPoints, showMinutes, showSeconds) {
    if (!obj || !obj.canvas) return;
    maxPoints = maxPoints || 20;
    if (!messages || messages.length === 0) return;

    const noDataDiv = document.getElementById(obj.canvas.id + '-nodata');
    const chartBox = obj.canvas.parentElement;   // .chart-box: porta l'altezza
    const liveCircle = document.getElementById('live-circle');
    const isLive = obj.canvas.id.endsWith('-live-chart');

    // Reset data for historical tabs
    if (!isLive) {
        obj.data.labels = [];
        obj.data.datasets[0].data = [];
        obj.ts = [];
    }
    obj.ts = obj.ts || [];   // epoch-ms di ogni punto, parallelo a labels: serve ai marcatori eventi

    for (const message of messages) {
        if (message.ts === undefined) continue;

        let dateStr;
        const date = new Date(message.ts);
        if (showMinutes && showSeconds) {
            dateStr = date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
        } else if (showMinutes) {
            dateStr = date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
        } else {
            dateStr = date.toLocaleString([], { month: '2-digit', day: '2-digit', hour: '2-digit' });
        }

        obj.data.labels.push(dateStr);
        obj.data.datasets[0].data.push(message.value);
        obj.ts.push(date.getTime());   // ISO sulla board, int ms in SIM: Date li normalizza

        if (obj.data.labels.length > maxPoints) {
            obj.data.labels.shift();
            obj.data.datasets[0].data.shift();
            obj.ts.shift();
        }
    }
    applyEventMarkers(obj);

    const hasData = obj.data.labels.length > 0;

    if (!hasData) {
        if (chartBox) chartBox.style.display = 'none';
        if (noDataDiv) noDataDiv.style.display = 'flex';
        if (isLive && liveCircle) { liveCircle.style.display = 'none'; liveCircle.classList.remove('flash'); }
        if (obj.chart) { obj.chart.destroy(); obj.chart = null; }
    } else {
        if (chartBox) chartBox.style.display = 'block';
        if (noDataDiv) noDataDiv.style.display = 'none';

        if (isLive && liveCircle) {
            liveCircle.style.display = 'flex';
            liveCircle.classList.add('flash');
            if (liveCircleTimeout) clearTimeout(liveCircleTimeout);
            liveCircleTimeout = setTimeout(() => {
                liveCircle.classList.remove('flash');
                liveCircle.style.display = 'none';
            }, 2.5 * _sensorInterval * 1000);  // come le KPI: 10s fissi spegnevano il pallino tra due letture
        }

        if (!obj.chart) {
            obj.chart = newChart(obj.canvas.getContext('2d'), obj, obj.sensorKey);
        } else if (obj.canvas.offsetParent !== null) {
            obj.chart.update();
        } else {
            // Canvas in un tab nascosto (display:none → offsetParent null):
            // i dati sono già accodati, il ridisegno è inutile finché non si
            // torna sul tab. Prima OGNI campione socket ridisegnava i 6 grafici
            // Live anche guardando tutt'altra tab. Flush al rientro (switchTab).
            obj._pendingUpdate = true;
        }
    }
}

/* ---------- MARCATORI EVENTI su pH/EC ----------
   Le dosi sono linee a tutta altezza: sono l'evento da leggere. Rabbocchi e
   irrigazioni sono tacche in basso, su due file (`lane`, in frazione dell'asse y):
   arrivano quasi sempre nella stessa ora (il rabbocco segue l'irrigazione) e a
   tutta altezza si coprivano l'un l'altro, riempiendo il grafico di righe. Tipo
   distinto anche per posizione/forma, non solo per colore (PRODUCT.md principio 4);
   il dettaglio è nel tooltip del punto. */
const EVENT_STYLE = {
    dose_ph:    { color: '#e07b39', label: 'pH down' },
    dose_ec:    { color: '#4caf7d', label: 'Nutrienti' },
    // Dosi registrate prima del 24/09/2026: la pompa non era salvata. Grigio,
    // per non farle passare per pH down.
    dose:       { color: '#8a959c', label: 'Dosaggio (pompa non registrata)' },
    refill:     { color: STATE_COLORS.REFILLING,  label: 'Rabbocco vasca', lane: [0.07, 0.13] },
    irrigation: { color: STATE_COLORS.IRRIGATING, label: 'Irrigazione',    lane: [0, 0.06] },
};
// Tab con marcatori → giorni di eventi da chiedere. Le irrigazioni sono 13 al
// giorno: oltre il singolo giorno coprirebbero il grafico, restano fuori.
const EVENT_TABS = {
    live: { days: 0,  irrigation: true },
    '1h': { days: 1,  irrigation: true },
    '1d': { days: 1,  irrigation: true },
    '7d': { days: 7,  irrigation: false },
    '14d':{ days: 14, irrigation: false },
};

function toMarker(e) {
    if (e.kind === 'dose') {
        const kind = e.pump === 'ph_down' ? 'dose_ph' : e.pump === 'nutrients' ? 'dose_ec' : 'dose';
        const label = EVENT_STYLE[kind].label + (e.ml != null ? ` · ${e.ml} ml` : '')
                    + (e.source === 'manual' ? ' · manuale' : '');
        return { ts: e.ts, kind, label };
    }
    const label = EVENT_STYLE[e.kind].label + (e.min != null ? ` · ${e.min} min` : '');
    return { ts: e.ts, kind: e.kind, label };
}

function setChartEvents(tabId, events) {
    const cfg = EVENT_TABS[tabId], tab = charts[tabId];
    if (!cfg || !tab) return;
    tab.ph.events = [];
    tab.ec.events = [];
    for (const e of events || []) {
        if (e.kind === 'irrigation' && !cfg.irrigation) continue;
        const m = toMarker(e);
        // Tutti gli eventi su entrambi: i nutrienti spostano anche il pH, l'acido l'EC
        tab.ph.events.push(m);
        tab.ec.events.push(m);
    }
}

async function fetchChartEvents(days) {
    try {
        const resp = await fetch(`http://${window.location.host}/api/chart_events/${days}`);
        if (!resp.ok) return [];
        const data = await resp.json();
        return Array.isArray(data) ? data : [];
    } catch (_) {
        return [];   // senza eventi i grafici restano comunque utilizzabili
    }
}

// Live: gli eventi arrivano con state_changed e scorrono via insieme ai punti
function addLiveEvent(msg) {
    const tab = charts.live;
    if (!tab || !tab.ph.events) return;
    const pump = msg.detail === 'pH' ? 'ph_down' : msg.detail === 'EC' ? 'nutrients' : null;
    const kind = { DOSING: 'dose', REFILLING: 'refill', IRRIGATING: 'irrigation' }[msg.state];
    if (!kind) return;
    const m = toMarker({ ts: msg.ts || Date.now(), kind, pump });
    for (const k of ['ph', 'ec']) {
        tab[k].events.push(m);
        if (tab[k].events.length > 30) tab[k].events.shift();
    }
}

function nearestIndex(arr, t) {
    let lo = 0, hi = arr.length - 1;
    while (lo < hi) {
        const mid = (lo + hi) >> 1;
        if (arr[mid] < t) lo = mid + 1; else hi = mid;
    }
    return (lo > 0 && t - arr[lo - 1] < arr[lo] - t) ? lo - 1 : lo;
}

/* Gli assi x sono a categorie (etichette testuali): ogni evento va sul punto
   più vicino nel tempo. Eventi fuori dalla finestra mostrata non si disegnano. */
function applyEventMarkers(obj) {
    if (!obj.events) return;
    const ts = obj.ts || [], ann = {}, byIdx = {};
    if (ts.length) {
        const first = ts[0], last = ts[ts.length - 1];
        const half = ts.length > 1 ? (last - first) / (ts.length - 1) / 2 : 0;
        obj.events.forEach((ev, i) => {
            if (ev.ts < first - half || ev.ts > last + half) return;
            const idx = nearestIndex(ts, ev.ts), st = EVENT_STYLE[ev.kind];
            ann[`ev${i}`] = { type: 'line', xMin: idx, xMax: idx, borderColor: st.color,
                              borderWidth: st.lane ? 3 : 2 };
            if (st.lane) {
                // tacca: altezza in frazione dell'asse y, qualunque sia la scala
                const at = (f) => ({ chart }) => { const y = chart.scales.y; return y.min + (y.max - y.min) * f; };
                ann[`ev${i}`].yMin = at(st.lane[0]);
                ann[`ev${i}`].yMax = at(st.lane[1]);
            }
            (byIdx[idx] = byIdx[idx] || []).push(ev.label);
        });
    }
    // Dettaglio nel tooltip del punto (footer): una linea di 2px è difficile da
    // centrare col mouse, il tooltip "index" del grafico invece si prende ovunque.
    obj._eventsByIdx = byIdx;
    obj._markers = ann;
    const a = obj.chart && obj.chart.options.plugins.annotation;
    if (a) {
        for (const k of Object.keys(a.annotations)) if (k.startsWith('ev')) delete a.annotations[k];
        Object.assign(a.annotations, ann);
    }
}

function eventLegendHTML(sensorKey, tabId) {
    const cfg = EVENT_TABS[tabId];
    if (!cfg || (sensorKey !== 'ph' && sensorKey !== 'ec')) return '';
    // Glifi = forma del marcatore: linea intera per le dosi, tacca alta/bassa
    // (le dosi grigie senza pompa registrata spariscono coi 30 gg del log: le
    // spiega il tooltip, non occupano la legenda)
    const items = [['dose_ph', '│'], ['dose_ec', '│'], ['refill', '▔']];
    if (cfg.irrigation) items.push(['irrigation', '▁']);
    return `<span class="chart-legend">${items.map(([k, glyph]) =>
        `<span class="chart-legend-item"><span style="color:${EVENT_STYLE[k].color}">${glyph}</span> ${EVENT_STYLE[k].label}</span>`).join('')}</span>`;
}

/* Soglie dal server → allarmi KPI, bande dei grafici, esito dosaggi. Prima le
   bande restavano ai valori cablati in RANGE_BANDS qualunque soglia fosse
   configurata; i grafici già creati vengono aggiornati in place. */
function applyThresholds(t) {
    for (const k of ['ph', 'ec']) {
        const min = t[`${k}_min`], max = t[`${k}_max`];
        KPI_ALERTS[k].min = RANGE_BANDS[k].min = min;
        KPI_ALERTS[k].max = RANGE_BANDS[k].max = max;
        for (const tab of Object.values(charts)) {
            const c = tab[k] && tab[k].chart;
            const box = c && c.options.plugins.annotation && c.options.plugins.annotation.annotations.optimalBand;
            if (box && (box.yMin !== min || box.yMax !== max)) {
                box.yMin = min;
                box.yMax = max;
                c.update('none');
            }
        }
    }
}

function newChart(ctx, obj, sensorKey) {
    const isDark = document.documentElement.getAttribute('data-theme') === 'dark';
    const gridColor = isDark ? 'rgba(255,255,255,0.06)' : 'rgba(0,0,0,0.08)';
    const tickColor = isDark ? '#8899a6' : '#666';

    const opts = {
        responsive: true,
        // L'altezza la decide .chart-box in CSS (per breakpoint): con il
        // rapporto 2:1 di default un grafico su telefono era alto 162px, di
        // cui ~100 mangiati dalle etichette ruotate.
        maintainAspectRatio: false,
        animation: false,
        scales: {
            y: { grid: { color: gridColor }, ticks: { color: tickColor } },
            x: { grid: { display: false }, ticks: { maxRotation: 45, minRotation: 45, color: tickColor } },
        },
        interaction: { mode: 'index', intersect: false },
        plugins: {
            legend: { display: false },
            tooltip: {
                displayColors: false,
                callbacks: {
                    title: () => '',
                    label: (context) => `${context.label}: ${context.parsed.y.toFixed(2)} ${obj.unit || ''}`,
                    footer: (items) => (obj._eventsByIdx && items.length && obj._eventsByIdx[items[0].dataIndex]) || [],
                },
            },
        },
    };

    // Range band annotation
    const band = RANGE_BANDS[sensorKey];
    if (band) {
        opts.plugins.annotation = {
            annotations: {
                optimalBand: {
                    type: 'box',
                    yMin: band.min,
                    yMax: band.max,
                    backgroundColor: band.color,
                    borderWidth: 0,
                },
                ...(obj._markers || {}),   // marcatori eventi (solo pH/EC)
            },
        };
    }

    return new Chart(ctx, { type: 'line', data: obj.data, options: opts });
}

function newChartData(borderColor, backgroundColor) {
    return {
        labels: [],
        datasets: [{
            data: [],
            borderColor: borderColor,
            backgroundColor: backgroundColor,
            borderWidth: 2,
            pointRadius: 2,
            tension: 0.3,
            fill: true,
        }],
    };
}

/* ================================================================
 *  SETTINGS / SYSTEM TAB
 * ================================================================ */

function buildSettingsHTML() {
    return `
        <!-- STATUS STRIP -->
        <div class="sysinfo-grid" id="sysinfo-grid">
            <div class="sysinfo-item"><span class="sysinfo-label">State</span><span class="sysinfo-value" id="sys-state">--</span></div>
            <div class="sysinfo-item"><span class="sysinfo-label">In state for</span><span class="sysinfo-value" id="sys-state-elapsed">--</span></div>
            <div class="sysinfo-item"><span class="sysinfo-label">Next irrigation</span><span class="sysinfo-value" id="sys-next-irrig">--</span></div>
            <div class="sysinfo-item"><span class="sysinfo-label">Uptime</span><span class="sysinfo-value" id="sys-uptime">--</span></div>
            <div class="sysinfo-item"><span class="sysinfo-label">Sensor interval</span><span class="sysinfo-value" id="sys-interval">--</span></div>
            <div class="sysinfo-item"><span class="sysinfo-label">Connection</span><span class="sysinfo-value sysinfo-conn" id="sys-conn">--</span></div>
        </div>

        <!-- CONFIGURATION GRID -->
        <div class="settings-grid">

            <!-- col 1: thresholds -->
            <div class="settings-section">
                <h3>pH / EC thresholds</h3>
                <div class="setting-row"><label>pH min</label><input type="number" step="0.1" id="cfg-ph-min" value="5.5"></div>
                <div class="setting-row"><label>pH max</label><input type="number" step="0.1" id="cfg-ph-max" value="6.5"></div>
                <div class="setting-row"><label>EC min (mS/cm)</label><input type="number" step="0.1" id="cfg-ec-min" value="1.0"></div>
                <div class="setting-row"><label>EC max (mS/cm)</label><input type="number" step="0.1" id="cfg-ec-max" value="2.0"></div>
                <div class="setting-row"><label>Sensor interval (s)</label><input type="number" step="1" id="cfg-interval" value="30"></div>
                <button class="btn btn-save" onclick="saveThresholds()">Save thresholds</button>
            </div>

            <!-- calibrazione EC (2 punti) -->
            <div class="settings-section">
                <h3>Calibrazione EC</h3>
                <p class="setting-hint">Conversione lineare a 2 punti: misura la tensione del sensore in soluzioni a EC nota.</p>
                <div class="setting-row"><label>V a 0 mS/cm</label><input type="number" step="0.01" id="cfg-ec-cal-v0" value="0"></div>
                <div class="setting-row"><label>V di riferimento</label><input type="number" step="0.01" id="cfg-ec-cal-vref" value="2.5"></div>
                <div class="setting-row"><label>mS/cm a V riferimento</label><input type="number" step="0.01" min="0" id="cfg-ec-cal-ref" value="1.5"></div>
                <div class="setting-row"><label>Compensazione termica (/°C, 0 = off)</label><input type="number" step="0.001" min="0" max="0.05" id="cfg-ec-cal-tcoef" value="0.02"></div>
                <button class="btn btn-save" onclick="saveEcCalibration()">Save calibrazione EC</button>
            </div>

            <!-- col 2: cycle timings -->
            <div class="settings-section">
                <h3>Cycle timings</h3>
                <div class="setting-row"><label>Irrigation (s)</label><input type="number" step="1" min="10" id="cfg-irrigation-sec" value="180"></div>
                <div class="setting-row"><label>Mixing (s)</label><input type="number" step="1" min="10" id="cfg-mixing-sec" value="300"></div>
                <div class="setting-row"><label>Dosing (s)</label><input type="number" step="1" min="1" id="cfg-dosing-sec" value="10"></div>
                <div class="setting-row"><label>Recirculation (s)</label><input type="number" step="1" min="10" id="cfg-recirculation-sec" value="120"></div>
                <div class="setting-row"><label>Refill timeout (s)</label><input type="number" step="1" min="10" id="cfg-refill-timeout-sec" value="120"></div>
                <div class="setting-row"><label>Drain wait (s)</label><input type="number" step="1" min="10" id="cfg-drain-wait-sec" value="300"></div>
                <div class="setting-row"><label for="cfg-water-off">Acqua di rabbocco chiusa</label><input type="checkbox" id="cfg-water-off"></div>
                <div class="setting-row"><label for="cfg-low-max-hours">Ore massime con acqua bassa</label><input type="number" step="1" min="1" max="720" id="cfg-low-max-hours" value="72"></div>
                <p class="setting-hint">Per l'inverno: con l'acqua chiusa il livello basso non blocca l'impianto, che continua a irrigare e dosare. Se resta basso oltre queste ore si ferma, per non far girare le pompe a secco.</p>
                <button class="btn btn-save" onclick="saveTimings()">Save timings</button>
            </div>

            <!-- col 3: livello vasca (ultrasuoni) -->
            <div class="settings-section">
                <h3>Livello vasca (ultrasuoni)</h3>
                <div class="setting-row">
                    <label>Sensore attivo</label>
                    <input type="checkbox" id="cfg-level-enabled">
                </div>
                <div class="setting-row"><label>Refill se distanza ≥ (cm)</label><input type="number" step="0.5" min="0" id="cfg-refill-distance" value="25"></div>
                <div class="setting-row"><label>Pieno se distanza ≤ (cm)</label><input type="number" step="0.5" min="0" id="cfg-full-distance" value="10"></div>
                <div class="setting-row"><label>Vasca vuota a (cm)</label><input type="number" step="0.5" min="0" id="cfg-tank-empty" value="30"></div>
                <div class="setting-row"><label>Vasca piena a (cm)</label><input type="number" step="0.5" min="0" id="cfg-tank-full" value="8"></div>
                <div class="setting-row"><label>Campioni mediana</label><input type="number" step="1" min="1" id="cfg-level-median" value="3"></div>
                <p class="setting-hint">La distanza cresce quando la vasca si svuota: refill &gt; pieno, vuota &gt; piena.</p>
                <button class="btn btn-save" onclick="saveLevelSensor()">Save livello vasca</button>
            </div>

            <!-- batteria LiTime (BLE, sola lettura) -->
            <div class="settings-section" id="battery-section">
                <h3>Batteria LiTime <span class="battery-conn" id="batt-conn">--</span></h3>
                <div class="battery-soc-wrap">
                    <div class="battery-soc-bar"><div class="battery-soc-fill" id="batt-soc-fill"></div></div>
                    <span class="battery-soc-label" id="batt-soc">--%</span>
                </div>
                <div class="sysinfo-grid battery-grid">
                    <div class="sysinfo-item"><span class="sysinfo-label">Tensione</span><span class="sysinfo-value" id="batt-voltage">--</span></div>
                    <div class="sysinfo-item"><span class="sysinfo-label">Corrente</span><span class="sysinfo-value" id="batt-current">--</span></div>
                    <div class="sysinfo-item"><span class="sysinfo-label">Potenza</span><span class="sysinfo-value" id="batt-power">--</span></div>
                    <div class="sysinfo-item"><span class="sysinfo-label">Capacità</span><span class="sysinfo-value" id="batt-cap">--</span></div>
                    <div class="sysinfo-item"><span class="sysinfo-label">SOH</span><span class="sysinfo-value" id="batt-soh">--</span></div>
                    <div class="sysinfo-item"><span class="sysinfo-label">Cicli</span><span class="sysinfo-value" id="batt-cycles">--</span></div>
                </div>
                <p class="setting-hint" id="batt-updated">In attesa di dati…</p>
            </div>

            <!-- schedule -->
            <div class="settings-section">
                <h3>Irrigation schedule</h3>
                <p class="setting-hint">Click hours to toggle them on / off</p>
                <div class="schedule-hours" id="schedule-hours"></div>
                <button class="btn btn-save" onclick="saveSchedule()">Save schedule</button>
            </div>

            <!-- data export -->
            <div class="settings-section">
                <h3>Data export</h3>
                <div class="settings-export-row">
                    <div class="export-range-row">
                        <span class="export-label">Period:</span>
                        <button class="btn-range" data-days="1">1 day</button>
                        <button class="btn-range" data-days="7">7 days</button>
                        <button class="btn-range active" data-days="14">14 days</button>
                        <button class="btn-range" data-days="30">1 month</button>
                        <button class="btn-range" data-days="90">3 months</button>
                        <button class="btn-range" data-days="365">1 year</button>
                    </div>
                    <div class="export-range-row">
                        <span class="export-label">Resolution:</span>
                        <button class="btn-aggr" data-aggr="1m">1 min</button>
                        <button class="btn-aggr active" data-aggr="5m">5 min</button>
                        <button class="btn-aggr" data-aggr="15m">15 min</button>
                        <button class="btn-aggr" data-aggr="1h">1 h</button>
                        <button class="btn-aggr" data-aggr="6h">6 h</button>
                    </div>
                    <div class="export-actions">
                        <button class="btn btn-save" onclick="exportFullCSV()">Export full CSV</button>
                        <p class="export-hint">Sensors, FSM state, dosing events and liquid refills.</p>
                    </div>
                </div>
            </div>

            <!-- test attuatori: uno alla volta, spegnimento automatico -->
            <div class="settings-section">
                <h3>Test attuatori</h3>
                <p class="setting-hint">Accende un attuatore per la durata scelta e lo spegne da solo. Solo a impianto fermo (IDLE); STOP ALL interrompe il test.</p>
                <div class="export-range-row">
                    <span class="export-label">Durata:</span>
                    ${[3, 5, 10, 30].map(s => `<button class="btn-test-dur${s === 5 ? ' active' : ''}" data-sec="${s}">${s} s</button>`).join('')}
                </div>
                <div class="pump-test-list">
                    ${PUMP_NAMES.map(p => `
                    <div class="pump-test-row">
                        <span class="pump-test-name">${PUMP_LABELS[p]}</span>
                        <span class="pump-test-state" id="ptest-${p}">OFF</span>
                        <button class="btn-pump-test" data-pump="${p}">Test</button>
                    </div>`).join('')}
                </div>
                <p class="pump-test-status" id="ptest-status" role="status" aria-live="polite"></p>
            </div>

        <!-- FSM HISTORY — inside config grid, full width -->
        <div class="settings-history-section">
            <div class="settings-history-header">
                <span class="settings-history-title">FSM history</span>
                <span class="settings-history-sub">Last 7 days · long IDLE periods filtered</span>
            </div>
            <div class="table-scroll">
                <table class="data-table fsm-table">
                    <thead><tr>
                        <th>Timestamp</th><th>State</th><th>Duration</th>
                    </tr></thead>
                    <tbody id="fsm-tbody"></tbody>
                </table>
            </div>
            <div class="pagination" id="fsm-pagination"></div>
        </div>
            </div>
`;}

async function loadSystemStatus() {
    try {
        const resp = await fetch(`http://${window.location.host}/api/system_status`);
        if (!resp.ok) return;
        const data = await resp.json();

        const el = (id) => document.getElementById(id);

        // Timer stato: ripristina dal server (elapsed noto, si sincronizza)
        if (data.state) {
            const statusEl = el('system-status');
            if (statusEl) {
                // Stesso formato di reconcileSystemState: prima qui si perdeva " · pH"
                statusEl.textContent = data.state_detail ? `${data.state} · ${data.state_detail}` : data.state;
                statusEl.className = 'status-value ' + data.state;
            }
            initStateTimer(data.state, data.state_duration_sec ?? null, data.state_elapsed_sec ?? 0);
        }

        // Uptime
        const hrs = Math.floor(data.uptime_sec / 3600);
        const mins = Math.floor((data.uptime_sec % 3600) / 60);
        if (el('sys-uptime')) el('sys-uptime').textContent = `${hrs}h ${mins}m`;
        if (el('sys-state')) el('sys-state').textContent = data.state;
        // Sincronizza stato pulsanti con lo stato FSM reale (es. dopo reload pagina)
        updateActionButtons(data.state);
        // Riconcilia anche la barra pompe dalla stessa fonte autorevole: prima la
        // barra si aggiornava SOLO su evento socket pump_status, quindi un evento
        // perso la lasciava bloccata (es. "Irrigazione" accesa a sistema IDLE).
        if (data.pumps) updatePumpStatus(data.pumps);
        if (el('sys-state-elapsed')) {
            const eSec = data.state_elapsed_sec;
            el('sys-state-elapsed').textContent = eSec > 60 ? `${Math.floor(eSec / 60)}m ${eSec % 60}s` : `${eSec}s`;
        }
        if (el('sys-next-irrig')) el('sys-next-irrig').textContent = data.next_irrigation;
        if (el('sys-interval')) el('sys-interval').textContent = `${data.sensor_interval}s`;

        // Update next irrigation badge in pump bar
        if (el('next-irrig-text')) el('next-irrig-text').textContent = data.next_irrigation;

        // Thresholds
        if (data.thresholds) {
            if (el('cfg-ph-min')) el('cfg-ph-min').value = data.thresholds.ph_min;
            if (el('cfg-ph-max')) el('cfg-ph-max').value = data.thresholds.ph_max;
            if (el('cfg-ec-min')) el('cfg-ec-min').value = data.thresholds.ec_min;
            if (el('cfg-ec-max')) el('cfg-ec-max').value = data.thresholds.ec_max;
            applyThresholds(data.thresholds);
        }
        if (el('cfg-interval')) el('cfg-interval').value = data.sensor_interval;

        // Timings
        if (data.timings) {
            if (el('cfg-irrigation-sec'))   el('cfg-irrigation-sec').value   = data.timings.irrigation_sec;
            if (el('cfg-mixing-sec'))        el('cfg-mixing-sec').value        = data.timings.mixing_sec;
            if (el('cfg-dosing-sec'))        el('cfg-dosing-sec').value        = data.timings.dosing_sec;
            if (el('cfg-recirculation-sec')) el('cfg-recirculation-sec').value = data.timings.recirculation_sec;
            if (el('cfg-refill-timeout-sec') && data.timings.refill_timeout_sec != null) el('cfg-refill-timeout-sec').value = data.timings.refill_timeout_sec;
            if (el('cfg-drain-wait-sec')     && data.timings.drain_wait_sec     != null) el('cfg-drain-wait-sec').value     = data.timings.drain_wait_sec;
        }

        if (data.refill) {
            if (el('cfg-water-off'))     el('cfg-water-off').checked   = !!data.refill.water_off;
            if (el('cfg-low-max-hours')) el('cfg-low-max-hours').value = data.refill.low_max_hours;
        }

        // Calibrazione EC
        if (data.ec_calibration) {
            const ec = data.ec_calibration;
            if (el('cfg-ec-cal-v0')   && ec.voltage_zero != null) el('cfg-ec-cal-v0').value   = ec.voltage_zero;
            if (el('cfg-ec-cal-vref') && ec.voltage_ref  != null) el('cfg-ec-cal-vref').value = ec.voltage_ref;
            if (el('cfg-ec-cal-ref')  && ec.ec_ref_ms    != null) el('cfg-ec-cal-ref').value  = ec.ec_ref_ms;
            if (el('cfg-ec-cal-tcoef') && ec.temp_coeff  != null) el('cfg-ec-cal-tcoef').value = ec.temp_coeff;
        }

        // Livello vasca (ultrasuoni)
        if (data.level_sensor) {
            const ls = data.level_sensor;
            if (el('cfg-level-enabled'))  el('cfg-level-enabled').checked = !!ls.enabled;
            if (el('cfg-refill-distance')) el('cfg-refill-distance').value = ls.refill_distance_cm;
            if (el('cfg-full-distance'))   el('cfg-full-distance').value   = ls.full_distance_cm;
            if (el('cfg-tank-empty'))      el('cfg-tank-empty').value      = ls.tank_empty_cm;
            if (el('cfg-tank-full'))       el('cfg-tank-full').value       = ls.tank_full_cm;
            if (el('cfg-level-median'))    el('cfg-level-median').value    = ls.median_samples;
        }

        // Batteria LiTime (sola lettura)
        updateBatteryCard(data.battery);

        // Schedule hours — chip cliccabili
        const container = el('schedule-hours');
        if (container && data.watering_hours) {
            _scheduleHours = new Set(data.watering_hours);
            renderScheduleChips(container, data.watering_hours);
        }

        bindExportButtons();
    } catch (e) {
        console.log('System status fetch error:', e.message);
    }
}

/* Carica la tabella FSM history. Chiamata SOLO all'ingresso del tab System:
   gli aggiornamenti successivi arrivano in real-time dal socket state_changed
   (vedi initSocketIO), quindi non serve ripeterla nel refresh dei 7s — prima
   ogni tick rifaceva una query storica completa lato server. */
async function loadFsmHistory() {
    const fsmRaw = await fetchFsmHistory(7);
    fsmData = (fsmRaw || [])
        .filter(r => !(r.state === 'IDLE' && r.duration_min !== null && r.duration_min > 60))
        .map(r => ({
            ts:       r.ts,
            state:    FSM_STATES_BY_NAME[r.state] || { name: r.state },
            duration: r.duration_min !== null ? String(r.duration_min) : '--',
        }));
    fsmPage = 0;
    renderFSMTable();
}

/* ── helpers save ──────────────────────────────────────────────── */
let _scheduleHours = new Set();

function renderScheduleChips(container, activeHours) {
    container.innerHTML = '';
    for (let h = 0; h < 24; h++) {
        const chip = document.createElement('div');
        chip.className = 'hour-chip' + (_scheduleHours.has(h) ? ' hour-active' : '');
        chip.textContent = String(h).padStart(2, '0');
        chip.title = `${String(h).padStart(2,'0')}:00`;
        chip.addEventListener('click', () => {
            if (_scheduleHours.has(h)) {
                _scheduleHours.delete(h);
                chip.classList.remove('hour-active');
            } else {
                _scheduleHours.add(h);
                chip.classList.add('hour-active');
            }
        });
        container.appendChild(chip);
    }
}

async function _postConfig(params, label) {
    try {
        const resp = await fetch(`http://${window.location.host}/api/config/update?${params}`);
        const data = await resp.json();
        if (data.status === 'ok') {
            showToast(`${label} salvato ✓`);
            loadSystemStatus();
        } else {
            showToast(`Error: ${data.message || 'sconosciuto'}`, true);
        }
    } catch (e) {
        showToast(`Error connessione: ${e.message}`, true);
    }
}

function showToast(msg, isError = false) {
    let t = document.getElementById('cfg-toast');
    if (!t) {
        t = document.createElement('div');
        t.id = 'cfg-toast';
        document.body.appendChild(t);
    }
    t.textContent = msg;
    t.className = 'cfg-toast' + (isError ? ' cfg-toast-error' : '');
    t.style.opacity = '1';
    clearTimeout(t._hide);
    t._hide = setTimeout(() => { t.style.opacity = '0'; }, 2500);
}

async function saveThresholds() {
    const el = (id) => document.getElementById(id);
    _postConfig(new URLSearchParams({
        ph_min:          el('cfg-ph-min')?.value || '',
        ph_max:          el('cfg-ph-max')?.value || '',
        ec_min:          el('cfg-ec-min')?.value || '',
        ec_max:          el('cfg-ec-max')?.value || '',
        sensor_interval: el('cfg-interval')?.value || '',
    }), 'Soglie');
}

async function saveTimings() {
    const el = (id) => document.getElementById(id);
    _postConfig(new URLSearchParams({
        irrigation_sec:    el('cfg-irrigation-sec')?.value   || '',
        mixing_sec:        el('cfg-mixing-sec')?.value       || '',
        dosing_sec:        el('cfg-dosing-sec')?.value       || '',
        recirculation_sec: el('cfg-recirculation-sec')?.value || '',
        refill_timeout_sec: el('cfg-refill-timeout-sec')?.value || '',
        drain_wait_sec:     el('cfg-drain-wait-sec')?.value     || '',
        water_off:          el('cfg-water-off')?.checked ? '1' : '0',
        low_max_hours:      el('cfg-low-max-hours')?.value || '',
    }), 'Tempi ciclo');
}

async function saveEcCalibration() {
    const el = (id) => document.getElementById(id);
    _postConfig(new URLSearchParams({
        ec_cal_v0:     el('cfg-ec-cal-v0')?.value   || '',
        ec_cal_vref:   el('cfg-ec-cal-vref')?.value || '',
        ec_cal_ref_ms: el('cfg-ec-cal-ref')?.value  || '',
        ec_cal_tcoef:  el('cfg-ec-cal-tcoef')?.value ?? '',   // "0" è valido: spegne la compensazione
    }), 'Calibrazione EC');
}

async function saveSchedule() {
    const hours = [..._scheduleHours].sort((a, b) => a - b).join(',');
    _postConfig(new URLSearchParams({ watering_hours: hours }), 'Schedule');
}

async function saveLevelSensor() {
    const el = (id) => document.getElementById(id);
    _postConfig(new URLSearchParams({
        level_enabled:        el('cfg-level-enabled')?.checked ? '1' : '0',
        refill_distance_cm:   el('cfg-refill-distance')?.value || '',
        full_distance_cm:     el('cfg-full-distance')?.value   || '',
        tank_empty_cm:        el('cfg-tank-empty')?.value      || '',
        tank_full_cm:         el('cfg-tank-full')?.value       || '',
        level_median_samples: el('cfg-level-median')?.value    || '',
    }), 'Livello vasca');
}

/* ================================================================
 *  CSV EXPORT (pagina System)
 * ================================================================ */

let _exportDays = 14;
let _exportAggr = "5m";

function bindExportButtons() {
    document.querySelectorAll('.btn-range').forEach(b => {
        b.onclick = () => {
            document.querySelectorAll('.btn-range').forEach(x => x.classList.remove('active'));
            b.classList.add('active');
            _exportDays = parseInt(b.dataset.days);
        };
    });
    document.querySelectorAll('.btn-aggr').forEach(b => {
        b.onclick = () => {
            document.querySelectorAll('.btn-aggr').forEach(x => x.classList.remove('active'));
            b.classList.add('active');
            _exportAggr = b.dataset.aggr;
        };
    });
}

async function exportFullCSV() {
    const btn = event && event.target ? event.target : null;
    const orig = btn ? btn.textContent : null;
    try {
        if (btn) { btn.disabled = true; btn.textContent = 'Esportazione in corso...'; }
        const resp = await fetch(`http://${window.location.host}/api/export_csv/${_exportDays}/${_exportAggr}`);
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        let csv = await resp.text();
        // WebUI serializza le stringhe come JSON: le de-serializza se necessario
        if (csv.startsWith('"') && csv.endsWith('"')) { try { csv = JSON.parse(csv); } catch(_) {} }
        if (csv.startsWith('error,')) throw new Error(csv.slice(6));
        const blob = new Blob([csv], { type: 'text/csv;charset=utf-8' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        const today = new Date().toISOString().slice(0, 10);
        a.href = url;
        a.download = `idroponica_full_${_exportDays}d_${today}.csv`;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        URL.revokeObjectURL(url);
    } catch (e) {
        showToast(`Export fallito: ${e.message}`, true);
    } finally {
        if (btn) { btn.disabled = false; btn.textContent = orig; }
    }
}

/* ================================================================
 *  TEST ATTUATORI (tab System)
 * ================================================================ */

let _pumpTestSec  = 5;
let _pumpTestBusy = false;   // un test alla volta (il backend li rifiuta comunque)
let _pumpTestTimer = null;   // fine test lato UI; STOP ALL lo anticipa (endPumpTest)
let _lastFsmState = null;    // aggiornato da updateActionButtons

function bindPumpTest() {
    document.querySelectorAll('.btn-test-dur').forEach(b => {
        b.onclick = () => {
            document.querySelectorAll('.btn-test-dur').forEach(x => x.classList.remove('active'));
            b.classList.add('active');
            _pumpTestSec = parseInt(b.dataset.sec);
        };
    });
    document.querySelectorAll('.btn-pump-test').forEach(b => {
        b.onclick = () => runPumpTest(b.dataset.pump);
    });
}

function setPumpTestButtons() {
    const enabled = _lastFsmState === 'IDLE' && !_pumpTestBusy;
    document.querySelectorAll('.btn-pump-test').forEach(b => {
        b.disabled = !enabled;
        b.title = enabled ? '' : (_pumpTestBusy ? 'Test in corso' : 'Solo a impianto fermo (IDLE)');
    });
}

async function runPumpTest(pump) {
    const label = PUMP_LABELS[pump];
    const st = document.getElementById('ptest-status');
    const setStatus = (text, isErr) => {
        if (!st) return;
        st.textContent = text;
        st.className = 'pump-test-status' + (isErr ? ' err' : '');
    };
    // Le dosatrici mandano acido e nutrienti veri: in vasca, se il tubo è lì.
    if ((pump === 'ph_down' || pump === 'nutrients') &&
        !confirm(`${label}: il liquido esce davvero dalla bottiglia (in vasca, o nel cilindro se l'hai messo sotto il tubo). Continuare?`)) return;
    try {
        const resp = await fetch(`http://${window.location.host}/api/pump_test/${pump}/${_pumpTestSec}`, { method: 'POST' });
        const data = await resp.json();
        if (data.status !== 'ok') { setStatus(`${label}: ${data.message || 'test rifiutato'}`, true); return; }
        _pumpTestBusy = true;
        setPumpTestButtons();
        setStatus(`${label} acceso per ${data.duration} s — STOP ALL per interrompere`);
        _pumpTestTimer = setTimeout(() => endPumpTest(`${label}: test di ${data.duration} s finito`),
                                    (data.duration + 1) * 1000);
    } catch (e) {
        setStatus(`${label}: errore di connessione (${e.message})`, true);
    }
}

function endPumpTest(msg) {
    if (!_pumpTestBusy) return;
    clearTimeout(_pumpTestTimer);
    _pumpTestBusy = false;
    setPumpTestButtons();
    const st = document.getElementById('ptest-status');
    if (st) { st.textContent = msg; st.className = 'pump-test-status'; }
}

/* ================================================================
 *  LIQUIDI — Fase 1 (configurazione bottiglie + test pompe)
 * ================================================================ */

let _liquidsState = null;

async function fetchLiquids() {
    try {
        const resp = await fetch(`http://${window.location.host}/api/liquids`);
        if (!resp.ok) return null;
        const data = await resp.json();
        if (data.error) return null;
        return data;
    } catch (e) {
        console.log('Liquids fetch error:', e.message);
        return null;
    }
}

async function loadLiquids() {
    _liquidsState = await fetchLiquids();
    renderLiquidsCards();
    if (_liquidsState) {
        const tankInput = document.getElementById('liq-tank-volume');
        if (tankInput) tankInput.value = _liquidsState.tank_volume_l;
        const hint = document.getElementById('liq-tank-hint');
        if (hint) {
            hint.textContent = _liquidsState.tank_calibrated_l
                ? `Calibrato: ${_liquidsState.tank_calibrated_l} L`
                : 'Valore nominale, calibrare misurando con secchio graduato';
        }
    }
}

/* Valori dinamici delle card bottiglia, condivisi tra build e update in-place. */
function _bottleCardDynamics(b) {
    const lvl = b.level_pct != null ? b.level_pct : 0;
    return {
        lvlPct: lvl,
        lvlClass: lvl < 15 ? 'liquids-bar-critical'
                : lvl < 35 ? 'liquids-bar-warn'
                : 'liquids-bar-ok',
        pct: `${lvl.toFixed(1)}%`,
        ml: `${(b.current_level_ml ?? 0).toFixed(0)} / ${(b.bottle_volume_ml ?? 0).toFixed(0)} ml`,
        conc: (b.concentration_g_l_estimated != null ? `${b.concentration_g_l_estimated} g/L` : '—')
            + ` <span class="badge ${
                  b.concentration_source === 'theoretical' ? 'badge-theo'
                : b.concentration_source === 'measured'    ? 'badge-meas'
                : 'badge-emp'}">${
                  b.concentration_source === 'theoretical' ? 'teorico'
                : b.concentration_source === 'measured'    ? 'misurato'
                : 'empirico'}</span>`,
        flow: `${(b.pump_flow_ml_min ?? 0).toFixed(2)} ml/min <span class="badge ${
                  b.pump_flow_source === 'calibrated' ? 'badge-meas' : 'badge-theo'}">${
                  b.pump_flow_source === 'calibrated' ? 'calibrato' : 'default'}</span>`,
        lastRefill: b.last_refill_ts ? fmtTs(b.last_refill_ts) : 'mai registrato',
        autonomy: b.autonomy
            ? `${b.autonomy.days_remaining} gg (consumo ~${b.autonomy.avg_ml_per_day} ml/d)`
            : '—',
    };
}

function _updateBottleCard(card, b) {
    const dyn = _bottleCardDynamics(b);
    const fill = card.querySelector('.liquids-level-fill');
    if (fill) {
        fill.className = 'liquids-level-fill ' + dyn.lvlClass;
        fill.style.width = dyn.lvlPct + '%';
    }
    card.querySelectorAll('[data-lv]').forEach(elx => {
        const k = elx.dataset.lv;
        if (k === 'conc' || k === 'flow') elx.innerHTML = dyn[k];
        else if (dyn[k] !== undefined) elx.textContent = dyn[k];
    });
}

// true → al prossimo renderLiquidsCards ricostruisce le card da zero
// (ingresso tab o dopo un salvataggio: input ri-sincronizzati dal server)
let _liquidsCardsStale = false;

function renderLiquidsCards() {
    const root = document.getElementById('liquids-cards');
    if (!root) return;
    if (!_liquidsState || !_liquidsState.bottles) {
        root.innerHTML = '<div class="liquids-empty">Caricamento bottiglie...</div>';
        return;
    }
    const bottles = _liquidsState.bottles;
    const ids = Object.keys(bottles);

    // Update in-place quando possibile: il rebuild integrale ad ogni
    // liquids_update richiudeva il <details> di configurazione e cancellava
    // i valori che l'utente stava digitando negli input delle bottiglie.
    const cards = root.querySelectorAll('.liquids-card');
    const haveAll = !_liquidsCardsStale && cards.length === ids.length &&
        ids.every(id => root.querySelector(`.liquids-card[data-bid="${id}"]`));
    if (haveAll) {
        ids.forEach(id => _updateBottleCard(
            root.querySelector(`.liquids-card[data-bid="${id}"]`), bottles[id]));
        return;
    }
    _liquidsCardsStale = false;
    root.innerHTML = ids.map(id => buildBottleCardHTML(id, bottles[id])).join('');
}

function buildBottleCardHTML(id, b) {
    const dyn = _bottleCardDynamics(b);

    return `
        <div class="liquids-card" data-bid="${id}">
            <div class="liquids-card-header">
                <span class="liquids-card-title">${b.name}</span>
                <span class="liquids-card-pump">pompa: ${b.pump_name}</span>
            </div>
            <div class="liquids-card-product">${b.product}</div>

            <div class="liquids-level-wrap">
                <div class="liquids-level-bar">
                    <div class="liquids-level-fill ${dyn.lvlClass}" style="width:${dyn.lvlPct}%"></div>
                </div>
                <div class="liquids-level-text">
                    <span class="liquids-level-pct" data-lv="pct">${dyn.pct}</span>
                    <span class="liquids-level-ml" data-lv="ml">${dyn.ml}</span>
                </div>
            </div>

            <div class="liquids-info-grid">
                <div class="liquids-info-row">
                    <span class="liquids-info-k">Concentrazione</span>
                    <span class="liquids-info-v" data-lv="conc">${dyn.conc}</span>
                </div>
                <div class="liquids-info-row">
                    <span class="liquids-info-k">Portata pompa</span>
                    <span class="liquids-info-v" data-lv="flow">${dyn.flow}</span>
                </div>
                <div class="liquids-info-row">
                    <span class="liquids-info-k">Ultimo rabbocco</span>
                    <span class="liquids-info-v" data-lv="lastRefill">${dyn.lastRefill}</span>
                </div>
                <div class="liquids-info-row">
                    <span class="liquids-info-k">Autonomia stimata</span>
                    <span class="liquids-info-v" data-lv="autonomy">${dyn.autonomy}</span>
                </div>
            </div>

            <details class="liquids-config">
                <summary>Configuration</summary>
                <div class="liquids-config-grid">
                    <label>Volume bottiglia (ml)
                        <input type="number" step="1" min="0" data-fld="bottle_volume_ml" value="${b.bottle_volume_ml ?? ''}">
                    </label>
                    <label>Prodotto puro
                        <input type="number" step="0.1" min="0" data-fld="pure_amount" value="${b.pure_amount ?? ''}">
                    </label>
                    <label>Unità
                        <select data-fld="pure_unit">
                            ${['ml', 'g', 'cc', 'misurini'].map(u => `<option value="${u}" ${b.pure_unit === u ? 'selected' : ''}>${u}</option>`).join('')}
                        </select>
                    </label>
                    <label>Acqua aggiunta (ml)
                        <input type="number" step="1" min="0" data-fld="water_added_ml" value="${b.water_added_ml ?? ''}">
                    </label>
                    <label>Densità (g/ml, liquidi)
                        <input type="number" step="0.001" min="0" data-fld="density_g_ml" value="${b.density_g_ml ?? ''}">
                    </label>
                    <label>Peso 1 misurino (g)
                        <input type="number" step="0.01" min="0" data-fld="scoop_grams" value="${b.scoop_grams ?? ''}" placeholder="se hai una bilancia">
                    </label>
                    <label>Portata pompa (ml/min)
                        <input type="number" step="0.01" min="0" data-fld="pump_flow_ml_min" value="${b.pump_flow_ml_min ?? ''}">
                    </label>
                    <label>Livello attuale (ml)
                        <input type="number" step="1" min="0" data-fld="current_level_ml" value="${(b.current_level_ml ?? 0).toFixed(0)}">
                    </label>
                </div>
                <div class="liquids-config-actions">
                    <button class="btn btn-save liquids-btn-sm" onclick="saveBottleConfig('${id}')">Save configurazione</button>
                    <button class="btn btn-dose liquids-btn-sm" onclick="recordBottleRefill('${id}')">Registra rabbocco (Level = pieno)</button>
                </div>
            </details>

            <div class="liquids-tests">
                <span class="liquids-tests-label">Pump test (calibrazione portata):</span>
                <button class="btn btn-dose liquids-btn-test" onclick="pumpTest('${b.pump_name}', 5)">5s</button>
                <button class="btn btn-dose liquids-btn-test" onclick="pumpTest('${b.pump_name}', 10)">10s</button>
                <button class="btn btn-dose liquids-btn-test" onclick="pumpTest('${b.pump_name}', 30)">30s</button>
                <span class="liquids-test-status" id="liq-test-${id}-status"></span>
            </div>
            <div class="liquids-calib" id="liq-calib-${id}" style="display:none">
                <span>Quanti ml hai raccolto?</span>
                <input type="number" step="0.1" min="0" id="liq-calib-${id}-ml" placeholder="ml">
                <button class="btn btn-save liquids-btn-sm" onclick="submitPumpCalib('${b.pump_name}', '${id}')">Save calibrazione</button>
                <button class="btn liquids-btn-sm" onclick="cancelPumpCalib('${id}')">Annulla</button>
            </div>
        </div>`;
}

async function saveBottleConfig(bottleId) {
    const card = document.querySelector(`.liquids-card[data-bid="${bottleId}"]`);
    if (!card) return;
    const fields = {};
    const params = new URLSearchParams();
    card.querySelectorAll('[data-fld]').forEach(el => {
        const key = el.dataset.fld;
        let val = el.value;
        if (el.tagName === 'INPUT' && el.type === 'number') {
            val = val === '' ? null : parseFloat(val);
        }
        fields[key] = val;
        // Invia anche come query param (pattern affidabile per App Lab WebUI)
        if (val !== null && val !== '' && val !== undefined) {
            params.append(key, val);
        }
    });
    try {
        const url = `http://${window.location.host}/api/liquids/config/${bottleId}?${params.toString()}`;
        const resp = await fetch(url, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(fields),
        });
        const data = await resp.json();
        if (data.status === 'ok') {
            _liquidsCardsStale = true;   // rebuild: input confermati dal server
            await loadLiquids();
        } else {
            showToast('Save error: ' + (data.message || 'unknown'), true);
        }
    } catch (e) {
        showToast('Connection error: ' + e.message, true);
    }
}

async function recordBottleRefill(bottleId) {
    if (!confirm('Confermi rabbocco? Il Level tornerà al valore massimo della bottiglia.')) return;
    const card = document.querySelector(`.liquids-card[data-bid="${bottleId}"]`);
    const fields = {};
    if (card) {
        card.querySelectorAll('[data-fld]').forEach(el => {
            const key = el.dataset.fld;
            let val = el.value;
            if (el.tagName === 'INPUT' && el.type === 'number') {
                val = val === '' ? null : parseFloat(val);
            }
            fields[key] = val;
        });
    }
    try {
        const resp = await fetch(`http://${window.location.host}/api/liquids/refill/${bottleId}`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(fields),
        });
        const data = await resp.json();
        if (data.status === 'ok') {
            // loadDosaggiTab include già loadLiquids: la chiamata separata
            // precedente duplicava il fetch di /api/liquids.
            _liquidsCardsStale = true;   // rebuild: livello pieno confermato dal server
            loadDosaggiTab();
        } else {
            showToast('Error: ' + (data.message || 'unknown'), true);
        }
    } catch (e) {
        showToast('Connection error: ' + e.message, true);
    }
}

async function pumpTest(pumpName, durationSec) {
    const bid = pumpName === 'ph_down' ? 'ph_down' : 'nutrients';
    const statusEl = document.getElementById(`liq-test-${bid}-status`);
    const calibEl  = document.getElementById(`liq-calib-${bid}`);
    if (statusEl) {
        statusEl.textContent = `Test in corso: ${durationSec}s — metti cilindro graduato sotto il tubo!`;
        statusEl.className = 'liquids-test-status pending';
    }
    try {
        const resp = await fetch(`http://${window.location.host}/api/liquids/pump_test/${pumpName}/${durationSec}`, {
            method: 'POST'
        });
        const data = await resp.json();
        if (data.status === 'ok') {
            // Aspetta la fine del test, poi mostra form per inserire ml misurati
            setTimeout(() => {
                if (statusEl) {
                    statusEl.textContent = `Test ${durationSec}s completato. Inserisci ml raccolti:`;
                    statusEl.className = 'liquids-test-status ok';
                }
                if (calibEl) {
                    calibEl.style.display = 'flex';
                    calibEl.dataset.duration = durationSec;
                }
            }, (durationSec + 1) * 1000);
        } else {
            if (statusEl) {
                statusEl.textContent = 'Error: ' + (data.message || 'sconosciuto');
                statusEl.className = 'liquids-test-status err';
            }
        }
    } catch (e) {
        if (statusEl) {
            statusEl.textContent = 'Error connessione: ' + e.message;
            statusEl.className = 'liquids-test-status err';
        }
    }
}

async function submitPumpCalib(pumpName, bottleId) {
    const calibEl = document.getElementById(`liq-calib-${bottleId}`);
    const input   = document.getElementById(`liq-calib-${bottleId}-ml`);
    if (!input || !calibEl) return;
    const ml  = parseFloat(input.value);
    const dur = parseFloat(calibEl.dataset.duration || '0');
    if (!ml || ml <= 0 || !dur) {
        showToast('Please enter a valid ml value.', true);
        return;
    }
    try {
        const resp = await fetch(`http://${window.location.host}/api/liquids/pump_calibrate/${pumpName}/${dur}/${ml}`, {
            method: 'POST'
        });
        const data = await resp.json();
        if (data.status === 'ok') {
            calibEl.style.display = 'none';
            input.value = '';
            _liquidsCardsStale = true;   // rebuild: portata calibrata dal server
            await loadLiquids();
        } else {
            showToast('Error: ' + (data.message || 'unknown'), true);
        }
    } catch (e) {
        showToast('Connection error: ' + e.message, true);
    }
}

function cancelPumpCalib(bottleId) {
    const calibEl = document.getElementById(`liq-calib-${bottleId}`);
    const input   = document.getElementById(`liq-calib-${bottleId}-ml`);
    if (calibEl) calibEl.style.display = 'none';
    if (input) input.value = '';
}

/* ================================================================
 *  FASE 2 — PID + Consumi (UI)
 * ================================================================ */

let _pidStatus = null;
const _consumptionCharts = { ph_down: null, nutrients: null };
let _consumptionDays = 30;
let _consumptionData = { ph_down: null, nutrients: null };

async function loadPidStatus() {
    try {
        const resp = await fetch(`http://${window.location.host}/api/pid/status`);
        if (!resp.ok) return;
        const data = await resp.json();
        if (data.status === 'ok') {
            _pidStatus = data.pid;
            renderPidCards();
        }
    } catch (e) {
        console.log('PID status fetch error:', e.message);
    }
}

/* Valori dinamici delle card PID, condivisi tra build iniziale e update
   in-place (così formattazione e logica restano in un punto solo). */
function _pidCardDynamics(kind, loop, setpoints) {
    const params = loop.params     || {};
    const rawP   = loop.raw_params || {};
    const st     = loop.state      || {};
    const isPh   = kind === 'ph';
    const sp     = setpoints[kind];
    const unit   = isPh ? '' : ' mS/cm';
    const badges =
        (st.in_lockout ? '<span class="badge badge-err">LOCKOUT</span>'
                       : '<span class="badge badge-meas">OK</span>')
      + (st.noisy_count > 0 ? ` <span class="badge badge-warn">σ rumoroso (${st.noisy_count})</span>` : '')
      + (st.ineffective_count > 0 ? ` <span class="badge badge-warn">${st.ineffective_count} cicli inefficaci</span>` : '');
    return {
        badges,
        setpoint: sp != null ? sp.toFixed(2) + unit : '–',
        err:      (st.last_error != null) ? st.last_error.toFixed(3) : '–',
        u:        (st.last_u_ml != null) ? st.last_u_ml.toFixed(2) + ' ml' : '–',
        integral: (st.integral != null) ? st.integral.toFixed(3) : '–',
        hourly:   (st.hourly_dispensed_ml != null)
                  ? st.hourly_dispensed_ml.toFixed(2) + ' / ' +
                    (params.dose_max_per_hour_ml || 0).toFixed(1) + ' ml'
                  : '–',
        sigma:    st.last_sigma != null ? st.last_sigma.toFixed(3) : '–',
        paramsMode: `Parametri (effettivi: ${rawP.kp != params.kp ? 'ultra-conservativi' : 'nominali'})`,
        effective:  `Effettivi: kp=${params.kp ?? '–'}, ki=${params.ki ?? '–'}, dose_max=${params.dose_max_per_cycle_ml ?? '–'} ml`,
    };
}

// true → al prossimo renderPidCards ricostruisce le card da zero (usato dopo
// un salvataggio config, quando gli input vanno ri-sincronizzati dal server)
let _pidCardsStale = false;

function renderPidCards() {
    const root = document.getElementById('pid-cards');
    if (!root || !_pidStatus) return;

    // Master badge & checkboxes
    const badge = document.getElementById('pid-master-badge');
    if (badge) {
        if (_pidStatus.enabled) {
            badge.className = 'badge badge-meas';
            badge.textContent = 'ATTIVO';
        } else {
            badge.className = 'badge badge-warn';
            badge.textContent = 'DRY-RUN';
        }
    }
    const cbEnabled = document.getElementById('pid-enabled-cb');
    if (cbEnabled) cbEnabled.checked = !!_pidStatus.enabled;
    const cbUltra = document.getElementById('pid-ultra-cb');
    if (cbUltra) cbUltra.checked = !!_pidStatus.ultra_conservative;

    // Update in-place quando le card esistono già: il rebuild integrale ad
    // ogni push socket pid_status richiudeva i <details> aperti e cancellava
    // i parametri che l'utente stava digitando negli input.
    const haveCards = root.querySelector('.pid-card[data-loop="ph"]')
                   && root.querySelector('.pid-card[data-loop="ec"]');
    if (haveCards && !_pidCardsStale) {
        ['ph', 'ec'].forEach(k => {
            const card = root.querySelector(`.pid-card[data-loop="${k}"]`);
            const dyn  = _pidCardDynamics(k, _pidStatus[k] || {}, _pidStatus.setpoints || {});
            card.querySelectorAll('[data-pv]').forEach(elx => {
                const key = elx.dataset.pv;
                if (key === 'badges') elx.innerHTML = dyn.badges;
                else if (dyn[key] !== undefined) elx.textContent = dyn[key];
            });
        });
        return;
    }
    _pidCardsStale = false;

    // Card pH + EC affiancate (build iniziale o forzata post-salvataggio)
    root.innerHTML = ['ph', 'ec'].map(k => buildPidCardHTML(k, _pidStatus[k] || {},
                                                            _pidStatus.setpoints || {})).join('');
}

function buildPidCardHTML(kind, loop, setpoints) {
    const rawP = loop.raw_params || {};
    const isPh = kind === 'ph';
    const dyn  = _pidCardDynamics(kind, loop, setpoints);
    return `
    <div class="pid-card" data-loop="${kind}">
        <div class="pid-card-header">
            <span class="pid-card-title">${isPh ? 'pH' : 'EC'} loop</span>
            <span data-pv="badges">${dyn.badges}</span>
        </div>
        <div class="pid-card-grid">
            <div class="pid-info-row"><span>Setpoint</span><b data-pv="setpoint">${dyn.setpoint}</b></div>
            <div class="pid-info-row"><span>Ultimo errore</span><b data-pv="err">${dyn.err}</b></div>
            <div class="pid-info-row"><span>Output (u)</span><b data-pv="u">${dyn.u}</b></div>
            <div class="pid-info-row"><span>Integratore</span><b data-pv="integral">${dyn.integral}</b></div>
            <div class="pid-info-row"><span>Dispensato 1h</span><b data-pv="hourly">${dyn.hourly}</b></div>
            <div class="pid-info-row"><span>σ ultima lettura</span><b data-pv="sigma">${dyn.sigma}</b></div>
        </div>
        <details class="pid-params">
            <summary data-pv="paramsMode">${dyn.paramsMode}</summary>
            <div class="pid-params-grid">
                <label>Kp <input type="number" step="0.01" min="0" data-pid="${kind}" data-fld="kp" value="${rawP.kp ?? ''}"></label>
                <label>Ki <input type="number" step="0.001" min="0" data-pid="${kind}" data-fld="ki" value="${rawP.ki ?? ''}"></label>
                <label>Kd <input type="number" step="0.01" min="0" data-pid="${kind}" data-fld="kd" value="${rawP.kd ?? ''}"></label>
                <label>Deadband <input type="number" step="0.01" min="0" data-pid="${kind}" data-fld="deadband" value="${rawP.deadband ?? ''}"></label>
                <label>Dose max/ciclo (ml) <input type="number" step="0.1" min="0" data-pid="${kind}" data-fld="dose_max_per_cycle_ml" value="${rawP.dose_max_per_cycle_ml ?? ''}"></label>
                <label>Dose max/ora (ml) <input type="number" step="0.5" min="0" data-pid="${kind}" data-fld="dose_max_per_hour_ml" value="${rawP.dose_max_per_hour_ml ?? ''}"></label>
                <label>Dose min (sec) <input type="number" step="1" min="1" data-pid="${kind}" data-fld="dose_min_sec" value="${rawP.dose_min_sec ?? ''}"></label>
                <label>Dose max (sec) <input type="number" step="1" min="1" data-pid="${kind}" data-fld="dose_max_sec" value="${rawP.dose_max_sec ?? ''}"></label>
            </div>
            <button class="btn btn-save liquids-btn-sm" onclick="savePidParams('${kind}')">Save ${kind.toUpperCase()}</button>
        </details>
        <div class="pid-effective">
            <small data-pv="effective">${dyn.effective}</small>
        </div>
    </div>`;
}

async function togglePidEnabled() {
    const cb = document.getElementById('pid-enabled-cb');
    if (!cb) return;
    const wantEnable = cb.checked;
    if (wantEnable) {
        const ok = confirm('Attivare il PID significa che le pompe verranno azionate AUTOMATICAMENTE.\n\n' +
                           'Hai già calibrato volumetricamente le pompe? (Pump test 30s × 3, ml raccolti inseriti)\n\n' +
                           'Premi OK per attivare, Annulla per restare in dry-run.');
        if (!ok) {
            cb.checked = false;
            return;
        }
    }
    await postPidConfig({ pid_enabled: wantEnable });
}

async function toggleUltraConservative() {
    const cb = document.getElementById('pid-ultra-cb');
    if (!cb) return;
    await postPidConfig({ ultra_conservative: cb.checked });
}

async function savePidParams(kind) {
    const root = document.getElementById('pid-cards');
    if (!root) return;
    const patch = {};
    root.querySelectorAll(`[data-pid="${kind}"]`).forEach(el => {
        const fld = el.dataset.fld;
        const v = el.value;
        if (v !== '' && v != null) {
            patch[fld] = parseFloat(v);
        }
    });
    await postPidConfig({ [kind]: patch });
}

async function resetPidLockouts() {
    try {
        const resp = await fetch(`http://${window.location.host}/api/pid/reset`);
        const data = await resp.json();
        if (data.status === 'ok') {
            _pidCardsStale = true;   // ri-sincronizza anche gli input dal server
            await loadPidStatus();
        }
    } catch (e) {
        showToast('Error reset PID: ' + e.message, true);
    }
}

async function postPidConfig(body) {
    // Appiattisce i campi nested (ph/ec) come ph_kp, ec_ki, ecc.
    // necessario per il fallback query-params del framework App Lab WebUI.
    const params = new URLSearchParams();
    for (const [k, v] of Object.entries(body)) {
        if (v !== null && v !== undefined && typeof v !== 'object') {
            params.append(k, v);
        } else if (typeof v === 'object' && v !== null) {
            for (const [fld, val] of Object.entries(v)) {
                if (val !== null && val !== undefined) {
                    params.append(`${k}_${fld}`, val);
                }
            }
        }
    }
    try {
        const resp = await fetch(
            `http://${window.location.host}/api/pid/config?${params.toString()}`,
            {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(body),
            }
        );
        const data = await resp.json();
        if (data.status === 'ok') {
            _pidStatus = null;       // forza reload completo
            _pidCardsStale = true;   // rebuild card: input ri-sincronizzati dal server
            await loadPidStatus();
        } else {
            showToast('Error: ' + (data.message || 'unknown'), true);
        }
    } catch (e) {
        showToast('Connection error: ' + e.message, true);
    }
}

function showPidAlert(msg) {
    const root = document.getElementById('consumption-alerts');
    if (!root) return;
    const div = document.createElement('div');
    const sev = (msg.type === 'ineffective_lockout' || msg.type === 'bottle_low' || msg.type === 'bottle_empty')
                ? 'consumption-alert-err' : 'consumption-alert-warn';
    div.className = 'consumption-alert ' + sev;
    div.textContent = `[${(msg.kind || '').toUpperCase()}] ${msg.message || msg.type || 'alert PID'}`;
    root.prepend(div);
    setTimeout(() => div.remove(), 30000);
}

/* ---------- Consumption charts (Chart.js) ---------- */

async function fetchConsumption(bottleId, days) {
    try {
        const resp = await fetch(`http://${window.location.host}/api/liquids/consumption/${bottleId}/${days}`);
        if (!resp.ok) return null;
        const data = await resp.json();
        if (data.status !== 'ok' && data.error) return null;
        return data;
    } catch (e) {
        console.log('Consumption fetch error:', e.message);
        return null;
    }
}

async function loadConsumptionCharts(days) {
    _consumptionDays = days || _consumptionDays;
    const [phD, nuD] = await Promise.all([
        fetchConsumption('ph_down', _consumptionDays),
        fetchConsumption('nutrients', _consumptionDays),
    ]);
    _consumptionData = { ph_down: phD, nutrients: nuD };
    renderConsumptionChart('ph_down', phD);
    renderConsumptionChart('nutrients', nuD);
    renderConsumptionAlerts();
}

function renderConsumptionChart(bottleId, data) {
    const canvas = document.getElementById(`cons-chart-${bottleId}`);
    if (!canvas || !data) return;
    if (typeof Chart === 'undefined') {
        console.log('Chart.js non caricato, salto chart consumi');
        return;
    }
    // Distruggi chart precedente
    if (_consumptionCharts[bottleId]) {
        try { _consumptionCharts[bottleId].destroy(); } catch (e) {}
        _consumptionCharts[bottleId] = null;
    }
    const histLabels = (data.history || []).map(h => {
        const d = new Date(h.ts);
        return d.toISOString().slice(5, 10);
    });
    const histValues = (data.history || []).map(h => h.ml);
    const forecast = data.forecast || [];
    // Etichette per forecast: estrapola i giorni successivi all'ultimo storico
    const lastTs = (data.history || []).length
                 ? data.history[data.history.length - 1].ts
                 : Date.now();
    const forecastLabels = forecast.map(f => {
        const d = new Date(lastTs + f.day_offset * 86400000);
        return d.toISOString().slice(5, 10);
    });
    const forecastValues = forecast.map(f => f.ml);
    const forecastLow    = forecast.map(f => f.ml_low);
    const forecastHigh   = forecast.map(f => f.ml_high);
    const allLabels = histLabels.concat(forecastLabels);
    // Padding: il dataset storico riempie i primi N punti, poi null per forecast
    const padBack = new Array(forecast.length).fill(null);
    const padFront = new Array(histValues.length).fill(null);

    _consumptionCharts[bottleId] = new Chart(canvas, {
        type: 'line',
        data: {
            labels: allLabels,
            datasets: [
                {
                    label: 'Consumo storico (ml/gg)',
                    data: histValues.concat(padBack),
                    borderColor: bottleId === 'ph_down' ? '#e07b39' : '#4caf7d',
                    backgroundColor: bottleId === 'ph_down' ? 'rgba(224,123,57,0.12)' : 'rgba(76,175,125,0.12)',
                    tension: 0.3,
                    fill: false,
                    pointRadius: 2,
                },
                {
                    label: 'Forecast (ml/gg)',
                    data: padFront.concat(forecastValues),
                    borderColor: '#888',
                    borderDash: [4, 4],
                    fill: false,
                    pointRadius: 1,
                },
                {
                    label: 'Banda alta (+2σ)',
                    data: padFront.concat(forecastHigh),
                    borderColor: 'rgba(150,150,150,0.4)',
                    borderDash: [2, 2],
                    fill: '+1',
                    backgroundColor: 'rgba(150,150,150,0.08)',
                    pointRadius: 0,
                },
                {
                    label: 'Banda bassa (-2σ)',
                    data: padFront.concat(forecastLow),
                    borderColor: 'rgba(150,150,150,0.4)',
                    borderDash: [2, 2],
                    fill: false,
                    pointRadius: 0,
                },
            ],
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            scales: {
                y: { beginAtZero: true, title: { display: true, text: 'ml / giorno' } },
            },
            plugins: {
                legend: { position: 'bottom', labels: { boxWidth: 12, font: { size: 10 } } },
                tooltip: { mode: 'index', intersect: false },
            },
        },
    });
}

function renderConsumptionAlerts() {
    const root = document.getElementById('consumption-alerts');
    if (!root) return;
    // Mantieni eventuali pid_alert già aggiunti, aggiungi i nuovi solo se mancanti
    // Strategia semplice: pulisci e ridisegna le anomalie/bottiglie basse.
    const persistent = [];
    ['ph_down', 'nutrients'].forEach(bid => {
        const d = _consumptionData[bid];
        if (!d) return;
        const label = bid === 'ph_down' ? 'pH Down' : 'Nutrients';
        if (d.anomaly && d.anomaly.anomaly) {
            persistent.push({
                cls: 'consumption-alert-warn',
                text: `Consumo anomalo ${label}: oggi ${d.anomaly.today_ml} ml (z=${d.anomaly.z_score}, μ=${d.anomaly.mu_baseline}). Controlla sensori o perdite.`,
            });
        }
        if (d.autonomy && d.autonomy.days_remaining != null && d.autonomy.days_remaining < 3) {
            persistent.push({
                cls: 'consumption-alert-err',
                text: `Autonomia ${label}: ${d.autonomy.days_remaining} gg residui (min ${d.autonomy.days_low}). Rabbocco a breve.`,
            });
        }
    });
    // Filtra fuori i vecchi alert persistenti (li ridisegnamo); mantieni i pid_alert recenti
    root.querySelectorAll('.consumption-alert-persist').forEach(el => el.remove());
    persistent.forEach(p => {
        const div = document.createElement('div');
        div.className = `consumption-alert consumption-alert-persist ${p.cls}`;
        div.textContent = p.text;
        root.appendChild(div);
    });
}

async function saveTankVolume() {
    const inp = document.getElementById('liq-tank-volume');
    if (!inp) return;
    const v = parseFloat(inp.value);
    if (!v || v <= 0) { showToast('Invalid volume', true); return; }
    try {
        const resp = await fetch(`http://${window.location.host}/api/liquids/tank?volume_l=${v}`, {
            method: 'GET'
        });
        const data = await resp.json();
        if (data.status === 'ok') {
            await loadLiquids();
        } else {
            showToast('Error: ' + (data.message || 'unknown'), true);
        }
    } catch (e) {
        showToast('Connection error: ' + e.message, true);
    }
}

/* ================================================================
 *  MANUAL DOSING
 * ================================================================ */

let _doseRefreshTimer = null;

function updateDoseDurationLabel() {
    const slider = document.getElementById('dose-duration');
    const label = document.getElementById('dose-duration-label');
    if (slider && label) label.textContent = slider.value + 's';
}

let _manualCooldownUntil = 0;   // Date.now() di fine cooldown dosaggio manuale (da system_status)

/* Tab Dosing: disegnato dai dati già in pagina (socket + riallineamento dei 7s),
   nessuna richiesta. Prima interrogava /api/current_sensors ogni 5s: una
   chiamata all'MCU sul bridge per ogni browser con il tab aperto. */
function renderDoseSensors() {
    if (document.hidden) return;
    const el = (id) => document.getElementById(id);
    const ph = kpiState.ph.current, ec = kpiState.ec.current;
    const levelOk = kpiState.level.current !== 0;          // null = non ancora letto
    const t = KPI_ALERTS;
    const fsm = _lastFsmState || '--';
    const cooldown = Math.max(0, Math.ceil((_manualCooldownUntil - Date.now()) / 1000));
    const cls = (v, r) => 'dose-sensor-value' + (v == null ? '' : v < r.min ? ' dose-low' : v > r.max ? ' dose-high' : ' dose-ok');

    if (el('dose-ph-current')) { el('dose-ph-current').textContent = ph != null ? ph.toFixed(2) : '--'; el('dose-ph-current').className = cls(ph, t.ph); }
    if (el('dose-ph-range'))   el('dose-ph-range').textContent = `${t.ph.min} - ${t.ph.max}`;
    if (el('dose-ec-current')) { el('dose-ec-current').textContent = ec != null ? ec.toFixed(3) : '--'; el('dose-ec-current').className = cls(ec, t.ec); }
    if (el('dose-ec-range'))   el('dose-ec-range').textContent = `${t.ec.min} - ${t.ec.max}`;
    if (el('dose-fsm-state')) {
        el('dose-fsm-state').textContent = fsm;
        el('dose-fsm-state').className = 'dose-sensor-value' + (fsm === 'IDLE' ? ' dose-ok' : ' dose-warn');
    }
    if (el('dose-cooldown')) {
        el('dose-cooldown').textContent = cooldown > 0 ? cooldown + 's' : 'Pronto';
        el('dose-cooldown').className = 'dose-sensor-value' + (cooldown > 0 ? ' dose-warn' : ' dose-ok');
    }

    // Enable/disable buttons
    const hasData = ph != null && ec != null;
    const canDose = hasData && fsm === 'IDLE' && cooldown === 0 && levelOk;
    const btnPh = el('btn-dose-ph');
    const btnEc = el('btn-dose-ec');
    if (btnPh && !btnPh.classList.contains('dosing-active')) {
        btnPh.disabled = !canDose || ph <= t.ph.min;
        btnPh.title = ph != null && ph <= t.ph.min ? `pH gia basso (${ph.toFixed(2)})`
                    : !canDose ? 'Attendere stato IDLE e cooldown' : '';
    }
    if (btnEc && !btnEc.classList.contains('dosing-active')) {
        btnEc.disabled = !canDose || ec >= t.ec.max;
        btnEc.title = ec != null && ec >= t.ec.max ? `EC gia alto (${ec.toFixed(3)})`
                    : !canDose ? 'Attendere stato IDLE e cooldown' : '';
    }

    // Motivo sempre visibile sotto i pulsanti quando il dosaggio è bloccato
    // (prima l'unico segnale era il tooltip: "i pulsanti non rispondono").
    const hintEl = el('dose-gate-hint');
    if (hintEl) {
        let hint = '';
        if (!hasData)                 hint = 'In attesa della prima lettura dei sensori';
        else if (!levelOk)            hint = '⚠ Livello acqua basso: dosaggio bloccato per sicurezza';
        else if (fsm !== 'IDLE')      hint = `Dosaggio manuale disponibile solo a riposo — stato attuale: ${fsm}`;
        else if (cooldown > 0)        hint = `Cooldown dosaggio attivo: attendere ${cooldown}s`;
        hintEl.textContent = hint;
        hintEl.style.display = hint ? 'block' : 'none';
    }
}

async function manualDose(pump) {
    const duration = document.getElementById('dose-duration')?.value || '5';
    const feedback = document.getElementById('dose-feedback');
    const btn = document.getElementById(pump === 'ph_down' ? 'btn-dose-ph' : 'btn-dose-ec');

    if (btn) { btn.disabled = true; btn.classList.add('dosing-active'); }
    if (feedback) { feedback.style.display = 'block'; feedback.className = 'dose-feedback dose-feedback-pending'; feedback.textContent = `Dosaggio ${pump === 'ph_down' ? 'pH Down' : 'Nutrients'} in corso (${duration}s)...`; }

    try {
        const resp = await fetch(`http://${window.location.host}/api/manual_dose/${pump}/${duration}`);
        const data = await resp.json();

        if (data.status === 'ok') {
            reconcileSystemState();   // stato DOSING + cooldown dal server, subito
            if (feedback) {
                feedback.className = 'dose-feedback dose-feedback-ok';
                feedback.textContent = `Dosaggio avviato: ${pump === 'ph_down' ? 'pH Down' : 'Nutrients'} per ${data.duration}s (pH: ${data.sensors_before.ph}, EC: ${data.sensors_before.ec})`;
            }
            // Attendi fine dosaggio poi aggiorna sensori e livelli liquidi
            setTimeout(() => {
                reconcileSystemState();
                loadLiquids();   // fix bug #5: reload diretto livelli — non dipendere solo dal socket
                if (btn) btn.classList.remove('dosing-active');
            }, (data.duration + 2) * 1000);
        } else {
            if (feedback) {
                feedback.className = 'dose-feedback dose-feedback-err';
                feedback.textContent = data.message;
            }
            if (btn) btn.classList.remove('dosing-active');
        }
    } catch (e) {
        if (feedback) {
            feedback.className = 'dose-feedback dose-feedback-err';
            feedback.textContent = 'Error di connessione: ' + e.message;
        }
        if (btn) btn.classList.remove('dosing-active');
    }

    // Auto-hide feedback dopo 10s
    setTimeout(() => {
        if (feedback) feedback.style.display = 'none';
    }, 10000);
}

let _tablesRefreshTimer = null;
let _dosaggiRefreshDebounce = null;

/* Raggruppa refresh ravvicinati in un'unica ricarica del tab: un ciclo di
   dosaggio può emettere più liquids_update a breve distanza, e ogni
   loadDosaggiTab costa diverse query al DB sulla board. */
function scheduleDosaggiRefresh() {
    clearTimeout(_dosaggiRefreshDebounce);
    _dosaggiRefreshDebounce = setTimeout(loadDosaggiTab, 1500);
}

/* Start/stop dose sensor refresh when dosaggi tab is shown */
function startDoseRefresh() {
    renderDoseSensors();
    if (_doseRefreshTimer) clearInterval(_doseRefreshTimer);
    // Solo ridisegno locale (countdown cooldown): nessuna richiesta di rete.
    _doseRefreshTimer = setInterval(renderDoseSensors, 1000);
    // Safety net a 5 min: il refresh "vero" di tabelle/grafici è event-driven
    // (liquids_update via socket → scheduleDosaggiRefresh). Prima girava ogni
    // 60s e scatenava l'intero fan-out di query anche senza alcun dosaggio.
    if (_tablesRefreshTimer) clearInterval(_tablesRefreshTimer);
    _tablesRefreshTimer = setInterval(loadDosaggiTab, 300000);
}

function stopDoseRefresh() {
    if (_doseRefreshTimer)   { clearInterval(_doseRefreshTimer);   _doseRefreshTimer   = null; }
    if (_tablesRefreshTimer) { clearInterval(_tablesRefreshTimer); _tablesRefreshTimer = null; }
    clearTimeout(_dosaggiRefreshDebounce);
    _dosaggiRefreshDebounce = null;
}

/* ================================================================
 *  PUMP STATUS
 * ================================================================ */

function updatePumpStatus(status) {
    PUMP_NAMES.forEach(name => {
        const el = document.getElementById(`pump-${name}`);
        if (el) {
            if (status[name]) {
                el.classList.add('active');
            } else {
                el.classList.remove('active');
            }
            // Stato anche come testo, mai solo colore (PRODUCT.md principio 4)
            const txt = el.querySelector('.pump-state');
            if (txt) txt.textContent = status[name] ? 'ON' : 'OFF';
        }
        // Stessa fonte per le righe del box "Test attuatori": ON/OFF reale, non presunto
        const row = document.getElementById(`ptest-${name}`);
        if (row) {
            row.textContent = status[name] ? 'ON' : 'OFF';
            row.classList.toggle('on', !!status[name]);
        }
    });
}

/* ================================================================
 *  COMMANDS
 * ================================================================ */

/**
 * Aggiorna lo stato enabled/disabled dei 3 pulsanti di avvio manuale
 * (IRRIGATE, MIX, REFILL) in base allo stato FSM corrente.
 * Quando FSM != IDLE i pulsanti sono disabilitati e mostrano uno stile
 * "busy" per comunicare visivamente che il sistema è occupato.
 */
function updateActionButtons(fsmStateName) {
    const idle = (fsmStateName === 'IDLE');
    const ids = ['irrigate-btn', 'mix-btn', 'refill-btn'];
    ids.forEach(id => {
        const btn = document.getElementById(id);
        if (!btn) return;
        btn.disabled = !idle;
        if (idle) {
            btn.classList.remove('btn-busy');
            btn.title = '';
        } else {
            btn.classList.add('btn-busy');
            btn.title = `Sistema in ${fsmStateName} — attendere IDLE`;
        }
    });
    // STOP ALL è sempre abilitato (emergency stop)
    const stopBtn = document.getElementById('stop-all-btn');
    if (stopBtn) stopBtn.disabled = false;
    _lastFsmState = fsmStateName;
    setPumpTestButtons();
}

async function sendCommand(cmd) {
    // Disabilita subito i pulsanti di avvio (ottimistic update) per evitare
    // doppio click o click concorrente su comandi diversi
    const isStartCmd = ['start_irrigation', 'start_recirculation', 'refill_on'].includes(cmd);
    if (isStartCmd) {
        ['irrigate-btn', 'mix-btn', 'refill-btn'].forEach(id => {
            const b = document.getElementById(id);
            if (b) { b.disabled = true; b.classList.add('btn-busy'); }
        });
    }
    try {
        const response = await fetch(`http://${window.location.host}/api/command/${cmd}`);
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const data = await response.json();
        if (data.status === 'error') {
            // Il server ha rifiutato (es. FSM non IDLE) → ripristina pulsanti
            showToast(data.message || 'Comando rifiutato', true);
            if (isStartCmd) updateActionButtons('IDLE');
        } else {
            console.log('Command OK:', cmd, data);
            if (cmd === 'stop_all') endPumpTest('Test interrotto da STOP ALL');
        }
    } catch (error) {
        console.error('Command failed:', cmd, error);
        showToast('Command failed: ' + error.message, true);
        if (isStartCmd) updateActionButtons('IDLE');
    }
}

/* ================================================================
 *  THEME
 * ================================================================ */

function initTheme() {
    const saved = localStorage.getItem('hydro-theme') || 'dark';
    document.documentElement.setAttribute('data-theme', saved);
    updateToggleIcon(saved);
}

function toggleTheme() {
    const current = document.documentElement.getAttribute('data-theme');
    const next = current === 'dark' ? 'light' : 'dark';
    document.documentElement.setAttribute('data-theme', next);
    localStorage.setItem('hydro-theme', next);
    updateToggleIcon(next);
    applyChartTheme();
}

function updateToggleIcon(theme) {
    const btn = document.getElementById('theme-toggle');
    if (btn) btn.textContent = theme === 'dark' ? '\u2600\ufe0f' : '\ud83c\udf19';
}

function applyChartTheme() {
    const isDark = document.documentElement.getAttribute('data-theme') === 'dark';
    const gridColor = isDark ? 'rgba(255,255,255,0.06)' : 'rgba(0,0,0,0.08)';
    const tickColor = isDark ? '#8899a6' : '#666';

    Chart.defaults.color = tickColor;
    Chart.defaults.borderColor = gridColor;

    // Update all existing charts
    for (const tabId of Object.keys(charts)) {
        for (const key of Object.keys(charts[tabId])) {
            const c = charts[tabId][key].chart;
            if (c) {
                c.options.scales.y.grid.color = gridColor;
                c.options.scales.y.ticks.color = tickColor;
                c.options.scales.x.ticks.color = tickColor;
                c.update();
            }
        }
    }
}

/* ================================================================
 *  HELPERS
 * ================================================================ */

function fmtTs(ts) {
    const d = new Date(ts);
    return d.toLocaleString('it-IT', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
}
