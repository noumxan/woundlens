import { useEffect, useMemo, useState } from 'react'
import { Link, useOutletContext, useParams } from 'react-router-dom'
import { api, day, DEMO, pct } from '../api'
import type { Assessment, Episode, NursingOptions, Profile, User } from '../types'
import { Grade, Icon, Segmented, Verdict } from '../ui/bits'
import { BedHistory, ProfileForm, Prompts } from '../ui/Bed'
import { ChangeCard } from '../ui/Certainty'
import { Compare } from '../ui/Compare'
import { Lens } from '../ui/Lens'
import { Rings } from '../ui/Rings'
import { Discrepancies, IndicatorCard, SafetyBanner } from '../ui/Safety'
import { Trend } from '../ui/Trend'

const days = (a: string, b: string) => Math.round((new Date(b).getTime() - new Date(a).getTime()) / 864e5)

export default function EpisodePage() {
  const { id } = useParams()
  const user = useOutletContext<User>()
  const [e, setE] = useState<Episode | null>(null)
  const [error, setError] = useState('')
  const [pick, setPick] = useState(-1)
  const [view, setView] = useState<'evidence' | 'measure'>('evidence')
  const [nur, setNur] = useState<NursingOptions | null>(null)
  const [edit, setEdit] = useState<Profile | null>(null)
  const [note, setNote] = useState('')
  const [mode, setMode] = useState<'lens' | 'compare' | 'rings'>('lens')
  useEffect(() => {
    api<NursingOptions>('/nursing/options')
      .then(setNur)
      .catch(() => {})
  }, [])
  useEffect(() => {
    setE(null)
    api<Episode>(`/episodes/${id}`)
      .then((x) => {
        setE(x)
        setPick(x.assessments.length - 1)
      })
      .catch((x) => setError(x.message))
  }, [id])
  const points = useMemo(
    () =>
      e?.assessments.map((a) => ({
        label: day(a.taken_on),
        day: days(e.assessments[0].taken_on, a.taken_on),
        area: a.measurement?.area_cm2 ?? null,
        grade: a.quality.grade,
        comparable: a.comparability?.label !== 'not_comparable',
      })) ?? [],
    [e],
  )
  if (error)
    return (
      <p className="error" role="alert">
        {error}
      </p>
    )
  if (!e) return null
  const a: Assessment | undefined = e.assessments[pick],
    prev = e.assessments.find((x) => x.id === a?.compared_with),
    evidence = view === 'evidence'
  const usable = e.assessments.filter((x) => x.quality.grade !== 'C' && x.measurement)
  const ahead =
    evidence && e.forecast && usable.at(-1)?.taken_on === e.forecast_from
      ? { f: e.forecast, from: days(e.assessments[0].taken_on, e.forecast_from!) }
      : null
  const alarm = a?.safety.action === 'emergency' || a?.safety.action === 'urgent'
  const change = a?.measurement && prev?.measurement ? a.measurement.area_cm2 / prev.measurement.area_cm2 - 1 : null
  const blocked = evidence && a?.comparability?.label === 'not_comparable'
  const saveProfile = async () => {
    try {
      setE(await api<Episode>(`/episodes/${e.id}/profile`, { method: 'PUT', json: edit }))
      setEdit(null)
      setNote('')
    } catch (x) {
      setNote((x as Error).message)
    }
  }
  const leaflet = async () => {
    const { text } = await api<{ text: string }>(`/assessments/${a!.id}/patient-note`)
    const w = open('', '_blank')
    if (!w) return
    const d = w.document
    d.title = 'Your wound today'
    const s = d.createElement('style')
    s.textContent =
      'body{font:20px/1.55 system-ui,sans-serif;max-width:34em;margin:2.5em auto;padding:0 1.2em;color:#10303c;white-space:pre-line}'
    d.head.append(s)
    d.body.textContent = text
    w.print()
  }
  const save = async () => {
    const md = await api<string>(`/episodes/${e.id}/summary.md`, { text: true })
    const u = URL.createObjectURL(new Blob([md], { type: 'text/markdown' }))
    Object.assign(document.createElement('a'), { href: u, download: `${e.patient.code}-summary.md` }).click()
    setTimeout(() => URL.revokeObjectURL(u), 1000)
  }
  return (
    <>
      <header>
        <div>
          <h1>{e.patient.name}</h1>
          <p className="lead">
            {e.site}, {e.patient.code}
          </p>
        </div>
        <div className="cta">
          {!DEMO && (
            <button className="btn sm ghost" onClick={save}>
              Export summary
            </button>
          )}
          {!DEMO && a && (
            <button className="btn sm ghost" onClick={leaflet}>
              Patient note
            </button>
          )}
          {user?.role !== 'admin' && (
            <Link className="btn sm primary" to={`/visit/${e.id}`}>
              <Icon name="camera" />
              Start a visit
            </Link>
          )}
        </div>
      </header>
      {!a ? (
        <p className="lead">No visits yet. Start one to take the first photo.</p>
      ) : (
        <div className="episode">
          {alarm && (
            <div className="ep-alarm">
              <SafetyBanner s={a.safety} />
              <p className="small">
                Recorded {day(a.taken_on)} by {a.author}
              </p>
            </div>
          )}
          <div className="ep-main">
            <div className="ep-tools">
              <Segmented
                label="Photo view"
                value={mode}
                onChange={setMode}
                options={[
                  ['lens', 'Photo'],
                  ['compare', 'Compare'],
                  ['rings', 'Rings'],
                ]}
              />
              <Segmented
                label="Evidence view"
                value={view}
                onChange={setView}
                options={[
                  ['evidence', 'With evidence'],
                  ['measure', 'Numbers only'],
                ]}
              />
            </div>
            {mode === 'rings' ? (
              <Rings visits={e.assessments} />
            ) : mode === 'compare' && prev ? (
              <Compare a={prev} b={a} outline={evidence} />
            ) : (
              <Lens key={a.id} a={a} alt={`Wound on ${day(a.taken_on)}`} />
            )}
            {mode === 'compare' && !prev && (
              <p className="small">This is the first visit, so there is nothing to compare it with yet.</p>
            )}
            {nur && <BedHistory visits={e.assessments} names={nur.tissue} />}
            <Trend points={points} evidence={evidence} onPick={setPick} picked={pick} forecast={ahead} />
            {ahead && (
              <p className="small">
                {e.forecast!.halving_days && e.forecast!.halving_days < 200
                  ? `At this pace the wound halves about every ${e.forecast!.halving_days} days. `
                  : 'At this pace it is not clearly shrinking. '}
                The shaded range is where the size should fall 8 times in 10 if nothing changes. A trend line, not a clinical
                prediction.
              </p>
            )}
          </div>
          <aside className="ep-side">
            <div className="now">
              <p className="small">
                {day(a.taken_on)}, by {a.author}
              </p>
              <p className={`figure sm ${blocked || (evidence && a.quality.grade === 'C') ? 'weak' : ''}`}>
                {a.measurement ? a.measurement.area_cm2.toFixed(1) : 'Not measured'}
                {a.measurement && <small>cm²</small>}
              </p>
              {evidence && a.quality.grade === 'C' && a.measurement && (
                <p className="tag not_comparable">Do not rely on this size</p>
              )}
              {evidence && a.measurement?.range90 && !a.measurement.area_low && (
                <p className="small">
                  True size likely {a.measurement.range90[0].toFixed(1)} to {a.measurement.range90[1].toFixed(1)} cm²
                </p>
              )}
              {evidence && a.measurement?.area_low && (
                <p className="small">
                  Model outline, likely {a.measurement.area_low.toFixed(1)} to {a.measurement.area_high!.toFixed(1)} cm²
                </p>
              )}
              {evidence && a.comparability && <Verdict c={a.comparability.label} />}
              {change !== null &&
                (blocked ? (
                  <p className="small">The change is hidden because these photos cannot be compared.</p>
                ) : evidence && a.change ? (
                  <ChangeCard c={a.change} since={day(prev!.taken_on)} />
                ) : (
                  <p>
                    {pct(change)} since {day(prev!.taken_on)}
                  </p>
                ))}
              {evidence &&
                a.comparability?.reasons.map((r) => (
                  <p className="small" key={r.text}>
                    {r.text}
                  </p>
                ))}
            </div>
            {evidence && (
              <ul className="checks">
                {a.quality.checks.map((c) => (
                  <li key={c.name} className={c.level}>
                    <Icon name={c.level === 'pass' ? 'check' : c.level === 'warn' ? 'warn' : 'cross'} size={18} />
                    <span>{c.message}</span>
                  </li>
                ))}
                <li className="g">
                  <Grade g={a.quality.grade} />
                  <span>Overall photo grade</span>
                </li>
              </ul>
            )}
            <dl className="facts">
              {a.measurement?.length_cm && (
                <div>
                  <dt>Length and width</dt>
                  <dd>
                    {a.measurement.length_cm.toFixed(1)} by {a.measurement.width_cm!.toFixed(1)} cm
                  </dd>
                </div>
              )}
              {a.push && (
                <div>
                  <dt>PUSH score, 0 is healed and 17 is worst</dt>
                  <dd>{a.push.score}</dd>
                </div>
              )}
              {a.bed?.depth_mm != null && (
                <div>
                  <dt>Depth, by probe</dt>
                  <dd>{a.bed.depth_mm} mm</dd>
                </div>
              )}
              {nur && !!a.bed?.skin?.length && (
                <div>
                  <dt>Skin around it</dt>
                  <dd>{a.bed.skin.map((k) => nur.skin[k].toLowerCase()).join(', ')}</dd>
                </div>
              )}
              {nur && !!a.care?.dressings?.length && (
                <div>
                  <dt>Dressing</dt>
                  <dd>{a.care.dressings.map((k) => nur.dressings[k].toLowerCase()).join(', ')}</dd>
                </div>
              )}
              <div>
                <dt>Exudate</dt>
                <dd>{a.exudate}</dd>
              </div>
              <div>
                <dt>Pain</dt>
                <dd>
                  {a.pain ?? (a.pain_unable ? 'Could not say' : 'Not recorded')}
                  {a.pain !== null && '/10'}
                </dd>
              </div>
              {evidence && a.suggestion?.tissue && a.quality.grade !== 'C' && (
                <div>
                  <dt>Tissue, model estimate</dt>
                  <dd>
                    {Object.entries(a.suggestion.tissue)
                      .filter(([, v]) => v >= 0.05)
                      .map(([k, v]) => `${Math.round(v * 100)}% ${k}`)
                      .join(', ')}
                  </dd>
                </div>
              )}
            </dl>
          </aside>
          <div className="ep-flags">
            {evidence && e.prompts.length > 0 && (
              <section>
                <h2 className="h-sm">To do</h2>
                <Prompts items={e.prompts} />
              </section>
            )}
            {!alarm && <SafetyBanner s={a.safety} />}
            {evidence && a.discrepancies.length > 0 && (
              <section>
                <h2 className="h-sm">Does not add up</h2>
                <Discrepancies items={a.discrepancies} />
              </section>
            )}
            {pick === e.assessments.length - 1 && e.indicators.length > 0 && (
              <section>
                <h2 className="h-sm">Review prompts</h2>
                <div className="indicators">
                  {(evidence ? e.indicators : e.indicators.map((i) => ({ ...i, state: 'raised' as const, evidence: [] }))).map(
                    (i) => (
                      <IndicatorCard key={i.rule} i={i} />
                    ),
                  )}
                </div>
              </section>
            )}
            {nur && (
              <section className="plan">
                <h2 className="h-sm">Wound and care plan</h2>
                {edit ? (
                  <>
                    <ProfileForm o={nur} e={{ ...e, profile: edit }} onChange={setEdit} />
                    {note && (
                      <p className="error" role="alert">
                        {note}
                      </p>
                    )}
                    <div className="chips">
                      <button className="btn sm primary" onClick={saveProfile}>
                        Save plan
                      </button>
                      <button className="btn sm ghost" onClick={() => setEdit(null)}>
                        Cancel
                      </button>
                    </div>
                  </>
                ) : (
                  <>
                    <dl className="facts wide">
                      <div>
                        <dt>Type</dt>
                        <dd>
                          {nur.types[e.profile.type ?? 'unknown']}
                          {e.profile.category && `, category ${e.profile.category}`}
                        </dd>
                      </div>
                      {e.profile.abpi && (
                        <div>
                          <dt>ABPI</dt>
                          <dd>{e.profile.abpi.toFixed(2)}</dd>
                        </div>
                      )}
                      <div>
                        <dt>Next dressing change</dt>
                        <dd>{e.next_dressing ? day(e.next_dressing) : 'Not planned'}</dd>
                      </div>
                      {!!e.profile.factors?.length && (
                        <div>
                          <dt>Slows healing</dt>
                          <dd>{e.profile.factors.map((k) => nur.factors[k].toLowerCase()).join(', ')}</dd>
                        </div>
                      )}
                      <div>
                        <dt>Allergies</dt>
                        <dd>
                          {e.profile.allergies?.length
                            ? e.profile.allergies.map((k) => nur.allergies[k].toLowerCase()).join(', ')
                            : 'None recorded'}
                        </dd>
                      </div>
                    </dl>
                    {user?.role !== 'admin' && (
                      <div>
                        <button className="btn sm ghost" onClick={() => setEdit(e.profile)}>
                          Edit plan
                        </button>
                      </div>
                    )}
                  </>
                )}
              </section>
            )}
          </div>
        </div>
      )}
    </>
  )
}
