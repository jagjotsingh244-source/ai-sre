// @vitest-environment happy-dom
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { CasePage } from './case.jsx'

const alarm = { incident: 'INC-900', alerts: [{ service: 'checkout', symptom: 'Checkout fails', started_at: '2026-01-05T10:00:00Z', severity: 'P1' }] }
const claim = (text, ...receipts) => ({ text, receipts })
const cause = { sentence: 'A new version cut the connections', receipts_for: [1], receipts_against: [], link_only_in_code: null }
const report = {
  noticed: [claim('Many could not pay.', 1)], happened: [claim('A version went live.', 2)], how_bad: [claim('Half failed.', 1)], how_we_know: [claim('All say the same.', 2)],
  not_the_cause: [claim('The database was fine.', 2)], not_checked: ['The archive'], first_action: { kind: 'go back', target: 'version abc', check_before: ['Is it gone?'] },
  call: ['Sam Example: on call'], warnings: [], crossed_out: [],
}
const receipt = n => ({ number: n, tool: 'read_number', question: `Question ${n}?`, value: `${n}00 failed`, normal: '0', file: 'metrics.csv', lines: [235], sources: ['checkout'], notes: ['a note'] })
let root, live, body, asked, again
beforeEach(() => {
  globalThis.IS_REACT_ACT_ENVIRONMENT = true
  asked = []
  again = { result: 'different', value: '90 failed' }
  body = { causes: [cause], reports: [report] }
  vi.stubGlobal('EventSource', class { constructor() { this.on = {}; live = this } addEventListener(n, f) { this.on[n] = f } close() {} })
  vi.stubGlobal('fetch', async (address, how) => {
    asked.push([address, how?.method ?? 'GET'])
    return new Response(JSON.stringify(address.endsWith('/again') ? again : address.includes('/receipts/') ? { lines: [{ line: 235, text: 'the,real,line' }] } : body))
  })
  document.body.innerHTML = '<div id="root"></div>'
  root = createRoot(document.getElementById('root'))
})
afterEach(async () => { await act(() => root.unmount()); vi.unstubAllGlobals() })

const text = () => document.body.textContent
const click = async words => act(async () => { [...document.querySelectorAll('button')].find(b => b.textContent === words).click() })
async function finished(state, change = {}, signedIn = false) {
  Object.assign(body, change)
  await act(async () => { root.render(<CasePage number="7" signedIn={signedIn} onSignedOut={() => {}} />) })
  const get = (name, data) => act(async () => { live.on[name]({ data: JSON.stringify(data) }) })
  for (const n of [1, 2]) await get('step', { step: { case: 7, number: n, kind: 'measured', seconds: 0.4, tokens: 0, usd: 0, text: null, receipt: n }, receipt: receipt(n) })
  await get('case', { number: 7, alarm, state, seconds: 1, usd: 0, ai_calls: 3 })
}

test('the answer starts with what customers noticed, and has all its parts', async () => {
  await finished('cause found')
  expect(document.querySelector('h1').textContent).toContain('Many could not pay.')
  const order = ['Many could not pay', 'What happened', 'How bad', 'How we know', "What it's not", 'First action', 'Go back to version abc', 'Sam Example', "What we couldn't check"].map(words => text().indexOf(words))
  expect(order.every(at => at >= 0) && order.join() === [...order].sort((a, b) => a - b).join()).toBe(true)
  expect(text().toLowerCase()).not.toContain('fix it')
})

test('a click opens the real line, and measuring again shows the new number next to the old one', async () => {
  await finished('cause found')
  await click('R1')
  for (const words of ['RECEIPT R1', 'the,real,line', 'metrics.csv, line 235', '100 failed']) expect(text()).toContain(words)
  await click('Measure again')
  expect(asked.at(-1)).toEqual(['/api/cases/7/receipts/1/again', 'POST'])
  for (const words of ['Not the same any more', '100 failed', '90 failed']) expect(document.querySelector('.slip [role=status]').textContent).toContain(words)
  await click('Back to all steps')
  expect(text()).toContain('TOTAL')
})

test('every chip on the page opens a receipt', async () => {
  await finished('cause found')
  for (const chip of [...document.querySelectorAll('.sheet .chip')]) {
    await act(async () => chip.click())
    expect(document.querySelector('.slip header').textContent).toBe(`RECEIPT ${chip.textContent}`)
  }
})

test("can't tell has its own look and names no cause as the answer", async () => {
  await finished("can't tell")
  expect(document.querySelector('.banner.amber').textContent).toContain("Can't tell")
  expect(document.querySelector('.big').textContent).not.toContain('cut the connections')
})

test('checks failed: a clear warning, and the bad sentence is crossed out with the reason', async () => {
  await finished('checks failed', { reports: [{ ...report, crossed_out: [{ text: cause.sentence, why: 'No tool made R99 in this case' }] }] })
  expect(document.querySelector('.banner').textContent).toContain("Don't act on this answer")
  expect(document.querySelector('s').textContent).toBe(cause.sentence)
  expect(text()).toContain('No tool made R99')
  expect(document.querySelector('.big').textContent).not.toContain(cause.sentence)
})

test('one crossed-out sentence is shown too when the cause stands, without the warning', async () => {
  const why = '13 of 977 is the number for 03:10 to 03:35, not for 03:15 to 03:28'
  await finished('cause found', { reports: [{ ...report, crossed_out: [{ text: 'A sentence with the wrong minutes', why }] }] })
  expect(document.querySelector('s').textContent).toBe('A sentence with the wrong minutes')
  expect(text()).toContain(why)
  expect(text()).not.toContain("Don't act on this answer")
  expect(document.querySelector('.big').textContent).toContain(cause.sentence)
})

test('how sure each cause is, with a word of its own and receipts that open', async () => {
  const more = [['proven', '2 receipts from 2 kinds of records speak for it: logs, numbers'], ['not enough proof', 'Only 1 receipt from logs speaks for it'], ['ruled out', 'Code cleared it, see R2']]
  await finished('cause found', { causes: more.map(([certainty, why]) => ({ ...cause, certainty, why, link_only_in_code: certainty === 'proven' ? 'No log names the coupon' : null })) })
  const looks = [...document.querySelectorAll('.grid .result b')].map(b => [b.textContent, b.className])
  expect(looks).toEqual([['Proven', 'yes'], ['Not enough proof', 'ask'], ['Ruled out', 'no']])
  expect(text()).toContain('Only the code shows this link: No log names the coupon')
  await act(async () => [...document.querySelectorAll('.grid .chip')].findLast(chip => chip.closest('td').textContent.includes('Code cleared it')).click())
  expect(document.querySelector('.slip header').textContent).toBe('RECEIPT R2')
})

test("can't tell says what's missing, and its receipt opens", async () => {
  await finished("can't tell", { reports: [{ ...report, missing: ['18 of the 18 bad minutes have no logs, see R1'] }] })
  expect(document.querySelector('.banner.amber').textContent).toContain('18 of the 18 bad minutes')
  await act(async () => document.querySelector('.banner.amber .chip').click())
  expect(document.querySelector('.slip header').textContent).toBe('RECEIPT R1')
})

test('each change stands next to what the errors say', async () => {
  const row = { change: 'f9aa74f3aaaa', author: 'Sam Example', what: 'rank items in search', touched: 'It touched catalog.search', errors: 'card processor timed out', way: 'no path', receipts: [2, 1] }
  await finished('cause found', { reports: [{ ...report, side_by_side: [row] }] })
  for (const words of ['rank items in search', 'card processor timed out', "It can't reach what fails", 'f9aa74f3']) expect(document.querySelector('.pair').textContent).toContain(words)
})

test("when the checks fail, what's missing is shown too", async () => {
  await finished('checks failed', { reports: [{ ...report, crossed_out: [{ text: 'A bad one', why: "799 isn't on R2" }], missing: ['A change could have done it'] }] })
  expect(document.querySelector('.why').textContent).toContain('A change could have done it')
  await act(async () => document.querySelector('s + .small .chip').click())
  expect(document.querySelector('.slip header').textContent).toBe('RECEIPT R2')
})
