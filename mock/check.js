// Opens every screen in every state, without a browser, and reports what's broken. Run: node mock/check.js
const fs = require('fs'), dir = __dirname;
const el = () => ({ innerHTML: '', textContent: '', classList: { toggle() {}, add() {}, remove() {}, contains() {} }, insertAdjacentHTML() {}, focus() {}, remove() {}, querySelectorAll: () => [], style: {}, hidden: false });
const els = {}; const loc = { _h: '' };
global.document = { querySelector: s => (s === '#guesslist' || s === '#yes2') ? null : (els[s] ??= el()), querySelectorAll: () => [], addEventListener() {}, body: el(), createElement: el, title: '' };
global.location = { get hash() { return loc._h; }, set hash(v) { loc._h = v; } };
global.addEventListener = () => {}; global.scrollTo = () => {}; global.innerWidth = 1400;
global.setTimeout = () => 0; global.clearTimeout = () => {};
const src = ['records.js', 'cases.js', 'terminal.js', 'app.js'].map(f => fs.readFileSync(dir + '/' + f, 'utf8')).join('\n');
const api = new Function(src + '\nreturn { SHOWS, changed, CASES, run: () => run };')();
let n = 0, bad = 0;
for (const key in api.SHOWS) {
  const shows = Object.keys(api.SHOWS[key]); if (!shows.length) shows.push('');
  for (const s of shows) for (const r of key.startsWith('case/') ? ['', ...Object.keys(api.CASES[key.slice(5)].receipts), 'R12'] : ['']) {
    loc._h = `#/${key}${r ? '/' + r : ''}${s ? '?show=' + s : ''}`; n++;
    try { api.changed(); const h = els['#page'].innerHTML; const m = h.match(key === 'terminal' ? /undefined|NaN|\[object/ : /undefined|NaN|\[object|\[R\d+\]|null/); if (m || h.length < 200) { bad++; console.log(loc._h, m ? '"' + m[0] + '" near: ' + h.slice(Math.max(0, m.index - 60), m.index + 40) : 'short page ' + h.length); } }
    catch (e) { bad++; console.log(loc._h, e.message, e.stack.split('\n')[1]); }
  }
}
console.log(n, 'screens tried,', bad, 'problems');
