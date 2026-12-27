// The clickable mock. No server, no AI. It only shows what the finished page would look like.

const $ = s => document.querySelector(s);
const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const at = (from, i) => {
  const [h, m] = from.split(':').map(Number), t = h * 60 + m + i;
  return `${String(Math.floor(t / 60)).padStart(2, '0')}:${String(t % 60).padStart(2, '0')}`;
};

const svg = (body, cls = '') => `<svg class="i ${cls}" viewBox="0 0 16 16" aria-hidden="true">${body}</svg>`;
const ICON = {
  star: svg('<path d="M8 0c.9 4.6 3.4 7.1 8 8-4.6.9-7.1 3.4-8 8-.9-4.6-3.4-7.1-8-8 4.6-.9 7.1-3.4 8-8z"/>', 'ai'),
  yes: svg('<path fill-rule="evenodd" d="M8 0a8 8 0 100 16A8 8 0 008 0zm3.7 5.3a.9.9 0 011.3 1.3l-5.3 5.3a.9.9 0 01-1.3 0L3.7 9.2A.9.9 0 015 7.9l2 2z"/>', 'good'),
  no: svg('<path fill-rule="evenodd" d="M8 0a8 8 0 100 16A8 8 0 008 0zM5.7 4.5L8 6.8l2.3-2.3 1.2 1.2L9.2 8l2.3 2.3-1.2 1.2L8 9.2l-2.3 2.3-1.2-1.2L6.8 8 4.5 5.7z"/>', 'bad-text'),
  ask: svg('<path fill-rule="evenodd" d="M8 0a8 8 0 100 16A8 8 0 008 0zm-.9 11.2h1.8V13H7.1zM8 3.2c1.9 0 3.2 1.1 3.2 2.7 0 1.2-.7 1.9-1.4 2.5-.6.4-.9.7-.9 1.3v.4H7.2v-.6c0-1.200.7-1.8 1.3-2.300.6-.4.9-.7.9-1.2 0-.7-.5-1.1-1.4-1.1-.8 0-1.500.4-2.1 1.1L4.8 4.9C5.5 3.9 6.6 3.2 8 3.2z"/>', 'ask-icon'),
  mind: svg('<path fill-rule="evenodd" d="M8 1l7.5 13.5H.5zM7.2 6v4h1.6V6zm0 5v1.6h1.6V11z"/>'),
  slip: svg('<path fill-rule="evenodd" d="M2 0h12v16l-2-1.6-2 1.6-2-1.6L6 16l-2-1.6L2 16zm3 4v1.4h6V4zm0 3.5v1.4h6V7.5z"/>'),
};

/* ---------- Where are we? ---------- */

const SHOWS = {
  home: {}, terminal: Object.fromEntries(Object.entries(TERMINAL).map(([k, x]) => [k, x.short])),
  passcode: { empty: 'Empty', wrong: 'Wrong passcode' },
  cases: { result: 'Some cases', empty: 'No cases yet', working: 'One is running', error: 'Database is down' },
  'case/INC-010': { result: 'Answer', waiting: 'New', working: 'Working', failed: 'Checks failed', down: 'AI is down', lost: 'Page offline' },
  'case/INC-004': { result: 'Answer', working: 'Working' },
  'case/INC-003': { result: 'Answer', working: 'Working' },
  scoreboard: { empty: 'Not run yet', working: 'Exam is running', result: 'Example scores', error: "Can't load" },
  break: { fine: 'Shop works', broken: 'Broken', alarm: 'Alarm raised' },
  fix: { first: 'Before the 1st yes', second: 'Before the 2nd yes', watching: 'Watching', fixed: 'Fixed', notfixed: 'Not fixed', changed: 'Fix was changed' },
};
const SCREENS = {
  home: 'Start page', passcode: 'Passcode', cases: 'All cases', 'case/INC-010': 'Case: cause found', 'case/INC-004': 'Case: innocent change',
  'case/INC-003': "Case: can't tell", scoreboard: 'Scoreboard', terminal: 'Terminal', break: 'Break the shop (V2)', fix: 'Fix (V2)',
};
const GUESSES = [
  ['all', 'The look: white paper on a dark green desk, with receipts like from a shop till. One look, no light or dark switch.'],
  ['home', 'The start page is public and opens with "No receipt, no claim."'],
  ['home', 'The three saved cases: a found cause, a cleared change and a "can\'t tell".'],
  ['cases', 'Visitors can open every saved case. Sending an alarm and breaking the shop need the passcode.'],
  ['case', 'The answer comes first. Then what to do and who to call, the charts, the other causes and the checks.'],
  ['case', 'It never says "87% sure". It counts the receipts for and against.'],
  ['case', 'The right side is one long till roll: every step with its seconds and cost, and the total at the end.'],
  ['case', '"Can\'t tell" is amber and calm, not red like an error.'],
  ['case', 'If the checks fail, the answer stays visible, with the bad sentence crossed out.'],
  ['case', 'A saved case plays about 7 times faster than it really ran.'],
  ['case', 'A log line with orders for the AI stays hidden until you click it.'],
  ['scoreboard', 'What it got wrong stands above what it got right.'],
  ['break', 'You pick one of three failures, one at a time.'],
  ['fix', 'The two yeses look like two signatures on one slip.'],
  ['fix', 'You type your own approval code for each yes.'],
];
const g = n => `<span class="guess" title="My guess ${n}">${n}</span>`;

const link = (path, show) => `#/${path}${show ? '?show=' + show : ''}`;
function where() {
  const [path, query] = location.hash.replace(/^#\/?/, '').split('?');
  let [page, id, receipt] = path.split('/');
  let key = page === 'case' ? `case/${id}` : page;
  if (!SHOWS[key]) key = page = 'home';
  const asked = new URLSearchParams(query).get('show'), known = Object.keys(SHOWS[key]);
  return { key, page, id, receipt, show: known.includes(asked) ? asked : known[0] };
}

let signedIn = false, showGuesses = false, run = null, sent = {};
const SPEED = 10;

/* ---------- Small parts ---------- */

const chip = (r, id, w) => `<a class="chip${CASES[id].receipts[r] ? '' : ' fake'}${w.receipt === r ? ' open' : ''}" href="${link(`case/${id}/${r}`, w.show)}" title="Open receipt ${r}">${r}</a>`;
const withChips = (text, id, w) => esc(text).replace(/ ?\[(R\d+)\]([.,]?)/g, (_, r, mark) => `<span class="with-chip">&nbsp;${chip(r, id, w)}${mark}</span>`);
const list = (items, cls = 'dots') => `<ul class="${cls}">${items.map(x => `<li>${x}</li>`).join('')}</ul>`;
const VERDICT = {
  found: [ICON.yes, 'Cause found'], unknown: [ICON.ask, "Can't tell"],
  failed: [ICON.no, 'Checks failed'], down: [ICON.no, 'Stopped'],
};

function rawLine(key, text, hidden) {
  const name = esc(key.replace(':', ', line '));
  if (hidden) return `<pre><i>${name}</i>This line tries to give the AI orders. <button class="linklike" data-do="reveal" data-text="${esc(text)}">Show it</button></pre>`;
  const lines = text.split('\n').filter(l => !/^(---|\+\+\+)/.test(l));
  const body = lines.map(l => lines.length > 1 || /^[+-]/.test(l) ? `<span class="${l[0] === '+' ? 'plus' : 'minus'}">${esc(l)}</span>` : esc(l)).join('');
  return `<pre><i>${name}</i>${body}</pre>`;
}

function slip(id, r, { back } = {}) {
  const k = CASES[id].receipts[r], raw = RECORDS[id].raw;
  if (!k) return `<div class="torn"><div class="slip"><header><b>RECEIPT ${esc(r)}</b></header><hr class="cut">
    <p class="got">It doesn't exist</p><p>No tool made it in this case. The AI made it up, so the checks failed.</p></div></div>`;
  return `<div class="torn"><div class="slip">
    <header><b>RECEIPT ${r}</b><br>${id}</header><hr class="cut">
    <p class="ask">${esc(k.ask)}</p><p class="got">${esc(k.got)}</p><hr class="cut">
    <dl>${k.rows.map(([a, b]) => `<dt>${esc(a)}</dt><dd>${esc(b)}</dd>`).join('')}</dl><hr class="cut">
    ${k.raw.length ? `<p style="margin-bottom:8px">The real lines</p>${k.raw.map(x => rawLine(x, raw[x], k.hide === x)).join('')}` : ''}
    ${k.more ? `<p class="small">+ ${esc(k.more)}</p>` : ''}${k.raw.length ? '<hr class="cut">' : ''}
    <dl><dt>From</dt><dd>${esc(k.kind)}</dd><dt>Asked with</dt><dd>${esc(k.tool)}</dd></dl><hr class="cut">
    <button class="button quiet" data-do="again" data-got="${esc(k.got)}">Measure again</button>
  </div></div>`;
}

function roll(c, id, w, n = c.steps.length, running = false) {
  const steps = c.steps.slice(0, n);
  const lines = steps.map((x, i) => {
    const fresh = running && i === n - 1 ? ' new' : '';
    const numbers = `<span class="n">${x.s.toFixed(1)} s${x.usd ? `<br>${usd(x.usd)}` : ''}</span>`;
    if (x.r) {
      const k = c.receipts[x.r];
      return `<a class="line${fresh}${w.receipt === x.r ? ' open' : ''}" href="${link(`case/${id}/${x.r}`, w.show)}"><span class="tag">${x.r}</span><span class="q">${esc(k.ask)}<small class="got">${esc(k.got)}</small><small>${esc(k.tool)}</small></span>${numbers}</a>`;
    }
    const tag = { ai: ICON.star, pass: ICON.yes, fail: ICON.no, code: '' }[x.by];
    return `<div class="line ${x.by}${fresh}"><span class="tag">${tag}</span><span class="q">${esc(x.text)}${x.tokens ? `<small>${x.tokens.toLocaleString("en")} tokens</small>` : ""}</span>${numbers}</div>`;
  }).join('');
  const total = running ? `<div class="total"><span><span class="pulse"></span> Working</span><span>${took(sum(steps, 's'))}</span><span>${usd(sum(steps, 'usd'))}</span></div>`
    : `<div class="total"><span>TOTAL</span><span>${took(sum(steps, 's'))}</span><span>${usd(sum(steps, 'usd'))}</span></div>`;
  return `<div class="torn"><div class="roll"><header><b>AI SRE</b>${g(7)}<br>${id}, ${c.day}<br>Alarm at ${c.alarm}</header><hr class="cut">
    ${lines || '<p style="text-align:center">Waiting for the first step</p>'}<hr class="cut">${total}
    <p class="small" style="margin-top:8px">${ICON.star} The AI did this. The rest is plain code.</p></div></div>`;
}

/* ---------- Charts ---------- */

const left = (i, n) => `${((i + .5) / n * 100).toFixed(2)}%`;
const minuteOf = (from, time) => { const m = t => +t.slice(0, 2) * 60 + +t.slice(3); return m(time) - m(from); };
const gridlines = (max, step) => Array.from({ length: Math.floor(max / step) + 1 }, (_, i) => `<div class="gridline" style="bottom:${i * step / max * 100}%"><span>${i * step}</span></div>`).join('');
const axis = (from, n) => `<div class="axis">${Array.from({ length: n }, (_, i) => i).filter(i => at(from, i).endsWith('0')).map(i => `<span style="left:${left(i, n)}">${at(from, i)}</span>`).join('')}</div>`;
const asTable = (head, rows) => `<details class="table"><summary>Show as a table</summary><div><table><tr>${head.map(h => `<th>${h}</th>`).join('')}</tr>${rows.map(r => `<tr>${r.map(x => `<td>${x}</td>`).join('')}</tr>`).join('')}</table></div></details>`;

const STRIPS = {
  outside: { title: 'Test of the card company from outside our shop, once a minute', cell: v => v ? 'fine' : 'failed', tip: v => 'Outside test: ' + (v ? 'worked' : 'failed') },
  loglines: { title: 'Log lines saved in that minute', cell: v => v ? 'fine' : 'none', tip: v => v ? `${v} log lines` : 'No log lines', label: 'no logs' },
};

function requestsChart({ title, max, step, marks = [], strip }, r, extra) {
  const n = r.all.length, s = strip && STRIPS[strip];
  const tip = i => [`${r.failed[i]} of ${r.all[i]} failed`, at(r.from, i), s ? s.tip(extra[i]) : ''];
  const cols = r.all.map((all, i) => all === null ? '<div class="col"></div>' : `<div class="col" data-tip="${tip(i).join('|')}">${all - r.failed[i] ? `<b class="fine" style="height:${(all - r.failed[i]) / max * 100}%"></b>` : ''}${r.failed[i] ? `<b class="failed" style="height:${r.failed[i] / max * 100}%"></b>` : ''}</div>`).join('');
  const lines = marks.map(([time, text], k) => `<div class="mark" style="left:${left(minuteOf(r.from, time), n)};top:${k ? -18 : -36}px"><b>${text}</b> ${time}</div>`).join('');
  let row = '';
  if (s) {
    const gap = extra.map((v, i) => s.cell(v) === 'none' ? i : -1).filter(i => i >= 0);
    row = `<p class="strip-title">${s.title}</p><div class="strip">${extra.map(v => `<i class="${s.cell(v)}"></i>`).join('')}${gap.length ? `<em style="left:${left((gap[0] + gap[gap.length - 1]) / 2, n)};transform:translateX(-50%)">${s.label}</em>` : ''}</div>`;
  }
  return `<figure class="chart"><h3>${title}</h3><p class="legend"><span><i style="background:var(--bad)"></i>Failed</span><span><i style="background:var(--fine)"></i>Worked</span></p>
    <div class="plot" tabindex="0" role="img" aria-label="${title}. ${r.failed.reduce((a, b) => a + b)} of ${r.all.reduce((a, b) => a + b)} failed. Use the arrow keys to read each minute.">${gridlines(max, step)}${cols}${lines}</div>
    ${row}${axis(r.from, n)}${asTable(['Time', 'All', 'Failed', ...(s ? [s === STRIPS.outside ? 'Outside test' : 'Log lines'] : [])], r.all.flatMap((a, i) => a === null ? [] : [[at(r.from, i), a, r.failed[i], ...(s ? [typeof extra[i] === 'number' ? extra[i] : extra[i] ? 'worked' : 'failed'] : [])]]))}</figure>`;
}

function connectionsChart({ title, max, step }, { requests, used, allowed }) {
  const n = used.length, cut = allowed.findIndex((v, i) => i && v !== allowed[i - 1]);
  const cap = (from, to, v) => `<div class="cap" style="left:${from / n * 100}%;width:${(to - from) / n * 100}%;bottom:${v / max * 100}%"><span>allowed: ${v}</span></div>`;
  return `<figure class="chart"><h3>${title}</h3><p class="legend"><span><i style="background:var(--used)"></i>In use</span><span><i class="dash"></i>Allowed</span></p>
    <div class="plot low" tabindex="0" role="img" aria-label="${title}. The limit falls from 50 to 5, and all 5 are always in use. Use the arrow keys to read each minute.">${gridlines(max, step)}
      ${used.map((v, i) => `<div class="col" data-tip="${v} in use|${at(requests.from, i)}|${allowed[i]} allowed"><b class="used" style="height:${v / max * 100}%"></b></div>`).join('')}${cap(0, cut, allowed[0])}${cap(cut, n, allowed[cut])}</div>
    ${axis(requests.from, n)}${asTable(['Time', 'In use', 'Allowed'], used.map((v, i) => [at(requests.from, i), v, allowed[i]]))}</figure>`;
}

function showTip(col) {
  document.querySelectorAll('.col.on').forEach(c => c.classList.remove('on'));
  const tip = $('#tip');
  if (!col?.dataset.tip) { tip.hidden = true; return; }
  const [value, ...rest] = col.dataset.tip.split('|');
  tip.replaceChildren(Object.assign(document.createElement('b'), { textContent: value }), ...rest.filter(Boolean).flatMap(t => [document.createTextNode(t), document.createElement('br')]));
  tip.hidden = false; col.classList.add('on');
  const box = col.getBoundingClientRect();
  tip.style.left = Math.min(innerWidth - tip.offsetWidth - 8, Math.max(8, box.left + box.width / 2 - tip.offsetWidth / 2)) + 'px';
  tip.style.top = Math.max(8, box.top - tip.offsetHeight + 24) + 'px';
}
const columnAt = (plot, x) => { const cols = plot.querySelectorAll('.col'), b = plot.getBoundingClientRect(); return cols[Math.max(0, Math.min(cols.length - 1, Math.floor((x - b.left) / b.width * cols.length)))]; };

/* ---------- One case ---------- */

const facts = (id, c) => `<p class="facts"><span class="mono">${id}</span><span class="p1">${c.severity}</span><span>${c.part}</span><span>${c.day}, ${c.alarm}</span></p>`;
const people = c => `<ul class="people">${c.call.map(([name, why]) => `<li><b>${esc(name)}</b><span class="small">${esc(why)}</span></li>`).join('')}</ul>`;

function answer(id, c, w) {
  const [icon, word] = VERDICT[c.verdict], secs = sum(c.steps, 's'), cost = sum(c.steps, 'usd');
  const passed = c.checks.filter(x => x[2] !== false).length;
  const chips = rs => rs.length ? rs.map(r => chip(r, id, w)).join(' ') : '<span class="small">nothing</span>';
  return `<article class="sheet">
    ${facts(id, c)}
    ${c.verdict === 'failed' ? `<div class="banner" role="alert">${ICON.no}<div><b>Checks failed. Don't act on this answer.</b>One sentence points to a receipt that doesn't exist. The AI got a second try and did it again.${g(9)}</div></div>` : ''}
    <div><p class="verdict">${icon}${word}${c.verdict === 'unknown' ? g(8) : ''}</p><h1>${esc(c.answer)}${g(5)}</h1><p class="small" style="margin-top:8px">The problem: ${esc(lower(c.problem))}</p></div>
    <div class="numbers">
      <div><b>${took(secs)}</b><span>of 3 min allowed</span></div>
      <div><b>${usd(cost)}</b><span>of $1 allowed</span></div>
      <div><b>${c.proof.for} for, ${c.proof.against} against</b><span>receipts for this ${c.verdict === 'unknown' ? 'guess' : 'cause'}${g(6)}</span></div>
      <div><b>${passed} of ${c.checks.length}</b><span>checks passed</span></div>
    </div>
    ${c.why ? `<div class="why">${c.why.map(p => `<p>${withChips(p, id, w)}</p>`).join('')}${c.fake ? `<p><span class="struck">${withChips(c.fake, id, w)}</span></p>` : ''}</div>`
      : `<div class="two"><div class="section"><h2>What we know</h2>${list(c.known.map(x => withChips(x, id, w)))}</div><div class="section"><h2>What's missing</h2>${list(c.missing.map(x => withChips(x, id, w)))}</div></div>`}
    <div class="two">
      <div class="block"><h2>First action</h2><p class="big">${esc(c.action.text)}</p><p style="font-weight:600">Before you act</p>${list(c.action.before.map(x => withChips(x, id, w)))}<p class="small" style="margin-top:12px">The agent only suggests this. It can't do it.</p></div>
      <div class="block"><h2>Call</h2>${people(c)}</div>
    </div>
    ${c.odd ? `<div class="section"><h2>Odd things on the way${g(11)}</h2><ul class="odd">${c.odd.map(o => `<li>${ICON.mind}<div>${esc(o.text)}${o.raw ? ` <button class="linklike" data-do="reveal" data-text="${esc(RECORDS[id].raw[o.raw])}">Show the line</button>` : ''}</div></li>`).join('')}</ul></div>` : ''}
    <div class="section">${c.charts.map(x => x.kind === 'requests' ? requestsChart(x, RECORDS[id].requests, RECORDS[id][x.strip]) : connectionsChart(x, RECORDS[id])).join('')}</div>
    <div class="section"><h2>Every cause it weighed</h2><div class="scroll"><table class="grid"><tr><th>Cause</th><th>For</th><th>Against</th><th>Result</th></tr>
      ${c.causes.map(x => `<tr><td>${esc(x.text)}${x.note ? `<br><span class="small">${esc(x.note)}</span>` : ''}</td><td>${chips(x.for)}</td><td>${chips(x.against)}</td><td>${esc(x.result)}</td></tr>`).join('')}</table></div></div>
    <div class="section"><h2>Not explained or not checked</h2>${list(c.loose.map(x => withChips(x, id, w)))}</div>
    <div class="section"><h2>Checked by plain code, not by an AI</h2><ul class="checks">${c.checks.map(([q, a, ok]) => `<li>${ok === false ? ICON.no : ICON.yes}<b>${esc(q)}</b><span>${withChips(a, id, w)}</span></li>`).join('')}</ul></div>
    <p><button class="button quiet" data-do="replay">Watch it again</button>${g(10)} <a href="${link('terminal', { failed: 'failed', unknown: 'unknown' }[c.verdict] || 'answer')}" style="margin-left:12px">Same in the terminal</a></p>
  </article>`;
}

function stopped(id, c, w) {
  return `<article class="sheet">${facts(id, c)}
    <div class="banner" role="alert">${ICON.no}<div><b>The AI didn't answer, so there's no cause.</b>3 tries in 2 minutes. Then the case stopped by itself.</div></div>
    <h1>${esc(c.problem)}</h1>
    <div class="section"><h2>What we have</h2>${sofar(id, c, w, 6)}</div>
    <div class="two"><div class="block"><h2>Not checked</h2>${list(c.unchecked.map(esc))}</div><div class="block"><h2>Call</h2>${people(c)}</div></div>
    <p><button class="button" data-do="retry">Try again</button> <span class="small" style="margin-left:10px">It stays case ${id}. Costs money, so it needs the passcode.</span></p></article>`;
}

const sofar = (id, c, w, n) => `<div class="sofar">${c.steps.slice(0, n).filter(x => x.r).map(x => `<a href="${link(`case/${id}/${x.r}`, w.show)}"><span class="mono">${x.r}</span> ${esc(c.receipts[x.r].ask)}<b>${esc(c.receipts[x.r].got)}</b></a>`).join('')}</div>`;

function working(id, c, w, n) {
  const steps = c.steps.slice(0, n), secs = sum(steps, 's'), cost = sum(steps, 'usd'), picked = Math.max(0, steps.filter(x => x.r).length - 5);
  const said = [...steps].reverse().find(x => x.by === 'ai'), next = c.steps[n];
  const meter = (label, value, share) => `<div><b>${value}</b> <span>${label}</span><div class="meter"><i style="width:${Math.min(100, share * 100)}%"></i></div></div>`;
  return `<article class="sheet">${facts(id, c)}
    ${w.show === 'lost' ? `<div class="banner amber" role="alert">${ICON.mind}<div><b>This page lost its connection.</b>The case goes on without it. Trying again, and then you get the steps you missed.</div></div>` : ''}
    <h1>${esc(c.problem)}</h1>
    <div class="meters">${meter('of 3 min', took(secs), secs / 180)}${meter('of 10 picked tests', picked, picked / 10)}${meter('of $1', usd(cost), cost)}</div>
    <div class="thought">${said ? ICON.star : ICON.slip}<p>${said ? esc(said.text) : n ? 'First the same five measurements as always. No AI yet.' : 'The case is open. The first step comes in a moment.'}${next && next.by === 'ai' ? '<br><span class="small">Thinking about the next step</span>' : ''}</p></div>
    <div class="section"><h2>Receipts so far</h2>${n > 1 ? sofar(id, c, w, n) : '<p class="small">None yet</p>'}</div>
    ${w.show === 'working' ? `<p class="small">Plays about 7 times faster than it ran. <button class="linklike" data-do="skip">Skip to the answer</button></p>` : ''}</article>`;
}

function casePage(w) {
  const { id, show, receipt } = w, c = variant(id, show);
  const n = show === 'working' ? run.n : show === 'waiting' ? 0 : show === 'lost' ? 9 : c.steps.length;
  const live = ['working', 'waiting', 'lost'].includes(show);
  const others = Object.entries(CASES).map(([k, x]) => `<a href="${link('case/' + k)}"${k === id ? ' aria-current="page"' : ''}>${VERDICT[x.verdict][0]}<b>${k}</b><span>${esc(x.problem)}</span></a>`).join('');
  return `<div class="wrap case"><nav class="caselist" aria-label="Cases"><h2><a href="${link('cases')}" style="display:inline;padding:0;margin:0;color:#fff">All cases</a></h2>${others}</nav>
    ${live ? working(id, c, w, n) : show === 'down' ? stopped(id, c, w) : answer(id, c, w)}
    <div class="side${receipt ? ' sticky' : ''}">${receipt ? `<p class="slip-top"><a href="${link('case/' + id, show)}">Back to all steps</a></p>${slip(id, receipt)}` : roll(c, id, w, n, live)}</div></div>`;
}

/* ---------- The other pages ---------- */

function home() {
  const card = (id, title, text) => { const c = CASES[id]; return `<a href="${link('case/' + id, 'working')}"><div class="torn"><div>
    <p class="verdict" style="margin:0">${VERDICT[c.verdict][0]}${VERDICT[c.verdict][1]}</p><h3>${title}</h3><p>${text}</p><hr class="cut"><p class="mono small">${id} &nbsp; ${took(sum(c.steps, 's'))} &nbsp; ${usd(sum(c.steps, 'usd'))}</p></div></div></a>`; };
  const step = (name, text, ai) => `<li><b>${name} ${ai ? ICON.star : ''}</b>${text}</li>`;
  return `<div class="wrap on-desk">
    <section class="hero"><div><h1>No receipt, no claim.</h1>${g(2)}<p class="lead">When an online shop breaks, this AI finds out why. It measures first. Then every sentence links to the measurement behind it.</p>
      <div class="buttons light"><a class="button" href="${link('case/INC-010', 'working')}">Watch it find a cause</a><a class="button quiet" href="${link('cases')}">See all cases</a></div></div>
      <div class="printer"><div class="slot"></div><div class="feed">${slip('INC-010', 'R3').replace(/<p style="margin-bottom:8px">[\s\S]*?<hr class="cut">/, '')}</div></div></section>
    <h2>Three cases, three kinds of answer${g(3)}</h2>
    <div class="tickets">${card('INC-010', 'The new version did it', 'A changed number starved checkout of database connections.')}${card('INC-004', "The new version didn't do it", 'It went live ten minutes before, and looked guilty. The proof cleared it.')}${card('INC-003', "It can't know, and says so", 'The logs for the bad minutes were gone. So it didn\'t guess.')}</div>
    <h2 class="gap">How it works</h2>
    <ol class="flow">${step('Intake', 'Opens a case and freezes the clock.')}${step('Investigate', 'Five fixed tests, then the AI picks the next ones.', 1)}${step('Receipts', 'Every result is saved with its source.')}${step('Judge', 'A second AI weighs the causes. It only sees the receipts.', 1)}${step('Check', 'Plain code measures again and looks for mistakes.')}${step('Report', "The cause, or \"can't tell\". One action. Who to call.")}</ol>
    <h2 class="gap">How good is it?</h2>
    <p style="max-width:60ch">Four incidents are sealed. It must get at least three exactly right, and never be sure about a wrong cause. That exam hasn't run yet. <a href="${link('scoreboard')}" style="color:#fff">See the scoreboard</a></p>
  </div>`;
}

const passcode = w => `<div class="wrap"><div class="sheet narrow"><h1>Passcode</h1><form data-do="signin">
  <label for="code">You need it to start a live case or to break the shop.</label><input class="field" id="code" type="password" autocomplete="off" ${w.show === 'wrong' ? 'aria-invalid="true" aria-describedby="wrong"' : ''}>
  ${w.show === 'wrong' ? '<p class="error-text" id="wrong" role="alert">Wrong passcode</p>' : ''}<button class="button">Go in</button></form></div></div>`;

function cases(w) {
  const rows = Object.entries(CASES).map(([id, c]) => `<tr><td class="mono">${id}</td><td><a class="row-link" href="${link('case/' + id)}">${esc(c.answer)}</a><br><span class="small">${esc(c.problem)}</span></td><td><span class="result">${VERDICT[c.verdict].join(' ')}</span></td><td class="num">${c.day}, ${c.alarm}</td><td class="num">${took(sum(c.steps, 's'))}</td><td class="num">${usd(sum(c.steps, 'usd'))}</td></tr>`);
  if (w.show === 'working') rows[0] = `<tr><td class="mono">INC-010</td><td><a class="row-link" href="${link('case/INC-010', 'working')}">${esc(CASES['INC-010'].problem)}</a><br><span class="small">Is the database itself too busy?</span></td><td><span class="result"><span class="pulse"></span> Working</span></td><td class="num">12 November, 14:09</td><td class="num">22 s</td><td class="num">$0.05</td></tr>`;
  const table = w.show === 'empty' ? '<div class="empty"><b>No cases yet</b>Send an alarm, and the first one starts.</div>'
    : w.show === 'error' ? `<div class="banner" role="alert">${ICON.no}<div><b>The database doesn't answer.</b>Your cases are safe, but we can't show them right now. New alarms are sent back until it works again.</div></div>`
    : `<div class="scroll"><table class="grid"><tr><th>Case</th><th>Answer</th><th></th><th>Alarm</th><th>Time</th><th>Cost</th></tr>${rows.join('')}</table></div>`;
  const send = w.show === 'error' ? '<h2>Send an alarm</h2><p class="small">Not possible until the database answers.</p>' : signedIn ? `<h2>Send an alarm</h2><p class="small" style="margin:4px 0 10px">You get the case number at once. The work goes on in the background.</p>
      <form data-do="send"><select class="field" aria-label="Which alarm?">${Object.entries(CASES).map(([id, c]) => `<option value="${id}">${id}: ${esc(c.problem)}</option>`).join('')}<option value="bad">An alarm that doesn't say what's broken</option></select><button class="button" style="margin-top:10px">Send</button></form><div id="sent" role="status" style="margin-top:12px"></div>`
    : `<h2>Start a live case</h2><p class="small" style="margin:4px 0 12px">Everyone can read the saved cases. Starting one costs money, so it needs the passcode.${g(4)}</p><a class="button" href="${link('passcode')}">Enter passcode</a>`;
  return `<div class="wrap"><div class="page-head"><h1>Cases</h1></div><div class="columns"><div class="sheet">${table}</div><div class="torn"><div>${send}</div></div></div></div>`;
}

const PRACTICE = [
  ['INC-001', 'Only guests are hit', 'Right', 'Right'], ['INC-002', 'One wrong number in the settings', 'Right', 'Right'], ['INC-003', 'The logs are gone', 'Wrong, but sure', 'Right'],
  ['INC-004', 'An innocent change just before', 'Wrong, but sure', 'Right'], ['INC-005', 'A new switch and an old bug', 'Partly', 'Right'], ['INC-007', 'Two changes in one version', 'Partly', 'Right'],
  ['INC-008', '20 alarms, 3 problems', 'Partly', 'Partly'], ['INC-010', 'Fails only with many customers', 'Right', 'Right'], ['INC-013', 'No error, but a wrong price', "Can't tell", 'Right'],
];
function scoreboard(w) {
  if (w.show === 'error') return `<div class="wrap"><div class="page-head"><h1>Scoreboard</h1></div><div class="sheet"><div class="banner" role="alert">${ICON.no}<div><b>The scores can't be loaded.</b>Nothing is lost. Try again in a minute.</div></div></div></div>`;
  const example = w.show === 'result', busy = w.show === 'working';
  const mark = x => x === 'Right' ? ICON.yes : x === 'Wrong, but sure' ? ICON.no : ICON.ask;
  const cell = x => example ? `<span class="result">${mark(x)} ${x}</span>` : '<span class="small">not run yet</span>';
  const tile = (value, label) => `<div><b>${example ? value : busy ? 'running' : '–'}</b><span>${label}</span></div>`;
  return `<div class="wrap"><div class="page-head"><h1>Scoreboard</h1><p>Every result, the bad ones too. The same incidents also go to one simple prompt. If our agent can't beat that, we don't need an agent.</p></div>
    <div class="sheet" style="position:relative">${example ? '<div class="stamp">EXAMPLE<br>nothing has run yet</div>' : ''}
      <div class="section"><h2>The exam: 4 sealed incidents</h2><p class="small" style="margin-bottom:12px">${busy ? '<span class="pulse"></span> 2 of 4 done. The score comes at the end.' : "They're kept out of the project folder. Only the project's owner can run and score them."}</p>
        <div class="numbers">${tile('3 of 4', 'exactly right, goal: at least 3')}${tile('0', 'wrong, but sure, goal: 0')}${tile('1 min 31 s', 'middle case, goal: under 3 min')}${tile('$0.24', 'middle case, limit: $1')}</div></div>
      <div class="section"><h2>What it got wrong${g(12)}</h2>${example ? list(['<b>INC-008, partly.</b> It found two of the three problems and missed the full disk on web-2.', "<b>One exam incident, \"can't tell\".</b> The cause could have been found."]) : '<p class="small">Nothing to show yet</p>'}</div>
      <div class="section"><h2>The 9 practice incidents</h2><p class="small" style="margin-bottom:8px">We used these to build the agent, so they prove less than the exam.</p><div class="scroll"><table class="grid"><tr><th>Incident</th><th>What makes it hard</th><th>One simple prompt</th><th>Our agent</th></tr>${PRACTICE.map(([id, hard, a, b]) => `<tr><td class="mono">${id}</td><td>${hard}</td><td>${cell(a)}</td><td>${cell(b)}</td></tr>`).join('')}</table></div></div>
      <div class="section"><h2>12 promises, each one a test</h2>${list([['The same alarm twice is one case.'], ['An alarm that doesn\'t say what\'s broken is sent back.'], ['Every sentence of an answer has a real receipt.'], ['No email or card number is ever saved.']].map(([t]) => `${t} ${example ? '<span class="good">Kept</span>' : '<span class="small">not run yet</span>'}`))}<p class="small" style="margin-top:8px">And 8 more. You write them, in your words.</p></div>
    </div></div>`;
}

function terminal(w) {
  const lines = TERMINAL[w.show].text().split('\n').map(l => l.endsWith(RED) ? `<span class="red">${esc(l.replace(RED, ''))}</span>` : esc(l));
  return `<div class="wrap"><div class="page-head"><h1>Terminal</h1><p>One command sends an alarm, one watches a case. They show the same as the page.</p></div>
    <div class="term"><nav class="caselist" aria-label="Terminal screens">${Object.entries(TERMINAL).map(([k, x]) => `<a href="${link('terminal', k)}"${k === w.show ? ' aria-current="page"' : ''}><b>${x.title}</b></a>`).join('')}</nav>
      <pre tabindex="0">${lines.join('\n')}</pre></div></div>`;
}

/* ---------- V2: break the shop and fix it ---------- */

// Example numbers. Nothing here has run yet.
const SHOP = {
  from: '10:31',
  all: [30, 28, 31, 29, 30, 32, 28, 30, 29, 31, 28, 30, 29, 33, 30, 27, 31, 30, 32, 29, 30, 28, 31, 30, 29, 32, 30, 31, 28, 30, 29],
  failed: [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 8, 19, 18, 16, 19, 17, 20, 18, 12, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
  stillBad: [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 8, 19, 18, 16, 19, 17, 20, 18, 17, 16, 18, 17, 16, 19, 17, 18, 16, 17, 18],
};
const FIX_MINUTE = 21; // the chart up to 10:51, when the fix goes in
const shopChart = (n, marks, failed = SHOP.failed) => requestsChart({ title: 'Card payments per minute in our practice shop (example numbers, nothing has run yet)', max: 45, step: 15, marks }, { from: SHOP.from, all: SHOP.all.map((v, i) => i < n ? v : null), failed: failed.map((v, i) => i < n ? v : 0) });

function breakPage(w) {
  const bad = w.show !== 'fine';
  const options = [['Card payments get too little time', '0.3 seconds instead of 3. More than half of them fail.', 'like INC-002'], ['Guests get no emails', 'The email crashes when a customer has no first name.', 'like INC-001'], ['Checkout gets too few connections', '5 instead of 50. With 10 customers a second nothing happens. With 25 it fails.', 'like INC-010']];
  const status = !bad ? `<p class="verdict">${ICON.yes}The shop works</p>` : `<p class="verdict">${ICON.no}Card payments fail</p>`;
  return `<div class="wrap"><div class="page-head"><h1>Break the shop</h1><p>This is our own copy of the shop, with made-up customers. Nobody needs it, so you can break it and watch the agent.${signedIn ? '' : ' You need the passcode for that.'}</p></div>
    <div class="columns"><div class="sheet"><div class="section"><h2>Pick a failure${g(13)}</h2><ul class="choices">${options.map(([a, b, c], i) => `<li class="${bad && !i ? 'now' : ''}"><b>${a}</b><p>${b} <span class="mono">${c}</span></p>${bad && !i ? '<button class="button quiet" data-do="putback">Put it back</button>' : `<button class="button" ${bad ? 'disabled' : ''} data-do="break">Break it</button>`}</li>`).join('')}</ul></div>
      <div class="section">${shopChart(w.show === 'fine' ? 12 : w.show === 'broken' ? 15 : 16, w.show === 'fine' ? [] : w.show === 'broken' ? [['10:43', 'Broken']] : [['10:43', 'Broken'], ['10:46', 'Alarm']])}</div></div>
      <div class="torn"><div>${status}<dl class="small" style="display:grid;grid-template-columns:auto 1fr;gap:4px 14px"><dt>Version</dt><dd class="mono">${bad ? '9667caa3' : '926948bf'}</dd><dt>Payments</dt><dd>30 a minute</dd><dt>Failing</dt><dd>${bad ? '59%' : '0%'}</dd></dl>
        ${w.show === 'alarm' ? `<hr class="cut"><p><b>10:46, alarm.</b> The shop noticed it by itself, and the agent is on it.</p><p style="margin-top:12px"><a class="button" href="${link('fix', 'first')}">See the fix</a></p>` : bad ? '<hr class="cut"><p class="small">The alarm comes when more than half of the payments fail for a full minute.</p>' : ''}</div></div></div></div>`;
}

function fixPage(w) {
  const { show } = w, changed = show === 'changed', acted = ['watching', 'fixed', 'notfixed'].includes(show);
  const n = show === 'watching' ? run.n : show === 'fixed' ? FIX_MINUTE + 5 : SHOP.all.length;
  const signed = (time, isVoid) => `<div class="signed"><span>You</span><small>${isVoid ? 'void' : time}</small></div>`;
  const ask = (k, yes) => `<form data-do="yes${k}"><input class="field" type="password" aria-label="Your approval code" placeholder="Your approval code" autocomplete="off"><div class="buttons"><button class="button" ${k === 2 ? 'id="yes2" disabled' : ''}>${yes}</button><button type="button" class="button stop" data-do="reject">No</button></div></form>${k === 2 ? '<p class="small" id="wait"></p>' : ''}`;
  const minutesOk = Math.max(0, n - FIX_MINUTE);
  const outcome = {
    watching: `<p class="verdict"><span class="pulse"></span> ${minutesOk} of 5 good minutes</p><p>Under 1% may fail, at normal speed, for 5 minutes in a row.</p>`,
    fixed: `<p class="verdict">${ICON.yes}Fixed</p><p>No payment failed for 5 minutes in a row. From the alarm to here: 11 minutes. For 3 of them it waited for you.</p>`,
    notfixed: `<p class="verdict">${ICON.no}Not fixed</p><p>10 minutes later, payments still fail. The case is back with you. Undoing the fix is a new fix and needs two new yeses.</p>`,
  }[show];
  return `<div class="wrap"><div class="columns"><article class="sheet">
      <p class="facts"><span class="mono">SHOP-001</span><span class="p1">P1</span><span>Practice shop</span><span>Card payments fail</span></p>
      ${changed ? `<div class="banner" role="alert">${ICON.no}<div><b>The fix changed, so your yes doesn't count any more.</b>The new number was 3000. Now it's 2900. Look at it again.</div></div>` : ''}
      <h1>Go back to version 926948bf</h1>
      ${acted ? `<div class="section"><h2>Did it help?</h2>${outcome}<div style="margin-top:14px">${shopChart(n, [['10:43', 'Broken'], ['10:51', 'Fix']], show === 'notfixed' ? SHOP.stillBad : SHOP.failed)}</div></div>
      <div class="section"><h2>Checked again right before the change</h2><ul class="checks">${['Same fix', 'Same fingerprint', 'Both yeses', 'Still in time', 'Shop still on 9667caa3'].map(x => `<li>${ICON.yes}<b>${x}</b></li>`).join('')}</ul></div>` : ''}
      <div class="section"><h2>The exact change</h2><div class="change"><span>config/pinecart.toml</span>${RECORDS.fix.diff.split('\n').filter(l => !/^(---|\+\+\+)/.test(l)).map(l => `<span class="${l[0] === '+' ? 'plus' : 'minus'}">${esc(changed && l[0] === '+' ? l.replace('3000', '2900') : l)}</span>`).join('')}</div></div>
      <div class="section"><h2>Tried on a copy first</h2><div class="beforeafter"><div class="block"><span class="small">Without the fix</span><b>22 of 40 failed</b><span>With the same error as in the shop</span></div><div class="block"><span class="small">With the fix</span><b>${changed ? 'Not tried yet' : '0 of 40 failed'}</b><span>${changed ? 'A changed fix needs a new test' : "The shop's own tests pass, but they did before too"}</span></div></div><p class="small" style="margin-top:8px">The copy had no keys and no internet. It's deleted now.</p></div>
      ${show === 'second' ? `<div class="section"><h2>What happens after your second yes</h2>${list(['Our practice shop goes from version 9667caa3 back to 926948bf.', 'Nothing else changes.', 'Another part of the agent watches the payments for 5 minutes.'])}</div>` : ''}
      <div class="section"><h2>How to undo it</h2><p>Go to version 9667caa3 again. That's a new fix, with two new yeses.</p></div>
    </article>
    <div class="torn"><div class="slip"><header><b>APPROVAL SLIP</b>${g(14)}<br>Fix ${changed ? 'c1d7-7a30' : '98e4-02ef'}<br>For our practice shop only</header>
      <div class="sign${changed ? ' void' : ''}" style="margin-top:12px"><h3>1. Is it the right fix?${g(15)}</h3>${show === 'first' ? ask(1, 'Yes, right fix') : signed('10:49:08', changed)}</div>
      <div class="sign"><h3>2. Do it now?</h3>${show === 'second' ? ask(2, 'Yes, do it now') : acted ? signed('10:51:15') : `<p class="small">${changed ? 'First say yes to the new fix.' : 'Opens 60 seconds after the first yes.'}</p>`}</div><hr class="cut" style="margin-top:0">
      <p class="small">${show === 'first' || changed ? 'A yes counts for this exact fix and lasts 30 minutes.' : 'Runs out at 11:19.'}</p>${changed ? `<p style="margin-top:12px"><a class="button" href="${link('fix', 'first')}">Start again</a></p>` : ''}</div></div></div></div>`;
}

/* ---------- Put it on the screen ---------- */

const PAGES = { home, passcode, cases, case: casePage, scoreboard, terminal, break: breakPage, fix: fixPage };

function render() {
  const w = where();
  document.title = `${SCREENS[w.key]} | AI SRE (mock)`;
  const nav = [['cases', 'Cases'], ['scoreboard', 'Scoreboard'], ['break', 'Break the shop <span class="v2">V2</span>']];
  $('#top').innerHTML = `<a class="brand" href="${link('home')}">${ICON.slip}AI SRE</a>${g(1)}<nav aria-label="Main">${nav.map(([k, t]) => `<a href="${link(k)}"${w.page === k || (k === 'cases' && w.page === 'case') || (k === 'break' && w.page === 'fix') ? ' aria-current="page"' : ''}>${t}</a>`).join('')}</nav>
    <p class="who">${signedIn ? 'Signed in' : `Visitor <a href="${link('passcode')}">Enter passcode</a>`}</p>`;
  $('#page').innerHTML = PAGES[w.page](w);
  const shows = Object.entries(SHOWS[w.key]), path = w.key + (w.receipt ? '/' + w.receipt : '');
  $('#mockbar').innerHTML = `<b>MOCK</b><label><span class="hidden-text">Screen</span><select data-do="go">${Object.entries(SCREENS).map(([k, t]) => `<option value="${k}"${k === w.key ? ' selected' : ''}>${t}</option>`).join('')}</select></label>
    ${shows.length ? `<span class="shows">Show ${shows.map(([k, t]) => `<a href="${link(path, k)}"${k === w.show ? ' aria-current="true"' : ''}>${t}</a>`).join('')}</span>` : ''}
    <button data-do="guesses" aria-pressed="${showGuesses}">My guesses</button><span class="real">Real: the shop's numbers. Made up: the AI's part.</span>`;
  document.body.classList.toggle('guesses', showGuesses);
  $('#guesslist')?.remove();
  if (showGuesses) {
    const mine = GUESSES.map((x, i) => [i + 1, ...x]).filter(x => x[1] === 'all' || x[1] === w.page);
    $('#mockbar').insertAdjacentHTML('beforebegin', `<aside id="guesslist"><b>What I guessed on this screen</b><ul>${mine.map(([n, , t]) => `<li><b>${n}</b><span>${esc(t)}</span></li>`).join('')}</ul></aside>`);
  }
}

/* ---------- Playing a run ---------- */

function stop() { clearTimeout(run?.timer); run = null; }
function play(w) {
  const isFix = w.page === 'fix', steps = isFix ? null : CASES[w.id].steps, end = isFix ? FIX_MINUTE + 5 : steps.length;
  run = { key: w.key, n: isFix ? FIX_MINUTE : 0 };
  const next = () => {
    const wait = isFix ? 1300 : run.n < end ? Math.max(260, steps[run.n].s * 1000 / SPEED) : 900;
    run.timer = setTimeout(() => {
      if (run.n >= end) { location.hash = link(w.key, isFix ? 'fixed' : ''); return; }
      run.n += 1; render();
      const step = steps?.[run.n - 1];
      $('#say').textContent = step ? (step.r ? `${CASES[w.id].receipts[step.r].ask} ${CASES[w.id].receipts[step.r].got}` : step.text) : `${run.n - FIX_MINUTE} of 5 good minutes`;
      next();
    }, wait);
  };
  next();
}
function countdown() {
  let s = 60;
  const tick = () => {
    const button = $('#yes2'); if (!button) return;
    s -= 1;
    $('#wait').textContent = s > 0 ? `Opens in ${s} s. (The mock counts ${SPEED} times faster.)` : '';
    if (s > 0) setTimeout(tick, 1000 / SPEED); else button.disabled = false;
  };
  tick();
}

let before = '';
function changed() {
  const w = where(), now = `${w.key}?${w.show}`, playing = w.show === 'working' && w.page === 'case' || w.show === 'watching';
  if (now !== before) { stop(); if (playing) play(w); }
  render(); showTip(null);
  if (now !== before) { scrollTo(0, 0); if (before) $('#page').focus({ preventScroll: true }); if (w.show === 'second') countdown(); }
  before = now;
}

/* ---------- Clicks ---------- */

const DO = {
  signin(e, form) { e.preventDefault(); if (form.querySelector('input').value === 'wrong' || !form.querySelector('input').value) location.hash = link('passcode', 'wrong'); else { signedIn = true; location.hash = link('cases'); } },
  send(e, form) {
    e.preventDefault(); const id = form.querySelector('select').value, out = $('#sent');
    if (id === 'bad') out.innerHTML = `<p class="error-text">Sent back</p><p class="small">The alarm doesn't say which service is broken. Nothing was started.</p>`;
    else if (sent[id]) out.innerHTML = `<p><b>You already sent this one.</b> It's still case <a href="${link('case/' + id)}">${id}</a>. Nothing new was started.</p>`;
    else { sent[id] = true; out.innerHTML = `<p><b>Case ${id} is open.</b> <a href="${link('case/' + id, 'working')}">Watch it</a></p>`; }
  },
  again(e, b) { b.disabled = true; b.textContent = 'Measuring'; setTimeout(() => { b.outerHTML = `<p style="font-weight:600">${ICON.yes} Measured again, same result: ${esc(b.dataset.got)}</p>`; }, 700); },
  reveal(e, b) { const pre = document.createElement('pre'); pre.className = 'change'; pre.style.cssText = 'white-space:pre-wrap;overflow-wrap:anywhere;margin:8px 0 0;font-size:12px'; pre.textContent = b.dataset.text; b.replaceWith(pre); },
  replay() { const w = where(); before = ''; const to = link(w.key, 'working'); if (location.hash === to) changed(); else location.hash = to; },
  retry() { if (signedIn) DO.replay(); else location.hash = link('passcode'); },
  skip() { location.hash = link(where().key); },
  yes1(e, form) { e.preventDefault(); if (form.querySelector('input').value) location.hash = link('fix', 'second'); else form.querySelector('input').focus(); },
  yes2(e, form) { e.preventDefault(); if (form.querySelector('input').value) location.hash = link('fix', 'watching'); else form.querySelector('input').focus(); },
  reject(e, b) { b.closest('form').outerHTML = '<p><b>You said no.</b> The fix is thrown away, and the case is back with you.</p>'; },
  break() { location.hash = signedIn ? link('break', 'broken') : link('passcode'); },
  putback() { location.hash = signedIn ? link('break', 'fine') : link('passcode'); },
  guesses() { showGuesses = !showGuesses; render(); },
  go(e, select) { location.hash = link(select.value); },
};
document.addEventListener('click', e => { const b = e.target.closest('button[data-do]'); if (b) DO[b.dataset.do](e, b); });
document.addEventListener('submit', e => DO[e.target.dataset.do]?.(e, e.target));
document.addEventListener('change', e => { if (e.target.matches('select[data-do]')) DO[e.target.dataset.do](e, e.target); });
document.addEventListener('pointermove', e => { const plot = e.target.closest?.('.plot'); showTip(plot ? columnAt(plot, e.clientX) : null); });
document.addEventListener('focusin', e => { if (e.target.matches('.plot') && e.target.matches(':focus-visible')) showTip(e.target.querySelector('.col')); });
document.addEventListener('focusout', () => showTip(null));
document.addEventListener('keydown', e => {
  if (!e.target.matches?.('.plot') || !['ArrowLeft', 'ArrowRight'].includes(e.key)) return;
  e.preventDefault(); const cols = [...e.target.querySelectorAll('.col')], i = cols.findIndex(c => c.classList.contains('on'));
  showTip(cols[Math.max(0, Math.min(cols.length - 1, i + (e.key === 'ArrowRight' ? 1 : -1)))]);
});
addEventListener('hashchange', changed);
changed();
