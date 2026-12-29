// @vitest-environment happy-dom
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, beforeEach, expect, test } from 'vitest'
import { Fix } from './fix.jsx'

const fix = { title: 'Go back to version 926948bf', code: 'Fix 27dc-3c58', for: 'Only for our practice shop, and only for version 22a6ea78', goes_back: ['Somebody made it for a reason'], undo: 'Go to version 22a6ea78 again',
  change: [{ kind: 'file', text: 'app/config.toml' }, { kind: 'minus', text: '-timeout = 300' }, { kind: 'plus', text: '+timeout = 3000' }],
  before: ['34 of 60 failed', 'With the same error as in the shop'], errors: ['timed out'], after: ['0 of 60 failed', "The shop's own 52 tests pass"], room: "It's deleted now." }
const text = () => document.body.textContent

let root
const show = more => act(async () => { root.render(<Fix {...more} />) })
beforeEach(() => { globalThis.IS_REACT_ACT_ENVIRONMENT = true; document.body.innerHTML = '<div id="root"></div>'; root = createRoot(document.getElementById('root')) })
afterEach(() => act(() => root.unmount()))

test('it shows the fix, its exact change and both tries, and no button', async () => {
  await show({ tried: { fix, none: null, not_offered: ["Undo only change 1b1b994d: it isn't the cause"], call: [] } })
  for (const one of ['Go back to version 926948bf', 'Fix 27dc-3c58', '-timeout = 300', '+timeout = 3000', '34 of 60 failed', '0 of 60 failed', 'Go to version 22a6ea78 again', "it isn't the cause"]) expect(text()).toContain(one)
  expect(document.querySelector('button, a, input')).toBeNull()
  expect(document.querySelector('.minus').textContent).toBe('-timeout = 300')
})

test('without a fix it says so, and who to call', async () => {
  await show({ tried: { fix: null, none: 'No fix worked on a copy', not_offered: ['Go back: it still failed'], call: ['Wei Chen: on call'] } })
  for (const one of ['No fix worked on a copy', 'it still failed', 'Wei Chen']) expect(text()).toContain(one)
})

test('while the lab tries one it says that, and a recorded case shows nothing', async () => {
  await show({ tried: null, lab: 'The lab tries a fix on a copy' })
  expect(document.querySelector('[role=status]').textContent).toBe('The lab tries a fix on a copy.')
  await show({ tried: undefined, lab: null })
  expect(document.querySelector('.fix')).toBeNull()
})
