import { useEffect, useState } from 'react'
import { Navigate, NavLink, Outlet, useNavigate } from 'react-router-dom'
import { api, ApiError, DEMO, signOut } from '../api'
import type { User } from '../types'
import { Logo } from './bits'

export function Shell() {
  const [user, setUser] = useState<User | null>(null)
  const [state, setState] = useState<'loading' | 'in' | 'out' | string>('loading')
  const nav = useNavigate()
  useEffect(() => {
    api<User>('/auth/me')
      .then((u) => {
        setUser(u)
        setState('in')
      })
      .catch((e: ApiError) => setState(e.status === 401 ? 'out' : e.message))
  }, [])
  if (state === 'out') return <Navigate to="/login" replace />
  return (
    <div className="app">
      <header className="bar">
        <Logo />
        <nav aria-label="Main">
          <NavLink to="/patients">Patients</NavLink>
          <NavLink to="/lab">Model lab</NavLink>
          {user?.role === 'admin' && <NavLink to="/audit">Audit log</NavLink>}
        </nav>
        {user && (
          <span className="who small">
            {DEMO ? 'Demo, fictional data' : user.workspace?.demo ? `${user.name}, demo` : user.name}
          </span>
        )}
        {!DEMO && user && (
          <button
            className="small"
            onClick={() => {
              signOut()
              nav('/login')
            }}
          >
            Sign out
          </button>
        )}
      </header>
      <main className="page">
        {state === 'in' ? (
          <Outlet context={user} />
        ) : state === 'loading' ? null : (
          <p className="error" role="alert">
            {state}
          </p>
        )}
      </main>
    </div>
  )
}
