import { useEffect, useState } from 'react'
import { State } from './cases.jsx'

/* What to look at. The answer, the seconds and the cost under each one come from the saved case itself */
const SHOWN = [
  ['INC-010', 'The new version did it', 'A changed number starved checkout of database connections.'],
  ['INC-004', "The new version didn't do it", 'It went live just before, and looked guilty. The proof cleared it.'],
  ['INC-003', "It can't know, and says so", "The logs for the bad minutes were gone. So it didn't guess."],
]
const FLOW = [
  ['Intake', 'Opens a case and freezes the clock.'],
  ['Investigate', 'Five fixed tests. Then an AI picks the next ones, and tries to prove itself wrong.'],
  ['Receipts', 'Every result is saved with its source.'],
  ['Judge', 'A second AI weighs the causes. It only sees the receipts.'],
  ['Check', 'Plain code measures everything again and looks for mistakes.'],
  ['Report', 'The cause, or "can\'t tell". One first action, and who to call.'],
  ['Repair', 'Only in our practice shop: it tries a fix on a copy, waits for two yeses, and counts whether it helped.'],
]

/* The start page works without the passcode, the database and the AI. */
export function Home() {
  const [saved, setSaved] = useState([])
  const [repairs, setRepairs] = useState([])
  const [receipt, setReceipt] = useState(null)
  const [scores, setScores] = useState(null)
  useEffect(() => {
    fetch('/api/saved').then(answer => answer.ok ? answer.json() : []).then(setSaved).catch(() => {})
    fetch('/api/repairs').then(answer => answer.ok ? answer.json() : []).then(setRepairs).catch(() => {})
    fetch('/api/cases/INC-010/receipts/3').then(answer => answer.ok ? answer.json() : null).then(setReceipt).catch(() => {})
    fetch('/api/scores').then(answer => answer.ok ? answer.json() : null).then(setScores).catch(() => {})
  }, [])

  return (
    <div className="wrap home">
      <section className="hero">
        <div>
          <h1>No receipt, no claim.</h1>
          <p className="lead">When an online shop breaks, this AI finds out why, and links every sentence to the measurement that proves it.</p>
          <p className="buttons"><a className="button light" href="#/cases/INC-010/watch">Watch it find a cause</a><a href="#/cases">See all cases</a></p>
        </div>
        {receipt && <a className="torn sample" href="#/cases/INC-010" aria-label="One of its receipts. Open the case it's from"><div className="roll slip">
          <header><b>RECEIPT R{receipt.receipt.number}</b><br />INC-010</header><hr className="cut" />
          <p>{receipt.receipt.question}</p><p className="got">{receipt.receipt.value}</p>
          {receipt.lines[0] && <pre><i>{receipt.receipt.file}, line {receipt.lines[0].line}</i>{receipt.lines[0].text}</pre>}
        </div></a>}
      </section>
      <h2>Three cases, three kinds of answer</h2>
      <div className="tickets">
        {SHOWN.map(([name, title, text]) => {
          const one = saved.find(found => found.name === name)?.case
          return (
            <a className="torn" href={`#/cases/${name}/watch`} key={name}><div>
              {one && <State state={one.state} />}
              <h3>{title}</h3><p>{text}</p><hr className="cut" />
              <p className="mono small">{name}{one && <> &nbsp; {Math.round(one.seconds)} s &nbsp; ${one.usd.toFixed(2)}</>}</p>
            </div></a>
          )
        })}
      </div>
      {repairs.map(({ name, recorded }) => <section className="sheet repair" key={name}>
        <h2>Watch a real repair</h2>
        <p className="lead">From the alarm to "fixed": the cause, the fix tried on a copy, the two yeses, and the checkouts after it.</p>
        <p className="small">{recorded.note}</p>
        <p><a className="button" href={`#/cases/${name}/watch`}>Watch the repair</a></p>
      </section>)}
      <h2>How it works</h2>
      <ol className="flow">{FLOW.map(([name, text]) => <li key={name}><b>{name}</b>{text}</li>)}</ol>
      {scores && <>
        <h2>How good is it?</h2>
        <p className="lead">{scores.exam?.scored ? `Right in ${scores.exam.agent.right} of 4 sealed exam incidents.` : `Right in ${scores.practice.agent.right} of ${scores.practice.agent.runs} real runs on practice incidents. ${scores.exam ? "The sealed exam ran, but it isn't scored yet." : 'The sealed exam is still to come.'}`} <a href="#/scoreboard">See every result, the bad ones too</a></p>
      </>}
      <p className="small">Pinecart is a made-up shop, and its incidents are practice records. The runs of the AI are real.</p>
    </div>
  )
}
