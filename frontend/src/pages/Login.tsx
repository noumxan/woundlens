import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { signIn, startDemo } from '../api'
import type { User } from '../types'
import { Icon, Logo } from '../ui/bits'
import { Tissue } from '../ui/Tissue'

const FOCUS: [number, number] = [0.76, 0.5]

export default function Login() {
  const nav = useNavigate()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const enter = async (role: User['role']) => {
    setBusy(true)
    setError('')
    try {
      await startDemo(role)
      nav(role === 'admin' ? '/audit' : '/patients')
    } catch (x) {
      setError((x as Error).message)
      setBusy(false)
    }
  }
  const submit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const f = new FormData(e.currentTarget)
    setBusy(true)
    setError('')
    try {
      await signIn(String(f.get('email')), String(f.get('password')))
      nav('/patients')
    } catch (x) {
      setError((x as Error).message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <main className="login">
      <Tissue centre={FOCUS} calm />
      <form onSubmit={submit}>
        <Logo />
        <h1>Sign in</h1>
        <label className="field">
          <span>Email</span>
          <input className="input" name="email" type="email" autoComplete="username" required />
        </label>
        <label className="field">
          <span>Password</span>
          <input className="input" name="password" type="password" autoComplete="current-password" required />
        </label>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        <button className="btn primary wide" disabled={busy}>
          {busy ? 'Signing in' : 'Sign in'}
          <Icon name="arrow" />
        </button>
        <div className="try">
          <p>No account? Open a private copy with fictional patients.</p>
          <div className="chips">
            {(['nurse', 'specialist', 'admin'] as const).map((r) => (
              <button key={r} type="button" className="chip" disabled={busy} onClick={() => enter(r)}>
                {r[0].toUpperCase() + r.slice(1)}
              </button>
            ))}
          </div>
        </div>
      </form>
    </main>
  )
}
