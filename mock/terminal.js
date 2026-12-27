// What the terminal shows. It reads the same cases as the page, so both always say the same.
// "node mock/terminal.js" writes each screen into a text file in mock/terminal/.

const RED = '   (this line is red)';

function fold(text, width) {
  const lines = [''];
  for (const word of text.split(' ')) {
    const last = lines.length - 1;
    if (lines[last] && (lines[last] + ' ' + word).length > width) lines.push(word);
    else lines[last] += (lines[last] ? ' ' : '') + word;
  }
  return lines;
}
const para = (text, first = '  ', rest = first) => fold(text, 78 - rest.length).map((l, i) => (i ? rest : first) + l);
const item = text => para(text, '  - ', '    ');

const stepLines = (c, steps) => steps.flatMap(x => {
  const k = x.r && c.receipts[x.r], tag = x.r || { ai: 'AI', pass: 'ok', fail: 'no', code: '' }[x.by];
  const [first, ...rest] = fold(k ? k.ask : x.text, 54);
  const under = k ? [k.got, k.tool] : x.tokens ? [`${x.tokens.toLocaleString('en')} tokens`] : [];
  return [`  ${tag.padEnd(4)}${first.padEnd(56)}${(x.s.toFixed(1) + ' s').padStart(8)}${(x.usd ? usd(x.usd) : '').padStart(7)}`.trimEnd(),
    ...[...rest, ...under].map(l => '      ' + l)];
});
const total = steps => `  TOTAL${`${took(sum(steps, 's'))}`.padStart(63)}${usd(sum(steps, 'usd')).padStart(7)}`;
const head = (id, c) => [`${id}   ${c.severity}   ${c.part}   ${c.day}, ${c.alarm}`, ''];
const callLines = c => ['CALL', ...c.call.flatMap(([name, why]) => para(why, '  ' + name.padEnd(16), ' '.repeat(18))), ''];

function answerLines(id, c) {
  const passed = c.checks.filter(x => x[2] !== false).length;
  return [...head(id, c),
    ...(c.verdict === 'failed' ? ["CHECKS FAILED. Don't act on this answer." + RED, "One sentence points to a receipt that doesn't exist. The AI got a second", 'try and did it again.', ''] : [{ found: 'CAUSE FOUND', unknown: "CAN'T TELL" }[c.verdict]]),
    ...para(c.answer, ''), ...para(`The problem: ${lower(c.problem)}`, ''), '',
    `${took(sum(c.steps, 's'))} of 3 min   ${usd(sum(c.steps, 'usd'))} of $1   ${c.proof.for} for, ${c.proof.against} against   ${passed} of ${c.checks.length} checks`, '',
    ...(c.why ? ['WHY', ...c.why.flatMap(p => para(p)), ...(c.fake ? para('NO SUCH RECEIPT: ' + c.fake).map(l => l + RED) : []), '']
      : ['WHAT WE KNOW', ...c.known.flatMap(item), '', "WHAT'S MISSING", ...c.missing.flatMap(item), '']),
    'FIRST ACTION', ...para(c.action.text), '  Before you act:', ...c.action.before.flatMap(item), "  The agent only suggests this. It can't do it.", '',
    ...callLines(c),
    'EVERY CAUSE IT WEIGHED',
    ...c.causes.flatMap((x, i) => [`  ${i + 1}. ${x.text.padEnd(55)}${x.result}`, `     for: ${x.for.join(' ') || 'nothing'}   against: ${x.against.join(' ') || 'nothing'}`, ...(x.note ? para(x.note, '     ') : [])]), '',
    'NOT EXPLAINED OR NOT CHECKED', ...c.loose.flatMap(item), '',
    'CHECKED BY PLAIN CODE, NOT BY AN AI',
    ...c.checks.flatMap(([q, a, ok]) => para(a, `  ${ok === false ? 'no' : 'ok'}  ${q.padEnd(25)}`, ' '.repeat(31)).map(l => ok === false ? l + RED : l)), '',
    `Open a receipt on the page: [the live link]/case/${id}/R4`];
}

const SEND = '$ aisre send environment/incidents/INC-010/alert.json';
const TERMINAL = {
  send: { file: '1-send', short: 'Send', title: 'You send an alarm', text: () => [SEND, '', 'Case INC-010 is open. Working on it.', 'Watch it:  aisre watch INC-010', '', '', "(The passcode comes from your .env file. You never type it here.)"].join('\n') },
  again: { file: '2-same-alarm', short: 'Same alarm', title: 'You send the same one again', text: () => [SEND, '', "You already sent this one. It's still case INC-010.", 'Nothing new was started.', 'Watch it:  aisre watch INC-010'].join('\n') },
  back: { file: '3-sent-back', short: 'Sent back', title: "The alarm isn't complete", text: () => ['$ aisre send half-an-alarm.json', '', "Sent back. The alarm doesn't say which service is broken." + RED, 'Nothing was started.', '', '', 'And with a wrong passcode:', '', '$ aisre send half-an-alarm.json', '', 'Wrong passcode' + RED].join('\n') },
  watch: { file: '4-watch', short: 'Working', title: 'You watch it work', text: () => {
    const c = CASES['INC-010'], steps = c.steps.slice(0, 10);
    return ['$ aisre watch INC-010', '', ...head('INC-010', c), c.problem, '', ...stepLines(c, steps), '', `  Working: ${took(sum(steps, 's'))} of 3 min, ${steps.filter(x => x.r).length - 5} of 10 picked tests, ${usd(sum(steps, 'usd'))} of $1`].join('\n');
  } },
  answer: { file: '5-answer', short: 'Answer', title: 'The answer', text: () => { const c = CASES['INC-010']; return ['$ aisre watch INC-010', '', ...stepLines(c, c.steps), '', total(c.steps), '', '-'.repeat(78), '', ...answerLines('INC-010', c)].join('\n'); } },
  unknown: { file: '6-cant-tell', short: "Can't tell", title: "It can't tell", text: () => { const c = CASES['INC-003']; return ['$ aisre watch INC-003', '', ...stepLines(c, c.steps), '', total(c.steps), '', '-'.repeat(78), '', ...answerLines('INC-003', c)].join('\n'); } },
  failed: { file: '7-checks-failed', short: 'Checks failed', title: 'The checks failed', text: () => { const c = variant('INC-010', 'failed'); return ['$ aisre watch INC-010', '', ...stepLines(c, c.steps), '', total(c.steps), '', '-'.repeat(78), '', ...answerLines('INC-010', c)].join('\n'); } },
  down: { file: '8-ai-down', short: 'AI is down', title: "The AI doesn't answer", text: () => {
    const c = variant('INC-010', 'down');
    return ['$ aisre watch INC-010', '', ...stepLines(c, c.steps), '', total(c.steps), '', '-'.repeat(78), '', ...head('INC-010', c),
      "The AI didn't answer, so there's no cause." + RED, '3 tries in 2 minutes. Then the case stopped by itself.', '', c.problem, '',
      'WHAT WE HAVE', ...c.steps.filter(x => x.r).map(x => `  ${x.r}  ${c.receipts[x.r].ask.padEnd(34)}${c.receipts[x.r].got}`), '',
      'NOT CHECKED', ...c.unchecked.flatMap(item), '', ...callLines(c), 'Try again:  ' + SEND.slice(2) + ' --again'].join('\n');
  } },
};

if (typeof require === 'function' && typeof module === 'object' && require.main === module) {
  const fs = require('fs'), path = require('path');
  (0, eval)(fs.readFileSync(path.join(__dirname, 'cases.js'), 'utf8').replace(/^const /gm, 'var '));
  for (const x of Object.values(TERMINAL)) fs.writeFileSync(path.join(__dirname, 'terminal', x.file + '.txt'), x.text().trimEnd() + '\n');
  console.log(Object.keys(TERMINAL).length + ' text files written');
}
