import { motion } from 'motion/react'
import type { Change } from '../types'
import { ease } from './bits'

/** Quantile of the standard normal (Acklam's approximation, good to about 1e-9 in the middle). */
function z(p: number): number {
  const a = [-39.69683028665376, 220.9460984245205, -275.9285104469687, 138.357751867269, -30.66479806614716, 2.506628277459239],
    b = [-54.47609879822406, 161.5858368580409, -155.6989798598866, 66.80131188771972, -13.28068155288572]
  const q = p - 0.5,
    r = q * q
  if (Math.abs(q) <= 0.47575)
    return (
      ((((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q) /
      (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1)
    )
  const s = Math.sqrt(-2 * Math.log(Math.min(p, 1 - p)))
  return Math.sign(q) * (s - (2.30753 + 0.27061 * s) / (1 + 0.99229 * s + 0.04481 * s * s))
}
export const phi = (x: number) => {
  const t = 1 / (1 + 0.2316419 * Math.abs(x)),
    d = 0.3989423 * Math.exp((-x * x) / 2),
    p = d * t * (0.3193815 + t * (-0.3565638 + t * (1.781478 + t * (-1.821256 + t * 1.330274))))
  return x > 0 ? 1 - p : p
}

/** Forty plausible sizes for each visit, one dot each. Where the piles overlap, the change may not be real. */
export function DotPiles({ a, b, sd, labels }: { a: number; b: number; sd: number; labels: [string, string] }) {
  const n = 40,
    W = 640,
    H = 420,
    lo = 3.4,
    hi = 11.2,
    bin = 0.24,
    r = 9.6
  const x = (v: number) => 26 + ((v - lo) / (hi - lo)) * (W - 52)
  const pile = (m: number) => {
    const c: Record<number, number> = {}
    return Array.from({ length: n }, (_, i) => {
      const k = Math.round((m + z((i + 0.5) / n) * m * sd) / bin)
      c[k] = (c[k] ?? 0) + 1
      return [x(k * bin), c[k]] as const
    })
  }
  return (
    <svg
      viewBox={`0 0 ${W} ${H}`}
      className="piles"
      role="img"
      aria-label={`${labels[0]} about ${a.toFixed(1)}, ${labels[1]} about ${b.toFixed(1)} square centimetres`}
    >
      {(
        [
          [a, 1, 'before'],
          [b, -1, 'after'],
        ] as const
      ).map(([m, side, cls]) => (
        <g key={cls} className={cls}>
          {pile(m).map(([px, k], i) => (
            <motion.circle
              key={i}
              r={r}
              initial={false}
              animate={{ cx: px, cy: 206 - side * (k * r * 2.02 - r + 13) }}
              transition={{ duration: 0.5, delay: i * 0.004, ease }}
            />
          ))}
        </g>
      ))}
      <line x1="14" x2={W - 14} y1="206" y2="206" className="floor" />
      <text x="14" y="24">
        {labels[0]}
      </text>
      <text x="14" y={H - 10}>
        {labels[1]}
      </text>
    </svg>
  )
}

export function ChangeCard({ c, since }: { c: Change; since: string }) {
  const sure = Math.round((c.verdict === 'larger' ? 1 - c.p_smaller : c.p_smaller) * 100),
    pc = (v: number) => `${v > 0 ? '+' : v < 0 ? '−' : ''}${Math.abs(Math.round(v * 100))}%`
  return (
    <div className={`change ${c.verdict}`}>
      <p className="change-n">
        {c.verdict === 'uncertain' ? 'Too close to call' : `${sure > 99 ? 'Over 99' : sure}% sure it’s ${c.verdict}`}
      </p>
      <p className="small">
        {c.verdict === 'uncertain' ? 'The change is within measurement error' : `Since ${since}`}. Likely {pc(c.low)} to{' '}
        {pc(c.high)}.
      </p>
      {c.basis === 'different_people' && (
        <p className="small">
          Two people traced these, so only a big change can be trusted. The same nurse or the model gives a surer answer.
        </p>
      )}
      {c.basis === 'same_model' && <p className="small">The model outlined both photos, so they are judged the same way.</p>}
      {c.edge_mm_per_week !== null && c.verdict !== 'uncertain' && (
        <p className="small">
          Edge moving {c.edge_mm_per_week >= 0 ? 'in' : 'out'} {Math.abs(c.edge_mm_per_week).toFixed(1)} mm a week.
        </p>
      )}
    </div>
  )
}
