import { Delaunay } from 'd3-delaunay'
import { useEffect, useRef } from 'react'

interface Cell {
  x: number
  y: number
  vx: number
  vy: number
  s: number
  age: number
}

/**
 * A living sheet of skin cells with a wound in it. Cells at the edge crawl in,
 * divide where there is room, and close the gap. Press anywhere to open a new one.
 * Loosely modelled on a laboratory scratch assay.
 */
export function Tissue({ centre = [0.74, 0.5], calm = false }: { centre?: [number, number]; calm?: boolean }) {
  const ref = useRef<HTMLCanvasElement>(null)
  const [cx0, cy0] = centre
  useEffect(() => {
    const cv = ref.current!
    const g = cv.getContext('2d', { alpha: false })!
    const still = matchMedia('(prefers-reduced-motion: reduce)').matches
    let w = 0,
      h = 0,
      raf = 0,
      last = 0,
      visible = true,
      spacing = 40,
      max = 700
    let cells: Cell[] = []
    let wound = { x: 0, y: 0, r: 0, r0: 1, seed: 1, rest: 0, flash: 0 }
    const pointer = { x: -9999, y: -9999 }
    const edge = (a: number, r = wound.r) => {
      const s = wound.seed
      return r * (1 + 0.13 * Math.sin(2 * a + s) + 0.09 * Math.sin(3 * a + s * 2.3) + 0.05 * Math.sin(5 * a + s * 4.1))
    }
    const open = (x: number, y: number, r: number) => {
      wound = { x, y, r, r0: r, seed: (x * 0.013 + y * 0.029) % 6.28, rest: 0, flash: 1 }
      cells = cells.filter((c) => Math.hypot(c.x - x, c.y - y) > edge(Math.atan2(c.y - y, c.x - x)) * 0.98)
    }
    const size = () => {
      const b = cv.getBoundingClientRect(),
        d = Math.min(1.75, devicePixelRatio || 1)
      w = b.width
      h = b.height
      cv.width = Math.round(w * d)
      cv.height = Math.round(h * d)
      g.setTransform(d, 0, 0, d, 0, 0)
      spacing = Math.max(30, Math.sqrt((w * h) / 760))
      max = Math.round(((w + 80) * (h + 80)) / (spacing * spacing * 0.86))
      cells = []
      let k = 0
      for (let y = -40; y < h + 40; y += spacing * 0.88, k++)
        for (let x = -40 + (k % 2) * spacing * 0.5; x < w + 40; x += spacing)
          cells.push({
            x: x + (Math.random() - 0.5) * spacing * 0.55,
            y: y + (Math.random() - 0.5) * spacing * 0.55,
            vx: 0,
            vy: 0,
            s: Math.random(),
            age: 1,
          })
      const small = w < 820
      open(w * (small ? 0.62 : cx0), h * (small ? 0.79 : cy0), Math.min(w * (small ? 0.27 : 0.17), h * 0.3))
      for (let i = 0; i < 8; i++) relax(0)
      draw()
    }
    let polys: ([number, number][] | null)[] = []
    function relax(dt: number) {
      const vor = Delaunay.from(
        cells,
        (c) => c.x,
        (c) => c.y,
      ).voronoi([-60, -60, w + 60, h + 60])
      polys = []
      const areas: number[] = []
      let big = -1,
        bigArea = 0
      for (let i = 0; i < cells.length; i++) {
        const c = cells[i],
          p = vor.cellPolygon(i) as [number, number][] | null
        polys.push(p)
        areas.push(1e9)
        if (!p) continue
        let a = 0,
          x = 0,
          y = 0
        for (let j = 0; j < p.length - 1; j++) {
          const f = p[j][0] * p[j + 1][1] - p[j + 1][0] * p[j][1]
          a += f
          x += (p[j][0] + p[j + 1][0]) * f
          y += (p[j][1] + p[j + 1][1]) * f
        }
        x /= 3 * a
        y /= 3 * a
        a = Math.abs(a / 2)
        areas[i] = a
        const dx = c.x - wound.x,
          dy = c.y - wound.y,
          d = Math.hypot(dx, dy) || 1,
          rim = edge(Math.atan2(dy, dx))
        const near = wound.r > 2 && d < rim + spacing * 1.7
        if (dt === 0) {
          if (!near) {
            c.x += (x - c.x) * 0.5
            c.y += (y - c.y) * 0.5
          }
        } else {
          // settle towards the middle of the cell, and crawl inwards when there is open ground ahead
          const pull = near ? 0.25 : 0.9
          c.vx += ((x - c.x) * pull - c.vx) * Math.min(1, dt * 4)
          c.vy += ((y - c.y) * pull - c.vy) * Math.min(1, dt * 4)
          if (near) {
            const v = spacing * 0.34
            c.vx -= (dx / d) * v * dt * 4
            c.vy -= (dy / d) * v * dt * 4
          }
          const mx = c.x - pointer.x,
            my = c.y - pointer.y,
            md = Math.hypot(mx, my)
          if (md < 110) {
            c.vx += (mx / (md || 1)) * (110 - md) * dt * 2.2
            c.vy += (my / (md || 1)) * (110 - md) * dt * 2.2
          }
          c.x += c.vx * dt
          c.y += c.vy * dt
          c.age = Math.min(1, c.age + dt * 1.4)
        }
        const nd = Math.hypot(c.x - wound.x, c.y - wound.y),
          lim = edge(Math.atan2(c.y - wound.y, c.x - wound.x)) + spacing * 0.2
        if (wound.r > 2 && nd < lim) {
          c.x = wound.x + ((c.x - wound.x) / (nd || 1)) * lim
          c.y = wound.y + ((c.y - wound.y) / (nd || 1)) * lim
        }
        if (near && a > bigArea) {
          bigArea = a
          big = i
        }
      }
      // cells squeezed flat by the edge die off, so they never pile up
      if (dt === 0 || Math.random() < 0.5)
        for (let i = cells.length - 1; i >= 0; i--)
          if (areas[i] < spacing * spacing * 0.2) {
            cells.splice(i, 1)
            polys.splice(i, 1)
            if (i < big) big--
            else if (i === big) big = -1
          }
      if (dt && big >= 0 && cells.length < max && bigArea > spacing * spacing * 1.25) {
        const c = cells[big],
          a = Math.random() * 6.28
        cells.push({ x: c.x + Math.cos(a) * 5, y: c.y + Math.sin(a) * 5, vx: 0, vy: 0, s: Math.random(), age: 0 })
        c.age = 0
      }
    }
    function bed(r: number) {
      g.beginPath()
      for (let i = 0; i <= 72; i++) {
        const a = (i / 72) * Math.PI * 2,
          q = edge(a, r)
        g[i ? 'lineTo' : 'moveTo'](wound.x + Math.cos(a) * q, wound.y + Math.sin(a) * q)
      }
      g.closePath()
    }
    function draw() {
      g.fillStyle = '#0b3a4a'
      g.fillRect(0, 0, w, h)
      g.lineJoin = 'round'
      for (let i = 0; i < cells.length; i++) {
        const p = polys[i],
          c = cells[i]
        if (!p) continue
        const dx = c.x - wound.x,
          dy = c.y - wound.y,
          d = Math.hypot(dx, dy) - edge(Math.atan2(dy, dx))
        const heat = wound.r > 1 ? Math.max(0, 1 - d / (spacing * 4.2)) : 0,
          grow = 0.8 + 0.2 * c.age
        g.beginPath()
        for (let j = 0; j < p.length - 1; j++) {
          const x = c.x + (p[j][0] - c.x) * 0.93 * grow,
            y = c.y + (p[j][1] - c.y) * 0.93 * grow
          j ? g.lineTo(x, y) : g.moveTo(x, y)
        }
        g.closePath()
        const mix = (a: number, b: number) => Math.round(a + (b - a) * heat)
        g.fillStyle = `rgb(${mix(15 + c.s * 8, 246)},${mix(74 + c.s * 16, 150)},${mix(92 + c.s * 16, 128)})`
        g.fill()
        g.strokeStyle = `rgba(${mix(96, 255)},${mix(190, 205)},${mix(198, 188)},${0.16 + heat * 0.5})`
        g.lineWidth = 1.1
        g.stroke()
        g.fillStyle = `rgba(${mix(140, 122)},${mix(222, 34)},${mix(220, 44)},${0.2 + heat * 0.45})`
        g.beginPath()
        g.ellipse(c.x, c.y, 3.4 + c.s * 1.6 + (1 - c.age) * 3, 2.8 + c.s, c.s * 3, 0, 7)
        g.fill()
      }
      if (wound.r > 1) {
        const q = g.createRadialGradient(wound.x, wound.y, 0, wound.x, wound.y, wound.r * 1.25)
        q.addColorStop(0, '#6d1526')
        q.addColorStop(0.62, '#a92a35')
        q.addColorStop(1, '#df5a4c')
        bed(wound.r)
        g.fillStyle = q
        g.fill()
        g.save()
        g.clip()
        // granulation: small wet beads fixed to the wound, so they vanish as it closes
        for (let i = 0; i < 120; i++) {
          const a = i * 2.39996,
            rr = Math.sqrt(i / 120) * wound.r0 * 1.15,
            x = wound.x + Math.cos(a) * rr,
            y = wound.y + Math.sin(a) * rr,
            s = 4 + ((i * 7) % 9)
          g.fillStyle = i % 3 ? 'rgba(232,96,86,.34)' : 'rgba(84,10,28,.36)'
          g.beginPath()
          g.arc(x, y, s, 0, 7)
          g.fill()
          g.fillStyle = 'rgba(255,214,200,.28)'
          g.beginPath()
          g.arc(x - s * 0.3, y - s * 0.35, s * 0.2, 0, 7)
          g.fill()
        }
        g.restore()
        bed(wound.r)
        g.strokeStyle = '#ffc3b2'
        g.lineWidth = 2.2
        g.stroke()
        // the edge at the start, kept as a faint outline: this is what the nurse compares against
        bed(wound.r0)
        g.setLineDash([3, 9])
        g.strokeStyle = 'rgba(214,245,242,.75)'
        g.lineWidth = 1.6
        g.stroke()
        g.setLineDash([])
      }
    }
    const loop = (t: number) => {
      const dt = Math.min(0.04, (t - last) / 1000 || 0)
      last = t
      if (visible && dt) {
        relax(dt)
        if (wound.r > 0) {
          wound.r -= dt * (wound.r0 / (calm ? 22 : 15)) * (0.55 + 0.45 * (wound.r / wound.r0))
          if (wound.r <= 1) {
            wound.r = 0
            wound.rest = 0
          }
        } else if ((wound.rest += dt) > 4) {
          const small = w < 820
          open(
            w * (small ? 0.62 : cx0) + (Math.random() - 0.5) * 60,
            h * (small ? 0.79 : cy0) + (Math.random() - 0.5) * 50,
            Math.min(w * (small ? 0.27 : 0.17), h * 0.3),
          )
        }
        draw()
      }
      raf = requestAnimationFrame(loop)
    }
    const at = (e: PointerEvent) => {
      const b = cv.getBoundingClientRect()
      return [e.clientX - b.left, e.clientY - b.top]
    }
    const move = (e: PointerEvent) => {
      if (e.pointerType === 'mouse') [pointer.x, pointer.y] = at(e)
    }
    const press = (e: PointerEvent) => {
      const [x, y] = at(e)
      open(x, y, Math.min(w, h) * 0.17)
      if (still) {
        relax(0)
        draw()
      }
    }
    const io = new IntersectionObserver(([x]) => {
        visible = x.isIntersecting
      }),
      ro = new ResizeObserver(size)
    io.observe(cv)
    ro.observe(cv)
    cv.addEventListener('click', press as unknown as EventListener)
    if (!still) {
      addEventListener('pointermove', move, { passive: true })
      raf = requestAnimationFrame(loop)
    }
    return () => {
      cancelAnimationFrame(raf)
      removeEventListener('pointermove', move)
      cv.removeEventListener('click', press as unknown as EventListener)
      io.disconnect()
      ro.disconnect()
    }
  }, [cx0, cy0, calm])
  return <canvas ref={ref} className="tissue" aria-hidden="true" />
}
