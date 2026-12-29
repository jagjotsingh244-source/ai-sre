import { useState } from 'react'
import { NO_ANSWER } from './cases.jsx'

/* Was it right? It stands at the end, so you have read the proof before you answer. The server decides what may be learned; this shows it and sends the answer. */
export function WasItRight({ number, first, signedIn, onSignedOut }) {
  const [now, setNow] = useState(first)
  const [asks, setAsks] = useState('')  // 'again': the two buttons once more. 'cause': what was it really?
  const [cause, setCause] = useState('')
  const [problem, setProblem] = useState('')
  const [busy, setBusy] = useState(false)

  async function say(body) {
    setBusy(true)
    setProblem('')
    try {
      const answer = await fetch(`/api/cases/${number}/right`, { method: 'POST', body: JSON.stringify(body) })
      if (answer.status === 401) onSignedOut()
      else if (!answer.ok) setProblem((await answer.json()).detail)
      else {
        setNow((await (await fetch(`/api/cases/${number}`)).json()).memory)
        setAsks('')
        setCause('')
      }
    } catch {
      setProblem(NO_ANSWER)
    }
    setBusy(false)
  }

  if (!now) return null
  const buttons = now.ask && signedIn && (!now.said || asks)
  return (
    <section className="right" aria-label="Was it right?" data-only-page>
      <h2>{now.said ? `You said: ${now.said}` : 'Was it right?'}</h2>
      <div role="status">
        {now.cause && <p><b>The real cause:</b> {now.cause}</p>}
        {now.said && <><p><b>It remembers:</b></p><ul className="dots">{now.remembers.map(one => <li key={one}>{one}</li>)}</ul></>}
      </div>
      {!now.ask && <p className="small">{now.why_not}.</p>}
      {now.ask && !now.said && <p>{signedIn ? 'Only you know what the cause really was. The next similar case starts with a hint from this one, but only if you say so.'
        : 'Only the owner can say it. After that, the next similar case starts with a hint from this one.'}</p>}
      {buttons && asks !== 'cause' && <p><button className="button" disabled={busy} onClick={() => say({ right: true })}>Yes, that was the cause</button> <button className="button stop" disabled={busy} onClick={() => setAsks('cause')}>No, it was something else</button></p>}
      {buttons && asks === 'cause' && <form onSubmit={event => { event.preventDefault(); say({ right: false, cause }) }}>
        <label htmlFor="real-cause">What was the real cause? The next similar case gets it as a hint.</label>
        <textarea className="field" id="real-cause" rows="3" maxLength="1000" value={cause} onChange={event => setCause(event.target.value)} />
        <p><button className="button" disabled={busy || !cause.trim()}>Save the real cause</button> <button type="button" className="linklike" onClick={() => setAsks('again')}>Back</button></p>
      </form>}
      {now.ask && now.said && signedIn && !asks && <p className="small"><button className="linklike" onClick={() => setAsks('again')}>Change your answer</button> The newest one counts.</p>}
      {problem && <p className="error-text" role="alert">{problem}</p>}
    </section>
  )
}
