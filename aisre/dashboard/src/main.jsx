import { StrictMode, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import './style.css'

const Logo = () => (
  <svg className="i" viewBox="0 0 16 16" aria-hidden="true">
    <path fillRule="evenodd" d="M2 0h12v16l-2-1.6-2 1.6-2-1.6L6 16l-2-1.6L2 16zm3 4v1.4h6V4zm0 3.5v1.4h6V7.5z" />
  </svg>
)

function Home({ signedIn }) {
  return (
    <div className="wrap">
      <section className="hero">
        <h1>No receipt, no claim.</h1>
        <p className="lead">When an online shop breaks, this AI finds out why. It measures first. Then every sentence links to the measurement behind it.</p>
        <p className="lead">It's still being built. {signedIn ? "You're signed in, but there's no case to start yet." : "There's no case to see yet."}</p>
      </section>
    </div>
  )
}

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

  useEffect(() => {
    const turn = () => setPage(location.hash)
    addEventListener('hashchange', turn)
    fetch('/api/passcode').then(answer => answer.json()).then(setSignedIn).catch(() => {})
    return () => removeEventListener('hashchange', turn)
  }, [])

  return (
    <>
      <header id="top">
        <a className="brand" href="#/"><Logo />AI SRE</a>
        <p className="who">{signedIn ? 'Signed in' : <>Visitor <a href="#/passcode">Enter passcode</a></>}</p>
      </header>
      <main>
        {page === '#/passcode'
          ? <Passcode onSignedIn={() => { setSignedIn(true); location.hash = '#/' }} />
          : <Home signedIn={signedIn} />}
      </main>
    </>
  )
}

createRoot(document.getElementById('root')).render(<StrictMode><App /></StrictMode>)
