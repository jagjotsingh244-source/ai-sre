// @vitest-environment happy-dom
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { WasItRight } from './right.jsx'

const open = { ask: true, why_not: null, said: null, cause: null, remembers: [] }
const right = { ...open, said: 'right', remembers: ['checkout broke first, with the error "timed out"', 'The cause: a setting'] }
const text = () => document.body.textContent
const press = name => act(async () => { [...document.querySelectorAll('button')].find(one => one.textContent === name).click() })
const type = words => act(async () => {
  const field = document.querySelector('textarea')
  Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set.call(field, words)
  field.dispatchEvent(new Event('input', { bubbles: true }))
})

let root, sent, answer, now, out
const show = (first, more) => act(async () => { root.render(<WasItRight number="7" first={first} signedIn onSignedOut={() => { out = true }} {...more} />) })
beforeEach(() => {
  globalThis.IS_REACT_ACT_ENVIRONMENT = true
  sent = []; out = false; now = right; answer = { ok: true, status: 200, json: async () => ({}) }
  vi.stubGlobal('fetch', async (address, how) => { if (!how) return { ok: true, json: async () => ({ memory: now }) }; sent.push([address, JSON.parse(how.body)]); return answer })
  document.body.innerHTML = '<div id="root"></div>'; root = createRoot(document.getElementById('root'))
})
afterEach(() => { act(() => root.unmount()); vi.unstubAllGlobals() })

test('one yes, and then it says what it remembers', async () => {
  await show(open)
  expect(text()).toContain('Was it right?')
  await press('Yes, that was the cause')
  expect(sent).toEqual([['/api/cases/7/right', { right: true }]])
  expect(text()).toContain('You said: right')
  expect(text()).toContain('checkout broke first')
})

test('a no asks for the real cause before anything is sent', async () => {
  await show(open)
  await press('No, it was something else')
  expect(sent).toEqual([])
  expect([...document.querySelectorAll('button')].find(one => one.textContent === 'Save the real cause').disabled).toBe(true)
  await type('The card company was slow')
  now = { ...right, said: 'wrong', cause: 'The card company was slow' }
  await press('Save the real cause')
  expect(sent).toEqual([['/api/cases/7/right', { right: false, cause: 'The card company was slow' }]])
  expect(text()).toContain('You said: wrong')
  expect(text()).toContain('The real cause: The card company was slow')
})

test('the owner can change the answer', async () => {
  await show(right)
  await press('Change your answer')
  await press('Yes, that was the cause')
  expect(sent.length).toBe(1)
  expect(text()).toContain('You said: right')
})

test('a visitor sees the answer and cannot give one', async () => {
  await show(open, { signedIn: false })
  expect(document.querySelector('button')).toBeNull()
  expect(text()).toContain('Only the owner can say it')
  await show(right, { signedIn: false })
  expect(document.querySelector('button')).toBeNull()
})

test('a locked incident says why it teaches nothing', async () => {
  await show({ ...open, ask: false, why_not: 'INC-004 is one of the four locked incidents' })
  expect(text()).toContain('INC-004 is one of the four locked incidents')
  expect(document.querySelector('button')).toBeNull()
})

test('without a memory from the server there is nothing to show', async () => {
  await show(undefined)
  expect(text()).toBe('')
})

test('what went wrong is said', async () => {
  await show(open)
  answer = { ok: false, status: 409, json: async () => ({ detail: 'Only a finished case has an answer to judge' }) }
  await press('Yes, that was the cause')
  expect(document.querySelector('[role=alert]').textContent).toBe('Only a finished case has an answer to judge')
  answer = { ok: false, status: 401 }
  await press('Yes, that was the cause')
  expect(out).toBe(true)
})
