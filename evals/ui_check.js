// Controlli della pagina senza browser: node evals/ui_check.js (lo lancia sim_eval.py --fast)
const fs = require('fs'), path = require('path'), vm = require('vm'), assert = require('assert');
const root = path.join(__dirname, '..');
const read = (f) => fs.readFileSync(path.join(root, f), 'utf8');
const js = read('assets/app.js'), html = read('assets/index.html'), py = read('python/main.py');

// app.js caricato con una pagina finta: servono solo le funzioni che non la toccano
const ctx = vm.createContext({ io: () => ({ on() {} }), document: { addEventListener() {} }, console, setTimeout, clearTimeout });
vm.runInContext(js, ctx);
const run = (code) => vm.runInContext(code, ctx);
const same = (code, want) => assert.strictEqual(JSON.stringify(run(code)), JSON.stringify(want), code);

// id e funzioni citati esistono
for (const [, id] of js.matchAll(/\$\('([\w-]+)'\)/g)) {
    if (id !== 'toast') assert(html.includes(`id="${id}"`) || js.includes(`id="${id}"`), `id ${id} non esiste`);
}
for (const [, fn] of (html + js).matchAll(/on(?:click|change|input)="(\w+)\(/g)) same(`typeof ${fn}`, 'function');

// ogni chiamata al server esiste in main.py
const routes = [...py.matchAll(/expose_api\(\s*"\w+",\s*"([^"]+)"/g)].map(m => m[1]);
for (const [, p] of js.matchAll(/[`'](\/(?:api|get_samples)[\w/]*)/g)) {
    // i parametri possono essere già scritti (ph_down) o ancora da comporre (percorso che finisce con /)
    const known = (r) => p.split('/').every((part, i, all) => { const s = r.split('/')[i]; return s?.startsWith('{') || s === part || (part === '' && i === all.length - 1 && s); });
    assert(routes.some(known), `${p} non è in main.py`);
}

// /get_samples rende al più 500 intervalli, vuoti compresi: oltre si perdono i dati recenti
for (const p of run('PERIODS')) {
    const unit = { m: 6e4, h: 36e5, d: 864e5 }, ms = (s) => parseInt(s.replace('-', '')) * unit[s.slice(-1)];
    assert(ms(p.start) / ms(p.aggr) <= 495, `${p.id}: troppi intervalli`);
    assert(ms(p.start) === p.ms && ms(p.aggr) === p.step, `${p.id}: durata o passo incoerenti`);
}

// dose manuale con livello basso: solo se l'acqua è dichiarata chiusa e dentro il limite
const block = (waterOff, hours) => run(`doseBlock('ph_down', { state: 'IDLE', refill: { water_off: ${waterOff}, low_hours: ${hours}, low_max_hours: 72 } },
    { ph: { value: 6 }, ec: { value: 1 }, level: { value: 0 } }, 0)`);
assert(block(true, 4) === '' && block(true, 73) !== '' && block(false, 4) !== '');

// testo dello stato: ciclo di oggi, di domani, spento, stato a tempo
const text = (s, now) => run(`stateText(${JSON.stringify({ state: 'IDLE', ...s })}, 60, ${now})`);
assert.strictEqual(text({ next_irrigation: '17:00' }, 59040), 'da 16:23, ciclo delle 17:00 tra 36 min');
assert.strictEqual(text({ next_irrigation: '07:00 (domani)' }, 79200), 'da 21:59, ciclo delle 07:00 tra 9:00 ore');
assert.strictEqual(text({ next_irrigation: 'disattivata' }, 30), 'da 23:59, irrigazione automatica spenta');
assert.strictEqual(text({ state: 'DOSING', state_detail: 'EC', state_duration_sec: 90 }, 0), 'nutrienti, finisce tra 0:30');

// corsie: l'evento in corso arriva ad adesso, il livello basso si unisce ma non attraversa i buchi
same(`laneSegments([{ ts: 900, state: 'IRRIGATING', duration_min: 0 }], [], 'IRRIGATING', 1000, 1).irrigation`, [[900, 1000]]);
same(`laneSegments([], [0, 10, 20, 90].map(x => ({ x, y: 0 })), 'IDLE', 100, 10).low`, [[-5, 20], [85, 90]]);
console.log('ui_check OK');
