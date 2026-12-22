import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, type ApiError, signedIn, startDemo } from '../api'
import { readyToSend } from '../photo'
import cards from '../samples.json'
import type { Analysis, Pt } from '../types'
import { Icon, Logo } from '../ui/bits'
import { Camera } from '../ui/Camera'
import { Tracer } from '../ui/Tracer'

type Area = { area_cm2: number; area_low?: number; area_high?: number }
type Found = Analysis & { area: Area | null }
type Row = {
  at: string
  card: number
  true_cm2: number
  measured_cm2: number | null
  grade: string
  outline: 'model' | 'edited' | 'none'
  sure: boolean
  shown_on: string
  device: string
}
const KEY = 'woundlens-phone-test'
const COLUMNS: (keyof Row)[] = ['at', 'card', 'true_cm2', 'measured_cm2', 'grade', 'outline', 'sure', 'shown_on', 'device']
const load = (): Row[] => {
  try {
    return JSON.parse(localStorage.getItem(KEY) ?? '[]')
  } catch {
    return []
  }
}
const off = (r: Row) => (r.measured_cm2! / r.true_cm2 - 1) * 100
const START = 'Tap the middle of it.'
const post = async <T,>(path: string, init: Parameters<typeof api>[1]) => {
  if (!signedIn()) await startDemo()
  try {
    return await api<T>(path, { method: 'POST', ...init })
  } catch (e) {
    if ((e as ApiError).status !== 401) throw e
    await startDemo() // the private workspace is deleted after a day
    return api<T>(path, { method: 'POST', ...init })
  }
}

/** Photograph a card of known size, tap it, and see how far off the measurement is. Photos are never stored. */
export default function Test() {
  const [rows, setRows] = useState(load)
  const [card, setCard] = useState<number | null>(() => {
    const last = load().at(-1)?.card
    return last && last < cards.length ? last + 1 : 1
  })
  const [on, setOn] = useState<'screen' | 'paper'>('screen')
  const [camera, setCamera] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [shot, setShot] = useState<{ url: string; file: Blob; a: Found } | null>(null)
  const [poly, setPoly] = useState<Pt[]>([])
  const [area, setArea] = useState<Area | null>(null)
  const [found, setFound] = useState<{ sure: boolean; edited: boolean; none: boolean } | null>(null)
  const [hint, setHint] = useState(START)
  const [install, setInstall] = useState<any>(null)
  const turn = useRef(0)
  const c = cards.find((x) => x.id === card)

  useEffect(() => {
    const keep = (e: Event) => {
      e.preventDefault()
      setInstall(e)
    }
    addEventListener('beforeinstallprompt', keep)
    return () => removeEventListener('beforeinstallprompt', keep)
  }, [])
  useEffect(() => () => void (shot && URL.revokeObjectURL(shot.url)), [shot])
  useEffect(() => {
    scrollTo(0, 0) // newer browsers return a promise here, which React must not see
  }, [shot])

  const save = (next: Row[]) => {
    setRows(next)
    try {
      localStorage.setItem(KEY, JSON.stringify(next))
    } catch {
      setError('This browser is not keeping results. Export them before you close it.')
    }
  }
  // the live tips need a session, so make one before the camera opens
  const open = async () => {
    setBusy(true)
    setError('')
    try {
      if (!signedIn()) await startDemo()
      setCamera(true)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }
  const take = async (b: Blob) => {
    setCamera(false)
    setBusy(true)
    setError('')
    try {
      const file = (await readyToSend(b)).photo
      const f = new FormData()
      f.append('photo', file, 'photo.jpg')
      const a = await post<Found>('/lab/analyse', { body: f })
      setPoly([])
      setArea(null)
      setFound(null)
      setHint(START)
      setShot({ url: URL.createObjectURL(file), file, a })
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }
  const tap = async ([x, y]: Pt) => {
    setHint('Finding the edge.')
    try {
      const f = new FormData()
      f.append('photo', shot!.file, 'photo.jpg')
      const r = await post<Found>(`/lab/analyse?x=${x}&y=${y}`, { body: f })
      const s = r.suggestion
      setPoly(s?.polygon ?? [])
      setArea(r.area)
      setFound({ sure: !!s?.trusted, edited: false, none: !s?.polygon })
      setHint(
        !s?.polygon
          ? 'No open wound found there. Tap again, or draw around it.'
          : s.trusted
            ? 'Drag any point to fix the edge.'
            : 'The model is unsure. Check every part of the edge.',
      )
    } catch (e) {
      setHint((e as Error).message)
    }
  }
  const change = (p: Pt[]) => {
    setPoly(p)
    setFound((x) => (p.length > 2 ? { sure: x?.sure ?? true, edited: true, none: false } : null))
    setArea(null)
  }
  // measure again once the finger has stopped moving
  useEffect(() => {
    const corners = shot?.a.quality.marker?.corners
    if (!found?.edited || !corners || poly.length < 3) return
    const mine = ++turn.current
    const t = setTimeout(() => {
      post<Area>('/lab/area', { json: { polygon: poly, corners, width: shot!.a.width, height: shot!.a.height } })
        .then((r) => mine === turn.current && setArea(r))
        .catch((e) => mine === turn.current && setHint(e.message))
    }, 450)
    return () => {
      clearTimeout(t)
      turn.current++
    }
  }, [poly, found?.edited, shot])

  const keep = () => {
    if (c && shot && found)
      save([
        ...rows,
        {
          at: new Date().toISOString(),
          card: c.id,
          true_cm2: c.area,
          measured_cm2: found.none ? null : (area?.area_cm2 ?? null),
          grade: shot.a.quality.grade,
          outline: found.none ? 'none' : found.edited ? 'edited' : 'model',
          sure: found.sure,
          shown_on: on,
          device: navigator.userAgent.replaceAll('"', ''),
        },
      ])
    if (card) setCard(card < cards.length ? card + 1 : 1)
    setShot(null)
  }
  const share = async () => {
    const text = [COLUMNS.join(','), ...rows.map((r) => COLUMNS.map((k) => `"${r[k] ?? ''}"`).join(','))].join('\n')
    const file = new File([text], 'woundlens-phone-test.csv', { type: 'text/csv' })
    if (navigator.canShare?.({ files: [file] })) return navigator.share({ files: [file] }).catch(() => {})
    const a = document.createElement('a')
    a.href = URL.createObjectURL(file)
    a.download = file.name
    a.click()
    setTimeout(() => URL.revokeObjectURL(a.href), 5000)
  }

  const measured = rows.filter((r) => r.true_cm2 > 0 && r.measured_cm2 !== null)
  const missed = rows.filter((r) => r.true_cm2 > 0 && r.outline === 'none').length
  const tricks = rows.filter((r) => r.true_cm2 === 0)
  const mean = measured.reduce((t, r) => t + Math.abs(off(r)), 0) / (measured.length || 1)
  const marker = shot?.a.quality.marker
  const issues = shot?.a.quality.checks.filter((x) => x.level !== 'pass') ?? []
  const canSave = !!found && (found.none || !marker || !!area)
  const iphone = /iPhone|iPad/.test(navigator.userAgent) && !matchMedia('(display-mode: standalone)').matches

  return (
    <div className="visit tester">
      <header className="bar">
        <Logo />
        <Link to="/try" className="small">
          Full nurse visit
        </Link>
      </header>
      <main>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        {!shot && (
          <>
            <h1>
              Try to <em>fool it.</em>
            </h1>
            <p className="lead">
              Photograph a sample card and see how close it gets. Some cards are scars or bruises, not wounds.
            </p>
            <p className="small">
              Open <Link to="/cards">the sample cards</Link> on a laptop, or{' '}
              <a href="samples/cards.pdf" target="_blank" rel="noreferrer">
                print them
              </a>
              . Hold your phone sideways to fit the whole card.
            </p>
            <div className="field">
              <span>Which card?</span>
              <div className="chips">
                {cards.map((x) => (
                  <button key={x.id} className="chip num" aria-pressed={card === x.id} onClick={() => setCard(x.id)}>
                    {x.id}
                  </button>
                ))}
                <button className="chip" aria-pressed={card === null} onClick={() => setCard(null)}>
                  Something else
                </button>
              </div>
            </div>
            {card ? (
              <div className="field">
                <span>Shown on</span>
                <div className="chips">
                  {(['screen', 'paper'] as const).map((x) => (
                    <button key={x} className="chip" aria-pressed={on === x} onClick={() => setOn(x)}>
                      {x === 'screen' ? 'A screen' : 'Paper'}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              <p className="small">
                It finds open wounds, not scars, moles or rashes. For a size, put the printed marker beside it. The photo is
                measured and not stored. This is a student prototype, so ask a pharmacist, nurse or NHS 111 about a real wound.
              </p>
            )}
            <div className="v-foot">
              <button className="btn primary" disabled={busy} onClick={open}>
                <Icon name="camera" />
                {busy ? 'One moment' : 'Take photo'}
              </button>
              <label className={`btn ghost ${busy ? 'off' : ''}`}>
                <Icon name="upload" />
                Choose a photo
                <input
                  className="sr"
                  type="file"
                  accept="image/jpeg,image/png"
                  disabled={busy}
                  onChange={(e) => {
                    const f = e.target.files?.[0]
                    e.target.value = ''
                    if (f) take(f)
                  }}
                />
              </label>
            </div>
            {rows.length > 0 && (
              <section className="tally">
                <h2 className="h-sm">Your results</h2>
                <p>
                  {measured.length > 0 && `${mean.toFixed(1)}% off on average over ${measured.length}. `}
                  {missed > 0 && `${missed} missed. `}
                  {tricks.length > 0 &&
                    `Not fooled by ${tricks.filter((r) => r.outline === 'none').length} of ${tricks.length} trick cards.`}
                </p>
                <ul>
                  {rows
                    .map((r, i) => (
                      <li key={r.at + i}>
                        <b>Card {r.card}</b>
                        <span className="num">
                          {r.true_cm2
                            ? r.measured_cm2 !== null
                              ? `${r.measured_cm2.toFixed(1)} of ${r.true_cm2.toFixed(1)} cm²`
                              : r.outline === 'none'
                                ? 'Missed'
                                : 'No marker, no size'
                            : r.outline === 'none'
                              ? 'Not fooled'
                              : r.sure
                                ? 'Fooled'
                                : 'Unsure'}
                        </span>
                        <span className="num">
                          {r.true_cm2 && r.measured_cm2 !== null ? `${Math.abs(off(r)).toFixed(1)}% off` : ''}
                        </span>
                      </li>
                    ))
                    .reverse()}
                </ul>
                <div className="chips">
                  <button className="btn ghost sm" onClick={share}>
                    Export results
                  </button>
                  <button className="btn ghost sm" onClick={() => confirm('Delete these results from this phone?') && save([])}>
                    Delete
                  </button>
                </div>
              </section>
            )}
            {install ? (
              <button className="btn ghost" onClick={() => install.prompt().finally(() => setInstall(null))}>
                Add WoundLens to this phone
              </button>
            ) : (
              iphone && <p className="small">To keep it on your phone, tap Share in Safari, then Add to Home Screen.</p>
            )}
          </>
        )}
        {shot && (
          <>
            <h1>
              {found?.none ? (
                <>
                  No open <em>wound.</em>
                </>
              ) : area ? (
                <>
                  <span className="num">{area.area_cm2.toFixed(1)}</span> <em>cm²</em>
                </>
              ) : found ? (
                <>
                  Edge <em>found.</em>
                </>
              ) : (
                <>
                  Tap the <em>wound.</em>
                </>
              )}
            </h1>
            {found && (
              <p
                className={`verdict-line ${c && !found.none && (c.area === 0 || Math.abs((area?.area_cm2 ?? c.area) / c.area - 1) > 0.1) ? 'bad' : ''}`}
              >
                {!c
                  ? area
                    ? 'Measured, with nothing to check it against.'
                    : ''
                  : c.area === 0
                    ? found.none
                      ? `Right. This is a ${c.kind.toLowerCase()}.`
                      : found.sure
                        ? `Fooled. This is a ${c.kind.toLowerCase()}.`
                        : `It was unsure, and it should be. This is a ${c.kind.toLowerCase()}.`
                    : found.none
                      ? `Missed. There is a ${c.area.toFixed(1)} cm² wound here.`
                      : area
                        ? `The true size is ${c.area.toFixed(1)} cm². That is ${Math.abs((area.area_cm2 / c.area - 1) * 100).toFixed(1)}% off.`
                        : ''}
              </p>
            )}
            <p className="lead" role="status">
              {hint}
            </p>
            {!marker && <p className="small">No marker in view, so there is no size.</p>}
            <Tracer
              src={shot.url}
              width={shot.a.width}
              height={shot.a.height}
              value={poly}
              marker={marker?.corners}
              suggestion={null}
              trusted={false}
              onTap={tap}
              onChange={change}
            />
            {issues.length > 0 && (
              <ul className="checks">
                {issues.map((x) => (
                  <li key={x.name} className={x.level}>
                    <Icon name={x.level === 'warn' ? 'warn' : 'cross'} size={18} />
                    <span>{x.message}</span>
                  </li>
                ))}
              </ul>
            )}
            <div className="v-foot">
              <button className="btn primary" disabled={!canSave} onClick={keep}>
                {c ? 'Save and next card' : 'Done'}
                <Icon name="arrow" />
              </button>
              <button className="btn ghost" onClick={() => setShot(null)}>
                Retake
              </button>
            </div>
          </>
        )}
      </main>
      {camera && <Camera onShot={take} onClose={() => setCamera(false)} />}
    </div>
  )
}
