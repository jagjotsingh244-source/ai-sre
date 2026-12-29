// @vitest-environment happy-dom
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { Helped } from './helped.jsx'

const minute = (n, failures = 0) => ({ minute: `2026-12-29T13:5${n}:00+00:00`, checkouts: 100, failures })
const watching = { title: '2 of 5 good minutes', answer: null, says: ['Under 1% may fail.'], good: 2, of: 5, watching: true, minutes: [minute(5), minute(6)], undo: false }
const ended = (answer, title) => ({ ...watching, answer, title, watching: false, undo: true, says: ['0 of 500 real checkouts failed.'] })
const text = () => document.body.textContent
const button = () => [...document.querySelectorAll('button')].find(one => one.textContent === 'Undo the fix')

let root, asked, status, sent
const show = (first, more) => act(async () => { root.render(<Helped number="7" first={first} signedIn onSignedOut={() => asked.push('signed out')} onOther={() => asked.push('other fix')} {...more} />) })
const later = () => act(async () => { await vi.advanceTimersByTimeAsync(2100) })
beforeEach(() => {
  vi.useFakeTimers(); globalThis.IS_REACT_ACT_ENVIRONMENT = true
  asked = []; status = watching; sent = { ok: true, status: 200, json: async () => ({}) }
  vi.stubGlobal('fetch', async (address, how) => { asked.push(address); return how ? sent : { ok: true, json: async () => status } })
  document.body.innerHTML = '<div id="root"></div>'; root = createRoot(document.getElementById('root'))
})
afterEach(() => { act(() => root.unmount()); vi.unstubAllGlobals(); vi.useRealTimers() })

test('the good minutes count up, and then the answer stays', async () => {
  await show(null)
  expect(text()).toBe('')  // no change was made yet
  await later()
  expect(text()).toContain('2 of 5 good minutes')
  expect(document.querySelectorAll('.five .on').length).toBe(2)
  expect(button()).toBeUndefined()
  status = ended('fixed', 'Fixed')
  await later()
  expect(document.querySelector('[role=status]').textContent).toContain('Fixed')
  const before = asked.length
  await later()
  expect(asked.length).toBe(before)
})

test('undoing asks for a new fix, and says so if it cannot', async () => {
  await show(ended('not fixed', 'Not fixed'))
  await act(async () => { button().click() })
  expect(asked).toEqual(['/api/cases/7/undo', 'other fix'])
  sent = { ok: false, status: 409, json: async () => ({ detail: "There's a new fix already" }) }
  await act(async () => { button().click() })
  expect(document.querySelector('[role=alert]').textContent).toBe("There's a new fix already")
  sent = { ok: false, status: 401 }
  await act(async () => { button().click() })
  expect(asked.at(-1)).toBe('signed out')
})

test('a visitor can only look, and so can everybody in a saved repair', async () => {
  await show(ended('too few to tell', 'Too few customers to tell'), { signedIn: false })
  expect(button()).toBeUndefined()
  await show(ended('fixed', 'Fixed'), { onOther: undefined })
  expect(button()).toBeUndefined()
})
