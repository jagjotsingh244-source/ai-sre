// @vitest-environment happy-dom
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { Cases } from './cases.jsx'

const alarm = { incident: 'INC-900', alerts: [{ service: 'checkout', symptom: 'slow', started_at: '2026-01-05T10:00:00Z', severity: 'P1' }] }
const answers = (body, status = 200) => async () => new Response(typeof body === 'string' ? body : JSON.stringify(body), { status })
const broken = async () => { throw new TypeError('no connection') }

let root, server
beforeEach(() => {
  globalThis.IS_REACT_ACT_ENVIRONMENT = true
  vi.useFakeTimers()
  server = { 'GET /api/cases': answers([]), 'GET /api/saved': answers([]), 'GET /api/repairs': answers([]), 'GET /api/practice-alarms': answers([alarm]),
    'GET /api/money': answers({ today: 0, project: 4.12, whole: 20, warning: null }) }
  vi.stubGlobal('fetch', (address, { method = 'GET' } = {}) => server[`${method} ${address}`]())
  document.body.innerHTML = '<div id="root"></div>'
  root = createRoot(document.getElementById('root'))
})
afterEach(async () => { await act(() => root.unmount()); vi.useRealTimers(); vi.unstubAllGlobals() })

const open = () => act(async () => { root.render(<Cases signedIn onSignedOut={() => {}} />) })
const send = () => act(async () => { document.querySelector('form').requestSubmit() })
const text = () => document.body.textContent

test('the menu comes by itself after the connection was gone for a moment', async () => {
  server['GET /api/practice-alarms'] = broken
  await open()
  expect(document.querySelector('select')).toBeNull()
  server['GET /api/practice-alarms'] = answers([alarm])
  await act(() => vi.advanceTimersByTimeAsync(6000))
  expect(document.querySelector('select')).not.toBeNull()
})

test('the costs that did not load never hide the cases, and are never shown as zero', async () => {
  for (const money of [broken, answers('Internal Server Error', 500)]) {
    server['GET /api/money'] = money
    await open()
    expect(text()).toContain('No cases yet')
    expect(text()).not.toContain("doesn't answer")
    expect(text()).not.toContain('The AI has cost')
  }
})

test.each([
  ['no connection', broken, "The server doesn't answer."],
  ['a broken server', answers('Internal Server Error', 500), "The server doesn't answer."],
  ['a database that was gone for a moment', answers({ detail: "The database doesn't answer." }, 503), "The database doesn't answer."],
])('a send that failed says so, also when the list loads fine: %s', async (_, answer, reason) => {
  server['POST /api/cases'] = answer
  await open()
  await send()
  expect(text()).toContain("That didn't work")
  expect(text()).toContain(reason)
  server['POST /api/cases'] = answers({ number: 7, new: true }, 201)
  await send()
  expect(text()).toContain('Case 7 is open')
  expect(text()).not.toContain("That didn't work")
})
