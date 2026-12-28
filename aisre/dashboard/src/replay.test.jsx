// @vitest-environment happy-dom
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { CasePage } from './case.jsx'
import { Home } from './home.jsx'

const alarm = { incident: 'INC-900', alerts: [{ service: 'checkout', symptom: 'Checkout fails', started_at: '2026-01-05T10:00:00Z', severity: 'P1' }] }
const one = { number: 900, alarm, state: 'working', seconds: 40, usd: 0.1, ai_calls: 1 }
const report = { noticed: [], happened: [], how_bad: [], how_we_know: [], not_the_cause: [], not_checked: [], first_action: { kind: 'call someone', target: null, check_before: [] }, call: [], warnings: ['The guide is old'], crossed_out: [] }
let root, live
beforeEach(() => {
  globalThis.IS_REACT_ACT_ENVIRONMENT = true
  vi.stubGlobal('EventSource', class { constructor(address) { this.address = address; this.on = {}; live = this } addEventListener(n, f) { this.on[n] = f } close() {} })
  document.body.innerHTML = '<div id="root"></div>'
  root = createRoot(document.getElementById('root'))
})
afterEach(async () => { await act(() => root.unmount()); vi.unstubAllGlobals() })
const text = () => document.body.textContent
const get = (name, data) => act(async () => { live.on[name]({ data: JSON.stringify(data) }) })

test('a replay says that it is one, and the end offers to watch it again', async () => {
  const again = vi.fn()
  vi.stubGlobal('fetch', async () => new Response(JSON.stringify({ causes: [], reports: [report], recorded: { at: '2026-12-28T18:46:02+00:00' } })))
  await act(async () => { root.render(<CasePage number="INC-900" replay onSignedOut={() => {}} onWatchAgain={again} />) })
  expect(live.address).toBe('/api/cases/INC-900/live?after=0&replay=true')
  await get('case', one)
  expect(text()).toContain('A replay of a real case.')
  expect(text()).toContain('INC-900, a saved case')
  await get('case', { ...one, state: 'cause found' })
  expect(text()).not.toContain('A replay of a real case.')
  for (const words of ['From a real run on 28 December 2026', 'Mind this', 'The guide is old']) expect(text()).toContain(words)
  await act(async () => { [...document.querySelectorAll('button')].find(b => b.textContent === 'Watch it again').click() })
  expect(again).toHaveBeenCalled()
})

test('the start page still says what this is when the server answers nothing', async () => {
  vi.stubGlobal('fetch', async () => { throw new TypeError('no connection') })
  await act(async () => { root.render(<Home />) })
  expect(text()).toContain('finds out why')
  expect(document.querySelector('a.button').getAttribute('href')).toBe('#/cases/INC-010/watch')
})
