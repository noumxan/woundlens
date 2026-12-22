import { motion } from 'motion/react'
import { useRef } from 'react'
import type { Assessment, Bed, Care, CarePrompt, Episode, NursingOptions, Profile } from '../types'
import { day } from '../api'

export const TISSUE = ['necrotic', 'slough', 'granulation', 'epithelial'] as const
type Tissue = Record<string, number>

/** One bar, four tissues. Drag the dividers, or move them with the arrow keys. Always adds up to 100. */
export function TissueBar({
  value,
  names,
  onChange,
}: {
  value: Tissue
  names: Record<string, string>
  onChange: (v: Tissue) => void
}) {
  const bar = useRef<HTMLDivElement>(null)
  const cuts = [0, 1, 2].map((i) => TISSUE.slice(0, i + 1).reduce((s, k) => s + (value[k] ?? 0), 0))
  const set = (i: number, v: number) => {
    const c = [...cuts]
    c[i] = Math.max(i ? c[i - 1] : 0, Math.min(i < 2 ? c[i + 1] : 100, Math.round(v / 5) * 5))
    onChange({ necrotic: c[0], slough: c[1] - c[0], granulation: c[2] - c[1], epithelial: 100 - c[2] })
  }
  const at = (x: number) => {
    const r = bar.current!.getBoundingClientRect()
    return ((x - r.left) / r.width) * 100
  }
  return (
    <div className="tissue-in">
      <div className="t-bar" ref={bar}>
        {TISSUE.map((k) => (
          <motion.i
            key={k}
            className={k}
            initial={false}
            animate={{ width: `${value[k] ?? 0}%` }}
            transition={{ duration: 0.18 }}
          />
        ))}
        {cuts.map((c, i) => (
          <button
            key={i}
            type="button"
            role="slider"
            className="t-cut"
            style={{ left: `${c}%`, zIndex: c > 50 ? 3 - i : i + 1 }}
            aria-label={`Between ${names[TISSUE[i]]} and ${names[TISSUE[i + 1]]}`}
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={c}
            onPointerDown={(e) => e.currentTarget.setPointerCapture(e.pointerId)}
            onPointerMove={(e) => e.currentTarget.hasPointerCapture(e.pointerId) && set(i, at(e.clientX))}
            onKeyDown={(e) => {
              const d = { ArrowLeft: -5, ArrowDown: -5, ArrowRight: 5, ArrowUp: 5 }[e.key]
              if (d) {
                e.preventDefault()
                set(i, c + d)
              }
            }}
          />
        ))}
      </div>
      <ul className="t-key">
        {TISSUE.map((k) => (
          <li key={k} className={value[k] ? '' : 'nil'}>
            <i className={k} />
            <span>{names[k]}</span>
            <b className="num">{value[k] ?? 0}%</b>
          </li>
        ))}
      </ul>
    </div>
  )
}

/** The wound bed at every visit, side by side. */
export function BedHistory({ visits, names }: { visits: Assessment[]; names: Record<string, string> }) {
  const rows = visits.filter((v) => v.bed?.tissue && Object.keys(v.bed.tissue).length)
  if (rows.length < 2) return null
  return (
    <figure className="bed-hist">
      <div>
        {rows.map((v, i) => (
          <div key={v.id} className="b-col">
            <div
              className="b-stack"
              role="img"
              aria-label={`${day(v.taken_on)}: ${TISSUE.filter((k) => v.bed!.tissue![k])
                .map((k) => `${names[k]} ${v.bed!.tissue![k]}%`)
                .join(', ')}`}
            >
              {TISSUE.map((k) => (
                <motion.i
                  key={k}
                  className={k}
                  initial={{ height: 0 }}
                  whileInView={{ height: `${v.bed!.tissue![k] ?? 0}%` }}
                  viewport={{ once: true }}
                  transition={{ delay: i * 0.07, duration: 0.55 }}
                />
              ))}
            </div>
            <span className="small">{day(v.taken_on)}</span>
          </div>
        ))}
      </div>
      <figcaption className="t-key">
        {TISSUE.filter((k) => rows.some((v) => v.bed!.tissue![k])).map((k) => (
          <span key={k}>
            <i className={k} />
            {names[k]}
          </span>
        ))}
      </figcaption>
    </figure>
  )
}

export function Prompts({ items }: { items: CarePrompt[] }) {
  return (
    <ul className="prompts">
      {items.map((p) => (
        <li key={p.id} className={p.level}>
          <b>{p.title}</b>
          <span>{p.text}</span>
          <span className="small">{p.source}</span>
        </li>
      ))}
    </ul>
  )
}

export function Pick({
  label,
  options,
  value,
  onChange,
}: {
  label: string
  options: Record<string, string>
  value: string | null | undefined
  onChange: (v: string | null) => void
}) {
  return (
    <div className="field">
      <span>{label}</span>
      <div className="chips">
        {Object.entries(options).map(([k, l]) => (
          <button
            key={k}
            type="button"
            className="chip"
            aria-pressed={value === k}
            onClick={() => onChange(value === k ? null : k)}
          >
            {l}
          </button>
        ))}
      </div>
    </div>
  )
}

export function PickMany({
  label,
  options,
  value,
  onChange,
}: {
  label: string
  options: Record<string, string>
  value: string[]
  onChange: (v: string[]) => void
}) {
  return (
    <div className="field">
      <span>{label}</span>
      <div className="chips">
        {Object.entries(options).map(([k, l]) => (
          <button
            key={k}
            type="button"
            className="chip"
            aria-pressed={value.includes(k)}
            onClick={() => onChange(value.includes(k) ? value.filter((x) => x !== k) : [...value, k])}
          >
            {l}
          </button>
        ))}
      </div>
    </div>
  )
}

function Num({
  label,
  unit,
  max,
  value,
  onChange,
}: {
  label: string
  unit: string
  max: number
  value?: number | null
  onChange: (v: number | null) => void
}) {
  return (
    <label className="field">
      <span>{label}</span>
      <div className="unit">
        <input
          className="input num"
          type="number"
          inputMode="numeric"
          min={0}
          max={max}
          value={value ?? ''}
          onChange={(e) => onChange(e.target.value === '' ? null : +e.target.value)}
        />
        <i>{unit}</i>
      </div>
    </label>
  )
}

export function BedForm({ o, v, onChange }: { o: NursingOptions; v: Bed; onChange: (b: Bed) => void }) {
  const t = v.tissue ?? {},
    set = (x: Partial<Bed>) => onChange({ ...v, ...x })
  return (
    <>
      <div className="field">
        <span>Tissue in the wound</span>
        {Object.keys(t).length ? (
          <TissueBar value={t} names={o.tissue} onChange={(tissue) => set({ tissue })} />
        ) : (
          <div className="chips">
            {TISSUE.map((k) => (
              <button key={k} type="button" className="chip" onClick={() => set({ tissue: { [k]: 100 } })}>
                Mostly {o.tissue[k].toLowerCase()}
              </button>
            ))}
          </div>
        )}
      </div>
      <PickMany label="Skin around it" options={o.skin} value={v.skin ?? []} onChange={(skin) => set({ skin })} />
      <Pick label="Edge" options={o.edges} value={v.edges} onChange={(edges) => set({ edges })} />
      <Pick label="Smell" options={o.odour} value={v.odour} onChange={(odour) => set({ odour })} />
      <Pick label="Fluid" options={o.fluid} value={v.fluid} onChange={(fluid) => set({ fluid })} />
      <div className="vitals">
        <Num label="Depth, by probe" unit="mm" max={150} value={v.depth_mm} onChange={(depth_mm) => set({ depth_mm })} />
        <Num
          label="Undermining"
          unit="mm"
          max={150}
          value={v.undermining_mm}
          onChange={(undermining_mm) => set({ undermining_mm })}
        />
      </div>
    </>
  )
}

export function CareForm({ o, v, leg, onChange }: { o: NursingOptions; v: Care; leg: boolean; onChange: (c: Care) => void }) {
  const set = (x: Partial<Care>) => onChange({ ...v, ...x })
  return (
    <>
      <PickMany
        label="Dressings used"
        options={o.dressings}
        value={v.dressings ?? []}
        onChange={(dressings) => set({ dressings })}
      />
      {leg && (
        <Pick
          label="Compression"
          options={o.compression}
          value={v.compression}
          onChange={(compression) => set({ compression })}
        />
      )}
      <div className="field">
        <span>Pain during the dressing change</span>
        <div className="pain">
          {Array.from({ length: 11 }, (_, i) => (
            <button
              key={i}
              type="button"
              aria-pressed={v.pain_during === i}
              aria-label={`Pain ${i}`}
              onClick={() => set({ pain_during: v.pain_during === i ? null : i })}
            >
              {i}
            </button>
          ))}
        </div>
      </div>
      <PickMany label="Done today" options={o.actions} value={v.actions ?? []} onChange={(actions) => set({ actions })} />
    </>
  )
}

export const isLeg = (p: Profile) => ['venous_leg', 'arterial_leg', 'mixed_leg'].includes(p.type ?? '') || !!p.leg

export function ProfileForm({ o, e, onChange }: { o: NursingOptions; e: Episode; onChange: (p: Profile) => void }) {
  const v = e.profile,
    set = (x: Partial<Profile>) => onChange({ ...v, ...x })
  return (
    <>
      <label className="field">
        <span>Wound type, as diagnosed</span>
        <select
          className="input"
          value={v.type ?? 'unknown'}
          onChange={(x) => set({ type: x.target.value, category: x.target.value === 'pressure' ? v.category : null })}
        >
          {Object.entries(o.types).map(([k, l]) => (
            <option key={k} value={k}>
              {l}
            </option>
          ))}
        </select>
      </label>
      {v.type === 'pressure' && (
        <Pick
          label="Category"
          options={Object.fromEntries(o.categories.map((c) => [c, c[0].toUpperCase() + c.slice(1)]))}
          value={v.category}
          onChange={(category) => set({ category })}
        />
      )}
      {(v.type ?? 'unknown') === 'unknown' && (
        <div className="chips">
          <button type="button" className="chip" aria-pressed={!!v.leg} onClick={() => set({ leg: !v.leg })}>
            It is on the lower leg
          </button>
        </div>
      )}
      <div className="vitals">
        {isLeg(v) && (
          <label className="field">
            <span>ABPI</span>
            <input
              className="input num"
              type="number"
              inputMode="decimal"
              min={0.1}
              max={2}
              step={0.01}
              value={v.abpi ?? ''}
              onChange={(x) => set({ abpi: x.target.value === '' ? null : +x.target.value })}
            />
          </label>
        )}
        <Num
          label="Change dressing every"
          unit="days"
          max={14}
          value={v.dressing_days}
          onChange={(d) => set({ dressing_days: d || null })}
        />
      </div>
      <PickMany
        label="Things that slow healing"
        options={o.factors}
        value={v.factors ?? []}
        onChange={(factors) => set({ factors })}
      />
      <PickMany label="Allergies" options={o.allergies} value={v.allergies ?? []} onChange={(allergies) => set({ allergies })} />
      <Pick
        label="Aim of care"
        options={{ heal: 'Healing', comfort: 'Comfort' }}
        value={v.goal ?? 'heal'}
        onChange={(goal) => set({ goal: goal ?? 'heal' })}
      />
    </>
  )
}
