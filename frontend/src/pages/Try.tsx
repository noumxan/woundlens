import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, DEMO, startDemo } from '../api'
import { Logo } from '../ui/bits'
import { Tissue } from '../ui/Tissue'

/** One tap from the landing page to a real visit: makes a private workspace, then opens the first patient. */
export default function Try() {
  const nav = useNavigate()
  const [error, setError] = useState('')
  const started = useRef(false)
  useEffect(() => {
    if (started.current) return
    started.current = true
    const go = async () => {
      if (DEMO) return nav('/visit/1', { replace: true })
      await startDemo()
      const patients = await api<{ episodes: { id: number }[] }[]>('/patients')
      nav(`/visit/${patients[0].episodes[0].id}`, { replace: true })
    }
    go().catch((e: Error) => setError(e.message))
  }, [nav])
  return (
    <main className="login">
      <Tissue centre={[0.76, 0.5]} calm />
      <div className="card" role="status">
        <Logo />
        <h1>{error ? 'That did not work' : 'Opening your clinic'}</h1>
        <p>{error || 'Setting up five fictional patients. Only you can see this copy, and it deletes itself after a day.'}</p>
        {error && (
          <Link className="btn primary wide" to="/login">
            Go to sign in
          </Link>
        )}
      </div>
    </main>
  )
}
