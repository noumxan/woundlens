import { AnimatePresence, motion } from 'motion/react'
import QRCode from 'qrcode'
import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, ApiError, day, DEMO, inDemo } from '../api'
import { readyToSend } from '../photo'
import { pickSample, samples } from '../demo/adapter'
import type { Assessment, Bed, Care, Episode, NursingOptions, Observations, Pt, SafetyOptions, Suggestion, User } from '../types'
import { ease, Icon, Logo, Verdict } from '../ui/bits'
import { BedForm, CareForm, isLeg, Prompts } from '../ui/Bed'
import { Discrepancies, SafetyBanner } from '../ui/Safety'
import { Tracer } from '../ui/Tracer'

const STEP = ['Photo', 'Check', 'Trace', 'Bed', 'Signs', 'Vitals', 'Care', 'Hand over']
const VITALS = [
  ['resp_rate', 'Breathing rate', '/min', 4, 60, 1],
  ['spo2', 'Oxygen saturation', '%', 50, 100, 1],
  ['pulse', 'Pulse', 'bpm', 20, 220, 1],
  ['systolic', 'Systolic pressure', 'mmHg', 50, 260, 1],
  ['temp', 'Temperature', '°C', 30, 43, 0.1],
] as const
const EXUDATE = ['none', 'light', 'moderate', 'heavy']

function Camera({ last, onShot, onClose }: { last?: Assessment; onShot: (b: Blob) => void; onClose: () => void }) {
  const video = useRef<HTMLVideoElement>(null)
  const [error, setError] = useState('')
  const [ghost, setGhost] = useState(true)
  const [coach, setCoach] = useState<{ ready: boolean; tip: string; level: [number, number] | null } | null>(null)
  useEffect(() => {
    // send a small frame about twice a second, never more than one at a time
    let on = true
    const c = document.createElement('canvas')
    const tick = async () => {
      const v = video.current
      if (v?.videoWidth) {
        c.width = Math.min(960, v.videoWidth)
        c.height = Math.round((c.width * v.videoHeight) / v.videoWidth)
        c.getContext('2d')!.drawImage(v, 0, 0, c.width, c.height)
        const b = await new Promise<Blob | null>((r) => c.toBlob(r, 'image/jpeg', 0.8))
        if (b && on) {
          const f = new FormData()
          f.append('photo', b, 'frame.jpg')
          try {
            const r = await api<typeof coach>(`/lab/coach?scale=${v.videoWidth / c.width}`, { method: 'POST', body: f })
            if (on) setCoach(r)
          } catch {
            if (on) setCoach(null)
          }
        }
      }
      if (on) setTimeout(tick, 450)
    }
    tick()
    return () => {
      on = false
    }
  }, [])
  useEffect(() => {
    let stream: MediaStream | undefined,
      gone = false
    const get = navigator.mediaDevices?.getUserMedia({
      video: { facingMode: 'environment', width: { ideal: 1920 }, height: { ideal: 1440 } },
    })
    if (!get) {
      setError('This browser cannot open the camera here. Choose a photo instead.')
      return
    }
    get
      .then((s) => {
        stream = s
        if (gone) s.getTracks().forEach((t) => t.stop())
        else if (video.current) video.current.srcObject = s
      })
      .catch(() => setError('The camera is blocked. Allow it in your browser settings, or choose a photo instead.'))
    return () => {
      gone = true
      stream?.getTracks().forEach((t) => t.stop())
    }
  }, [])
  const shoot = () => {
    const v = video.current!,
      c = document.createElement('canvas')
    c.width = v.videoWidth
    c.height = v.videoHeight
    c.getContext('2d')!.drawImage(v, 0, 0)
    c.toBlob((b) => b && onShot(b), 'image/jpeg', 0.94)
  }
  const p = last?.measurement?.polygon,
    m = last?.quality.marker?.corners,
    pts = (q: Pt[]) => q.map((x) => x.join(',')).join(' ')
  return (
    <div className="camera" role="dialog" aria-modal="true" aria-label="Camera">
      <video ref={video} autoPlay playsInline muted />
      {ghost && last && (
        <svg viewBox={`0 0 ${last.image.width} ${last.image.height}`} preserveAspectRatio="xMidYMid slice" aria-hidden="true">
          {p && <polygon points={pts(p)} />}
          {m && <polygon points={pts(m)} />}
        </svg>
      )}
      {coach?.level && (
        <div className={`level ${coach.ready ? 'ok' : ''}`} aria-hidden="true">
          <i style={{ transform: `translate(${coach.level[0] * 90}px, ${coach.level[1] * 90}px)` }} />
        </div>
      )}
      <p className={`cam-tip ${coach?.ready ? 'ok' : ''}`} aria-live="polite">
        {error ||
          coach?.tip ||
          (last ? 'Line up with last visit. Keep the marker flat.' : 'Fill the frame. Keep the marker flat beside the wound.')}
      </p>
      <div className="cam-bar">
        <button className="btn sm" onClick={onClose}>
          Close
        </button>
        <button className={`shutter ${coach?.ready ? 'ok' : ''}`} onClick={shoot} disabled={!!error} aria-label="Take photo" />
        {last ? (
          <button className="btn sm" aria-pressed={ghost} onClick={() => setGhost(!ghost)}>
            Outline {ghost ? 'on' : 'off'}
          </button>
        ) : (
          <span />
        )}
      </div>
    </div>
  )
}

function Glasses({
  quiet,
  episode,
  assessment,
  onPhoto,
  onCommand,
}: {
  /** keep the link alive without showing the pairing panel */
  quiet: boolean
  episode: number
  assessment?: number
  onPhoto: (id: number) => void
  onCommand: (c: string) => void
}) {
  const [s, setS] = useState<{ code: string; qr: string; url: string } | null>(null)
  const [paired, setPaired] = useState(false)
  const [error, setError] = useState('')
  const seen = useRef<string | null>(null),
    cb = useRef({ onPhoto, onCommand, assessment })
  cb.current = { onPhoto, onCommand, assessment }
  const start = async () => {
    setError('')
    try {
      const { code } = await api<{ code: string }>(`/glass/sessions?episode_id=${episode}`, { method: 'POST' })
      const url = `${location.origin}${location.pathname}#/glass?code=${code}`
      setS({ code, url, qr: await QRCode.toDataURL(url, { margin: 1, width: 360, color: { dark: '#10303c' } }) })
    } catch (e) {
      setError((e as Error).message)
    }
  }
  useEffect(() => {
    if (!s) return
    const id = setInterval(async () => {
      try {
        const r = await api<{ paired: boolean; command: string | null; command_at: string | null; assessment_id: number | null }>(
          `/glass/${s.code}/phone`,
        )
        setPaired(r.paired)
        if (r.command_at && r.command_at !== seen.current) {
          seen.current = r.command_at
          cb.current.onCommand(r.command!)
        }
        if (r.assessment_id && !cb.current.assessment) cb.current.onPhoto(r.assessment_id)
      } catch (e) {
        if ((e as ApiError).status === 404) {
          setS(null)
          setPaired(false)
        }
      }
    }, 1500)
    return () => clearInterval(id)
  }, [s])
  useEffect(() => {
    if (s && paired && assessment) api(`/glass/${s.code}/link/${assessment}`, { method: 'POST' }).catch(() => {})
  }, [s, paired, assessment])
  if (quiet && !paired) return null
  if (paired)
    return (
      <p className="glass-note">
        <Icon name="glasses" />
        Glasses connected
      </p>
    )
  if (!s)
    return (
      <>
        <button className="btn sm ghost" onClick={start}>
          <Icon name="glasses" />
          Use smart glasses
        </button>
        {error && <p className="error">{error}</p>}
      </>
    )
  return (
    <div className="glass-pair">
      <img src={s.qr} alt="QR code that opens WoundLens on the glasses" width="150" height="150" />
      <div>
        <p>Open this on the glasses, or enter the code.</p>
        <p className="code num">{s.code}</p>
        <p className="small">Works once, for 30 minutes.</p>
      </div>
    </div>
  )
}

const START = 'Tap the middle of the wound and the model finds its edge. You can also draw around it.'

export default function Visit() {
  const { id } = useParams()
  const nav = useNavigate()
  const [e, setE] = useState<Episode | null>(null)
  const [opt, setOpt] = useState<SafetyOptions | null>(null)
  const [step, setStep] = useState(0)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [camera, setCamera] = useState(false)
  const [exudate, setExudate] = useState('')
  const [pain, setPain] = useState<number | null>(null)
  const [a, setA] = useState<Assessment | null>(null)
  const [poly, setPoly] = useState<Pt[]>([])
  const [source, setSource] = useState<'manual' | 'model' | 'model_edited'>('manual')
  const [obs, setObs] = useState<Observations>({ signs: [], red_flags: [] })
  const [text, setText] = useState('')
  const [nur, setNur] = useState<NursingOptions | null>(null)
  const [bed, setBed] = useState<Bed>({})
  const [care, setCare] = useState<Care>({})
  const [copied, setCopied] = useState(false)
  const top = useRef<HTMLHeadingElement>(null)
  const load = useCallback(() => api<Episode>(`/episodes/${id}`).then(setE), [id])
  useEffect(() => {
    load().catch((x) => (x.status === 401 ? nav('/login') : setError(x.message)))
    api<SafetyOptions>('/safety/options')
      .then(setOpt)
      .catch(() => {})
    api<NursingOptions>('/nursing/options')
      .then(setNur)
      .catch(() => {})
  }, [load, nav])
  useEffect(() => {
    scrollTo(0, 0)
    if (step) top.current?.focus()
  }, [step])
  const last = e?.assessments.filter((x) => x.id !== a?.id && x.quality.grade !== 'C' && x.measurement).at(-1)
  const act = async (f: () => Promise<void>) => {
    setBusy(true)
    setError('')
    try {
      await f()
    } catch (x) {
      setError((x as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const [sandbox, setSandbox] = useState(inDemo)
  useEffect(() => {
    if (!DEMO)
      api<User>('/auth/me')
        .then((u) => setSandbox(!!u.workspace?.demo))
        .catch(() => {})
  }, [])

  const upload = (b: Blob | null) =>
    act(async () => {
      setCamera(false)
      const f = new FormData()
      if (b) {
        const { photo, date } = await readyToSend(b)
        f.append('photo', photo, 'photo.jpg')
        if (date) f.append('camera_date', date)
      }
      f.append('taken_on', new Date().toLocaleDateString('en-CA'))
      f.append('exudate', exudate)
      if (pain !== null) f.append('pain', String(pain))
      const x = await api<Assessment>(`/episodes/${id}/assessments`, { method: 'POST', body: f })
      const full = (await api<Episode>(`/episodes/${id}`)).assessments.find((q) => q.id === x.id) ?? x
      setA(full)
      setPoly([])
      setStep(1)
    })
  const fromGlasses = (aid: number) => {
    load()
    api<Episode>(`/episodes/${id}`).then((x) => {
      const q = x.assessments.find((y) => y.id === aid)
      if (q) {
        setE(x)
        setA(q)
        setExudate(q.exudate)
        setStep(1)
      }
    })
  }
  const [hint, setHint] = useState(START)
  const outline = async ([x, y]: Pt) => {
    setHint('Finding the edge.')
    try {
      const s = await api<Suggestion>(`/assessments/${a!.id}/outline`, { method: 'POST', json: { x, y } })
      if (!s.polygon) return setHint('No clear edge there. Draw around the wound with your finger.')
      setPoly(s.polygon)
      setSource('model')
      setHint(
        s.trusted
          ? 'Drag any point to fix it, or tap the line to add one.'
          : 'The model is unsure here. Check every part of the edge and drag the points to fix it.',
      )
    } catch (x) {
      setHint((x as Error).message)
    }
  }
  const saveBoundary = () =>
    act(async () => {
      const r = await api<{ assessment: Assessment }>(`/assessments/${a!.id}/boundary`, {
        method: 'PUT',
        json: { polygon: poly, source },
      })
      setA({ ...a!, ...r.assessment, comparability: a!.comparability })
      setStep(3)
    })
  const before = e?.assessments.filter((x) => x.id !== a?.id).at(-1)
  const saveRecord = (next: number) =>
    act(async () => {
      const r = await api<Assessment>(`/assessments/${a!.id}/record`, { method: 'PUT', json: { bed, care } })
      setA({ ...a!, ...r, comparability: a!.comparability })
      if (next === 7) {
        setText((await api<{ text: string }>(`/assessments/${a!.id}/handover`)).text)
        await load()
      }
      setStep(next)
    })
  const saveObs = (next: number) =>
    act(async () => {
      const r = await api<Assessment>(`/assessments/${a!.id}/observations`, { method: 'PUT', json: obs })
      setA({ ...a!, ...r, comparability: a!.comparability })
      setStep(next)
    })
  const flip = (k: 'signs' | 'red_flags', v: string) =>
    setObs({ ...obs, [k]: obs[k].includes(v) ? obs[k].filter((x) => x !== v) : [...obs[k], v] })
  const chip = (k: 'signs' | 'red_flags', v: string, label: string, cls = '') => (
    <button key={v} type="button" className={`chip ${cls}`} aria-pressed={obs[k].includes(v)} onClick={() => flip(k, v)}>
      {label}
    </button>
  )
  const fail = a?.quality.grade === 'C'

  return (
    <div className="visit">
      <header className="bar">
        <Logo />
        <div className="v-steps" aria-label={`Step ${step + 1} of ${STEP.length}, ${STEP[step]}`} role="img">
          {STEP.map((s, i) => (
            <span key={s} className={i < step ? 'done' : i === step ? 'on' : ''}>
              <i />
              <b>{s}</b>
            </span>
          ))}
        </div>
        <Link to={e ? `/episode/${e.id}` : '/patients'} className="small">
          Leave
        </Link>
      </header>
      <main>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        <AnimatePresence mode="wait" initial={false}>
          <motion.div
            key={step}
            className="v-step"
            initial={{ opacity: 0, x: 36 }}
            animate={{ opacity: 1, x: 0 }}
            exit={{ opacity: 0, x: -24 }}
            transition={{ duration: 0.32, ease }}
          >
            {step === 0 && e && (
              <>
                <h1 ref={top} tabIndex={-1}>
                  {e.patient.name}, <em>{e.site.toLowerCase()}</em>
                </h1>
                <div className="field">
                  <span>Exudate today</span>
                  <div className="chips">
                    {EXUDATE.map((x) => (
                      <button key={x} type="button" className="chip" aria-pressed={exudate === x} onClick={() => setExudate(x)}>
                        {x[0].toUpperCase() + x.slice(1)}
                      </button>
                    ))}
                  </div>
                </div>
                <div className="field">
                  <span>Pain, 0 to 10</span>
                  <div className="pain">
                    {Array.from({ length: 11 }, (_, i) => (
                      <button
                        key={i}
                        type="button"
                        aria-pressed={pain === i}
                        aria-label={`Pain ${i}`}
                        onClick={() => setPain(pain === i ? null : i)}
                      >
                        {i}
                      </button>
                    ))}
                  </div>
                </div>
                {(DEMO || sandbox) && (
                  <div className="field">
                    <span>{exudate ? 'Choose a photo to submit' : 'Choose the exudate first, then a photo'}</span>
                    <div className="samples">
                      {samples.map((s, i) => (
                        <button
                          key={s.name}
                          disabled={!exudate || busy}
                          onClick={() => {
                            pickSample(i)
                            if (DEMO) upload(null)
                            else act(async () => upload(await (await fetch(s.image)).blob()))
                          }}
                        >
                          <img src={s.image} alt="" />
                          <span>{s.name}</span>
                        </button>
                      ))}
                    </div>
                  </div>
                )}
                {!DEMO && (
                  <div className="v-foot">
                    <button
                      className={`btn ${sandbox ? 'ghost' : 'primary'}`}
                      disabled={!exudate || busy}
                      onClick={() => setCamera(true)}
                    >
                      <Icon name="camera" />
                      {busy ? 'Checking the photo' : 'Take photo'}
                    </button>
                    <label className={`btn ghost ${!exudate || busy ? 'off' : ''}`}>
                      <Icon name="upload" />
                      Choose a photo
                      <input
                        className="sr"
                        type="file"
                        accept="image/jpeg,image/png"
                        disabled={!exudate || busy}
                        onChange={(x) => {
                          const f = x.target.files?.[0]
                          if (f) upload(f)
                        }}
                      />
                    </label>
                  </div>
                )}
                {sandbox && (
                  <p className="small">
                    This is a public demo. Print the marker and try it on a drawing, never on a real patient.
                  </p>
                )}
              </>
            )}
            {step === 1 && a && (
              <>
                <h1 ref={top} tabIndex={-1}>
                  {fail ? (
                    <>
                      Take it <em>again.</em>
                    </>
                  ) : a.quality.grade === 'A' ? (
                    <>
                      Good <em>photo.</em>
                    </>
                  ) : (
                    <>
                      Good <em>enough.</em>
                    </>
                  )}
                </h1>
                <div className="v-two">
                  <img src={a.image.url} alt="The photo you just took" />
                  <div>
                    <ul className="checks">
                      {a.quality.checks.map((c, i) => (
                        <motion.li
                          key={c.name}
                          className={c.level}
                          initial={{ opacity: 0, x: -10 }}
                          animate={{ opacity: 1, x: 0 }}
                          transition={{ delay: 0.1 + i * 0.09 }}
                        >
                          <Icon name={c.level === 'pass' ? 'check' : c.level === 'warn' ? 'warn' : 'cross'} size={19} />
                          <span>{c.message}</span>
                        </motion.li>
                      ))}
                    </ul>
                    {a.comparability && (
                      <div className="v-cmp">
                        <Verdict c={a.comparability.label} />
                        <span className="small">with {last ? day(last.taken_on) : 'the last visit'}</span>
                      </div>
                    )}
                  </div>
                </div>
                <div className="v-foot">
                  {fail ? (
                    <>
                      <button className="btn primary" onClick={() => setStep(0)}>
                        Retake
                      </button>
                      <button className="btn ghost" onClick={() => setStep(a.quality.marker ? 2 : 3)}>
                        Carry on, marked as weak evidence
                      </button>
                    </>
                  ) : (
                    <button className="btn primary" onClick={() => setStep(2)}>
                      Trace the wound
                      <Icon name="arrow" />
                    </button>
                  )}
                </div>
                {fail && !DEMO && (
                  <p className="small">A retake replaces this photo. The audit log keeps a fingerprint of the failed one.</p>
                )}
              </>
            )}
            {step === 2 && a && (
              <>
                <h1 ref={top} tabIndex={-1}>
                  {poly.length > 2 ? (
                    <>
                      Check the <em>edge.</em>
                    </>
                  ) : (
                    <>
                      Tap the <em>wound.</em>
                    </>
                  )}
                </h1>
                <p className="lead" role="status">
                  {hint}
                </p>
                <Tracer
                  src={a.image.url}
                  width={a.image.width}
                  height={a.image.height}
                  value={poly}
                  marker={a.quality.marker?.corners}
                  suggestion={a.suggestion?.polygon ?? null}
                  trusted={!!a.suggestion?.trusted}
                  onTap={outline}
                  onChange={(p, how) => {
                    setPoly(p)
                    setSource(
                      how === 'model' ? 'model' : how === 'draw' ? 'manual' : source === 'manual' ? 'manual' : 'model_edited',
                    )
                  }}
                />
                <div className="v-foot">
                  <button className="btn primary" disabled={poly.length < 3 || busy} onClick={saveBoundary}>
                    {busy ? 'Measuring' : 'Measure'}
                    <Icon name="arrow" />
                  </button>
                </div>
              </>
            )}
            {step === 3 && nur && (
              <>
                <h1 ref={top} tabIndex={-1}>
                  The wound <em>bed.</em>
                </h1>
                {before?.bed?.tissue && !Object.keys(bed).length && (
                  <div className="chips">
                    <button type="button" className="btn sm ghost" onClick={() => setBed(before.bed!)}>
                      Start from {day(before.taken_on)}
                    </button>
                  </div>
                )}
                <BedForm o={nur} v={bed} onChange={setBed} />
                <div className="v-foot">
                  <button className="btn primary" disabled={busy} onClick={() => saveRecord(4)}>
                    {Object.keys(bed).length ? 'Next' : 'Skip'}
                    <Icon name="arrow" />
                  </button>
                </div>
              </>
            )}
            {step === 4 && opt && (
              <>
                <h1 ref={top} tabIndex={-1}>
                  What do you <em>see?</em>
                </h1>
                {(
                  [
                    ['Around the wound', { ...opt.signs.overt, ...opt.signs.covert }],
                    ['Spreading', opt.signs.spreading],
                    ['The patient', opt.signs.systemic],
                  ] as const
                ).map(([t, g]) => (
                  <div className="field" key={t}>
                    <span>{t}</span>
                    <div className="chips">{Object.entries(g).map(([k, l]) => chip('signs', k, l))}</div>
                  </div>
                ))}
                <div className="v-foot">
                  <button className="btn primary" disabled={busy} onClick={() => saveObs(5)}>
                    {obs.signs.length ? 'Next' : 'None of these'}
                    <Icon name="arrow" />
                  </button>
                </div>
              </>
            )}
            {step === 5 && opt && (
              <>
                <h1 ref={top} tabIndex={-1}>
                  Vital <em>signs</em>
                </h1>
                <div className="vitals">
                  {VITALS.map(([k, n, u, lo, hi, st]) => (
                    <label key={k} className="field">
                      <span>{n}</span>
                      <div className="unit">
                        <input
                          className="input num"
                          type="number"
                          inputMode="decimal"
                          min={lo}
                          max={hi}
                          step={st}
                          value={(obs[k] as number) ?? ''}
                          onChange={(x) => setObs({ ...obs, [k]: x.target.value === '' ? null : +x.target.value })}
                        />
                        <i>{u}</i>
                      </div>
                    </label>
                  ))}
                  <label className="field">
                    <span>Alertness</span>
                    <select
                      className="input"
                      value={obs.acvpu ?? ''}
                      onChange={(x) => setObs({ ...obs, acvpu: x.target.value || null })}
                    >
                      <option value="">Not checked</option>
                      <option value="A">Alert</option>
                      <option value="C">New confusion</option>
                      <option value="V">Responds to voice</option>
                      <option value="P">Responds to pain</option>
                      <option value="U">Unresponsive</option>
                    </select>
                  </label>
                </div>
                <div className="chips">
                  <button
                    type="button"
                    className="chip"
                    aria-pressed={!!obs.on_oxygen}
                    onClick={() => setObs({ ...obs, on_oxygen: !obs.on_oxygen })}
                  >
                    On oxygen
                  </button>
                  <button
                    type="button"
                    className="chip"
                    aria-pressed={!!obs.spo2_scale2}
                    onClick={() => setObs({ ...obs, spo2_scale2: !obs.spo2_scale2 })}
                  >
                    Target oxygen 88 to 92%, set by a clinician
                  </button>
                </div>
                <div className="field">
                  <span>Red flags</span>
                  <div className="chips">
                    {Object.entries(opt.red_flags).map(([k, r]) => chip('red_flags', k, r.label, r.level))}
                  </div>
                </div>
                <details>
                  <summary>Add a ruler check</summary>
                  <div className="vitals">
                    {(
                      [
                        ['ruler_length', 'Longest length'],
                        ['ruler_width', 'Widest width'],
                      ] as const
                    ).map(([k, n]) => (
                      <label key={k} className="field">
                        <span>{n}</span>
                        <div className="unit">
                          <input
                            className="input num"
                            type="number"
                            inputMode="decimal"
                            min="0.1"
                            max="60"
                            step="0.1"
                            value={obs[k] ?? ''}
                            onChange={(x) => setObs({ ...obs, [k]: x.target.value === '' ? null : +x.target.value })}
                          />
                          <i>cm</i>
                        </div>
                      </label>
                    ))}
                  </div>
                </details>
                <div className="v-foot">
                  <button className="btn primary" disabled={busy} onClick={() => saveObs(6)}>
                    {busy ? 'Checking' : 'Next'}
                    <Icon name="arrow" />
                  </button>
                </div>
              </>
            )}
            {step === 6 && nur && e && (
              <>
                <h1 ref={top} tabIndex={-1}>
                  What you <em>did.</em>
                </h1>
                {before?.care?.dressings?.length && !Object.keys(care).length ? (
                  <div className="chips">
                    <button
                      type="button"
                      className="btn sm ghost"
                      onClick={() => setCare({ dressings: before.care!.dressings, compression: before.care!.compression })}
                    >
                      Same dressing as {day(before.taken_on)}
                    </button>
                  </div>
                ) : null}
                <CareForm o={nur} v={care} leg={isLeg(e.profile)} onChange={setCare} />
                <div className="v-foot">
                  <button className="btn primary" disabled={busy} onClick={() => saveRecord(7)}>
                    {busy ? 'Saving' : 'Finish'}
                    <Icon name="arrow" />
                  </button>
                </div>
              </>
            )}
            {step === 7 && a && (
              <>
                <h1 ref={top} tabIndex={-1}>
                  {a.measurement ? (
                    <>
                      {a.measurement.area_cm2.toFixed(1)} <em>cm²</em>
                    </>
                  ) : (
                    <>
                      Visit <em>saved.</em>
                    </>
                  )}
                </h1>
                <SafetyBanner s={a.safety} />
                {e && e.prompts.length > 0 && (
                  <section>
                    <h2 className="h-sm">Before you go</h2>
                    <Prompts items={e.prompts} />
                  </section>
                )}
                {a.discrepancies.length > 0 && (
                  <section>
                    <h2 className="h-sm">Does not add up</h2>
                    <Discrepancies items={a.discrepancies} />
                  </section>
                )}
                {text && (
                  <section className="sbar">
                    <h2 className="h-sm">Handover</h2>
                    <pre>{text}</pre>
                    <button
                      className="btn sm ghost"
                      onClick={() =>
                        navigator.clipboard?.writeText(text).then(
                          () => setCopied(true),
                          () => setError('Copying is blocked here. Select the text instead.'),
                        )
                      }
                    >
                      <Icon name={copied ? 'check' : 'copy'} size={18} />
                      {copied ? 'Copied' : 'Copy'}
                    </button>
                  </section>
                )}
                <div className="v-foot">
                  <Link className="btn primary" to={`/episode/${id}`}>
                    Open the record
                    <Icon name="arrow" />
                  </Link>
                </div>
              </>
            )}
          </motion.div>
        </AnimatePresence>
        {!DEMO && e && (
          <Glasses
            quiet={step > 0}
            episode={e.id}
            assessment={a?.id}
            onPhoto={fromGlasses}
            onCommand={(c) => {
              if (c === 'capture' && exudate) setCamera(true)
            }}
          />
        )}
      </main>
      {camera && <Camera last={last} onShot={upload} onClose={() => setCamera(false)} />}
    </div>
  )
}
