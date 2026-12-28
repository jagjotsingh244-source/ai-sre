import { useEffect, useRef, useState } from 'react'
import { NO_ANSWER } from './cases.jsx'

const STORY = [['happened', 'What happened'], ['how_bad', 'How bad'], ['how_we_know', 'How we know'], ['not_the_cause', "What it's not"]]
const ACTIONS = { 'go back': 'Go back to', 'undo one change': 'Undo only', 'switch off': 'Switch off', 'wait for the vendor': 'Wait for', 'call someone': 'Call' }
const upTo = (text, mark) => { const at = text.indexOf(mark); return at < 0 ? [text, ''] : [text.slice(0, at), text.slice(at + mark.length)] }

export const Chips = ({ numbers, open, onOpen }) => numbers.map(n => (
  <button key={n} className={`chip${open === n ? ' open' : ''}`} aria-label={`Open receipt ${n}`} onClick={() => onOpen(n)}>R{n}</button>
))
const Claims = ({ claims, ...chips }) => claims.map((claim, i) => <span key={i}>{claim.text} <Chips numbers={claim.receipts} {...chips} /> </span>)
const List = ({ items }) => <ul className="dots">{items.map((item, i) => <li key={i}>{item}</li>)}</ul>

/* The finished answer. What customers noticed comes first. Every claim opens its receipt. */
export function Answer({ one, report, causes, ...chips }) {
  const failed = one.state === 'checks failed', cause = causes[0]
  const struck = report.crossed_out.some(bad => bad.text === cause?.sentence)
  return (
    <>
      {failed && <div className="banner" role="alert"><b>Checks failed. Don't act on this answer.</b>Plain code found something in it that can't be trusted. It's crossed out below.</div>}
      {one.state === "can't tell" && <div className="banner amber"><b>Can't tell.</b>The receipts don't show one clear cause. So it doesn't guess.</div>}
      <div>
        <h1>{report.noticed.length ? <Claims claims={report.noticed} {...chips} /> : one.alarm.alerts[0].symptom}</h1>
        {one.state !== "can't tell" && cause && !struck && <p className="big">{cause.sentence}</p>}
      </div>
      <div className="why">
        {STORY.filter(([part]) => report[part].length).map(([part, title]) => <section key={part}><h2>{title}</h2><p><Claims claims={report[part]} {...chips} /></p></section>)}
        {failed && <section><h2>Crossed out</h2>{report.crossed_out.map((bad, i) => <p key={i}><s>{bad.text}</s> <span className="small">{bad.why}.</span></p>)}</section>}
      </div>
      <div className="two">
        <section className="block">
          <h2>First action</h2>
          <p className="big">{ACTIONS[report.first_action.kind]} {report.first_action.target ?? 'the team on call'}</p>
          <p><b>Before you act</b></p><List items={report.first_action.check_before} />
          <p className="small">The agent only suggests this. It can't do it.</p>
        </section>
        <section className="block"><h2>Call</h2>{report.call.map(person => { const [name, why] = upTo(person, ': '); return <p key={person}><b>{name}</b><br /><span className="small">{why}</span></p> })}</section>
      </div>
      {causes.length > 0 && <section>
        <h2>Every cause it weighed</h2>
        <div className="scroll"><table className="grid">
          <thead><tr><th>Cause</th><th>For</th><th>Against</th></tr></thead>
          <tbody>{causes.map((c, i) => (
            <tr key={i}>
              <td>{c.sentence}{c.link_only_in_code && <><br /><span className="small">Only the code shows this: {c.link_only_in_code}</span></>}</td>
              <td>{c.receipts_for.length ? <Chips numbers={c.receipts_for} {...chips} /> : 'nothing'}</td>
              <td>{c.receipts_against.length ? <Chips numbers={c.receipts_against} {...chips} /> : 'nothing'}</td>
            </tr>
          ))}</tbody>
        </table></div>
        {/* Goes away in step 6, when code counts the proof */}
        <p className="small">The judge ranked them. Whether the proof is enough isn't checked yet.</p>
      </section>}
      {report.not_checked.length > 0 && <section><h2>What we couldn't check</h2><List items={report.not_checked} /></section>}
    </>
  )
}

const SAME = { same: 'The same again', different: 'Not the same any more', gone: "It can't be measured any more" }

/* One receipt with its real lines. Measuring again puts the new number next to the old one. */
export function Slip({ number, r, onClose }) {
  const [lines, setLines] = useState(null)
  const [again, setAgain] = useState(null)
  const [problem, setProblem] = useState('')
  const top = useRef(null)
  const address = `/api/cases/${number}/receipts/${r.number}`

  useEffect(() => {
    let gone = false
    top.current?.focus()
    fetch(address).then(answer => answer.ok ? answer.json() : Promise.reject()).then(body => gone || setLines(body.lines)).catch(() => gone || setProblem("The real lines can't be shown right now."))
    return () => { gone = true }
  }, [address])

  async function measure() {
    setAgain('busy')
    setProblem('')
    try {
      const answer = await fetch(`${address}/again`, { method: 'POST' })
      const body = await answer.json()
      if (answer.ok) return setAgain(body)
      setProblem(body.detail)
    } catch {
      setProblem(NO_ANSWER)
    }
    setAgain(null)
  }

  return (
    <div className="beside">
      <p className="back"><button className="linklike" ref={top} onClick={onClose}>Back to all steps</button></p>
      <div className="torn"><div className="roll slip">
        <header><b>RECEIPT R{r.number}</b></header><hr className="cut" />
        <p>{r.question}</p><p className="got">{r.value ?? 'Nothing is recorded'}</p>
        <dl><dt>Normal</dt><dd>{r.normal ?? 'Nothing to compare with'}</dd></dl><hr className="cut" />
        {r.notes?.length > 0 && <><p><b>What it found</b></p>{r.notes.map((note, i) => <pre key={i}>{note}</pre>)}<hr className="cut" /></>}
        {lines?.length > 0 && <><p><b>The real lines</b></p>{lines.map(one => <pre key={one.line}><i>{r.file}, line {one.line}</i>{one.text}</pre>)}<hr className="cut" /></>}
        <dl><dt>Looked in</dt><dd>{r.sources.join(', ')}</dd><dt>Asked with</dt><dd>{r.tool}</dd></dl><hr className="cut" />
        <button className="button" disabled={again === 'busy'} onClick={measure}>Measure again</button>
        <div role="status">{again?.result && <><p><b>{SAME[again.result]}</b></p><dl><dt>Before</dt><dd>{r.value ?? 'Nothing is recorded'}</dd><dt>Now</dt><dd>{again.result === 'gone' ? 'Nothing' : again.value ?? 'Nothing is recorded'}</dd></dl></>}</div>
        {problem && <p className="error-text" role="alert">{problem}</p>}
      </div></div>
    </div>
  )
}
