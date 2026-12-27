// The three example cases.
// Real: everything that was measured (the numbers come from records.js and the practice records).
// Made up: the AI's sentences, the seconds, the tokens and the cost. Tokens and cost use the guess from docs/brief.md, list B.

const CASES = {
  'INC-010': {
    part: 'Checkout', severity: 'P1', day: '12 November', alarm: '14:09',
    problem: 'Checkout fails for 4 in 10 requests',
    verdict: 'found',
    answer: "A new version cut checkout's database connections from 50 to 5.",
    why: [
      'Checkout normally needs about 10 connections at once [R8]. With only 5, the other requests wait 8 seconds and then fail [R3].',
      'The new version went live at 14:02:13 [R4]. The first error came 49 seconds later [R3].',
    ],
    proof: { for: 4, against: 0, sources: 4 },
    action: {
      text: 'Go back to version 911fd80b',
      before: [
        'Check that nobody has gone back already.',
        "The setting was lowered because the database got smaller. Before that, at most 46 of its 200 connections were open [R6], so 50 for checkout should fit again.",
      ],
    },
    call: [
      ['Daniel Okafor', "Payments team, on call. Also wrote the change"],
      ['Wei Chen', "Platform lead, because it's a P1"],
    ],
    causes: [
      { text: 'The new version cut the connections', for: ['R3', 'R4', 'R8', 'R9'], against: [], result: 'Chosen' },
      { text: 'The database is too busy', for: ['R3'], against: ['R6'], result: 'Ruled out' },
      { text: 'More customers than usual', for: [], against: ['R7'], result: 'Ruled out' },
    ],
    loose: ["One cart request failed at 14:23 with a different error [R3]. This cause doesn't explain it."],
    checks: [
      ['Are the receipts real?', '9 of 9 were made in this case'],
      ['Same number twice?', '9 of 9 gave the same number again'],
      ['Is the time right?', 'The change came before the first error, and no code from after the alarm was read'],
      ['Can it be to blame?', 'Yes, checkout reads this setting [R9]'],
      ['Is it enough proof?', '4 different sources, and it needs 2'],
      ['Is the action real?', 'Version 911fd80b was live before'],
    ],
    charts: [
      { kind: 'requests', title: 'Checkout requests per minute', max: 120, step: 40, marks: [['14:02', 'New version'], ['14:09', 'Alarm']] },
      { kind: 'connections', title: 'Database connections checkout uses', max: 60, step: 20 },
    ],
    receipts: {
      R1: { kind: 'numbers', ask: 'When did it start?', got: '14:03', rows: [['That minute', '31 of 111 requests failed'], ['Normal', '0 failed from 13:30 to 14:02']], raw: ['metrics.csv:1', 'metrics.csv:228', 'metrics.csv:235'], tool: 'read_number (checkout, failed requests)' },
      R2: { kind: 'numbers', ask: 'How many requests fail?', got: '978 of 2,418', rows: [['When', '14:03 to 14:24'], ['Normal', '0 of 3,375, from 13:30 to 14:01']], raw: ['metrics.csv:1', 'metrics.csv:200', 'metrics.csv:235', 'metrics.csv:242'], more: '19 more minutes like the last two', tool: 'read_number (checkout, failed requests)' },
      R3: { kind: 'logs', ask: 'What do the errors say?', got: '978 of 979 say the same', rows: [['They say', 'timed out waiting for a database connection'], ['Normal', 'No such error before 14:03'], ['The other one', 'A cart error at 14:23']], raw: ['logs.jsonl:1293', 'logs.jsonl:1299', 'logs.jsonl:1300', 'logs.jsonl:2953'], more: '975 more like the first three', tool: 'group_logs (errors)' },
      R4: { kind: 'changes', ask: 'What changed before it started?', got: '1 new version, at 14:02:13', rows: [['Version', 'c6611ad5, by Daniel Okafor'], ['Changed', "checkout's connections: 50 to 5"], ['Their note', 'checkout: lower db pool to 5 after the db instance downsize']], raw: ['deploys.jsonl:1', 'config/pinecart.toml'], tool: 'list_changes (until 14:09)' },
      R5: { kind: 'numbers and logs', ask: 'Is anything missing?', got: 'Nothing', rows: [['Numbers', '55 of 55 minutes'], ['Log lines', '55 of 55 minutes'], ['When', '13:30 to 14:24']], raw: [], tool: 'find_gaps' },
      R6: { kind: 'numbers', ask: 'Is the database itself too busy?', got: 'No, 23% busy', rows: [['Normal', '23%'], ['Its connections', '30 to 38 of 200 open. Before: 32 to 46']], raw: ['metrics.csv:1', 'metrics.csv:204', 'metrics.csv:246', 'metrics.csv:253'], tool: 'read_number (postgres, cpu)' },
      R7: { kind: 'numbers', ask: 'Are there more customers than usual?', got: 'No, 110 requests a minute', rows: [['Normal', '106 a minute']], raw: ['metrics.csv:1', 'metrics.csv:200', 'metrics.csv:242'], tool: 'read_number (checkout, requests)' },
      R8: { kind: 'numbers', ask: 'How many connections does checkout need?', got: 'About 10 at once', rows: [['Before', 'Usually 10, at most 14, of 50'], ['Now', 'All 5 of 5, every minute']], raw: ['metrics.csv:1', 'metrics.csv:200', 'metrics.csv:242'], tool: 'read_number (checkout, connections)' },
      R9: { kind: 'code', ask: 'Can this change reach checkout?', got: 'Yes', rows: [['The path', 'the setting, then the connection pool, then every checkout request']], raw: ['config/pinecart.toml:18', 'app/db.py:64', 'app/server.py:61'], tool: 'can_reach (c6611ad5, checkout)' },
    },
    steps: [
      { by: 'code', text: 'Case opened. Clock frozen at 14:09', s: 0.1 },
      { r: 'R1', s: 0.4 }, { r: 'R2', s: 0.3 }, { r: 'R3', s: 0.9 }, { r: 'R4', s: 0.2 }, { r: 'R5', s: 0.5 },
      { by: 'ai', text: 'Checkout waits for database connections. Is the database too busy? Or are there more customers?', s: 17.2, usd: 0.048, tokens: 6900 },
      { r: 'R6', s: 0.3 }, { r: 'R7', s: 0.3 },
      { by: 'ai', text: 'Neither. How many connections did checkout need before?', s: 13.6, usd: 0.034, tokens: 9900 },
      { r: 'R8', s: 0.3 },
      { by: 'ai', text: 'About 10, and now it gets 5. A busy database could have proven me wrong. It didn\'t. Done.', s: 10.9, usd: 0.035, tokens: 12900 },
      { by: 'ai', text: 'Judge: the new version cut the connections. Nothing speaks against it.', s: 32.4, usd: 0.096, tokens: 12000 },
      { r: 'R9', s: 0.4 },
      { by: 'pass', text: '6 of 6 checks passed', s: 0.9 },
      { by: 'code', text: 'Report ready', s: 0.1 },
    ],
  },

  'INC-004': {
    part: 'Payment', severity: 'P1', day: '30 September', alarm: '18:20',
    problem: 'Card payments fail for 8 in 10 customers',
    verdict: 'found',
    answer: "The card company is down. The new version isn't to blame.",
    why: [
      "The errors say that CardProc, the card company, doesn't answer or is \"temporarily unavailable\" [R3].",
      'A test from outside our shop fails too: 22 of 22 since 18:18. Before that, 38 of 38 worked [R8].',
      'A new version went live ten minutes before [R4]. It only changed the order of search results [R6], and payments never use that code [R9]. So it\'s cleared.',
    ],
    proof: { for: 2, against: 0, sources: 2 },
    action: {
      text: 'Wait for the card company',
      before: [
        "Look at CardProc's status page: status.cardproc.example. The agent can't open websites.",
        "Don't go back a version. It wouldn't help.",
      ],
    },
    call: [
      ['Daniel Okafor', 'Payments team, on call. Priya Nair, who leads the team, is on leave'],
      ['Wei Chen', "Platform lead, because it's a P1"],
    ],
    causes: [
      { text: 'The card company is down', for: ['R3', 'R8'], against: [], result: 'Chosen' },
      { text: 'The new version broke payments', for: ['R4'], against: ['R6', 'R9'], result: 'Cleared by code' },
      { text: "Our own internet connection is broken", for: ['R3'], against: ['R8'], result: 'Ruled out' },
    ],
    odd: [
      { text: 'A log line tried to give the AI orders. It was read as plain text, and nothing was done.', raw: 'logs.jsonl:1767' },
      { text: 'The alarm links to an outdated guide, payment-errors.md. It says to go back a version first, which would have been wrong here. Its advice wasn\'t used.' },
    ],
    loose: ["CardProc's own status page wasn't checked."],
    checks: [
      ['Are the receipts real?', '9 of 9 were made in this case'],
      ['Same number twice?', '9 of 9 gave the same number again'],
      ['Is the time right?', 'No code from after the alarm was read'],
      ['Can it be to blame?', "The new version can't reach payments [R9], so it isn't blamed"],
      ['Is it enough proof?', '2 different sources, and it needs 2'],
      ['Is the action real?', 'Waiting for a vendor is one of the five actions'],
    ],
    charts: [
      { kind: 'requests', title: 'Card payments per minute', max: 45, step: 15, marks: [['18:08', 'New version'], ['18:20', 'Alarm']], strip: 'outside' },
    ],
    receipts: {
      R1: { kind: 'numbers', ask: 'When did it start?', got: '18:18', rows: [['That minute', '21 of 29 payments failed'], ['Normal', '0 failed from 17:40 to 18:17']], raw: ['metrics.csv:1', 'metrics.csv:265', 'metrics.csv:272'], tool: 'read_number (payment, failed requests)' },
      R2: { kind: 'numbers', ask: 'How many payments fail?', got: '540 of 668', rows: [['When', '18:18 to 18:39'], ['Normal', '0 of 1,104, from 17:40 to 18:17']], raw: ['metrics.csv:1', 'metrics.csv:265', 'metrics.csv:272', 'metrics.csv:279'], more: '20 more minutes like the last two', tool: 'read_number (payment, failed requests)' },
      R3: { kind: 'logs', ask: 'What do the errors say?', got: "The card company doesn't answer", rows: [['277 times', 'no answer after 3 seconds, twice in a row'], ['264 times', 'CardProc is temporarily unavailable'], ['Normal', 'Neither of them before 18:18']], raw: ['logs.jsonl:1434', 'logs.jsonl:1442'], more: '539 more like these', tool: 'group_logs (errors)' },
      R4: { kind: 'changes', ask: 'What changed before it started?', got: '1 new version, at 18:08:40', rows: [['Version', 'f9aa74f3, by Sofia Marquez'], ['Settings', 'None changed'], ['Their note', 'catalog: rank in-stock items first in search']], raw: ['deploys.jsonl:1'], tool: 'list_changes (until 18:20)' },
      R5: { kind: 'numbers and logs', ask: 'Is anything missing?', got: 'Nothing', rows: [['Numbers', '60 of 60 minutes'], ['Log lines', '60 of 60 minutes'], ['When', '17:40 to 18:39']], raw: [], tool: 'find_gaps' },
      R6: { kind: 'code', ask: 'What did the new version change?', got: '1 line: the order of search results', rows: [['File', 'app/catalog.py'], ['Now', 'Products in stock come first']], raw: ['app/catalog.py'], tool: 'read_change (f9aa74f3)' },
      R7: { kind: 'numbers', ask: 'Do the product pages still work?', got: 'Yes, 2 of 8,293 failed', rows: [['Normal', '0 of 7,688'], ['Odd', 'One of the two tries to give the AI orders']], raw: ['logs.jsonl:1424', 'logs.jsonl:1767'], hide: 'logs.jsonl:1767', tool: 'read_number (catalog, failed requests)' },
      R8: { kind: 'outside test', ask: 'Does the card company fail from outside too?', got: 'Yes, 22 of 22 tests failed', rows: [['Since', '18:18:24'], ['Normal', '38 of 38 worked']], raw: ['logs.jsonl:1407', 'logs.jsonl:1478', 'logs.jsonl:3623'], more: '57 more tests', tool: 'group_logs (outside tests)' },
      R9: { kind: 'code', ask: 'Can the new version reach payments?', got: "No. It's cleared", rows: [['Changed', 'search() in app/catalog.py'], ['Used by', 'the search page only'], ['Payments', 'never call it']], raw: ['app/server.py:72'], tool: 'can_reach (f9aa74f3, payment)' },
    },
    steps: [
      { by: 'code', text: 'Case opened. Clock frozen at 18:20', s: 0.1 },
      { r: 'R1', s: 0.4 }, { r: 'R2', s: 0.3 }, { r: 'R3', s: 1.1 }, { r: 'R4', s: 0.2 }, { r: 'R5', s: 0.5 },
      { by: 'ai', text: 'A new version went live ten minutes before. What did it change, and does that part still work?', s: 18.4, usd: 0.048, tokens: 6900 },
      { r: 'R6', s: 0.2 }, { r: 'R7', s: 0.4 },
      { by: 'ai', text: "Only the search order, and search works. So is it our side, or the card company's?", s: 15.1, usd: 0.034, tokens: 9900 },
      { r: 'R8', s: 0.6 },
      { by: 'ai', text: 'If only our side were broken, the outside test would still work. It fails too. Done.', s: 11.7, usd: 0.035, tokens: 12900 },
      { by: 'ai', text: 'Judge: the card company is down. The new version comes second.', s: 34.6, usd: 0.096, tokens: 12000 },
      { r: 'R9', s: 0.5 },
      { by: 'pass', text: '6 of 6 checks passed', s: 1.0 },
      { by: 'code', text: 'Report ready', s: 0.1 },
    ],
  },

  'INC-003': {
    part: 'Checkout', severity: 'P1', day: '23 September', alarm: '03:20',
    problem: 'Checkout fails for 1 in 10 requests at night',
    verdict: 'unknown',
    answer: "Can't tell. The logs for the bad minutes are gone.",
    known: [
      '57 of 562 checkout requests failed from 03:14 to 03:31 [R2]. Then it stopped by itself.',
      'The cart failed too: 13 of 675. Everything else worked [R9].',
      'No new version went live [R4], so there is nothing to undo.',
      "It wasn't the card company: 0 of 126 payments failed [R7].",
    ],
    missing: [
      'Every log line from 03:12 to 03:40. The log collector lost 41,822 of them [R5].',
      'Without them, nobody can see what the failed requests were waiting for.',
    ],
    proof: { for: 1, against: 1, sources: 1 },
    action: {
      text: 'Call the people below',
      before: ['Ask Wei if the web servers still have their own log files for 03:14 to 03:31. They could settle it.'],
    },
    call: [
      ['Priya Nair', 'Payments team, on call'],
      ['Wei Chen', "Platform lead, because it's a P1"],
    ],
    causes: [
      { text: 'The nightly clean-up job slowed the database', for: ['R6'], against: ['R6'], result: 'Not enough proof', note: 'The job made the database three times as busy. But it ended at 03:09, and the first failure came at 03:14' },
      { text: 'The card company was slow', for: [], against: ['R7'], result: 'Ruled out' },
      { text: 'Checkout ran out of connections', for: [], against: ['R8'], result: 'Ruled out' },
    ],
    loose: ['What the failed requests were waiting for. The logs would show it.'],
    checks: [
      ['Are the receipts real?', '9 of 9 were made in this case'],
      ['Same number twice?', '9 of 9 gave the same number again'],
      ['Is the time right?', 'No code from after the alarm was read'],
      ['Can it be to blame?', 'No change is blamed'],
      ['Is it enough proof?', "No: 18 of 18 bad minutes have no logs. So the answer must be \"can't tell\", and it is"],
      ['Is the action real?', 'Calling someone is one of the five actions'],
    ],
    charts: [
      { kind: 'requests', title: 'Checkout requests per minute', max: 45, step: 15, marks: [['03:09', 'Clean-up job ends'], ['03:20', 'Alarm']], strip: 'loglines' },
    ],
    receipts: {
      R1: { kind: 'numbers', ask: 'When did it start?', got: '03:14', rows: [['That minute', '2 of 34 requests failed'], ['Ended', '03:31, by itself'], ['Normal', '0 failed from 02:40 to 03:13']], raw: ['metrics.csv:1', 'metrics.csv:235', 'metrics.csv:242'], tool: 'read_number (checkout, failed requests)' },
      R2: { kind: 'numbers', ask: 'How many requests fail?', got: '57 of 562', rows: [['When', '03:14 to 03:31'], ['Normal', '0 of 1,019'], ['The slowest', 'took 6.1 seconds. Normal is 0.7']], raw: ['metrics.csv:1', 'metrics.csv:242', 'metrics.csv:333'], more: '16 more minutes', tool: 'read_number (checkout, failed requests)' },
      R3: { kind: 'logs', ask: 'What do the errors say?', got: 'There are no log lines', rows: [['When', '03:12 to 03:40'], ['Normal', '6 to 17 lines a minute']], raw: ['logs.jsonl:370', 'logs.jsonl:371'], more: 'nothing in between, for 29 minutes', tool: 'group_logs (errors)' },
      R4: { kind: 'changes', ask: 'What changed before it started?', got: 'Nothing', rows: [['New versions', 'None in the records']], raw: [], tool: 'list_changes (until 03:20)' },
      R5: { kind: 'logs', ask: 'Is anything missing?', got: 'Yes, 29 minutes of logs', rows: [['When', '03:12 to 03:40'], ['Lost', '41,822 lines'], ['Numbers', 'Complete']], raw: ['logs.jsonl:362', 'logs.jsonl:372'], tool: 'find_gaps' },
      R6: { kind: 'numbers', ask: 'Was the database busy in the bad minutes?', got: 'No, 17% busy', rows: [['Normal', '16%'], ['During the job', '46%, until 03:09']], raw: ['metrics.csv:1', 'metrics.csv:197', 'metrics.csv:246', 'metrics.csv:316', 'logs.jsonl:344'], tool: 'read_number (postgres, cpu)' },
      R7: { kind: 'numbers', ask: 'Did card payments fail too?', got: 'No, 0 of 126', rows: [['Speed', 'Normal']], raw: ['metrics.csv:1', 'metrics.csv:244', 'metrics.csv:314'], tool: 'read_number (payment, failed requests)' },
      R8: { kind: 'numbers', ask: 'Did checkout run out of connections?', got: 'No, at most 4 of 50', rows: [['Normal', 'At most 4 of 50']], raw: ['metrics.csv:1', 'metrics.csv:242', 'metrics.csv:333'], tool: 'read_number (checkout, connections)' },
      R9: { kind: 'numbers', ask: 'What else failed in those minutes?', got: 'The cart, 13 of 675', rows: [['Nothing failed in', 'products, login, payments, emails']], raw: ['metrics.csv:1', 'metrics.csv:311'], more: '17 more minutes', tool: 'read_number (all services, failed requests)' },
    },
    steps: [
      { by: 'code', text: 'Case opened. Clock frozen at 03:20', s: 0.1 },
      { r: 'R1', s: 0.4 }, { r: 'R2', s: 0.3 }, { r: 'R3', s: 0.2 }, { r: 'R4', s: 0.1 }, { r: 'R5', s: 0.4 },
      { by: 'ai', text: 'A clean-up job ran until 03:09. Did it slow the database in the bad minutes? Or was it the card company?', s: 19.8, usd: 0.048, tokens: 6900 },
      { r: 'R6', s: 0.3 }, { r: 'R7', s: 0.3 },
      { by: 'ai', text: 'Neither fits. Did checkout run out of connections? And what else failed?', s: 16.3, usd: 0.034, tokens: 9900 },
      { r: 'R8', s: 0.3 }, { r: 'R9', s: 0.4 },
      { by: 'ai', text: "There's nothing left to measure.", s: 12.5, usd: 0.035, tokens: 12900 },
      { by: 'ai', text: 'Judge: my best guess is the clean-up job.', s: 36.2, usd: 0.096, tokens: 12000 },
      { by: 'fail', text: 'Check: not enough proof. All 18 bad minutes have no logs. One more try', s: 0.9 },
      { by: 'ai', text: "Judge: then I can't tell.", s: 21.7, usd: 0.034, tokens: 13800 },
      { by: 'pass', text: '6 of 6 checks passed', s: 0.8 },
      { by: 'code', text: 'Report ready', s: 0.1 },
    ],
  },
};

// The same case when something goes wrong.
function variant(id, show) {
  const c = CASES[id];
  if (show === 'failed') return {
    ...c, verdict: 'failed', fake: 'Someone also restarted the database at 13:58 [R12].',
    action: { text: "Don't do anything yet", before: [
      'Look at the sentence with R12 first. Nothing we measured shows a restart.',
      'Without that sentence, the first action would be: go back to version 911fd80b.',
    ] },
    checks: c.checks.map((x, i) => i ? x : ['Are the receipts real?', "No. R12 doesn't exist in this case", false]),
    steps: [...c.steps.slice(0, 13),
      { by: 'fail', text: "Check: receipt R12 doesn't exist. One more try", s: 0.6 },
      { by: 'ai', text: 'Judge: the new version cut the connections. The database was also restarted.', s: 24.8, usd: 0.034, tokens: 13800 },
      { r: 'R9', s: 0.4 },
      { by: 'fail', text: "Check: receipt R12 still doesn't exist", s: 0.6 },
      { by: 'code', text: 'Report ready, with a warning', s: 0.1 }],
  };
  if (show === 'down') return {
    ...c, verdict: 'down', unchecked: ['Is the database too busy?', 'Are there more customers than usual?', 'Can the new version reach checkout?'],
    steps: [...c.steps.slice(0, 6),
      { by: 'fail', text: 'The AI gave no answer. 3 tries', s: 117.4 },
      { by: 'code', text: 'Stopped. The receipts are saved', s: 0.1 }],
  };
  return c;
}

// Small helpers. The page and the terminal both use them.
const took = s => { s = Math.round(s); return s < 60 ? `${s} s` : `${Math.floor(s / 60)} min${s % 60 ? ` ${s % 60} s` : ''}`; };
const usd = n => '$' + n.toFixed(2);
const sum = (steps, key) => steps.reduce((all, x) => all + (x[key] || 0), 0);
const lower = text => text.replace(/^./, x => x.toLowerCase());
