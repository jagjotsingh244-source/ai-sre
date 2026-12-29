import { useCallback, useEffect, useRef, useState } from 'react'
import { NO_ANSWER } from './cases.jsx'

const LOOK_EVERY = 2000
const YES = { 1: 'Yes, right fix', 2: 'Yes, do it now' }

/* The approval slip. The server says in words how the yeses stand, and it decides what counts. This only shows it and sends one yes at a time. */
export function Approve({ number, first, signedIn, onSignedOut, onOther }) {
  const [now, setNow] = useState(first)
  const [code, setCode] = useState('')
  const [problem, setProblem] = useState('')
  const [busy, setBusy] = useState(false)
  const other = useRef(onOther)
  other.current = onOther

  const load = useCallback(async () => {
    try {
      const answer = await fetch(`/api/cases/${number}/approval`)
      if (!answer.ok) return
      const fresh = await answer.json()
      if (fresh?.fingerprint !== first.fingerprint) other.current()  // the page above still shows the old fix
      else setNow(fresh)
    } catch { /* the next look comes in a moment */ }
  }, [number, first.fingerprint])
  const ended = now.stage === 'done'
  useEffect(() => { if (ended) return; const timer = setInterval(load, LOOK_EVERY); return () => clearInterval(timer) }, [load, ended])

  async function send(address, body) {
    setBusy(true)
    setProblem('')
    setCode('')
    try {
      const answer = await fetch(`/api/cases/${number}/${address}`, { method: 'POST', body: JSON.stringify(body) })
      if (answer.status === 401) onSignedOut()
      else if (!answer.ok) setProblem((await answer.json()).detail)
    } catch {
      setProblem(NO_ANSWER)
    }
    await load()
    setBusy(false)
  }

  const say = event => { event.preventDefault(); send('yes', { yes: now.ask, code, fingerprint: now.fingerprint, version: now.version }) }
  return (
    <section className="approve" aria-label="Your two yeses">
      <h2>Your two yeses</h2>
      {now.ask === 1 && <>
        {now.cause && <p><b>The cause:</b> {now.cause}</p>}
        {now.warnings.length > 0 && <div className="banner amber"><b>Mind this before you say yes</b><ul className="dots">{now.warnings.map(one => <li key={one}>{one}</li>)}</ul></div>}
      </>}
      {now.signed.map((one, i) => <p key={i} className={`signed${one.counts ? '' : ' void'}`}><span>{one.what}, {one.who}</span><small>{one.at}{!one.counts && ', void'}</small></p>)}
      <div role="status"><h3>{now.title}</h3>
        {now.look && <ul className="dots">{now.look.map(one => <li key={one}>{one}</li>)}</ul>}
        {now.says.map(one => <p key={one} className="small">{one}</p>)}</div>
      {now.ask && (signedIn
        ? <form onSubmit={say}>
          <label htmlFor="approval">Your approval code. It isn't the passcode.</label>
          <input className="field" id="approval" type="password" autoComplete="off" value={code} onChange={event => setCode(event.target.value)} />
          <p><button className="button" disabled={busy || !code || now.wait > 0}>{YES[now.ask]}</button> <button type="button" className="button stop" disabled={busy} onClick={() => send('no', { fingerprint: now.fingerprint })}>No</button></p>
          {now.wait > 0 && <p className="small">Opens in {now.wait} seconds, so you have time for this last look.</p>}
        </form>
        : <p className="small" data-only-page>Only the owner can say yes or no.</p>)}
      <p className="small mono">{now.code}</p>
      {problem && <p className="error-text" role="alert">{problem}</p>}
    </section>
  )
}
