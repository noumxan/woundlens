import { useEffect, useState } from 'react'
import { api } from '../api'

interface Row {
  at: string
  user: string
  action: string
  target: string
  detail: Record<string, unknown>
}

export default function Audit() {
  const [rows, setRows] = useState<Row[]>([])
  const [error, setError] = useState('')
  const [seal, setSeal] = useState<{ intact: boolean; checked: number; broken_at: number | null; head: string | null } | null>(
    null,
  )
  useEffect(() => {
    api<typeof seal>('/audit/verify').then(setSeal, () => {})
    api<Row[]>('/audit')
      .then(setRows)
      .catch((e) => setError(e.message))
  }, [])
  return (
    <>
      <header>
        <h1>
          Audit <em>log</em>
        </h1>
        <p className="notice">Latest 100 events</p>
      </header>
      {seal && (
        <p className={`seal ${seal.intact ? '' : 'broken'}`}>
          {seal.intact ? (
            <>
              <b>Untouched.</b> All {seal.checked} entries match their seals. Latest seal <code>{seal.head?.slice(0, 16)}</code>
            </>
          ) : (
            <>
              <b>Tampered with.</b> Entry {seal.broken_at} or one just before it was changed or removed.
            </>
          )}
        </p>
      )}
      <header hidden></header>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th scope="col">When</th>
              <th scope="col">Who</th>
              <th scope="col">What</th>
              <th scope="col">Where</th>
              <th scope="col">Detail</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i}>
                <td className="num">{new Date(r.at + (/Z|\+/.test(r.at) ? '' : 'Z')).toLocaleString('en-GB')}</td>
                <td>{r.user}</td>
                <td>{r.action.replaceAll('_', ' ')}</td>
                <td>{r.target}</td>
                <td className="small">
                  {Object.entries(r.detail)
                    .filter(([k]) => k !== 'sha256')
                    .map(([k, v]) => `${k.replaceAll('_', ' ')}: ${Array.isArray(v) ? v.join(', ') || 'none' : (v ?? 'none')}`)
                    .join('; ')}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  )
}
