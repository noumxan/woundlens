import { motion } from 'motion/react'
import { useRef, useState } from 'react'
import type { Pt } from '../types'
import { Icon } from './bits'

const dist = (p: Pt, a: Pt, b: Pt) => {
  const dx = b[0] - a[0],
    dy = b[1] - a[1],
    l = dx * dx + dy * dy
  const t = l ? Math.max(0, Math.min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / l)) : 0
  return Math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)
}

/** Ramer-Douglas-Peucker: keeps the shape of a hand-drawn line with far fewer points. */
export function simplify(p: Pt[], tol: number): Pt[] {
  if (p.length < 3) return p
  let far = 0,
    best = 0
  for (let i = 1; i < p.length - 1; i++) {
    const d = dist(p[i], p[0], p[p.length - 1])
    if (d > best) {
      best = d
      far = i
    }
  }
  return best > tol
    ? [...simplify(p.slice(0, far + 1), tol).slice(0, -1), ...simplify(p.slice(far), tol)]
    : [p[0], p[p.length - 1]]
}

export function Tracer({
  src,
  width,
  height,
  value,
  onChange,
  suggestion,
  trusted,
  marker,
  onTap,
}: {
  src: string
  width: number
  height: number
  value: Pt[]
  onChange: (p: Pt[], how: 'draw' | 'edit' | 'model') => void
  suggestion: Pt[] | null
  trusted: boolean
  marker?: Pt[]
  /** Asks for an outline of whatever is under this point. */
  onTap?: (p: Pt) => Promise<void>
}) {
  const [tap, setTap] = useState<Pt | null>(null)
  const svg = useRef<SVGSVGElement>(null)
  const [draw, setDraw] = useState<Pt[] | null>(null)
  const [grab, setGrab] = useState<number | null>(null)
  // a new outline draws itself in; dragging a point does not restart that
  const born = value.length > 2 ? 'outline' : 'none'
  const undo = useRef<Pt[][]>([])
  const at = (e: React.PointerEvent): Pt => {
    const q = new DOMPoint(e.clientX, e.clientY).matrixTransform(svg.current!.getScreenCTM()!.inverse())
    return [Math.max(0, Math.min(width, q.x)), Math.max(0, Math.min(height, q.y))]
  }
  const keep = () => {
    undo.current.push(value)
  }
  const down = (e: React.PointerEvent) => {
    e.preventDefault()
    svg.current!.setPointerCapture(e.pointerId)
    const p = at(e),
      i = value.findIndex((q) => Math.hypot(q[0] - p[0], q[1] - p[1]) < width * 0.022)
    keep()
    if (i >= 0) return setGrab(i)
    const edge = value.findIndex((q, k) => dist(p, q, value[(k + 1) % value.length]) < width * 0.012)
    if (value.length > 2 && edge >= 0) {
      onChange([...value.slice(0, edge + 1), p, ...value.slice(edge + 1)], 'edit')
      return setGrab(edge + 1)
    }
    setDraw([p])
  }
  const move = (e: React.PointerEvent) => {
    if (grab !== null)
      onChange(
        value.map((q, i) => (i === grab ? at(e) : q)),
        'edit',
      )
    else if (draw) setDraw([...draw, at(e)])
  }
  const up = () => {
    if (draw) {
      const p = simplify(
        [...draw, draw[0]].filter((q, i, l) => !i || Math.hypot(q[0] - l[i - 1][0], q[1] - l[i - 1][1]) > 1),
        width * 0.0035,
      ).slice(0, -1)
      if (p.length > 4)
        onChange(
          p.map((q) => [Math.round(q[0] * 10) / 10, Math.round(q[1] * 10) / 10]),
          'draw',
        )
      else {
        undo.current.pop()
        if (onTap && !tap && value.length < 3) {
          setTap(draw[0])
          onTap(draw[0]).finally(() => setTap(null))
        }
      }
    }
    setDraw(null)
    setGrab(null)
  }
  const nudge = (i: number) => (e: React.KeyboardEvent) => {
    const s = width * (e.shiftKey ? 0.02 : 0.005),
      d = { ArrowLeft: [-s, 0], ArrowRight: [s, 0], ArrowUp: [0, -s], ArrowDown: [0, s] }[e.key]
    if (d) {
      e.preventDefault()
      onChange(
        value.map((q, k) => (k === i ? [q[0] + d[0], q[1] + d[1]] : q)),
        'edit',
      )
    }
    if ((e.key === 'Delete' || e.key === 'Backspace') && value.length > 3) {
      e.preventDefault()
      keep()
      onChange(
        value.filter((_, k) => k !== i),
        'edit',
      )
    }
  }
  const d = (p: Pt[]) => p.map((q) => q.join(',')).join(' ')
  return (
    <div className="tracer">
      <svg
        ref={svg}
        style={{ width: `min(100%, calc(58vh * ${(width / height).toFixed(3)}))` }}
        viewBox={`0 0 ${width} ${height}`}
        onPointerDown={down}
        onPointerMove={move}
        onPointerUp={up}
        onPointerCancel={up}
        role="group"
        aria-label="Wound photo. Tap the wound, draw around it, or move points with the arrow keys."
      >
        <image href={src} width={width} height={height} />
        {marker && (
          <polygon
            points={d(marker)}
            fill="none"
            stroke="#0a7f96"
            strokeWidth={width / 330}
            strokeDasharray={`${width / 90} ${width / 120}`}
          />
        )}
        {value.length > 2 && (
          <>
            <path
              d={`M0 0H${width}V${height}H0ZM${value.map((q) => q.join(' ')).join('L')}Z`}
              fillRule="evenodd"
              fill="rgba(20,23,31,.42)"
            />
            <polygon points={d(value)} fill="rgba(16,170,176,.12)" stroke="#fff" strokeWidth={width / 190} />
            <motion.polygon
              key={born}
              points={d(value)}
              fill="none"
              stroke="#0a7f96"
              strokeWidth={width / 360}
              initial={{ pathLength: 0 }}
              animate={{ pathLength: 1 }}
              transition={{ duration: 0.9, ease: 'easeOut' }}
            />
          </>
        )}
        {tap &&
          [0, 0.45, 0.9].map((delay) => (
            <motion.circle
              key={delay}
              cx={tap[0]}
              cy={tap[1]}
              fill="none"
              stroke="#fff"
              strokeWidth={width / 260}
              initial={{ r: width / 90, opacity: 0.95 }}
              animate={{ r: width / 7, opacity: 0 }}
              transition={{ duration: 1.35, delay, repeat: Infinity, ease: 'easeOut' }}
            />
          ))}
        {draw && <polyline points={d(draw)} fill="none" stroke="#0a7f96" strokeWidth={width / 230} strokeLinejoin="round" />}
        {!draw &&
          value.map((q, i) => (
            <circle
              key={i}
              cx={q[0]}
              cy={q[1]}
              r={width / (grab === i ? 75 : 130)}
              fill="#fff"
              stroke="#0a7f96"
              strokeWidth={width / 420}
              tabIndex={0}
              role="button"
              aria-label={`Point ${i + 1} of ${value.length}`}
              onKeyDown={nudge(i)}
            />
          ))}
      </svg>
      <div className="tracer-tools">
        {suggestion && (
          <button
            type="button"
            className="btn sm ghost"
            onClick={() => {
              keep()
              onChange(suggestion, 'model')
            }}
          >
            {trusted ? 'Use the model outline' : 'Try the model outline (unsure)'}
          </button>
        )}
        <button
          type="button"
          className="btn sm ghost"
          disabled={!undo.current.length}
          onClick={() => {
            const p = undo.current.pop()
            if (p) onChange(p, 'edit')
          }}
        >
          <Icon name="undo" size={17} />
          Undo
        </button>
      </div>
    </div>
  )
}
