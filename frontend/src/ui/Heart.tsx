import { useEffect, useRef } from 'react'

const bump = (t: number, c: number, w: number, a: number) => a * Math.exp(-(((t - c) / w) ** 2))
/** One heartbeat, t from 0 to 1. A drawing of an ECG, not a simulation of one. */
const beat = (t: number) =>
  bump(t, 0.18, 0.026, 0.13) +
  bump(t, 0.262, 0.0085, -0.14) +
  bump(t, 0.285, 0.0105, 1) +
  bump(t, 0.31, 0.0095, -0.27) +
  bump(t, 0.5, 0.045, 0.24)

export function Heart({ bpm, breaths, tone }: { bpm: number; breaths: number; tone: string }) {
  const ref = useRef<HTMLCanvasElement>(null),
    v = useRef({ bpm, breaths, tone })
  v.current = { bpm, breaths, tone }
  useEffect(() => {
    const cv = ref.current!,
      g = cv.getContext('2d')!,
      still = matchMedia('(prefers-reduced-motion: reduce)').matches
    let w = 0,
      h = 0,
      x = 0,
      phase = 0,
      air = 0,
      last = 0,
      raf = 0,
      on = true,
      ys: (number | null)[] = []
    const line = () => {
      g.clearRect(0, 0, w, h)
      g.strokeStyle = v.current.tone
      g.lineWidth = 2.6
      g.lineJoin = 'round'
      g.beginPath()
      let pen = false
      ys.forEach((y, i) => {
        if (y === null) {
          pen = false
          return
        }
        g[pen ? 'lineTo' : 'moveTo'](i, y)
        pen = true
      })
      g.stroke()
    }
    const put = (dt: number) => {
      phase = (phase + (dt * v.current.bpm) / 60) % 1
      air += (dt * v.current.breaths) / 60
      return h * 0.66 - beat(phase) * h * 0.5 + Math.sin(air * 6.283) * h * 0.035
    }
    const size = () => {
      const b = cv.getBoundingClientRect(),
        d = Math.min(2, devicePixelRatio || 1)
      w = Math.max(1, Math.round(b.width))
      h = b.height
      cv.width = w * d
      cv.height = h * d
      g.setTransform(d, 0, 0, d, 0, 0)
      ys = Array.from({ length: w }, () => put(1 / 210))
      x = 0
      line()
    }
    const loop = (t: number) => {
      const dt = Math.min(0.05, (t - last) / 1000 || 0)
      last = t
      if (on && dt) {
        for (let n = Math.max(1, Math.round(dt * 210)); n > 0; n--) {
          ys[Math.floor(x)] = put(1 / 210)
          x = (x + 1) % w
          for (let k = 0; k < 26; k++) ys[(Math.floor(x) + k) % w] = null
        }
        line()
        const y = ys[(Math.floor(x) - 1 + w) % w]
        if (y) {
          g.fillStyle = v.current.tone
          g.beginPath()
          g.arc(x, y, 5, 0, 7)
          g.fill()
        }
      }
      raf = requestAnimationFrame(loop)
    }
    const io = new IntersectionObserver(([e]) => {
        on = e.isIntersecting
      }),
      ro = new ResizeObserver(size)
    io.observe(cv)
    ro.observe(cv)
    if (!still) raf = requestAnimationFrame(loop)
    return () => {
      cancelAnimationFrame(raf)
      io.disconnect()
      ro.disconnect()
    }
  }, [])
  return <canvas ref={ref} className="heart" aria-hidden="true" />
}
