import { useEffect, useRef, useState } from 'react'
import { day } from '../api'
import type { Assessment, Pt } from '../types'
import { Icon } from './bits'

const N = 90
/** Distance to the edge in each direction from the centre, in mm. */
function radial(a: Assessment): number[] {
  const k = a.quality.marker!.px_per_mm,
    p = a.measurement!.polygon
  const c = p.reduce((s, q) => [s[0] + q[0] / p.length, s[1] + q[1] / p.length], [0, 0])
  const q = p.map((v): Pt => [(v[0] - c[0]) / k, (v[1] - c[1]) / k])
  // scale so the drawn ring has exactly the measured area, whichever method measured it
  const drawn =
    Math.abs(
      q.reduce((s, v, i) => {
        const n = q[(i + 1) % q.length]
        return s + v[0] * n[1] - n[0] * v[1]
      }, 0),
    ) / 200
  const fix = Math.sqrt(a.measurement!.area_cm2 / drawn)
  return Array.from({ length: N }, (_, i) => {
    const t = (i / N) * Math.PI * 2,
      dx = Math.cos(t),
      dy = Math.sin(t)
    let best = 0
    q.forEach((u, j) => {
      const v = q[(j + 1) % q.length],
        ex = v[0] - u[0],
        ey = v[1] - u[1],
        d = dx * ey - dy * ex
      if (Math.abs(d) < 1e-9) return
      const r = (u[0] * ey - u[1] * ex) / d,
        s = (u[0] * dy - u[1] * dx) / d
      if (r > 0 && s >= 0 && s <= 1) best = Math.max(best, r)
    })
    return best * fix
  })
}

/** Every visit as a ring, like the rings of a tree. Drag to rewind. Failed photos are left out. */
export function Rings({ visits, dark }: { visits: Assessment[]; dark?: boolean }) {
  const ok = visits.filter((a) => a.measurement && a.quality.marker && a.quality.grade !== 'C')
  const rad = useRef<number[][]>([])
  if (rad.current.length !== ok.length) rad.current = ok.map(radial)
  const [t, setT] = useState(ok.length - 1),
    [play, setPlay] = useState(false)
  useEffect(() => {
    if (!play) return
    let raf = 0,
      last = 0
    const step = (n: number) => {
      const dt = Math.min(0.05, (n - last) / 1000 || 0)
      last = n
      setT((v) => {
        const x = v + dt * 0.75
        if (x >= ok.length - 1) {
          setPlay(false)
          return ok.length - 1
        }
        return x
      })
      raf = requestAnimationFrame(step)
    }
    raf = requestAnimationFrame(step)
    return () => cancelAnimationFrame(raf)
  }, [play, ok.length])
  if (ok.length < 2) return <p className="small">Rings need two usable photos.</p>
  const i = Math.min(ok.length - 2, Math.floor(t)),
    f = t - i,
    r = rad.current,
    now = r[i].map((v, k) => v + (r[i + 1][k] - v) * f),
    R = Math.max(...r.flat()) * 1.16
  const d = (q: number[]) =>
    'M' +
    q
      .map((v, k) => `${(Math.cos((k / N) * Math.PI * 2) * v).toFixed(2)} ${(Math.sin((k / N) * Math.PI * 2) * v).toFixed(2)}`)
      .join('L') +
    'Z'
  const area = ok[i].measurement!.area_cm2 + (ok[i + 1].measurement!.area_cm2 - ok[i].measurement!.area_cm2) * f,
    near = Math.round(t)
  return (
    <div className={`rings ${dark ? 'on-dark' : ''}`}>
      <svg
        viewBox={`${-R} ${-R} ${2 * R} ${2 * R}`}
        role="img"
        aria-label={`Wound outline on ${ok.map((a) => `${day(a.taken_on)} ${a.measurement!.area_cm2.toFixed(1)} square centimetres`).join(', ')}`}
      >
        <defs>
          <radialGradient id="bed">
            <stop offset="0" stopColor="#6d1526" />
            <stop offset=".7" stopColor="#a92a35" />
            <stop offset="1" stopColor="#df5a4c" />
          </radialGradient>
        </defs>
        {r.map((q, k) => (
          <path key={k} d={d(q)} className="ring" style={{ fill: `rgba(240,140,118,${0.1 + 0.055 * k})` }} />
        ))}
        <path d={d(now)} fill="url(#bed)" stroke="#fff" strokeWidth={R / 90} />
        <g className="scale">
          <path d={`M${-R * 0.94} ${R * 0.93}h10`} strokeWidth={R / 70} />
          <text x={-R * 0.94 + 12} y={R * 0.95} fontSize={R / 13}>
            1 cm
          </text>
        </g>
      </svg>
      <div className="rings-bar">
        <button
          type="button"
          className="round"
          aria-label={play ? 'Pause' : 'Replay healing'}
          onClick={() => {
            if (!play && t >= ok.length - 1.01) setT(0)
            setPlay(!play)
          }}
        >
          <Icon name={play ? 'pause' : 'play'} />
        </button>
        <input
          type="range"
          min={0}
          max={ok.length - 1}
          step={0.01}
          value={t}
          aria-label="Visit"
          aria-valuetext={day(ok[near].taken_on)}
          onChange={(e) => {
            setPlay(false)
            setT(+e.target.value)
          }}
          style={{ '--p': `${(t / (ok.length - 1)) * 100}%` } as React.CSSProperties}
        />
        <output className="num">
          <b>{area.toFixed(1)} cm²</b>
          {day(ok[near].taken_on)}
        </output>
      </div>
      <p className="small">Outlines are lined up on their centres, so this shows size and shape, not which side moved.</p>
    </div>
  )
}
