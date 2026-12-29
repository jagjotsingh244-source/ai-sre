import { useCallback, useEffect, useState } from 'react'
import { NO_ANSWER, Sign, State } from './cases.jsx'

const LOOK_EVERY = 2000
const clock = time => new Date(time).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit', timeZone: 'UTC' })
const percent = (failed, all) => `${Math.round(failed / all * 100)}%`

/* One bar for each minute: what worked, and on top of it what failed. A minute that nobody counted stays empty and says so. */
export function Minutes({ minutes, title, all, failed, marks }) {
  const [on, setOn] = useState(null)
  const top = Math.max(1, ...minutes.map(one => one[all] ?? 0))
  const about = one => one[all] ? `${clock(one.minute)}: ${one[failed].toLocaleString('en')} of ${one[all].toLocaleString('en')} failed` : `${clock(one.minute)}: missing. Nobody counted this minute`
  return (
    <figure className="chart">
      <figcaption><h3>{title}</h3><p className="legend"><span><i className="fine" />Worked</span><span><i className="failed" />Failed</span></p></figcaption>
      <div className="plot" onMouseLeave={() => setOn(null)}>
        <span className="most">{top.toLocaleString('en')}</span>
        {minutes.map((one, i) => (
          <button key={one.minute} type="button" className={`col${on === i ? ' on' : ''}`} aria-label={about(one)} onMouseEnter={() => setOn(i)} onFocus={() => setOn(i)} onBlur={() => setOn(null)}>
            {marks.filter(mark => clock(mark.at) === clock(one.minute)).map(mark => <em key={mark.text}>{mark.text}</em>)}
            {one[all] ? <>
              {one[failed] > 0 && <b className="failed" style={{ height: `${one[failed] / top * 100}%` }} />}
              {one[all] > one[failed] && <b className="fine" style={{ height: `${(one[all] - one[failed]) / top * 100}%` }} />}
            </> : <small>?</small>}
          </button>
        ))}
      </div>
      <p className="ends"><span>{clock(minutes[0].minute)}</span><span>{clock(minutes.at(-1).minute)} UTC</span></p>
      <p className="small reads" role="status">{on === null || !minutes[on] ? 'Point at a minute to read it.' : about(minutes[on])}</p>
    </figure>
  )
}

function Now({ shop }) {
  const last = shop.minutes.at(-1), mail = shop.failure === 'emails' || last?.emails_failed > 0
  const all = mail ? last?.emails : last?.checkouts, failed = mail ? last?.emails_failed : last?.failures
  const bad = all && failed / all > 0.05, what = mail ? 'Order emails fail' : 'Checkouts fail'
  return (
    <div className="torn"><div>
      <p className="verdict" role="status">{bad ? <Sign sign="no" /> : all ? <Sign sign="yes" /> : <Sign sign="ask" />} {bad ? what : all ? 'The shop works' : 'No minute counted yet'}</p>
      <dl className="now">
        <dt>Version</dt><dd className="mono">{shop.version.slice(0, 8)}</dd>
        {last?.checkouts && <><dt>Checkouts</dt><dd>{last.checkouts.toLocaleString('en')} a minute</dd><dt>Middle time</dt><dd>{last.middle_ms} ms</dd></>}
        {all && <><dt>Failing</dt><dd>{percent(failed, all)}{mail ? ' of the emails' : ''}</dd></>}
      </dl>
      <hr className="cut" />
      {shop.alarm
        ? <><p><b>{clock(shop.alarm.received_at)}, alarm.</b> The shop noticed it by itself. {shop.rang > 1 && `It rang ${shop.rang} times, and it's still one case.`}</p>
          {shop.case ? <p><a className="button" href={`#/cases/${shop.case.number}`}>Open case {shop.case.number}</a> <State state={shop.case.state} /></p> : <p className="small">The case opens in a moment.</p>}</>
        : <p className="small">The alarm rings when more than half fails for 2 minutes in a row, or more than 5% for 6 minutes. One bad minute doesn't ring.</p>}
    </div></div>
  )
}

export function ShopPage({ signedIn, onSignedOut }) {
  const [shop, setShop] = useState(null)
  const [problem, setProblem] = useState('')
  const [busy, setBusy] = useState(false)

  const load = useCallback(() => fetch('/api/shop').then(answer => answer.json()).then(setShop).catch(() => setShop(before => before ? { ...before, on: false, off: NO_ANSWER } : { on: false, off: NO_ANSWER, failures: [] })), [])
  useEffect(() => { load(); const timer = setInterval(load, LOOK_EVERY); return () => clearInterval(timer) }, [load])

  async function click(address) {
    setBusy(true)
    setProblem('')
    try {
      const answer = await fetch(address, { method: 'POST' })
      if (answer.status === 401) onSignedOut()
      else if (!answer.ok) setProblem((await answer.json()).detail)
    } catch {
      setProblem(NO_ANSWER)
    }
    await load()
    setBusy(false)
  }

  const head = <div className="page-head"><h1>Break the shop</h1><p>This is our own copy of the shop, with made-up customers. Nobody needs it, so you can break it and watch the agent.{!signedIn && <> You need the <a href="#/passcode">passcode</a> for that.</>}</p></div>
  if (!shop) return <div className="wrap">{head}<div className="sheet"><div className="empty" role="status">Loading</div></div></div>
  const { on, failure } = shop, marks = !on ? [] : [shop.broken_at && { at: shop.broken_at, text: 'Broken' }, shop.alarm && { at: shop.alarm.received_at, text: 'Alarm' }, shop.fixed && { at: shop.fixed.at, text: 'Fix' }].filter(Boolean)
  const canBreak = on && signedIn && !shop.why_not && !busy
  return (
    <div className="wrap">{head}
      <div className={on ? 'columns' : ''}>
        <div className="sheet">
          {!on && <div className="banner amber" role="status"><b>Nothing can be broken right now.</b><span>{shop.off}<br /><a href="#/cases/INC-902/watch">Watch a saved repair</a></span></div>}
          {shop.trouble && <div className="banner" role="alert"><b>The practice shop has a problem.</b>{shop.trouble}</div>}
          <section><h2>Pick a failure</h2>
            <ul className="choices">{shop.failures.map(one => (
              <li key={one.name} className={failure === one.name ? 'chosen' : ''}>
                <b>{one.title}</b><p>{one.says} <span className="mono">like {one.like}</span></p>
                {failure === one.name
                  ? <button className="button" disabled={!signedIn || busy || /back/.test(shop.doing ?? '')} onClick={() => click('/api/shop/back')}>Put it back</button>
                  : <button className="button" disabled={!canBreak} aria-label={`Break it: ${one.title}`} onClick={() => click(`/api/shop/break/${one.name}`)}>Break it</button>}
              </li>))}</ul>
            {on && !failure && (shop.alarm || shop.fixed) && signedIn && <p><button className="button" disabled={busy} onClick={() => click('/api/shop/back')}>Put the good version back</button></p>}
            {on && shop.why_not && <p className="small" role="status">{shop.why_not}.</p>}
            {problem && <p className="error-text" role="alert">{problem}</p>}
          </section>
          {on && shop.minutes.length > 0 && <section>
            <Minutes minutes={shop.minutes} title="Checkouts a minute" all="checkouts" failed="failures" marks={marks} />
            {shop.minutes.some(one => one.emails_failed > 0) && <Minutes minutes={shop.minutes} title="Order emails a minute" all="emails" failed="emails_failed" marks={marks} />}
          </section>}
        </div>
        {on && <Now shop={shop} />}
      </div>
    </div>
  )
}
