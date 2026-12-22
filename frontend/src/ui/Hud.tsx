import { useEffect, useRef } from 'react'

export interface HudView {
  title: string
  big?: string
  unit?: string
  lines: string[]
  tone?: 'ok' | 'bad' | 'alert'
  actions: { id: string; label: string }[]
}

/** One screen for the Meta Ray-Ban Display: fixed 600 x 600, black is see-through, arrows move and Enter selects. */
export function Hud({ v, onAction, autoFocus = false }: { v: HudView; onAction: (id: string) => void; autoFocus?: boolean }) {
  const box = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (autoFocus) box.current?.querySelector('button')?.focus()
  }, [v.title, autoFocus])
  const key = (e: React.KeyboardEvent) => {
    const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key]
    if (!step) return
    e.preventDefault()
    const b = [...box.current!.querySelectorAll('button')],
      i = b.indexOf(document.activeElement as HTMLButtonElement)
    b[(i + step + b.length) % b.length]?.focus()
  }
  return (
    <div className={`hud ${v.tone ?? ''}`} ref={box} onKeyDown={key}>
      <p className="hud-title">{v.title}</p>
      <div className="hud-body" aria-live="polite">
        {v.big && (
          <p className="hud-big">
            {v.big}
            {v.unit && <small>{v.unit}</small>}
          </p>
        )}
        {v.lines.map((l) => (
          <p key={l}>{l}</p>
        ))}
      </div>
      <div className="hud-actions">
        {v.actions.map((a) => (
          <button key={a.id} type="button" onClick={() => onAction(a.id)}>
            {a.label}
          </button>
        ))}
      </div>
    </div>
  )
}
