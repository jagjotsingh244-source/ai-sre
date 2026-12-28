import { useEffect, useState } from 'react'
import { Sign } from './cases.jsx'

const WHO = { agent: 'Our agent', rival: 'One simple prompt' }
const SIGN = { right: 'yes', 'wrong, but sure': 'no', 'no answer': 'no' }
const day = time => new Date(time).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' })
const upper = text => text[0].toUpperCase() + text.slice(1)

const Mark = ({ mark, times }) => <span className="result"><Sign sign={SIGN[mark] ?? 'ask'} />{upper(mark)}{times > 1 && ` ${times}×`}</span>
const Marks = ({ marks }) => [...new Set(marks)].map(mark => <Mark key={mark} mark={mark} times={marks.filter(one => one === mark).length} />)

function Totals({ of }) {
  return (
    <div className="scroll"><table className="grid totals">
      <thead><tr><th></th><th>Right</th><th>Wrong, but sure</th><th>Middle time</th><th>Middle cost</th></tr></thead>
      <tbody>{Object.keys(WHO).map(who => (
        <tr key={who}><td>{WHO[who]}</td><td><b>{of[who].right} of {of[who].runs}</b></td><td className="num">{of[who].wrong}</td><td className="num">{Math.round(of[who].seconds)} s</td><td className="num">${of[who].usd.toFixed(2)}</td></tr>
      ))}</tbody>
    </table></div>
  )
}

/* It ran, but nobody could score it yet. So there's no "right" anywhere */
function Answered({ of }) {
  return (
    <div className="scroll"><table className="grid totals">
      <thead><tr><th></th><th>Answered</th><th>Middle time</th><th>Middle cost</th></tr></thead>
      <tbody>{Object.keys(WHO).map(who => (
        <tr key={who}><td>{WHO[who]}</td><td><b>{of[who].answered} of {of[who].runs}</b></td><td className="num">{Math.round(of[who].seconds)} s</td><td className="num">${of[who].usd.toFixed(2)}</td></tr>
      ))}</tbody>
    </table></div>
  )
}

export function Scoreboard() {
  const [said, setSaid] = useState(null)
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    fetch('/api/scores').then(answer => answer.ok ? answer.json() : Promise.reject()).then(setSaid).catch(() => setFailed(true))
  }, [])

  return (
    <div className="wrap">
      <div className="page-head"><h1>Scoreboard</h1><p>Every result, the bad ones too. The same incidents also go to one simple prompt, so you see what the agent adds.</p></div>
      <div className="sheet scores">
        {failed ? <div className="banner" role="alert"><div><b>The scores can't be loaded.</b>Nothing is lost. Try again in a minute.</div></div>
          : !said ? <div className="empty" role="status">Loading</div> : <>
            <section>
              <h2>The exam: 4 sealed incidents</h2>
              <p className="small">{said.exam && !said.exam.scored && <><b>Not scored yet.</b> Nobody knows how many are right. </>}{said.exam ? `Run on ${day(said.exam.at)}. Expected before: ${said.exam.expected} of 4 right.${said.exam.before ? ` This is the second run. In the first one the agent answered ${said.exam.before.answered} of 4: ${said.exam.before.why}.` : ''}` : <><b>Not run yet.</b> They're kept out of the project. Only its owner can run and score them, once.</>} With 4 incidents, one more or less right moves the score by 25 points.</p>
              {said.exam && (said.exam.scored ? <Totals of={said.exam} /> : <Answered of={said.exam} />)}
            </section>
            <section>
              <h2>What went wrong</h2>
              {said.wrong.length ? <ul className="wrongs">{said.wrong.map((one, i) => <li key={i}><Mark mark={one.mark} /> <b>{WHO[one.who]}, {one.incident}.</b> <span>{one.why}</span></li>)}</ul> : <p className="small">Nothing so far</p>}
            </section>
            <section>
              <h2>The 9 practice incidents</h2>
              <p className="small">Every real run counts. These incidents helped to build the agent, so they prove less than the exam.</p>
              <Totals of={said.practice} />
              <div className="scroll"><table className="grid">
                <thead><tr><th>Incident</th><th>What makes it hard</th><th>One simple prompt</th><th>Our agent</th></tr></thead>
                <tbody>{said.incidents.map(one => (
                  <tr key={one.incident}><td className="num"><a href={`#/cases/${one.incident}`}>{one.incident}</a></td><td>{one.hard}</td><td><Marks marks={one.rival} /></td><td><Marks marks={one.agent} /></td></tr>
                ))}</tbody>
              </table></div>
              <p className="small">The simple prompt gets everything in one text and answers once. The agent measures step by step, and leaves a receipt for every claim.</p>
            </section>
            <section>
              <h2>10 promises, each one a test</h2>
              <p className="small">{said.promises.at ? `Checked on this link on ${day(said.promises.at)}, on all 9 practice incidents.` : 'Not checked on the live link yet. The everyday tests check them after every change.'}</p>
              <ol className="promises">{said.promises.all.map(one => <li key={one.number}>{one.text} {one.kept !== null && <span className="result"><Sign sign={one.kept ? 'yes' : 'no'} />{one.kept ? 'Kept' : 'Broken'}</span>}</li>)}</ol>
            </section>
          </>}
      </div>
    </div>
  )
}
