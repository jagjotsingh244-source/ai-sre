// @vitest-environment happy-dom
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { ShopPage } from './shop.jsx'

const failures = [{ name: 'card', title: 'Card', says: 'Too little time.', like: 'INC-002' }, { name: 'emails', title: 'Emails', says: 'No emails.', like: 'INC-001' }]
const minute = (n, more) => ({ minute: `2026-12-29T10:0${n}:00Z`, checkouts: 100, failures: 0, middle_ms: 400, emails: 100, emails_failed: 0, ...more })
const good = { on: true, off: null, failures, version: '926948bfd2446', good: true, failure: null, broken_at: null, doing: null, why_not: null, trouble: null, alarm: null, rang: 0, case: null, minutes: [minute(0), { minute: '2026-12-29T10:01:00Z' }, minute(2)] }
const text = () => document.body.textContent
const button = name => [...document.querySelectorAll('button')].find(one => (one.getAttribute('aria-label') ?? one.textContent).startsWith(name))

let root, clicks
async function show(shop, signedIn = true, status = 202) {
  clicks = []
  vi.stubGlobal('fetch', async (address, how) => { if (how) { clicks.push(address); return new Response('{"detail":"One failure at a time"}', { status }) } return new Response(JSON.stringify(shop)) })
  await act(async () => { root.render(<ShopPage signedIn={signedIn} onSignedOut={() => clicks.push('signed out')} />) })
}
beforeEach(() => { globalThis.IS_REACT_ACT_ENVIRONMENT = true; vi.useFakeTimers(); document.body.innerHTML = '<div id="root"></div>'; root = createRoot(document.getElementById('root')) })
afterEach(async () => { await act(() => root.unmount()); vi.unstubAllGlobals(); vi.useRealTimers() })

test('one click breaks it, and a visitor can only look', async () => {
  await show(good, false)
  expect(button('Break it: Card').disabled).toBe(true)
  expect(text()).toContain('You need the passcode')
  await show(good)
  await act(async () => { button('Break it: Card').click() })
  expect(clicks).toEqual(['/api/shop/break/card'])
})

test('a minute that nobody counted is missing, not zero', async () => {
  await show(good)
  expect(button('10:01').getAttribute('aria-label')).toContain('missing')
  expect(button('10:00').getAttribute('aria-label')).toBe('10:00: 0 of 100 failed')
})

test('while it is broken, the only click puts it back, and the alarm leads to its case', async () => {
  await show({ ...good, good: false, failure: 'card', broken_at: '2026-12-29T10:02:10Z', why_not: 'One failure at a time. Put the good version back first', minutes: [minute(0), minute(2, { failures: 57 })], rang: 3,
    alarm: { received_at: '2026-12-29T10:04:00Z' }, case: { number: 12, state: 'working' } })
  expect(button('Break it: Emails').disabled).toBe(true)
  expect(text()).toContain('Checkouts fail')
  expect(text()).toContain('57%')
  expect(text()).toContain("It rang 3 times, and it's still one case")
  expect(document.querySelector('a[href="#/cases/12"]')).toBeTruthy()
  await act(async () => { button('Put it back').click() })
  expect(clicks).toEqual(['/api/shop/back'])
})

test('failing emails have a chart of their own', async () => {
  await show({ ...good, failure: 'emails', minutes: [minute(0), minute(2, { emails_failed: 63 })] })
  expect(text()).toContain('Order emails fail')
  expect(text()).toContain('63% of the emails')
  expect(document.querySelectorAll('.chart').length).toBe(2)
})

test('a no is shown, and an old pass leads to the passcode', async () => {
  await show(good, true, 409)
  await act(async () => { button('Break it: Card').click() })
  expect(text()).toContain('One failure at a time')
  await show(good, true, 401)
  await act(async () => { button('Break it: Card').click() })
  expect(clicks).toContain('signed out')
})

test('if the shop is off, the page says so', async () => {
  await show({ on: false, failures, off: 'The practice shop is off. Start it.' })
  expect(text()).toContain('The practice shop is off')
  expect(button('Break it: Card').disabled).toBe(true)
})
