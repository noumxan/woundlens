import { useRef, useState } from 'react'
import { day } from '../api'
import type { Assessment, Pt } from '../types'
import { Evidence } from './Lens'

/** Before and after with a slider. Both photos are scaled so 1 mm is the same size, using the marker. */
export function Compare({ a, b, outline }: { a: Assessment; b: Assessment; outline: boolean }) {
  const [x, setX] = useState(50)
  const box = useRef<HTMLDivElement>(null)
  const fit = (s: Assessment) => {
    const { width: w, height: h } = s.image,
      ref = Math.max(a.quality.marker?.px_per_mm ?? 1, b.quality.marker?.px_per_mm ?? 1)
    const k = s.quality.marker ? ref / s.quality.marker.px_per_mm : 1
    const poly: Pt[] = s.measurement?.polygon ?? [[w / 2, h / 2]]
    const cx = poly.reduce((t, p) => t + p[0], 0) / poly.length / w,
      cy = poly.reduce((t, p) => t + p[1], 0) / poly.length / h
    // keep the photo covering the frame while bringing the wound towards the middle
    const pull = (c: number) => Math.max(-(k * 1.25 - 1) / 2, Math.min((k * 1.25 - 1) / 2, (0.5 - c) * k * 1.25))
    return { transform: `translate(${pull(cx) * 100}%, ${pull(cy) * 100}%) scale(${k * 1.25})` }
  }
  const drag = (e: React.PointerEvent) => {
    if (e.type === 'pointerdown') e.currentTarget.setPointerCapture(e.pointerId)
    else if (!e.currentTarget.hasPointerCapture(e.pointerId)) return
    const r = box.current!.getBoundingClientRect()
    setX(Math.max(0, Math.min(100, ((e.clientX - r.left) / r.width) * 100)))
  }
  const layer = (s: Assessment) => (
    <div className="cmp-img" style={fit(s)}>
      <img src={s.image.url} alt={`Wound on ${day(s.taken_on)}`} draggable={false} />
      {outline && <Evidence a={s} label={false} />}
    </div>
  )
  return (
    <div className="cmp" ref={box} onPointerDown={drag} onPointerMove={drag}>
      {layer(b)}
      <div className="cmp-top" style={{ clipPath: `inset(0 ${100 - x}% 0 0)` }}>
        {layer(a)}
      </div>
      <span className="cmp-tag l">{day(a.taken_on)}</span>
      <span className="cmp-tag r">{day(b.taken_on)}</span>
      <div className="cmp-bar" style={{ left: `${x}%` }}>
        <input
          type="range"
          min="0"
          max="100"
          value={x}
          onChange={(e) => setX(+e.target.value)}
          aria-label="Slide between the two photos"
        />
      </div>
    </div>
  )
}
