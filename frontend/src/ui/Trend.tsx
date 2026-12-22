import { motion, useReducedMotion } from 'motion/react'
import type { Forecast } from '../types'
import { ease } from './bits'

export interface TrendPoint {
  label: string
  day: number
  area: number | null
  grade?: string
  comparable?: boolean
}

/** Area over time. In evidence mode, a point that failed a check is hollow and the line to it is dashed. */
export function Trend({
  points,
  evidence,
  height = 300,
  truth,
  onPick,
  picked,
  forecast,
}: {
  points: TrendPoint[]
  evidence: boolean
  height?: number
  truth?: number
  onPick?: (i: number) => void
  picked?: number
  forecast?: { f: Forecast; from: number } | null
}) {
  const still = useReducedMotion()
  const W = 720,
    H = height,
    L = 46,
    R = 26,
    T = 30,
    B = 40
  const real = points.flatMap((p) => (p.area === null ? [] : [p.area]))
  if (!real.length) return <p className="lead">No measured photos yet.</p>
  const max = Math.max(...real, truth ?? 0, ...(forecast?.f.high.map((v) => Math.min(v, Math.max(...real) * 1.5)) ?? [])) * 1.18,
    span = Math.max(
      1,
      Math.max(points[points.length - 1].day, forecast ? forecast.from + forecast.f.days.at(-1)! : 0) - points[0].day,
    )
  const x = (d: number) => (points.length === 1 ? W / 2 : L + 22 + ((d - points[0].day) / span) * (W - L - R - 22)),
    y = (a: number) => H - B - (a / max) * (H - T - B)
  const step = max > 12 ? 5 : max > 5 ? 2 : 1
  const ticks = Array.from({ length: Math.floor(max / step) + 1 }, (_, i) => i * step)
  const bad = (p: TrendPoint) => evidence && (p.grade === 'C' || p.comparable === false)
  const shown = points.map((p, i) => ({ ...p, i })).filter((p) => p.area !== null) as (TrendPoint & { area: number; i: number })[]
  const desc = shown
    .map((p) => `${p.label}: ${p.area.toFixed(1)} square centimetres${bad(p) ? ', low confidence' : ''}`)
    .join('. ')
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="trend" role="group" aria-label={`Wound area over time. ${desc}`}>
      {ticks.map((t) => (
        <g key={t}>
          <line x1={L} x2={W - R} y1={y(t)} y2={y(t)} stroke="var(--line)" />
          <text x={L - 12} y={y(t) + 5} textAnchor="end" className="axis">
            {t}
          </text>
        </g>
      ))}
      <text x={L - 12} y={16} textAnchor="start" className="axis">
        cm²
      </text>
      {forecast && (
        <motion.g initial={still ? false : { opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.8 }}>
          <path
            className="band"
            d={`M${forecast.f.days.map((d, i) => `${x(forecast.from + d)} ${y(Math.min(max, forecast.f.high[i]))}`).join('L')}L${forecast.f.days
              .map((d, i) => `${x(forecast.from + d)} ${y(Math.min(max, forecast.f.low[i]))}`)
              .reverse()
              .join('L')}Z`}
          />
          <path
            className="mid"
            d={`M${forecast.f.days.map((d, i) => `${x(forecast.from + d)} ${y(Math.min(max, forecast.f.mid[i]))}`).join('L')}`}
          />
          <text x={W - R} y={H - 10} textAnchor="end" className="axis">
            in 6 weeks
          </text>
        </motion.g>
      )}
      {shown.slice(1).map((p, k) => {
        const a = shown[k],
          low = bad(p) || bad(a)
        return (
          <motion.line
            key={p.i}
            x1={x(a.day)}
            x2={x(p.day)}
            animate={{ y1: y(a.area), y2: y(p.area) }}
            initial={false}
            transition={{ duration: 0.7, ease }}
            stroke={low ? 'var(--faint)' : 'var(--blue)'}
            strokeWidth={low ? 1.6 : 2.4}
            strokeDasharray={low ? '3 7' : undefined}
            strokeLinecap="round"
          />
        )
      })}
      {truth !== undefined && evidence && (
        <g>
          <line
            x1={x(points[points.length - 1].day) - 26}
            x2={x(points[points.length - 1].day) + 14}
            y1={y(truth)}
            y2={y(truth)}
            stroke="var(--ink)"
            strokeWidth="2"
          />
          <text x={x(points[points.length - 1].day) - 34} y={y(truth) + 5} textAnchor="end" className="point">
            true size {truth}
          </text>
        </g>
      )}
      {shown.map((p, k) => {
        const low = bad(p)
        const dot = (
          <motion.g
            initial={still ? false : { opacity: 0, scale: 0.4 }}
            whileInView={{ opacity: 1, scale: 1 }}
            viewport={{ once: true }}
            transition={{ delay: 0.12 * k, duration: 0.5, ease }}
            style={{ transformBox: 'fill-box', transformOrigin: 'center' }}
          >
            {picked === p.i && <circle cx={x(p.day)} cy={y(p.area)} r="14" fill="var(--blue-soft)" />}
            <circle
              cx={x(p.day)}
              cy={y(p.area)}
              r="6.5"
              fill={low ? '#fff' : 'var(--blue)'}
              stroke={low ? 'var(--red)' : '#fff'}
              strokeWidth="2.2"
              strokeDasharray={low ? '3 3' : undefined}
            />
            <text x={x(p.day)} y={y(p.area) - 18} textAnchor="middle" className={`point ${low ? 'low' : ''}`}>
              {p.area.toFixed(1)}
            </text>
          </motion.g>
        )
        return onPick ? (
          <g
            key={p.i}
            role="button"
            tabIndex={0}
            aria-label={`Show ${p.label}`}
            aria-pressed={picked === p.i}
            className="hit"
            onClick={() => onPick(p.i)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault()
                onPick(p.i)
              }
            }}
          >
            <circle cx={x(p.day)} cy={y(p.area)} r="24" fill="transparent" />
            {dot}
          </g>
        ) : (
          <g key={p.i}>{dot}</g>
        )
      })}
      {points.map((p, i) =>
        // the latest date always shows, others only where there is room
        i < points.length - 1 &&
        (x(points[points.length - 1].day) - x(p.day) < 74 || (i > 0 && x(p.day) - x(points[i - 1].day) < 66)) ? null : (
          <text
            key={i}
            x={x(p.day)}
            y={H - 10}
            textAnchor={
              !forecast && points.length > 1 && i === points.length - 1
                ? 'end'
                : i === 0 && points.length > 1
                  ? 'start'
                  : 'middle'
            }
            className="axis"
          >
            {p.label}
          </text>
        ),
      )}
    </svg>
  )
}

export const Spark = ({ areas, grades }: { areas: (number | null)[]; grades: string[] }) => {
  const v = areas.map((a, i) => ({ a, i, g: grades[i] })).filter((p) => p.a !== null) as { a: number; i: number; g: string }[]
  if (v.length < 2) return null
  const m = Math.max(...v.map((p) => p.a)),
    x = (i: number) => 6 + (i / (areas.length - 1)) * 108,
    y = (a: number) => 36 - (a / m) * 28
  return (
    <svg width="120" height="42" viewBox="0 0 120 42" aria-hidden="true">
      {v.slice(1).map((p, k) => (
        <line
          key={p.i}
          x1={x(v[k].i)}
          y1={y(v[k].a)}
          x2={x(p.i)}
          y2={y(p.a)}
          stroke={p.g === 'C' ? 'var(--faint)' : 'var(--blue)'}
          strokeWidth="1.8"
          strokeDasharray={p.g === 'C' ? '2 4' : undefined}
          strokeLinecap="round"
        />
      ))}
      {v.map((p) => (
        <circle
          key={p.i}
          cx={x(p.i)}
          cy={y(p.a)}
          r="3"
          fill={p.g === 'C' ? '#fff' : 'var(--blue)'}
          stroke={p.g === 'C' ? 'var(--red)' : 'none'}
          strokeWidth="1.5"
        />
      ))}
    </svg>
  )
}
