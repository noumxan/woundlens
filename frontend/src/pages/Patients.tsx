import { motion } from 'motion/react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, day } from '../api'
import type { EpisodeRow, PatientRow } from '../types'
import { ease, Grade, Icon } from '../ui/bits'
import { HEAD } from '../ui/Safety'
import { Spark } from '../ui/Trend'

const RANK = { emergency: 0, urgent: 1, complete: 2, review: 3, none: 5 }

export default function Patients() {
  const [rows, setRows] = useState<PatientRow[] | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    api<PatientRow[]>('/patients')
      .then(setRows)
      .catch((e) => setError(e.message))
  }, [])
  const urgent = (e: EpisodeRow) => e.care.some((c) => c.level === 'urgent')
  const list = (rows ?? [])
    .flatMap((p) => p.episodes.map((e) => ({ p, e })))
    .sort(
      (a, b) =>
        RANK[a.e.safety] - RANK[b.e.safety] ||
        +urgent(b.e) - +urgent(a.e) ||
        b.e.raised - a.e.raised ||
        b.e.low_confidence - a.e.low_confidence,
    )
  const late = (e: EpisodeRow) => !!e.next_dressing && e.next_dressing < new Date().toLocaleDateString('en-CA')
  const need = list.filter(({ e }) => e.safety !== 'none' || e.raised || e.care.length).length
  return (
    <>
      <header>
        <h1>
          {rows ? (
            need ? (
              <>
                {need} need a <em>look.</em>
              </>
            ) : (
              <>
                All <em>quiet.</em>
              </>
            )
          ) : (
            'Patients'
          )}
        </h1>
        <p className="notice">Fictional records. Most urgent first.</p>
      </header>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <ul className="patients">
        {list.map(({ p, e }, i) => (
          <motion.li
            key={e.id}
            initial={{ opacity: 0, y: 14 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: i * 0.05, duration: 0.5, ease }}
          >
            <Link to={`/episode/${e.id}`}>
              <div className="p-name">
                <b>{p.name}</b>
                <span className="small">
                  {e.site}, {p.code}
                </span>
              </div>
              <Spark areas={e.areas} grades={e.grades} />
              <div className="p-last">
                <span className="small">{e.last_on ? `Seen ${day(e.last_on)}` : 'Not seen yet'}</span>
                {e.last_grade && <Grade g={e.last_grade} />}
                {e.next_dressing && (
                  <span className={`small p-due ${late(e) ? 'late' : ''}`}>
                    Dressing {late(e) ? 'was due' : 'due'} {day(e.next_dressing)}
                  </span>
                )}
              </div>
              <div className="p-flag">
                {e.safety === 'none' && urgent(e) ? (
                  <span className="status urgent">{e.care.find((c) => c.level === 'urgent')!.title}</span>
                ) : e.safety !== 'none' ? (
                  <span className={`status ${e.safety}`}>{HEAD[e.safety]}</span>
                ) : e.raised + e.care.length ? (
                  <span className="status review">
                    {e.raised + e.care.length === 1 ? '1 thing to review' : `${e.raised + e.care.length} things to review`}
                  </span>
                ) : e.low_confidence ? (
                  <span className="status weak">Retake the photo</span>
                ) : (
                  <span className="status">On track</span>
                )}
              </div>
              <Icon name="arrow" />
            </Link>
          </motion.li>
        ))}
      </ul>
    </>
  )
}
