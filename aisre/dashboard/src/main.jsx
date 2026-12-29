import { StrictMode, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { CasePage } from './case.jsx'
import { Cases } from './cases.jsx'
import { Home } from './home.jsx'
import { Scoreboard } from './scoreboard.jsx'
import { ShopPage } from './shop.jsx'
import './style.css'

const Logo = () => (
  <svg className="i" viewBox="0 0 16 16" aria-hidden="true">
    <path fillRule="evenodd" d="M2 0h12v16l-2-1.6-2 1.6-2-1.6L6 16l-2-1.6L2 16zm3 4v1.4h6V4zm0 3.5v1.4h6V7.5z" />
  </svg>
)

function Passcode({ onSignedIn }) {
  const [problem, setProblem] = useState('')
  const [busy, setBusy] = useState(false)

  async function enter(event) {
    event.preventDefault()
    const code = new FormData(event.currentTarget).get('code')
    setBusy(true)
    setProblem('')
    try {
      const answer = await fetch('/api/passcode', { method: 'POST', body: code })
      if (answer.ok) return onSignedIn()
      setProblem(answer.status === 401 ? 'Wrong passcode' : "The server doesn't answer. Try again in a moment.")
    } catch {
      setProblem("The server doesn't answer. Try again in a moment.")
    }
    setBusy(false)
  }

  return (
    <div className="wrap">
      <div className="sheet narrow">
        <h1>Passcode</h1>
        <form onSubmit={enter}>
          <label htmlFor="code">You need it to start a live case.</label>
          <input className="field" id="code" name="code" type="password" autoComplete="off" autoFocus
            aria-invalid={!!problem} aria-describedby={problem ? 'problem' : undefined} />
          {problem && <p className="error-text" id="problem" role="alert">{problem}</p>}
          <button className="button" disabled={busy}>Go in</button>
        </form>
      </div>
    </div>
  )
}

function App() {
  const [page, setPage] = useState(location.hash)
  const [signedIn, setSignedIn] = useState(false)
  const [round, setRound] = useState(0)

  useEffect(() => {
    const turn = () => { setPage(location.hash); scrollTo(0, 0) }
    addEventListener('hashchange', turn)
    fetch('/api/passcode').then(answer => answer.json()).then(setSignedIn).catch(() => {})
    return () => removeEventListener('hashchange', turn)
  }, [])

  const number = page.match(/^#\/cases\/(\d{1,9}|INC-\d{3})(\/watch)?$/)
  const watch = () => { setRound(n => n + 1); location.hash = `#/cases/${number[1]}/watch`; scrollTo(0, 0) }
  const signedOut = () => { setSignedIn(false); location.hash = '#/passcode' }
  return (
    <>
      <header id="top">
        <a className="brand" href="#/"><Logo />AI SRE</a>
        <nav aria-label="Main"><a href="#/cases" aria-current={page === '#/cases' ? 'page' : undefined}>Cases</a><a href="#/scoreboard" aria-current={page === '#/scoreboard' ? 'page' : undefined}>Scoreboard</a><a href="#/shop" aria-current={page === '#/shop' ? 'page' : undefined}>Break the shop</a></nav>
        <p className="who">{signedIn ? 'Signed in' : <>Visitor <a href="#/passcode">Enter passcode</a></>}</p>
      </header>
      <main>
        {page === '#/passcode'
          ? <Passcode onSignedIn={() => { setSignedIn(true); location.hash = '#/cases' }} />
          : page === '#/cases' ? <Cases signedIn={signedIn} onSignedOut={signedOut} />
          : page === '#/scoreboard' ? <Scoreboard />
          : page === '#/shop' ? <ShopPage signedIn={signedIn} onSignedOut={signedOut} />
          : number ? <CasePage key={`${page} ${round}`} number={number[1]} replay={!!number[2]} signedIn={signedIn} onSignedOut={signedOut} onWatchAgain={watch} />
          : <Home />}
      </main>
    </>
  )
}

createRoot(document.getElementById('root')).render(<StrictMode><App /></StrictMode>)
