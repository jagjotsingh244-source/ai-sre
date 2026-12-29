// @vitest-environment happy-dom
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { SentNote } from './cases.jsx'
import { Joined } from './joined.jsx'

const row = (number, more) => ({ number, alarm: `alarm ${number}`, rang: '10:01', why: 'Checkout needs payment, and both began at 10:00.', late: false, own_case: null, ...more })
const shown = { title: '3 alarms, one case', mind: 'Then the judge has to split them.', alarms: [row(null, { alarm: 'the first', why: 'The first one. It opened the case.' }), row(4), row(5, { late: true, why: 'The same part. It came later.' })] }
const text = () => document.body.textContent
const buttons = () => [...document.querySelectorAll('button')]

let root, sent, click, now, out
const show = more => act(async () => { root.render(<Joined number="7" running={false} signedIn onSignedOut={() => { out = true }} {...more} />) })
beforeEach(() => {
  globalThis.IS_REACT_ACT_ENVIRONMENT = true
  vi.useFakeTimers()
  sent = []; out = false; now = shown; click = new Response('{"number": 9}', { status: 201 })
  vi.stubGlobal('fetch', async (address, how) => { if (!how) return new Response(JSON.stringify({ alarms: now })); sent.push(address); return click })
  document.body.innerHTML = '<div id="root"></div>'; root = createRoot(document.getElementById('root'))
})
afterEach(() => { act(() => root.unmount()); vi.useRealTimers(); vi.unstubAllGlobals() })

test('every alarm with its reason, and which came later', async () => {
  await show()
  for (const words of ['3 alarms, one case', 'the first', 'Checkout needs payment, and both began at 10:00.', 'It came later.', 'Then the judge has to split them.']) expect(text()).toContain(words)
  expect(buttons().length).toBe(2)  // not for the one that opened the case
})

test('a click gives one its own case, and says where it is', async () => {
  await show()
  now = { ...shown, title: '2 alarms, one case', alarms: shown.alarms.slice(0, 2) }
  await act(async () => { buttons()[1].click() })
  expect(sent).toEqual(['/api/cases/7/alarms/5/own'])
  expect(text()).toContain('2 alarms, one case')
  expect(document.querySelector('a[href="#/cases/9"]')).not.toBeNull()
})

test('after the last one moved out, the way to its case stays', async () => {
  await show()
  now = null
  await act(async () => { buttons()[0].click() })
  expect(document.querySelector('a[href="#/cases/9"]')).not.toBeNull()
})

test('a visitor reads it and has no button', async () => {
  await show({ signedIn: false })
  expect(text()).toContain('3 alarms, one case')
  expect(buttons().length).toBe(0)
})

test('nothing joined, nothing shown', async () => {
  now = null
  await show()
  expect(text()).toBe('')
})

test('while the case runs, a new one appears by itself', async () => {
  now = null
  await show({ running: true })
  now = shown
  await act(async () => { await vi.advanceTimersByTimeAsync(2100) })
  expect(text()).toContain('3 alarms, one case')
})

test('what went wrong is said', async () => {
  await show()
  click = new Response('{"detail": "This alarm isn\'t in this case any more"}', { status: 409 })
  await act(async () => { buttons()[0].click() })
  expect(document.querySelector('[role=alert]').textContent).toBe("This alarm isn't in this case any more")
  click = new Response('{}', { status: 401 })
  await act(async () => { buttons()[0].click() })
  expect(out).toBe(true)
})

test('after sending, it says that the alarm belongs to a case that was there', async () => {
  await act(async () => { root.render(<SentNote sent={{ number: 7, new: false, joined: { why: 'The same part, and both began at 10:00', late: true } }} />) })
  expect(text()).toContain('It belongs to case 7: The same part, and both began at 10:00.')
  expect(text()).toContain('began before it came')
  expect(text()).not.toContain('already sent')
})
