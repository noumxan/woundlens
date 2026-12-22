import { useCallback, useEffect, useRef, useState } from 'react'
import type { Assessment, Pt } from '../types'

const path = (p: Pt[]) => 'M' + p.map((q) => q.join(' ')).join('L') + 'Z'

/** The evidence drawn on top of a photo: marker, scale axes and wound boundary. */
export function Evidence({ a, label = true }: { a: Assessment; label?: boolean }) {
  const { width: w, height: h } = a.image
  const m = a.quality.marker,
    poly = a.measurement?.polygon
  const c = poly && [poly.reduce((s, p) => s + p[0], 0) / poly.length, Math.max(...poly.map((p) => p[1]))]
  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="evidence" aria-hidden="true">
      {poly && <path d={path(poly)} fill="rgba(16,170,176,.2)" stroke="#0a7f96" strokeWidth={w / 260} />}
      {poly
        ?.filter((_, i) => i % 3 === 0)
        .map((p, i) => (
          <circle key={i} cx={p[0]} cy={p[1]} r={w / 240} fill="#fff" stroke="#0a7f96" strokeWidth={w / 600} />
        ))}
      {m && <path d={path(m.corners)} fill="none" stroke="#0a7f96" strokeWidth={w / 260} />}
      {m && label && (
        <g fontFamily="Atkinson Hyperlegible Next Variable, sans-serif" fontWeight="500" fontSize={w / 38}>
          <rect
            x={m.corners[0][0] - w * 0.012}
            y={m.corners[2][1] + h * 0.045}
            width={w * 0.15}
            height={h * 0.052}
            rx={h * 0.026}
            fill="#0a7f96"
          />
          <text x={m.corners[0][0] + w * 0.012} y={m.corners[2][1] + h * 0.082} fill="#fff">
            20.0 mm
          </text>
        </g>
      )}
      {c && label && (
        <g fontFamily="Atkinson Hyperlegible Next Variable, sans-serif" fontWeight="500" fontSize={w / 34}>
          <rect x={c[0] - w * 0.075} y={c[1] + h * 0.03} width={w * 0.15} height={h * 0.06} rx={h * 0.03} fill="#0a7f96" />
          <text x={c[0]} y={c[1] + h * 0.072} fill="#fff" textAnchor="middle">
            {a.measurement!.area_cm2.toFixed(1)} cm²
          </text>
        </g>
      )}
    </svg>
  )
}

/** A photo with a draggable lens. Outside you see the picture, inside you see what the software sees. */
export function Lens({ a, alt }: { a: Assessment; alt: string }) {
  const box = useRef<HTMLDivElement>(null)
  const [pos, setPos] = useState<[number, number]>([0.36, 0.42])
  const [touched, setTouched] = useState(false)
  const target = useRef(pos),
    cur = useRef(pos),
    raf = useRef(0)
  const run = useCallback(() => {
    cancelAnimationFrame(raf.current)
    const step = () => {
      const [x, y] = cur.current,
        [tx, ty] = target.current
      cur.current = [x + (tx - x) * 0.2, y + (ty - y) * 0.2]
      setPos(cur.current)
      if (Math.hypot(tx - cur.current[0], ty - cur.current[1]) > 0.0008) raf.current = requestAnimationFrame(step)
    }
    raf.current = requestAnimationFrame(step)
  }, [])
  const to = (x: number, y: number) => {
    target.current = [Math.min(0.96, Math.max(0.04, x)), Math.min(0.94, Math.max(0.06, y))]
    run()
  }
  useEffect(() => {
    if (touched || matchMedia('(prefers-reduced-motion: reduce)').matches) return
    const t0 = performance.now()
    const id = setInterval(() => {
      const t = (performance.now() - t0) / 1000
      to(0.56 + 0.2 * Math.sin(t * 0.62), 0.42 + 0.1 * Math.sin(t * 1.05))
    }, 60)
    return () => clearInterval(id)
  }, [touched]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => () => cancelAnimationFrame(raf.current), [])
  const drag = (e: React.PointerEvent) => {
    if (e.type === 'pointermove' && e.pointerType !== 'mouse' && !e.currentTarget.hasPointerCapture(e.pointerId)) return
    if (e.type === 'pointerdown') e.currentTarget.setPointerCapture(e.pointerId)
    const r = box.current!.getBoundingClientRect()
    setTouched(true)
    to((e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height)
  }
  const key = (e: React.KeyboardEvent) => {
    const d = { ArrowLeft: [-0.05, 0], ArrowRight: [0.05, 0], ArrowUp: [0, -0.05], ArrowDown: [0, 0.05] }[e.key]
    if (d) {
      e.preventDefault()
      setTouched(true)
      to(target.current[0] + d[0], target.current[1] + d[1])
    }
  }
  const at = `${pos[0] * 100}% ${pos[1] * 100}%`
  return (
    <div ref={box} className="lens" onPointerDown={drag} onPointerMove={drag}>
      <img src={a.image.url} alt={alt} draggable={false} />
      <div className="lens-in" style={{ clipPath: `circle(var(--r) at ${at})` }}>
        <img src={a.image.url} alt="" draggable={false} style={{ transformOrigin: at }} />
        <Evidence a={a} />
      </div>
      <div
        className="lens-ring"
        role="slider"
        tabIndex={0}
        aria-label="Lens. Use the arrow keys to move it over the photo and show the measurement."
        aria-valuenow={Math.round(pos[0] * 100)}
        style={{ left: `${pos[0] * 100}%`, top: `${pos[1] * 100}%` }}
        onKeyDown={key}
      />
    </div>
  )
}
