import { useReducedMotion, useScroll } from 'motion/react'
import { useEffect, useRef } from 'react'

/** Two sections meet at an open cut. Scrolling pulls the edges together and stitches them. */
export function Seam({ from, to, flip = false }: { from: string; to: string; flip?: boolean }) {
  const box = useRef<HTMLDivElement>(null),
    top = useRef<SVGPathElement>(null),
    low = useRef<SVGPathElement>(null),
    sew = useRef<SVGGElement>(null)
  const still = useReducedMotion()
  const { scrollYProgress } = useScroll({ target: box, offset: ['start 0.98', 'end 0.42'] })
  useEffect(() => {
    const W = 1440,
      H = 150,
      N = 72,
      S = 15
    const mid = (x: number) => H / 2 + 11 * Math.sin((x / W) * 7 + (flip ? 2 : 0)) + 5 * Math.sin((x / W) * 19 + 1)
    const set = (raw: number) => {
      const p = still ? 1 : raw
      const gap = (x: number) => {
        const u = flip ? 1 - x / W : x / W,
          shut = Math.max(0, Math.min(1, p * 1.7 - u * 0.7))
        return 43 * Math.pow(1 - shut, 1.6) * Math.sin(Math.PI * Math.min(1, Math.max(0, x / W))) ** 0.45
      }
      let a = `M-20 -20H${W + 20}V${mid(W)}`,
        b = `M-20 ${H + 20}H${W + 20}V${mid(W)}`
      for (let i = N; i >= 0; i--) {
        const x = (i / N) * W,
          m = mid(x),
          k = gap(x),
          j = Math.sin(i * 12.9) * Math.min(3, k * 0.2)
        a += `L${x} ${m - k + j}`
        b += `L${x} ${m + k + j}`
      }
      top.current!.setAttribute('d', a + `H-20Z`)
      low.current!.setAttribute('d', b + `H-20Z`)
      ;[...sew.current!.children].forEach((el, i) => {
        const x = ((i + 0.5) / S) * W,
          u = flip ? 1 - x / W : x / W,
          k = Math.max(0, Math.min(1, (p * 1.7 - u * 0.7 - 0.42) * 2.6)),
          m = mid(x),
          g = gap(x) + 17
        el.setAttribute('d', `M${x - 7} ${m - g}C${x - 2} ${m - g / 3} ${x + 2} ${m + g / 3} ${x + 7} ${m + g}`)
        ;(el as SVGPathElement).style.strokeDashoffset = String(1 - k)
      })
    }
    set(scrollYProgress.get())
    return scrollYProgress.on('change', set)
  }, [scrollYProgress, flip, still])
  return (
    <div className="seam" ref={box} aria-hidden="true">
      <svg viewBox="0 0 1440 150" preserveAspectRatio="none">
        <rect width="1440" height="150" fill="#a92a35" />
        <path ref={top} fill={from} stroke="#f3a08f" strokeWidth="2.5" />
        <path ref={low} fill={to} stroke="#f3a08f" strokeWidth="2.5" />
        <g ref={sew} fill="none" stroke="#123a46" strokeWidth="4" strokeLinecap="round">
          {Array.from({ length: 15 }, (_, i) => (
            <path key={i} pathLength={1} strokeDasharray="1" strokeDashoffset="1" />
          ))}
        </g>
      </svg>
    </div>
  )
}
