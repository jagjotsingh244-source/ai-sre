import { useCallback, useEffect, useRef, useState } from 'react'
import { NO_ANSWER, Sign } from './cases.jsx'
import { Minutes } from './shop.jsx'

const LOOK_EVERY = 2000
const SIGN = { fixed: 'yes', 'not fixed': 'no', 'too few to tell': 'ask' }

/* Did it help? The server counts the real checkouts after the change and says it in words. This only shows it, and can ask for an undo, which needs two new yeses. */
export function Helped({ number, first, signedIn, onSignedOut, onOther }) {
  const [now, setNow] = useState(first)
  const [problem, setProblem] = useState('')
  const [busy, setBusy] = useState(false)
  const other = useRef(onOther)
  other.current = onOther

  const load = useCallback(() => fetch(`/api/cases/${number}/recovery`).then(answer => answer.ok ? answer.json() : Promise.reject()).then(setNow).catch(() => { /* the next look comes in a moment */ }), [number])
  const ended = now && !now.watching
  useEffect(() => { if (ended) return; const timer = setInterval(load, LOOK_EVERY); return () => clearInterval(timer) }, [load, ended])

  async function undo() {
    setBusy(true)
    setProblem('')
    try {
      const answer = await fetch(`/api/cases/${number}/undo`, { method: 'POST' })
      if (answer.status === 401) onSignedOut()
      else if (answer.ok) other.current()
      else setProblem((await answer.json()).detail)
    } catch {
      setProblem(NO_ANSWER)
    }
    setBusy(false)
  }

  if (!now) return null
  return (
    <section className="helped" aria-label="Did it help?">
      <h2>Did it help?</h2>
      <p className="verdict" role="status">{now.watching ? <span className="pulse" /> : <Sign sign={SIGN[now.answer] ?? 'ask'} />} {now.title}</p>
      {(now.watching || now.good > 0) && <div className="five" aria-hidden="true">{Array.from({ length: now.of }, (_, i) => <i key={i} className={i < now.good ? 'on' : ''} />)}</div>}
      {now.says.map(one => <p key={one}>{one}</p>)}
      {now.minutes.length > 0 && <div data-only-page><Minutes minutes={now.minutes} title="Checkouts after the change" all="checkouts" failed="failures" marks={[]} /></div>}
      {now.undo && signedIn && onOther && <p data-only-page><button className="button stop" disabled={busy} onClick={undo}>Undo the fix</button> <span className="small">This shows you exactly what it would change. Nothing happens before two new yeses.</span></p>}
      {problem && <p className="error-text" role="alert">{problem}</p>}
    </section>
  )
}
