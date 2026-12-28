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
