// @vitest-environment happy-dom
/* The page next to the terminal. tests/step8/test_same_in_the_terminal.py writes what the terminal says, and starts this. */
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { expect, test, vi } from 'vitest'
import { CasePage } from './case.jsx'

const said = process.env.SAID ? JSON.parse(process.getBuiltinModule('fs').readFileSync(process.env.SAID, 'utf8')) : null
const bare = text => text.toLowerCase().replace(/[^a-z0-9$%.]/g, '')  // without spaces, marks and brackets: the page shows [R3] as a button

async function show(body) {
  globalThis.IS_REACT_ACT_ENVIRONMENT = true
  let live
  vi.stubGlobal('EventSource', class { constructor() { this.on = {}; live = this } addEventListener(n, f) { this.on[n] = f } close() {} })
  vi.stubGlobal('fetch', async () => new Response(JSON.stringify(body)))
  document.body.innerHTML = '<div id="root"></div>'
  const root = createRoot(document.getElementById('root'))
  await act(async () => { root.render(<CasePage number="INC-010" onSignedOut={() => {}} />) })
  const get = (name, data) => act(async () => { live.on[name]({ data: JSON.stringify(data) }) })
  for (const step of body.steps) await get('step', { step, receipt: body.receipts.find(r => r.number === step.receipt) ?? null })
  await get('case', body.case)
  const steps = [...document.querySelectorAll('.roll .line')].map(line => line.textContent)
  // The receipts have more on the page: what's normal, the file and the real lines. The terminal links to them
  document.querySelectorAll('[data-only-page]').forEach(part => part.remove())
  const article = document.querySelector('article')
  const blocks = [...article.querySelectorAll('h1, h2, p, li, td, s, b')].filter(one => !one.querySelector('h1, h2, p, li, td')).map(one => one.textContent)
  const whole = article.textContent
  await act(() => root.unmount())
  vi.unstubAllGlobals()
  return { steps, blocks, whole }
}

test.skipIf(!said).each(Object.keys(said ?? { 'only next to the terminal': 0 }))('%s', async name => {
  const { body, answer, steps } = said[name]
  const page = await show(body), whole = bare(page.whole), terminal = bare(answer.join(' '))
  expect(page.steps.length).toBe(steps.length)
  page.steps.forEach((line, at) => steps[at].forEach(part => expect(bare(line)).toContain(bare(part))))
  // Everything the terminal says is on the page. Its bullets, numbers and columns aren't words
  for (const line of answer) for (const part of line.replace(/^ *(- |\d+\. )?/, '').split(/ {3}/)) expect(whole, line).toContain(bare(part.replace(/^(For|Against): /, '')))
  // And the other way round
  for (const block of page.blocks) for (const part of block.split(/(?=For: |Against: )/)) expect(terminal, block).toContain(bare(part))
})
