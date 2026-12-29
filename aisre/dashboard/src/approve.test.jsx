// @vitest-environment happy-dom
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { Approve } from './approve.jsx'

const first = { stage: 'first', title: '1. Is it the right fix?', says: ['A yes counts for this exact fix only.'], ask: 1, wait: 0, look: null, version: '22a6ea78', fingerprint: '98e402ef', code: 'Fix 98e4-02ef', cause: 'The new version cut the limit.', warnings: ['Nobody is on call.'], signed: [] }
const second = { ...first, stage: 'second', title: '2. Do it now?', ask: 2, wait: 1, look: ['Our practice shop runs version 22a6ea78 right now.', 'To undo it: go there again'], signed: [{ what: 'First yes', who: 'The owner', at: '10:49:08 UTC', counts: true }] }
const text = () => document.body.textContent
const button = name => [...document.querySelectorAll('button')].find(one => one.textContent === name)

let root, asked, status, sent
const show = (approval, more) => act(async () => { root.render(<Approve number="7" first={approval} signedIn onSignedOut={() => { asked.push('signed out') }} onOther={() => { asked.push('other fix') }} {...more} />) })
const type = word => act(async () => { const field = document.querySelector('input'); Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(field, word); field.dispatchEvent(new Event('input', { bubbles: true })) })
beforeEach(() => {
  vi.useFakeTimers()
  globalThis.IS_REACT_ACT_ENVIRONMENT = true
  asked = []; status = first; sent = { ok: true, status: 200, json: async () => ({}) }
  globalThis.fetch = async (address, more) => { if (!more?.method) return { ok: true, json: async () => status }; asked.push([address, JSON.parse(more.body)]); return sent }
  document.body.innerHTML = '<div id="root"></div>'
  root = createRoot(document.getElementById('root'))
})
afterEach(() => { act(() => root.unmount()); vi.useRealTimers() })

test('the cause and the warnings stand above the first yes', async () => {
  await show(first)
  for (const one of ['The new version cut the limit.', 'Nobody is on call.', 'Fix 98e4-02ef']) expect(text()).toContain(one)
  expect(text().indexOf('Nobody is on call.')).toBeLessThan(text().indexOf('Yes, right fix'))
  expect(button('Yes, do it now')).toBeUndefined()
})

test('one click sends one yes, with the code, and the field is empty afterwards', async () => {
  await show(first)
  expect(button('Yes, right fix').disabled).toBe(true)
  await type('my own code')
  status = second
  await act(async () => { button('Yes, right fix').click() })
  expect(asked).toEqual([['/api/cases/7/yes', { yes: 1, code: 'my own code', fingerprint: '98e402ef', version: '22a6ea78' }]])
  expect(document.querySelector('input').value).toBe('')
  expect(text()).toContain('2. Do it now?')
})

test('the second yes opens when the wait is over, and shows the last look', async () => {
  status = second
  await show(second)
  await type('my own code')
  expect(button('Yes, do it now').disabled).toBe(true)
  for (const one of ['runs version 22a6ea78 right now', 'To undo it', 'The owner', '10:49:08']) expect(text()).toContain(one)
  status = { ...second, wait: 0 }
  await act(async () => { await vi.advanceTimersByTimeAsync(2100) })
  expect(button('Yes, do it now').disabled).toBe(false)
})

test('a wrong code is said, and nobody is signed out', async () => {
  sent = { ok: false, status: 403, json: async () => ({ detail: 'Wrong approval code. Nothing was approved' }) }
  await show(first)
  await type('nope')
  await act(async () => { button('Yes, right fix').click() })
  expect(document.querySelector('[role=alert]').textContent).toContain('Wrong approval code')
  expect(asked).not.toContain('signed out')
})

test('a no needs no code', async () => {
  await show(first)
  await act(async () => { button('No').click() })
  expect(asked).toEqual([['/api/cases/7/no', { fingerprint: '98e402ef' }]])
})

test('another fix is loaded, and a yes that is void is crossed out', async () => {
  await show({ ...first, signed: [{ ...second.signed[0], counts: false }] })
  expect(document.querySelector('.void').textContent).toContain('First yes')
  status = { ...first, fingerprint: 'c1d77a30' }
  await act(async () => { await vi.advanceTimersByTimeAsync(2100) })
  expect(asked).toContain('other fix')
})

test('a visitor and a finished fix get no buttons', async () => {
  await show(first, { signedIn: false })
  expect(document.querySelector('button, input')).toBeNull()
  status = { ...first, stage: 'done', title: 'The change is done', ask: null }
  await show(status, { signedIn: true })
  await act(async () => { await vi.advanceTimersByTimeAsync(2100) })
  expect(document.querySelector('button, input')).toBeNull()
  expect(text()).toContain('The change is done')
})
