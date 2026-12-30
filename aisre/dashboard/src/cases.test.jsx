import { renderToStaticMarkup } from 'react-dom/server'
import { expect, test } from 'vitest'
import { CasesView, SentNote } from './cases.jsx'

const alarm = { incident: 'INC-900', alerts: [{ service: 'checkout', symptom: 'Checkout <fails>', started_at: '2026-01-05T10:00:00Z', severity: 'P1' }] }
const one = { number: 7, alarm, state: 'working', created_at: '2026-01-05T10:00:01Z', seconds: 22.4, usd: 0.02, ai_calls: 1 }
const show = props => renderToStaticMarkup(<CasesView cases={[]} problem="" signedIn={false} alarms={[alarm]} {...props} />)

test('empty: it says how the first case starts', () => {
  expect(show({})).toContain('No cases yet')
})

test('not loaded yet: it never claims that there are none', () => {
  expect(show({ cases: null })).toContain('Loading')
  expect(show({ cases: null })).not.toContain('No cases yet')
})

test('working: the list shows exactly what the database has', () => {
  const page = show({ cases: [one, { ...one, number: 6, state: "can't tell" }] })
  for (const text of ['>7<', 'INC-900', 'Checkout &lt;fails&gt;', 'Working', '>6<', 'Can&#x27;t tell', '22 s', '$0.02']) expect(page).toContain(text)
  expect(page.match(/<tr/g)).toHaveLength(3)
  expect(page).not.toContain('No cases yet')
})

test('broken: it says so, and nothing can be sent', () => {
  const page = show({ cases: [one], problem: "The database doesn't answer.", signedIn: true })
  expect(page).toContain('The database doesn&#x27;t answer.')
  expect(page).toContain('Not possible until')
  expect(page).not.toContain('<select')
  expect(page).not.toContain('Working')
})

test('only somebody with the passcode sees the way to send', () => {
  expect(show({})).toContain('Enter passcode')
  expect(show({})).not.toContain('<select')
  expect(show({ signedIn: true })).toContain('<select')
})

test('only a stopped case can be started again, and only with the passcode', () => {
  const stopped = [{ ...one, state: 'stopped' }]
  expect(show({ cases: stopped, signedIn: true })).toContain('Try again')
  expect(show({ cases: stopped })).not.toContain('Try again')
  expect(show({ cases: [one], signedIn: true })).not.toContain('Try again')
})

test('what comes back after sending', () => {
  const note = sent => renderToStaticMarkup(<SentNote sent={sent} />)
  expect(note({ number: 7, new: true })).toContain('Case 7 is open')
  expect(note({ number: 7, new: false })).toContain('already sent')
  const refused = note({ reasons: ['Alert 1: the service is missing'] })
  expect(refused).toContain('Sent back')
  expect(refused).toContain('Alert 1: the service is missing')
})

test('the menu waits for the real alarms, so it never starts on the broken one', () => {
  expect(show({ signedIn: true, alarms: [] })).not.toContain('<select')
})

test('it says what a case does', () => {
  expect(show({})).toContain('every claim links to its receipt')
})

test('what the AI has cost today and in the whole project', () => {
  const money = { today: 0.084, project: 4.2, whole: 20, warning: null }
  expect(show({ money })).toContain('$0.08 today')
  expect(show({ money })).toContain('$4.20 of $20')
  expect(show({ money })).not.toContain('role="alert"')
  expect(show({ money: { ...money, warning: 'The whole project has used $15.02 of the $20' } })).toContain('$15.02 of the $20')
  expect(show({ money: { ...money, whole: null } })).toContain('$4.20 for the whole project')  // no limit, so none is named
  expect(show({})).not.toContain('$0.00 of')  // not loaded yet is never shown as nothing spent
})

test('every case opens with one click', () => {
  expect(show({ cases: [one] })).toContain('href="#/cases/7"')
  expect(renderToStaticMarkup(<SentNote sent={{ number: 7, new: true }} />)).toContain('href="#/cases/7"')
})

test('the list shows when the alarm fired, not when the trouble started', () => {
  const later = { ...alarm, alerts: [{ ...alarm.alerts[0], fired_at: '2026-01-05T10:06:00Z' }] }
  expect(show({ cases: [{ ...one, alarm: later }] })).toContain('10:06')
})
