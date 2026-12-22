import { animate, motion, useInView, useReducedMotion } from 'motion/react'
import { type ReactNode, useEffect, useId, useRef } from 'react'
import { Link } from 'react-router-dom'
import type { Comparability } from '../types'

export const ease = [0.2, 0.7, 0.1, 1] as const

export const Logo = ({ to = '/' }: { to?: string }) => (
  <Link className="logo" to={to} aria-label="WoundLens home">
    <svg
      width="26"
      height="26"
      viewBox="0 0 26 26"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.4"
      strokeLinecap="round"
      aria-hidden="true"
    >
      <circle cx="13" cy="13" r="10.4" />
      <path d="M6.5 16.5C9.5 11 16.5 15 19.5 9.5" stroke="#f0705c" />
      <path d="M9.2 10.6l1.3 5.2M15.4 10l1.3 5.2" stroke="#f0705c" />
    </svg>
    WoundLens
  </Link>
)

const PATHS = {
  arrow: 'M4 12h15M13 6l6 6-6 6',
  check: 'M5 12.5l4.5 4.5L19 7.5',
  cross: 'M6 6l12 12M18 6L6 18',
  warn: 'M12 4v10M12 18.5v.5',
  back: 'M20 12H5M11 6l-6 6 6 6',
  camera: 'M4 8h4l2-3h4l2 3h4v11H4zM12 16.5a3.2 3.2 0 100-6.4 3.2 3.2 0 000 6.4',
  upload: 'M12 16V4M7 9l5-5 5 5M5 20h14',
  glasses: 'M3 13a4 4 0 108 0 4 4 0 10-8 0M13 13a4 4 0 108 0 4 4 0 10-8 0M11 12h2',
  copy: 'M9 9h11v11H9zM5 15H4V4h11v1',
  undo: 'M8 5L4 9l4 4M4 9h10a5 5 0 010 10h-3',
  play: 'M8 5l11 7-11 7z',
  pause: 'M8 5v14M16 5v14',
  plus: 'M12 5v14M5 12h14',
}
export const Icon = ({ name, size = 20 }: { name: keyof typeof PATHS; size?: number }) => (
  <svg
    width={size}
    height={size}
    viewBox="0 0 24 24"
    fill={name === 'play' ? 'currentColor' : 'none'}
    stroke="currentColor"
    strokeWidth="1.8"
    strokeLinecap="round"
    strokeLinejoin="round"
    aria-hidden="true"
  >
    <path d={PATHS[name]} />
  </svg>
)

export function Segmented<T extends string>({
  value,
  options,
  onChange,
  label,
}: {
  value: T
  options: [T, string][]
  onChange: (v: T) => void
  label: string
}) {
  const id = useId()
  return (
    <div className="seg" role="group" aria-label={label}>
      {options.map(([v, text]) => (
        <button key={v} type="button" aria-pressed={v === value} onClick={() => onChange(v)}>
          {v === value && <motion.i className="knob" layoutId={id} transition={{ duration: 0.4, ease }} />}
          <span>{text}</span>
        </button>
      ))}
    </div>
  )
}

export const Grade = ({ g }: { g: string }) => (
  <span className={`grade ${g}`} title={`Photo grade ${g}`}>
    <span className="sr">Photo grade </span>
    {g}
  </span>
)

export const LABEL: Record<Comparability['label'], string> = {
  comparable: 'Comparable',
  caution: 'Compare with caution',
  not_comparable: 'Not comparable',
}
export const Verdict = ({ c }: { c: Comparability['label'] }) => (
  <span className={`tag ${c}`}>
    <Icon name={c === 'comparable' ? 'check' : c === 'caution' ? 'warn' : 'cross'} size={17} />
    {LABEL[c]}
  </span>
)

export function CountUp({ value, digits = 1, className }: { value: number; digits?: number; className?: string }) {
  const ref = useRef<HTMLSpanElement>(null)
  const from = useRef(value)
  const seen = useInView(ref, { once: true })
  const still = useReducedMotion()
  useEffect(() => {
    const el = ref.current
    if (!el || !seen) return
    if (still || from.current === value) {
      el.textContent = value.toFixed(digits)
      from.current = value
      return
    }
    const c = animate(from.current, value, {
      duration: 0.8,
      ease,
      onUpdate: (v) => {
        from.current = v
        el.textContent = v.toFixed(digits)
      },
    })
    return () => c.stop()
  }, [value, seen, still, digits])
  return (
    <span ref={ref} className={`num ${className ?? ''}`}>
      {value.toFixed(digits)}
    </span>
  )
}

/** Fades and lifts its children the first time they are scrolled to. */
export function Rise({ children, delay = 0, className }: { children: ReactNode; delay?: number; className?: string }) {
  const still = useReducedMotion()
  return (
    <motion.div
      className={className}
      initial={still ? false : { opacity: 0, y: 26 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: '0px 0px -12% 0px' }}
      transition={{ duration: 0.9, delay, ease }}
    >
      {children}
    </motion.div>
  )
}

export const Phone = ({ children, label }: { children: ReactNode; label: string }) => (
  <div className="phone" role="group" aria-label={label}>
    <div className="phone-screen">
      <div className="island" />
      {children}
    </div>
  </div>
)
