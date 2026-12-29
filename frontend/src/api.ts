import { demo } from './demo/adapter'
import type { User } from './types'

export const DEMO = import.meta.env.MODE === 'demo'
const KEY = 'woundlens-token'

function read(): string | null {
  try {
    return sessionStorage.getItem(KEY)
  } catch {
    return null
  }
}
let token = read()

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message)
  }
}

export async function api<T>(path: string, init: RequestInit & { json?: unknown; text?: boolean } = {}): Promise<T> {
  if (DEMO) return demo(path, init) as Promise<T>
  const headers = new Headers(init.headers)
  if (token) headers.set('Authorization', `Bearer ${token}`)
  if (init.json !== undefined) headers.set('Content-Type', 'application/json')
  let r: Response
  try {
    r = await fetch(`/api${path}`, { ...init, headers, body: init.json !== undefined ? JSON.stringify(init.json) : init.body })
  } catch {
    throw new ApiError(0, 'Cannot reach the server. Check your connection and try again.')
  }
  if (r.status === 401 && token && !/^\/auth\/(login|demo)/.test(path)) {
    signOut()
    if (!location.hash.startsWith('#/test')) location.hash = '#/login'
  }
  if (!r.ok) {
    const d = (await r.json().catch(() => null))?.detail
    throw new ApiError(
      r.status,
      typeof d === 'string' ? d : Array.isArray(d) ? d.map((x) => x.msg).join(' ') : 'Something went wrong. Try again.',
    )
  }
  return (init.text ? r.text() : r.json()) as Promise<T>
}

type SignedIn = { access_token: string; user: User }

export const signIn = async (email: string, password: string) =>
  keep(await api<SignedIn>('/auth/login', { method: 'POST', body: new URLSearchParams({ username: email, password }) }))

/** Opens a private workspace of fictional patients. It deletes itself after a day. */
export const startDemo = async (role: User['role'] = 'nurse') =>
  keep(await api<SignedIn>(`/auth/demo?role=${role}`, { method: 'POST' }))

export const signedIn = () => !!token

export let inDemo = false

function keep(r: SignedIn): User {
  inDemo = !!r.user.workspace?.demo
  token = r.access_token
  try {
    sessionStorage.setItem(KEY, token)
  } catch {
    /* private window: stay signed in for this page only */
  }
  return r.user
}

export function signOut() {
  // also ends the session on the server, so a copied token stops working
  if (token && !DEMO)
    fetch('/api/auth/logout', { method: 'POST', headers: { Authorization: `Bearer ${token}` }, keepalive: true }).catch(() => {})
  token = null
  try {
    sessionStorage.removeItem(KEY)
  } catch {
    /* nothing stored */
  }
}

export const day = (iso: string) => new Date(iso + 'T12:00').toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })
export const pct = (x: number) => `${x > 0 ? '+' : x < 0 ? '−' : ''}${Math.abs(Math.round(x * 100))}%`
