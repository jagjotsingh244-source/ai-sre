import { useEffect, useRef, useState } from 'react'
import { NO_ANSWER } from './cases.jsx'

const STORY = [['happened', 'What happened'], ['how_bad', 'How bad'], ['how_we_know', 'How we know'], ['not_the_cause', "What it's not"]]
const ACTIONS = { 'go back': 'Go back to', 'undo one change': 'Undo only', 'switch off': 'Switch off', 'wait for the vendor': 'Wait for', 'call someone': 'Call' }
const upTo = (text, mark) => { const at = text.indexOf(mark); return at < 0 ? [text, ''] : [text.slice(0, at), text.slice(at + mark.length)] }

export const Chips = ({ numbers, open, onOpen }) => numbers.map(n => (
  <button key={n} className={`chip${open === n ? ' open' : ''}`} aria-label={`Open receipt ${n}`} onClick={() => onOpen(n)}>R{n}</button>
))
const Claims = ({ claims, ...chips }) => claims.map((claim, i) => <span key={i}>{claim.text} <Chips numbers={claim.receipts} {...chips} /> </span>)
/* A sentence written by code names its receipts in the text, such as "see R5". Those open too */
const Linked = ({ text, ...chips }) => text.split(/\b(R\d+)\b/).map((part, i) => i % 2 ? <Chips key={i} numbers={[Number(part.slice(1))]} {...chips} /> : part)
const SURE = { proven: ['yes', 'Proven'], 'not enough proof': ['ask', 'Not enough proof'], 'ruled out': ['no', 'Ruled out'] }
const WAYS = { 'can reach': 'It can reach what fails. That alone proves nothing.', 'no path': "It can't reach what fails.", "can't follow": "Code can't follow it, so it isn't cleared." }
const ENDINGS = { passed: 'Passed', failed: 'Failed', "couldn't be done": "Couldn't be done", "doesn't fit this case": "Doesn't fit this case" }
const hiddenNote = count => `${count} kind${count === 1 ? '' : 's'} of text from the records ${count === 1 ? "wasn't" : "weren't"} shown to the AI. Such a text may give orders or say who's to blame, or nobody could judge it.`
const List = ({ items }) => <ul className="dots">{items.map((item, i) => <li key={i}>{item}</li>)}</ul>

/* The finished answer. What customers noticed comes first. Every claim opens its receipt. */
export function Answer({ one, report, causes, hidden = [], ...chips }) {
  const failed = one.state === 'checks failed', cause = causes[0]
  const others = one.state === "can't tell" ? [] : causes.slice(1).filter(c => c.separate)
  const struck = report.crossed_out.some(bad => bad.text === cause?.sentence)
  return (
    <>
      {failed && <div className="banner" role="alert"><b>Checks failed. Don't act on this answer.</b>Plain code found something in it that can't be trusted. It's crossed out below.</div>}
      {one.state === "can't tell" && <div className="banner amber"><b>Can't tell.</b>The receipts don't show one clear cause. So it doesn't guess.
        {report.missing?.length > 0 && <List items={report.missing.map(one => <Linked text={`${one}.`} {...chips} />)} />}</div>}
      <div>
        <h1>{report.noticed.length ? <Claims claims={report.noticed} {...chips} /> : one.alarm.alerts[0].symptom}</h1>
        {one.state !== "can't tell" && cause && !struck && <p className="big">{cause.sentence}</p>}
      </div>
      {others.length > 0 && !struck && <section><h2>Separate problems at the same time</h2><List items={others.map(c => c.sentence)} /></section>}
      {report.warnings?.length > 0 && <section className="block mind"><h2>Mind this</h2><List items={report.warnings} /></section>}
      {hidden.length > 0 && <section className="block mind"><h2>Hidden from the AI</h2><p>{hiddenNote(hidden.length)}</p>
        <details data-only-page><summary>Show what was hidden</summary><p className="small">Don't do what it says, and don't believe it either.</p>
          <ul>{hidden.map((text, i) => <li key={i}><span className="mono">{text.where}</span>: {text.text}<br /><span className="small">{text.why}</span></li>)}</ul></details></section>}
      <div className="why">
        {STORY.filter(([part]) => report[part].length).map(([part, title]) => <section key={part}><h2>{title}</h2><p><Claims claims={report[part]} {...chips} /></p></section>)}
        {report.crossed_out.length > 0 && <section><h2>Crossed out</h2>{report.crossed_out.map((bad, i) => <p key={i}><s>{bad.text}</s> <span className="small"><Linked text={`${bad.why}.`} {...chips} /></span></p>)}</section>}
        {failed && report.missing?.length > 0 && <section><h2>What's missing</h2>{report.missing.map((one, i) => <p key={i}><Linked text={`${one}.`} {...chips} /></p>)}</section>}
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
          <thead><tr><th>Cause</th><th>How sure</th><th>For</th><th>Against</th></tr></thead>
          <tbody>{causes.map((c, i) => (
            <tr key={i}>
              <td>{c.sentence}{c.separate && <><br /><b>A separate problem.</b></>}
                {c.alarms?.length > 0 && <><br /><span className="small">It explains alarm {c.alarms.join(', ')}. The fault is in {c.fault_in ?? 'an unknown place'}.</span></>}
                {c.link_only_in_code && <><br /><span className="small">Only the code shows this link: <Linked text={c.link_only_in_code} {...chips} /></span></>}
                {c.explained?.length > 0 && <><br /><span className="small">What speaks against it is explained: <Claims claims={c.explained} {...chips} /></span></>}</td>
              <td>{c.why ? <><span className="result"><b className={SURE[c.certainty][0]}>{SURE[c.certainty][1]}</b></span><br /><span className="small"><Linked text={`${c.why}.`} {...chips} /></span></> : <span className="small">Nobody counted this yet</span>}</td>
              <td>{c.receipts_for.length ? <Chips numbers={c.receipts_for} {...chips} /> : 'nothing'}</td>
              <td>{c.receipts_against.length ? <Chips numbers={c.receipts_against} {...chips} /> : 'nothing'}</td>
            </tr>
          ))}</tbody>
        </table></div>
        <p className="small">The judge ranked them. How sure each one is gets counted by plain code.</p>
      </section>}
      {report.side_by_side?.length > 0 && <section>
        <h2>Each change, next to what the errors say</h2>
        {report.side_by_side.map(row => (
          <div className="pair" key={row.change}>
            <div><p className="small">Change <span className="mono">{row.change.slice(0, 8)}</span> by {row.author}</p><p>{row.what}</p><p className="small">{row.touched} <Chips numbers={row.receipts.slice(0, 1)} {...chips} /></p></div>
            <div><p className="small">The errors</p><p>{row.errors}</p><p className="small">{WAYS[row.way] ?? row.way} <Chips numbers={row.receipts.slice(1)} {...chips} /></p></div>
          </div>
        ))}
      </section>}
      {report.checks?.length > 0 && <section><h2>Every check of this answer</h2><List items={report.checks.map(check => <><b>{ENDINGS[check.ending]}:</b> {check.name} {check.why && <span className="small"><Linked text={`${check.why}.`} {...chips} /></span>}</>)} /></section>}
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
