// @vitest-environment happy-dom
import { readFileSync } from 'node:fs'
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { CasePage } from './case.jsx'

const alarm = { incident: 'INC-900', alerts: [{ service: 'checkout', symptom: 'Checkout <fails>', started_at: '2026-01-05T10:00:00Z', severity: 'P1' }] }
const one = { number: 7, alarm, state: 'waiting', created_at: '2026-01-05T10:00:01Z', frozen_at: null, seconds: 0, usd: 0, ai_calls: 0 }
const step = (number, more = {}) => ({ step: { case: 7, number, kind: 'measured', at: '2026-01-05T10:00:02Z', seconds: 0.4, tokens: 0, usd: 0, text: null, receipt: null, ...more }, receipt: null })
const measured = (number, r, more = {}) => ({
  ...step(number, { receipt: r }),
  receipt: { number: r, tool: 'read_number', question: `Question ${r}?`, value: `${r}00 of 2,418 failed`, normal: '0 of 3,375', file: 'metrics.csv', lines: [235, 242, 249, 256], sources: ['checkout'], notes: ['a note'], ...more },
})

// Stands in for the browser's own live connection
class Live {
  static all = []
  constructor(address) { this.address = address; this.on = {}; Live.all.push(this) }
  addEventListener(name, what) { this.on[name] = what }
  close() { this.closed = true }
  get(name, data) { return act(async () => { this.on[name]({ data: JSON.stringify(data) }) }) }
  lose() { return act(async () => { this.on.error({}) }) }
}
const last = () => Live.all.at(-1)

let root, answers
beforeEach(async () => {
  globalThis.IS_REACT_ACT_ENVIRONMENT = true
  vi.useFakeTimers()
  Live.all = []
  answers = async () => new Response('{}', { status: 200 })
  vi.stubGlobal('EventSource', Live)
  vi.stubGlobal('fetch', (...asked) => answers(...asked))
  document.body.innerHTML = '<div id="root"></div>'
  root = createRoot(document.getElementById('root'))
})
afterEach(async () => { await act(() => root.unmount()); vi.useRealTimers(); vi.unstubAllGlobals() })

const open = (props = {}) => act(async () => { root.render(<CasePage number="7" signedIn onSignedOut={() => {}} {...props} />) })
const text = () => document.body.textContent
const count = words => text().split(words).length - 1

test('waiting: it says that the first step is coming', async () => {
  await open()
  expect(last().address).toBe('/api/cases/7/live?after=0')
  await last().get('case', one)
  for (const words of ['INC-900', 'Checkout <fails>', 'Waiting', 'None yet']) expect(text()).toContain(words)
})

test('the alarm time is when it fired, not when the trouble started', async () => {
  await open()
  await last().get('case', { ...one, alarm: { ...alarm, alerts: [{ ...alarm.alerts[0], fired_at: '2026-01-05T10:06:00Z' }] } })
  expect(document.querySelector('.roll').textContent).toContain('10:06')
  expect(document.querySelector('.facts').textContent).toContain('10:06')
})

test('the head shows the most urgent alarm, also if it joined later', async () => {
  await open()
  await last().get('case', { ...one, alarm: { ...alarm, alerts: [{ ...alarm.alerts[0], severity: 'P3' }, { ...alarm.alerts[0], severity: 'P1' }] } })
  expect(document.querySelector('.facts').textContent).toContain('P1')
})

test('working: each step appears as it happens, with what came back, the seconds and the cost', async () => {
  await open()
  await last().get('case', { ...one, state: 'working' })
  await last().get('step', step(1, { kind: 'case opened', text: 'Case opened. Clock frozen at 10:00', seconds: 0 }))
  expect(text()).toContain('Clock frozen at 10:00')
  expect(text()).not.toContain('Question 1?')
  await last().get('step', measured(2, 1))
  for (const words of ['Question 1?', '100 of 2,418 failed', '0 of 3,375', 'metrics.csv:235', 'read_number', '0.4 s', '$0.00', 'Working']) expect(text()).toContain(words)
  await last().get('step', measured(3, 2))
  expect(text()).toContain('200 of 2,418 failed')
  expect(document.querySelector('.total').textContent).toContain('0.8 s')
})

test('a measurement that broke says "not checked", never "fine"', async () => {
  await open()
  await last().get('case', { ...one, state: 'working' })
  await last().get('step', step(1, { kind: 'not checked', text: 'Is anything missing? Not checked: RuntimeError' }))
  expect(document.querySelector('.sheet').textContent).toContain('Is anything missing? Not checked: RuntimeError')
})

test('nothing recorded is never shown as zero', async () => {
  await open()
  await last().get('case', { ...one, state: 'working' })
  await last().get('step', measured(1, 1, { value: null, normal: null, lines: [] }))
  expect(text()).toContain('Nothing is recorded')
  expect(text()).toContain('Nothing to compare with')
})

test('connection lost: it says so, keeps what it has, and asks only for what it missed', async () => {
  await open()
  await last().get('case', { ...one, state: 'working' })
  for (const event of [step(1, { text: 'Case opened' }), measured(2, 1), measured(3, 2), measured(4, 3)]) await last().get('step', event)
  await last().lose()
  expect(text()).toContain('This page lost its connection')
  expect(text()).toContain('Question 3?')
  expect(Live.all[0].closed).toBe(true)
  await act(() => vi.advanceTimersByTimeAsync(2500))
  expect(Live.all).toHaveLength(2)
  expect(last().address).toBe('/api/cases/7/live?after=4')
  await last().get('step', measured(4, 3))  // even if one comes twice, it's there once
  await last().get('step', measured(5, 4))
  expect(text()).not.toContain('lost its connection')
  expect(document.querySelectorAll('.sofar > li')).toHaveLength(4)
  expect(count('Question 4?')).toBe(2)  // once on the page, once on the till roll
})

test('finished: the connection is closed, and nothing asks again', async () => {
  await open()
  await last().get('step', step(1, { kind: 'stopped', text: "That's all for now" }))
  await last().get('case', { ...one, state: 'stopped' })
  await last().get('end', null)
  await act(() => vi.advanceTimersByTimeAsync(20000))
  expect(Live.all).toHaveLength(1)
  expect(last().closed).toBe(true)
  expect(text()).toContain('Stopped')
  expect(text()).toContain("That's all for now")
  expect(document.querySelector('.total').textContent).toContain('TOTAL')
})

test('only a stopped case can be started again, only with the passcode, and it goes on after its last step', async () => {
  await open({ signedIn: false })
  await last().get('step', step(3))
  await last().get('case', { ...one, state: 'stopped' })
  await last().get('end', null)
  expect(document.querySelector('button')).toBeNull()
  await open()
  await act(async () => { document.querySelector('button').click() })
  expect(last().address).toBe('/api/cases/7/live?after=3')
})

test('a case that was cut off says why there is nothing more', async () => {
  await open()
  await last().get('step', measured(2, 1))
  await last().get('case', { ...one, state: 'stopped' })
  expect(document.querySelector('.thought').textContent).toContain('cut off')
})

test('an unknown case says so, and does not ask forever', async () => {
  answers = async () => new Response('{"detail":"There\'s no case 7"}', { status: 404 })
  await open()
  await last().lose()
  await act(() => vi.advanceTimersByTimeAsync(20000))
  expect(text()).toContain("There's no case 7")
  expect(Live.all).toHaveLength(1)
})

const asked = (number, more = {}) => step(number, { kind: 'asked the AI', text: 'It wants to run 2 tests. Its favourite cause right now: the pool', seconds: 9.2, tokens: 5000, usd: 0.0134, ...more })

test('the AI at work: what it believes, what each test could show, and the real cost of the step', async () => {
  await open()
  await last().get('case', { ...one, state: 'working', ai_calls: 1 })
  await last().get('step', measured(1, 1))
  await last().get('step', asked(2))
  expect(document.querySelector('.thought').textContent).toContain('Its favourite cause right now: the pool')
  await last().get('step', step(3, { kind: 'picked', text: 'Is the database busy? It could show: a second cause' }))
  await last().get('step', measured(4, 6))
  await last().get('step', step(5, { kind: 'tries to sink it', text: 'Can it reach? It would prove the favourite wrong if: no path' }))
  const roll = document.querySelector('.roll').textContent
  for (const words of ['It could show: a second cause', 'wrong if: no path', '$0.013', '9.2 s']) expect(roll).toContain(words)
  const meters = document.querySelector('.meters').textContent
  expect(meters).toContain('2 of 10 picked tests')
  expect(meters).toContain('1 of 15 AI calls')
})

test('the AI is down: it says so at the top, the receipts stay, and it can go on', async () => {
  await open()
  await last().get('step', measured(1, 1))
  await last().get('step', step(2, { kind: 'no answer', text: "The AI didn't answer, try 3 of 3: Google said 503" }))
  await last().get('step', step(3, { kind: 'stopped', text: "The AI didn't answer, so there's no cause. It was tried 3 times" }))
  await last().get('case', { ...one, state: 'stopped' })
  expect(document.querySelector('.banner').textContent).toContain("The AI didn't answer, so there's no cause")
  expect(text()).toContain('Question 1?')
  expect(document.querySelector('.button').textContent).toBe('Try again')
})

test('investigated and then cut off: it is not shown as a failure, and it can go on to the judge', async () => {
  await open()
  await last().get('step', measured(1, 1))
  await last().get('step', step(2, { kind: 'investigated', text: 'Done investigating. The AI picked 4 tests' }))
  await last().get('case', { ...one, state: 'stopped' })
  expect(document.querySelector('.thought').textContent).toContain('Done investigating')
  expect(document.querySelector('.banner')).toBeNull()
  expect(document.querySelector('.button').textContent).toBe('Try again')
})

test('started again: the 3 minutes count from there, the money and the tests count from the beginning', async () => {
  await open()
  await last().get('step', asked(1, { seconds: 100 }))
  await last().get('step', step(2, { kind: 'picked', text: 'a' }))
  await last().get('step', step(3, { kind: 'started again', text: 'Started again', seconds: 0 }))
  await last().get('step', asked(4, { seconds: 5 }))
  await last().get('case', { ...one, state: 'working', ai_calls: 2 })
  const meters = document.querySelector('.meters').textContent
  expect(meters).toContain('5.0 s of 3 min')
  expect(meters).toContain('1 of 10 picked tests')
  expect(document.querySelector('.total').textContent).toContain('$0.027')
})

test('there is no button that fixes anything', async () => {
  await open()
  await last().get('case', { ...one, state: 'working' })
  expect(document.querySelector('button')).toBeNull()
})

test('leaving the page closes the connection', async () => {
  await open()
  await act(async () => { root.render(null) })
  expect(last().closed).toBe(true)
})

test('a hint from an old case looks like a note, not like a receipt, and the end asks if it was right', async () => {
  const memory = { ask: true, why_not: null, said: null, cause: null, remembers: [] }
  await open()
  await last().get('case', { ...one, state: 'working' })
  await last().get('step', measured(1, 1))
  await last().get('step', step(2, { kind: 'hint', text: "A hint, not proof: case 4 began in the same way. If that doesn't fit, it goes on as always" }))
  expect(document.querySelector('.banner.amber b').textContent).toBe('A hint, not proof: case 4 began in the same way.')
  expect(document.querySelectorAll('.sofar > li').length).toBe(1)
  expect(text()).not.toContain('Was it right?')
  const saved = JSON.parse(readFileSync('../../tests/step13/inc_901.json'))
  answers = async () => new Response(JSON.stringify({ ...saved, hidden: [], memory }), { status: 200 })
  await last().get('case', { ...one, state: 'cause found' })
  expect(text()).toContain('Yes, that was the cause')
})
