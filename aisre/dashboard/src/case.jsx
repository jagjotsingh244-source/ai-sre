import { useCallback, useEffect, useRef, useState } from 'react'
import { Answer, Chips, Slip } from './report.jsx'
import { Fix } from './fix.jsx'
import { Joined } from './joined.jsx'
import { WasItRight } from './right.jsx'
import { fired, NO_ANSWER, State } from './cases.jsx'

const TRY_AGAIN_AFTER = 2000
const took = seconds => seconds < 60 ? `${seconds.toFixed(1)} s` : `${Math.floor(seconds / 60)} min ${Math.round(seconds % 60)} s`
const usd = dollars => `$${dollars.toFixed(dollars > 0 && dollars < 0.1 ? 3 : 2)}`  // one step often costs around a cent
const sum = (steps, what) => steps.reduce((all, { step }) => all + step[what], 0)
const from = r => r.lines.length ? `${r.file}:${r.lines[0]}${r.lines.length > 1 ? ` and ${r.lines.length - 1} more` : ''}` : r.file

export const isSaved = name => String(name).startsWith('INC-')

/* Watches one case. replay: a finished one once more, step by step. It remembers the last step it got, so after a lost connection it asks only for what it missed. */
function useLive(number, replay) {
  const [seen, setSeen] = useState({ steps: [], case: null, lost: false, missing: '' })
  const [again, setAgain] = useState(0)
  const last = useRef(0)

  useEffect(() => {
    let timer, gone = false
    const line = new EventSource(`/api/cases/${number}/live?after=${last.current}${replay ? '&replay=true' : ''}`)
    const change = more => setSeen(before => ({ ...before, lost: false, ...(typeof more === 'function' ? more(before) : more) }))
    line.addEventListener('case', event => change({ case: JSON.parse(event.data) }))
    line.addEventListener('step', event => {
      const one = JSON.parse(event.data)
      if (one.step.number <= last.current) return
      last.current = one.step.number
      change(before => ({ steps: [...before.steps, one] }))
    })
    line.addEventListener('end', () => line.close())
    line.addEventListener('error', async () => {
      line.close()  // the browser would give up after some errors, so this page tries again by itself
      setSeen(before => ({ ...before, lost: true }))
      const answer = await fetch(`/api/cases/${number}`).catch(() => null)
      if (gone) return
      if (answer?.status === 404 || answer?.status === 422) setSeen(before => ({ ...before, lost: false, missing: `There's no case ${number}` }))
      else timer = setTimeout(() => setAgain(n => n + 1), TRY_AGAIN_AFTER)
    })
    return () => { gone = true; clearTimeout(timer); line.close() }
  }, [number, replay, again])

  return [seen, useCallback(() => setAgain(n => n + 1), [])]
}

const Meter = ({ value, label, share }) => (
  <div><b>{value}</b> <span>{label}</span><div className="meter"><i style={{ width: `${Math.min(100, share * 100)}%` }} /></div></div>
)

function SoFar({ steps, ...chips }) {
  const receipts = steps.filter(one => one.receipt).map(one => one.receipt)
  if (!receipts.length) return <p className="small">None yet</p>
  return (
    <ul className="sofar">
      {receipts.map(r => (
        <li key={r.number}>
          <p><Chips numbers={[r.number]} {...chips} /> {r.question}</p>
          <b>{r.value ?? 'Nothing is recorded'}</b>
          <dl><dt>Normal</dt><dd>{r.normal ?? 'Nothing to compare with'}</dd><dt>From</dt><dd className="mono">{from(r)}</dd></dl>
          {r.notes?.length > 0 && <details><summary>What it found</summary><ul>{r.notes.map((note, i) => <li key={i}>{note}</li>)}</ul></details>}
        </li>
      ))}
    </ul>
  )
}

/* The first sentence says what happened, the rest explains it */
const Yellow = ({ text }) => { const at = text.indexOf('. ') + 1; return <div className="banner amber" role="status"><b>{text.slice(0, at)}</b>{text.slice(at)}</div> }

function Roll({ one, name, steps, running, asleep, ...chips }) {
  return (
    <div className="torn"><div className="roll">
      <header><b>AI SRE</b><br />{one.alarm.incident}, {isSaved(name) ? 'a saved case' : `case ${name}`}<br />Alarm at {fired(one)}</header>
      <hr className="cut" />
      {steps.length ? steps.map(({ step, receipt }) => (
        <div className="line" key={step.number}>
          <span className="tag">{receipt && <Chips numbers={[receipt.number]} {...chips} />}</span>
          <span>{receipt ? <>{receipt.question}<small className="got">{receipt.value ?? 'Nothing is recorded'}</small><small>{receipt.tool}</small></> : step.text ?? step.kind}</span>
          <span className="n">{took(step.seconds)}<br />{usd(step.usd)}</span>
        </div>
      )) : <p className="none">Waiting for the first step</p>}
      <hr className="cut" />
      <div className="total"><span>{running ? <><span className="pulse" /> {asleep ? 'Waiting for the AI' : 'Working'}</> : 'TOTAL'}</span><span>{took(sum(steps, 'seconds'))}</span><span>{usd(sum(steps, 'usd'))}</span></div>
    </div></div>
  )
}

/* number: 7 is a case of this server, INC-010 one of the saved ones */
export function CasePage({ number, replay = false, signedIn, onSignedOut, onWatchAgain }) {
  const [{ steps, case: one, lost, missing }, watch] = useLive(number, replay)
  const [problem, setProblem] = useState('')
  const [busy, setBusy] = useState(false)
  const [open, setOpen] = useState(null)
  const [answer, setAnswer] = useState(null)
  const [looks, setLooks] = useState(0)  // goes up when there's another fix
  const state = one?.state

  // The answer is saved before the case is finished. So once it says so, everything is there.
  useEffect(() => {
    if (!['cause found', "can't tell", 'checks failed'].includes(state)) return
    let gone = false, timer
    const get = async () => {
      try {
        const body = await (await fetch(`/api/cases/${number}`)).json()
        if (gone) return
        setAnswer({ report: body.reports.at(-1), causes: body.causes, hidden: body.hidden, recorded: body.recorded, fix: body.fix, lab: body.lab, approval: body.approval, recovery: body.recovery, memory: body.memory })
        if (body.lab) timer = setTimeout(get, TRY_AGAIN_AFTER)  // the lab still tries the fix
      } catch {
        if (!gone) timer = setTimeout(get, TRY_AGAIN_AFTER)
      }
    }
    get()
    return () => { gone = true; clearTimeout(timer) }
  }, [state, number, looks])

  async function startAgain() {
    setBusy(true)
    setProblem('')
    try {
      const answer = await fetch(`/api/cases/${number}/start`, { method: 'POST' })
      if (answer.status === 401) onSignedOut()
      else if (answer.ok) watch()
      else setProblem((await answer.json()).detail)
    } catch {
      setProblem(NO_ANSWER)
    }
    setBusy(false)
  }

  const back = <p className="back"><a href="#/cases">All cases</a></p>
  const lostNote = lost && <div className="banner amber" role="alert"><b>This page lost its connection.</b>The case goes on without it. Trying again, and then you get the steps you missed.</div>
  if (missing) return <div className="wrap">{back}<div className="sheet"><h1>{missing}</h1></div></div>
  if (!one) return <div className="wrap">{back}<div className="sheet">{lostNote || <div className="empty" role="status">Loading</div>}</div></div>

  const asleep = one.state === 'waiting for the AI'
  const running = one.state === 'waiting' || one.state === 'working' || asleep
  const alert = one.alarm.alerts[0]
  const unchecked = steps.filter(({ step }) => step.kind === 'not checked')
  const kinds = steps.map(({ step }) => step.kind)
  const picked = kinds.filter(kind => kind === 'picked' || kind === 'tries to sink it').length
  const seconds = sum(steps.slice(Math.max(0, kinds.lastIndexOf('started again'))), 'seconds')  // each start has its own 3 minutes
  const broke = !running && kinds.at(-1) === 'stopped' && steps.at(-1).step.text
  const thinks = steps.findLast(({ step }) => step.kind === 'asked the AI')?.step.text
  const wentOn = steps.findLast(({ step }) => step.kind === 'went on')?.step.text
  const hint = steps.findLast(({ step }) => step.kind === 'hint')?.step.text
  const said = broke || asleep ? null : running ? (one.state === 'waiting' ? 'The case is open. The first step comes in a moment.' : thinks ?? 'First the same five measurements as always. No AI yet.')
    : steps.at(-1)?.step.text ?? (one.state === 'stopped' ? "This case was cut off before it was done. What's measured is saved." : null)
  const chips = { open, onOpen: setOpen }
  const slip = steps.find(({ receipt }) => receipt?.number === open)?.receipt
  const report = !running && answer?.report
  const date = answer?.recorded && new Date(answer.recorded.at).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' })
  return (
    <div className="wrap">
      {back}
      <div className="case">
        <article className="sheet">
          <p className="facts"><span className="mono">{one.alarm.incident}</span><span className="p1">{one.alarm.alerts.map(each => each.severity).sort()[0]}</span><span>{alert.service}</span><span>{fired(one)} UTC</span><State state={one.state} /></p>
          {replay && running && <p className="replay" data-only-page><span className="pulse" /> <b>A replay of a real case.</b> It plays faster than it ran. The seconds and the costs are the real ones. <a href={`#/cases/${number}`}>Go to the answer</a></p>}
          {!running && one.state !== 'stopped' && <p className="replay" data-only-page>{date && <>From a real run on {date}. </>}<button className="linklike" onClick={onWatchAgain}>{replay ? 'Watch it again' : 'Watch how it found this'}</button></p>}
          {report && answer.recorded?.note && <p className="small" data-only-page>{answer.recorded.note}</p>}
          {lostNote}
          {wentOn && <Yellow text={wentOn} />}
          {hint && <Yellow text={`${hint}.`} />}
          {asleep && <Yellow text={`Waiting for the AI. ${steps.findLast(({ step }) => step.kind === 'waiting for the AI')?.step.text ?? ''}.`} />}
          {broke && <div className="banner" role="alert"><b>The case stopped.</b>{broke}</div>}
          {report ? <Answer {...{ one, ...answer, ...chips }} /> : <h1>{alert.symptom}</h1>}
          {report && <Fix tried={answer.fix} lab={answer.lab} approval={answer.approval} recovery={answer.recovery} {...{ number, signedIn, onSignedOut }} onOther={isSaved(number) ? undefined : () => setLooks(n => n + 1)} />}
          <div className="meters">
            <Meter value={took(seconds)} label="of 3 min" share={seconds / 180} />
            <Meter value={picked} label="of 10 picked tests" share={picked / 10} />
            <Meter value={one.ai_calls} label="of 15 AI calls" share={one.ai_calls / 15} />
          </div>
          <Joined {...{ number, running, signedIn, onSignedOut }} />
          {said && !report && <p className="thought" role="status">{said}</p>}
          <section data-only-page><h2>{report ? `All ${steps.filter(({ receipt }) => receipt).length} receipts` : 'Receipts so far'}</h2><SoFar steps={steps} {...chips} /></section>
          {unchecked.length > 0 && !report && <section><h2>Not checked</h2>{unchecked.map(({ step }) => <p key={step.number}>{step.text}</p>)}</section>}
          {report && <WasItRight number={number} first={answer.memory} {...{ signedIn, onSignedOut }} />}
          {one.state === 'stopped' && signedIn && <p><button className="button" disabled={busy} onClick={startAgain}>Try again</button> <span className="small">It stays case {one.number}, and what's measured stays too.</span></p>}
          {problem && <p className="error-text" role="alert">{problem}</p>}
        </article>
        {slip ? <Slip key={slip.number} number={number} r={slip} onClose={() => setOpen(null)} /> : <Roll {...{ one, name: number, steps, running, asleep, ...chips }} />}
      </div>
    </div>
  )
}
