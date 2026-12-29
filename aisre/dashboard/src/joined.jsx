import { useCallback, useEffect, useState } from 'react'
import { NO_ANSWER } from './cases.jsx'

const LOOK_AGAIN = 2000

/* Which alarms belong to this case, and why. The server says it in words. It asks by itself, because an alarm can join while the case runs. */
export function Joined({ number, running, signedIn, onSignedOut }) {
  const [now, setNow] = useState(null)
  const [own, setOwn] = useState(null)
  const [problem, setProblem] = useState('')
  const [busy, setBusy] = useState(false)

  const look = useCallback(async () => {
    try {
      const answer = await fetch(`/api/cases/${number}/alarms`)
      if (answer.ok) setNow((await answer.json()).alarms ?? null)
    } catch { /* the last known list stays */ }
  }, [number])

  useEffect(() => {
    look()
    if (!running) return
    const timer = setInterval(look, LOOK_AGAIN)
    return () => clearInterval(timer)
  }, [look, running])

  async function moveOut(alarm) {
    setBusy(true)
    setProblem('')
    try {
      const answer = await fetch(`/api/cases/${number}/alarms/${alarm}/own`, { method: 'POST' })
      if (answer.status === 401) onSignedOut()
      else if (answer.ok) setOwn((await answer.json()).number)
      else setProblem((await answer.json()).detail)
      await look()
    } catch {
      setProblem(NO_ANSWER)
    }
    setBusy(false)
  }

  if (!now && !own && !problem) return null
  const canMove = signedIn && now?.alarms.some(one => one.number)
  return (
    <section aria-label="Joined alarms">
      {now && <>
        <h2>{now.title}</h2>
        <div className="scroll"><table className="grid">
          <thead data-only-page><tr><th>Rang (UTC)</th><th>Alarm</th><th>Why it's here</th>{canMove && <th><span className="hidden">Its own case</span></th>}</tr></thead>
          <tbody>{now.alarms.map((one, place) => (
            <tr key={one.number ?? `first ${place}`}>
              <td className="num">{one.rang}</td><td>{one.alarm}</td><td>{one.why}</td>
              {canMove && <td>{one.number && <button className="linklike" disabled={busy} onClick={() => moveOut(one.number)}>Give it its own case<span className="hidden">: {one.alarm}</span></button>}</td>}
            </tr>
          ))}</tbody>
        </table></div>
        <p className="small">{now.mind}</p>
        {canMove && <p className="small" data-only-page>A case of its own costs money, so it needs the passcode.</p>}
      </>}
      {own && <p role="status"><b>It has its own case now:</b> <a href={`#/cases/${own}`}>case {own}</a>.</p>}
      {problem && <p className="error-text" role="alert">{problem}</p>}
    </section>
  )
}
