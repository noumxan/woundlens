import { motion } from 'motion/react'
import { useState } from 'react'
import five from '../demo/five.json'
import { data } from '../demo/data'

const INK = ['#0a5f7d', '#b83a2b', '#855008', '#0f5a53', '#5b3f8c']
const d = (p: number[][]) => `M${p.map((q) => q.join(' ')).join('L')}Z`

/** Five clinicians' real outlines of one wound. Only the lines are shown, never the photo. */
export function Five() {
  const [pick, setPick] = useState<number | null>(null)
  const e = data.models.expert?.same_wound_same_day
  return (
    <div className="split five">
      <svg
        viewBox={`-16 -16 ${five.w + 32} ${five.h + 32}`}
        role="img"
        aria-label={`Five outlines of the same wound. Their sizes run from ${Math.min(...five.outlines.map((o) => o.area))} to ${Math.max(...five.outlines.map((o) => o.area))}, where the middle one is 100.`}
      >
        {five.outlines.map((o, i) => (
          <motion.path
            key={i}
            d={d(o.p)}
            fill={INK[i]}
            stroke={INK[i]}
            strokeWidth={4}
            strokeLinejoin="round"
            initial={{ pathLength: 0, fillOpacity: 0 }}
            whileInView={{ pathLength: 1 }}
            viewport={{ once: true, amount: 0.4 }}
            animate={{ fillOpacity: pick === i ? 0.2 : 0, strokeOpacity: pick === null || pick === i ? 1 : 0.2 }}
            transition={{ pathLength: { duration: 1.5, delay: 0.35 * i, ease: 'easeInOut' }, default: { duration: 0.25 } }}
          />
        ))}
      </svg>
      <div>
        <div className="five-pick">
          {five.outlines.map((o, i) => (
            <button
              key={i}
              type="button"
              aria-pressed={pick === i}
              style={{ color: INK[i] }}
              onClick={() => setPick(pick === i ? null : i)}
            >
              <span className="num">{o.area}</span>
              <small>Clinician {i + 1}</small>
            </button>
          ))}
        </div>
        <p className="small">Wound size, where the middle answer is 100.</p>
        {e && (
          <p className="lead strong">
            Across {data.models.expert.photos} photos, two clinicians looking at the same one differed by more than 10%{' '}
            <em>{Math.round(e.share_over_10_percent * 100)}%</em> of the time.
          </p>
        )}
        <p className="small">
          So WoundLens compares two visits through one pair of eyes: the same nurse, or the same model. If it can’t, it asks for a
          bigger change before it says anything. Outlines from LUTSeg, CC BY 4.0.
        </p>
      </div>
    </div>
  )
}
