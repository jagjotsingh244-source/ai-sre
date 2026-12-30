import { useCallback, useEffect, useState } from 'react'

const STATES = {
  waiting: ['', 'Waiting'], working: ['pulse', 'Working'], 'cause found': ['yes', 'Cause found'],
  "can't tell": ['ask', "Can't tell"], 'checks failed': ['no', 'Checks failed'], stopped: ['no', 'Stopped'],
  'waiting for the AI': ['ask', 'Waiting for the AI'],
}
const SHAPES = {
  yes: 'M8 0a8 8 0 100 16A8 8 0 008 0zm3.7 5.3a.9.9 0 011.3 1.3l-5.3 5.3a.9.9 0 01-1.3 0L3.7 9.2A.9.9 0 015 7.9l2 2z',
  no: 'M8 0a8 8 0 100 16A8 8 0 008 0zM5.7 4.5L8 6.8l2.3-2.3 1.2 1.2L9.2 8l2.3 2.3-1.2 1.2L8 9.2l-2.3 2.3-1.2-1.2L6.8 8 4.5 5.7z',
  ask: 'M8 0a8 8 0 100 16A8 8 0 008 0zM7.1 11.2h1.8V13H7.1zM7.1 3.5h1.8v6H7.1z',
}

export const Sign = ({ sign }) => <svg className={`i ${sign}`} viewBox="0 0 16 16" aria-hidden="true"><path fillRule="evenodd" d={SHAPES[sign]} /></svg>

export function State({ state }) {
  const [sign, text] = STATES[state]
  return (
    <span className="result">
      {sign === 'pulse' ? <span className="pulse" /> : SHAPES[sign] && <Sign sign={sign} />}
      {text}
    </span>
  )
}

const when = time => new Date(time).toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', timeZone: 'UTC' })
export const fired = one => when(one.alarm.alerts[0].fired_at ?? one.alarm.alerts[0].started_at)
export const NO_ANSWER = "The server doesn't answer."

export function SentNote({ sent }) {
  if (sent.reasons) return <><p className="error-text">Sent back</p>{sent.reasons.map(r => <p className="small" key={r}>{r}</p>)}<p className="small">Nothing was started.</p></>
  if (sent.failed) return <><p className="error-text">That didn't work</p><p className="small">{sent.failed} You can safely try again: the same alarm never opens a second case.</p></>
  if (sent.new) return <p><b><a href={`#/cases/${sent.number}`}>Case {sent.number} is open.</a></b> Watch it work.</p>
  if (sent.joined) return <><p><b>It belongs to <a href={`#/cases/${sent.number}`}>case {sent.number}</a>: {sent.joined.why}.</b></p><p className="small">{sent.joined.late ? 'The work there began before it came, so it only gets listed.' : "It's looked at together with the others."} The case's page can give it its own case.</p></>
  return <p><b>You already sent this one.</b> It's still <a href={`#/cases/${sent.number}`}>case {sent.number}</a>. Nothing new was started.</p>
}

function List({ cases, problem, signedIn, onAgain }) {
  if (problem) return <div className="banner" role="alert"><div><b>{problem}</b>Your cases are safe, but we can't show them right now. New alarms are sent back until it works again.</div></div>
  if (!cases) return <div className="empty" role="status">Loading</div>
  if (!cases.length) return <div className="empty"><b>No cases yet</b>Send an alarm, and the first one starts.</div>
  return (
    <div className="scroll">
      <table className="grid">
        <thead><tr><th>Case</th><th>Problem</th><th>Answer</th><th>Alarm (UTC)</th><th>Time</th><th>Cost</th></tr></thead>
        <tbody>
          {cases.map(c => (
            <tr key={c.number}>
              <td className="num">{c.number}</td>
              <td><a className="row-link" href={`#/cases/${c.number}`}>{c.alarm.alerts[0].symptom}</a><br /><span className="small">{c.alarm.incident}, {c.alarm.alerts[0].service}{c.alarm.alerts.length > 1 && ` and ${c.alarm.alerts.length - 1} more`}</span></td>
              <td><State state={c.state} />{c.state === 'stopped' && signedIn && <><br /><button className="linklike" onClick={() => onAgain(c.number)}>Try again</button></>}</td>
              <td className="num">{fired(c)}</td>
              <td className="num">{Math.round(c.seconds)} s</td>
              <td className="num">${c.usd.toFixed(2)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

/* They come from files on the server, so they're there even while the database is down */
export function SavedList({ saved }) {
  return (
    <div className="scroll">
      <table className="grid">
        <thead><tr><th>Incident</th><th>Problem</th><th>Answer</th><th>Time</th><th>Cost</th></tr></thead>
        <tbody>{saved.map(({ name, case: c }) => (
          <tr key={name}>
            <td className="num">{name}</td>
            <td><a className="row-link" href={`#/cases/${name}`}>{c.alarm.alerts[0].symptom}</a><br /><span className="small">{c.alarm.alerts[0].service}{c.alarm.alerts.length > 1 && ` and ${c.alarm.alerts.length - 1} more`}. <a href={`#/cases/${name}/watch`}>Watch it<span className="hidden"> work on {name}</span></a></span></td>
            <td><State state={c.state} /></td>
            <td className="num">{Math.round(c.seconds)} s</td>
            <td className="num">${c.usd.toFixed(2)}</td>
          </tr>
        ))}</tbody>
      </table>
    </div>
  )
}

function Send({ alarms, problem, signedIn, sent, busy, onSend }) {
  if (problem) return <><h2>Send an alarm</h2><p className="small">Not possible until the server and its database answer.</p></>
  if (!signedIn) return <><h2>Start a live case</h2><p className="small">Everyone can read the saved cases. Starting one costs money, so it needs the passcode.</p><a className="button" href="#/passcode">Enter passcode</a></>
  return (
    <>
      <h2>Send an alarm</h2>
      <p className="small">You get the case number at once. The work goes on in the background.</p>
      {alarms.length > 0 && <form onSubmit={onSend}>
        <select className="field" name="which" aria-label="Which alarm?">
          {alarms.map((a, i) => <option key={a.incident} value={i}>{a.incident}: {a.alerts[0].symptom}</option>)}
          <option value="bad">An alarm that doesn't say what's broken</option>
        </select>
        <button className="button" disabled={busy}>Send</button>
      </form>}
      <div role="status">{sent && <SentNote sent={sent} />}</div>
    </>
  )
}

export function CasesView({ money, saved, repairs, ...props }) {
  return (
    <div className="wrap">
      <div className="page-head">
        <h1>Cases</h1>
        <p>A case takes five measurements, and then the AI picks up to ten more. A second AI weighs the causes, and every claim links to its receipt.</p>
        {money && <p className="small">The AI has cost ${money.today.toFixed(2)} today, and ${money.project.toFixed(2)}{money.whole ? ` of $${money.whole}` : ''} for the whole project.</p>}
        {money?.warning && <div className="banner amber" role="alert"><b>{money.warning}</b></div>}
      </div>
      <div className="columns">
        <div className="sheet">
          {saved?.length > 0 && <section><h2>Nine practice incidents</h2><p className="small">One real run of all nine, saved. Watching one again costs nothing.</p><SavedList saved={saved} /></section>}
          {repairs?.length > 0 && <section><h2>One real repair</h2><p className="small">Our own practice shop, with both yeses and what came after. New ones only run on the owner's Mac.</p><SavedList saved={repairs} /></section>}
          <section><h2>Live cases</h2><List {...props} /></section>
        </div>
        <div className="sheet side"><Send {...props} /></div>
      </div>
    </div>
  )
}

export function Cases({ signedIn, onSignedOut }) {
  const [cases, setCases] = useState(null)
  const [alarms, setAlarms] = useState(null)
  const [money, setMoney] = useState(null)
  const [saved, setSaved] = useState([])
  const [repairs, setRepairs] = useState([])
  const [problem, setProblem] = useState('')
  const [sent, setSent] = useState(null)
  const [busy, setBusy] = useState(false)

  const load = useCallback(async () => {
    try {
      const answer = await fetch('/api/cases')
      const body = await answer.json()
      setProblem(answer.ok ? '' : body.detail)
      if (answer.ok) setCases(body)
    } catch {
      setProblem(NO_ANSWER)
    }
    try {  // on its own: without the costs, the cases still show
      const cost = await fetch('/api/money')
      if (cost.ok) setMoney(await cost.json())
    } catch { /* the last known costs stay */ }
  }, [])

  useEffect(() => { load() }, [load])
  useEffect(() => { fetch('/api/saved').then(answer => answer.ok ? answer.json() : []).then(setSaved).catch(() => {})
    fetch('/api/repairs').then(answer => answer.ok ? answer.json() : []).then(setRepairs).catch(() => {}) }, [])

  // Asks again until they're there, or the menu would stay away.
  useEffect(() => {
    if (alarms) return
    const get = () => fetch('/api/practice-alarms').then(answer => answer.ok ? answer.json() : null).then(setAlarms).catch(() => {})
    get()
    const timer = setInterval(get, 5000)
    return () => clearInterval(timer)
  }, [alarms])

  // Only looks again while something can change by itself.
  const moving = problem || cases?.some(c => c.state === 'waiting' || c.state === 'working')
  useEffect(() => {
    if (!moving) return
    const timer = setInterval(load, problem ? 5000 : 1500)
    return () => clearInterval(timer)
  }, [moving, problem, load])

  async function start(address, alarm) {
    setBusy(true)
    setSent(null)
    try {
      const answer = await fetch(address, { method: 'POST', body: JSON.stringify(alarm) })
      const body = await answer.json()
      if (answer.status === 401) onSignedOut()
      else if (answer.status === 422) setSent({ reasons: body.detail })
      else if (!answer.ok) setSent({ failed: body.detail })
      else if (alarm) setSent(body)
    } catch {
      setSent({ failed: NO_ANSWER })
    }
    await load()
    setBusy(false)
  }

  function send(event) {
    event.preventDefault()
    const which = new FormData(event.currentTarget).get('which')
    const { service, ...silent } = alarms[0]?.alerts[0] ?? {}
    start('/api/cases', which === 'bad' ? { ...alarms[0], alerts: [silent] } : alarms[which])
  }

  return <CasesView {...{ cases, saved, repairs, money, alarms: alarms ?? [], problem, signedIn, sent, busy }} onSend={send} onAgain={n => start(`/api/cases/${n}/start`)} />
}
