/* The fix that the lab tried on a copy. The server says it in words, so the terminal shows exactly the same. The two yeses stand below it. */
import { Approve } from './approve.jsx'
import { Helped } from './helped.jsx'

const TRIES = ['Without the fix', 'With the fix']
const List = ({ title, items }) => items.length > 0 && <section><h2>{title}</h2><ul className="dots">{items.map(one => <li key={one}>{one}</li>)}</ul></section>

export function Fix({ tried, lab, approval, recovery, ...yeses }) {
  if (!tried) return lab ? <section className="fix"><h2>The fix</h2><p role="status">{lab}.</p></section> : null
  const { fix } = tried
  return (
    <div className="fix">
      {!fix ? <section><h2>The fix</h2><p className="big">{tried.none}.</p></section> : <>
        <section><h2>The fix</h2><p className="big">{fix.title}</p><p className="small mono">{fix.code}</p><p className="small">{fix.for}.</p><p className="small">The agent only tried it on a copy. Nothing changes in the shop without your two yeses.</p></section>
        <section><h2>The exact change</h2><div className="change">{fix.change.map((line, i) => <p key={i} className={line.kind}>{line.text}</p>)}</div></section>
        <List title="What goes back" items={fix.goes_back} />
        <section><h2>Tried on a copy first</h2>
          <div className="two">
            <div className="block"><p className="small">{(fix.tries ?? TRIES)[0]}</p><p className="count">{fix.before[0]}</p><p>{fix.before[1]}</p>{fix.errors.map(one => <p key={one} className="small mono">{one}</p>)}</div>
            <div className="block"><p className="small">{(fix.tries ?? TRIES)[1]}</p><p className="count">{fix.after[0]}</p><p>{fix.after[1]}</p>{fix.after.slice(2).map(one => <p key={one} className="small mono">{one}</p>)}</div>
          </div>
          <p className="small">{fix.room}</p></section>
        <section><h2>How to undo it</h2><p>{fix.undo}</p></section>
      </>}
      {fix && approval && <Approve key={approval.fingerprint} first={approval} {...yeses} />}
      {fix && <Helped key={`helped ${approval?.fingerprint}`} first={recovery} {...yeses} />}
      <List title="Not offered" items={tried.not_offered} />
      <List title="Who can help now" items={tried.call} />
    </div>
  )
}
