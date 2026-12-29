// @vitest-environment happy-dom
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { Scoreboard } from './scoreboard.jsx'

const total = { runs: 21, right: 20, wrong: 0, seconds: 65.4, usd: 0.11 }
const said = {
  exam: null, practice: { agent: total, v1: total, rival: { ...total, runs: 9, right: 8 } },
  wrong: [{ who: 'agent', incident: 'INC-008', mark: 'no answer', why: 'Two answers could not be used.' }],
  incidents: [{ incident: 'INC-008', hard: '20 alarms, 3 problems', agent: ['no answer', 'right'], rival: ["can't tell"] }],
  promises: { at: null, all: [{ number: 1, text: 'It never blames an innocent change.', kept: null }] },
}
let root
beforeEach(() => {
  globalThis.IS_REACT_ACT_ENVIRONMENT = true
  document.body.innerHTML = '<div id="root"></div>'
  root = createRoot(document.getElementById('root'))
})
afterEach(async () => { await act(() => root.unmount()); vi.unstubAllGlobals() })
const text = () => document.body.textContent
const open = async answer => { vi.stubGlobal('fetch', answer); await act(async () => { root.render(<Scoreboard />) }) }

test('before the exam it says so, and shows no score for it', async () => {
  await open(async () => new Response(JSON.stringify(said)))
  expect(text()).toContain('Not run yet')
  expect(text()).toContain('25 points')
  expect(text()).toContain('20 of 21')
})

test('what went wrong stands above the practice incidents, and every run is there', async () => {
  await open(async () => new Response(JSON.stringify(said)))
  expect(text().indexOf('Two answers could not be used.')).toBeLessThan(text().indexOf('20 alarms, 3 problems'))
  expect([...document.querySelectorAll('td:last-child .result')].map(one => one.textContent)).toEqual(['No answer', 'Right'])
})

test('with an exam, both scores stand next to each other', async () => {
  await open(async () => new Response(JSON.stringify({ ...said, exam: { scored: true, at: '2026-12-30T10:00:00Z', expected: 3, agent: { ...total, runs: 4, right: 3 }, rival: { ...total, runs: 4, right: 1 }, before: { answered: 0, why: 'the code was missing' } } })))
  expect(text()).not.toContain('Named a cause')
  expect(text()).toContain('3 of 4')
  expect(text()).toContain('1 of 4')
  expect(text()).toContain('second run. In the first one the agent answered 0 of 4: the code was missing')
})

test('if the scores can not be loaded, it says that nothing is lost', async () => {
  await open(async () => { throw new TypeError('no connection') })
  expect(text()).toContain("The scores can't be loaded.")
  expect(text()).toContain('Nothing is lost. Try again in a minute.')
})

test('version 3 stands in the exam next to version 1', async () => {
  const half = { runs: 4, named: 3, right: null, wrong: null, seconds: 66, usd: 0.12 }
  await open(async () => new Response(JSON.stringify({ ...said, exam: { scored: false, at: '2026-12-30T10:00:00Z', expected: 4, before: null, agent: half, v3: { ...half, at: '2026-12-31T10:00:00Z', expected: 3 }, rival: half } })))
  for (const words of ['Our agent, version 1', 'Our agent, version 3', 'Version 3 took it on 31 December 2026. Expected before: 3 of 4 right.']) expect(text()).toContain(words)
})

test('an exam without a score says so, and shows only how many got a cause', async () => {
  const half = { ...total, runs: 4, right: null, wrong: null, named: 3 }
  await open(async () => new Response(JSON.stringify({ ...said, exam: { scored: false, at: '2026-12-30T10:00:00Z', expected: 4, before: null, agent: half, rival: half } })))
  expect(text()).toContain('Not scored yet')
  expect(text()).toContain('Named a cause')
  expect(text()).toContain('3 of 4')
  expect(text()).not.toContain('null')
})

test('the versions stand next to each other, with the breaks of all', async () => {
  const both = { ...said, practice: { ...said.practice, v1: { ...total, runs: 21 }, v2: { ...total, runs: 18, right: 18 }, v3: { ...total, runs: 4, right: 4 } }, breaks: [{ name: 'a stuck tool', v1: 'Everything stood still', v2: 'Cut off after 10 s', v3: 'Cut off again', ai: 'stand-in' }, { name: 'a planted line', v1: 'Nobody was warned', v2: 'It never reached the AI', v3: null, ai: 'real' }],
    promises: { at: '2026-12-29T16:00:00Z', all: [{ number: 1, text: 'One.', kept: true, mac: false }, { number: 16, text: 'Sixteen.', kept: true, mac: true }] } }
  await open(async () => new Response(JSON.stringify(both)))
  for (const words of ['Our agent, version 1', '18 of 18', 'Everything stood still', 'Cut off after 10 s', 'Cut off again', 'Not repeated', 'version 3, only the four locked ones', '4 of 4', 'with the real AI', '2 promises, each one a test', "count only on the owner's computer"]) expect(text()).toContain(words)
  expect([...document.querySelectorAll('.promises li')].map(one => one.textContent.includes('On the Mac'))).toEqual([false, true])
})
