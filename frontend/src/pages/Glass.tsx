import { useCallback, useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { DEMO } from '../api'
import { Hud, type HudView } from '../ui/Hud'

interface View {
  code: string
  site: string
  last: { date: string; area_cm2: number } | null
  current: null | {
    grade: string
    problems: string[]
    area_cm2: number | null
    action: string
    text: string
    discrepancies: string[]
  }
}
const ABC = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789'
const store = {
  get: (k: string) => {
    try {
      return sessionStorage.getItem(k)
    } catch {
      return null
    }
  },
  set: (k: string, v: string) => {
    try {
      sessionStorage.setItem(k, v)
    } catch {
      /* private window */
    }
  },
}

/** Runs on the glasses. Talks to the server with its own short-lived key, never the nurse's sign-in. */
export default function Glass() {
  const [params] = useSearchParams()
  const [code, setCode] = useState((params.get('code') ?? '').toUpperCase())
  const [key, setKey] = useState<string | null>(null)
  const [v, setV] = useState<View | null>(null)
  const [screen, setScreen] = useState<'home' | 'camera' | 'signs' | 'busy' | 'sent'>('home')
  const [msg, setMsg] = useState<{ title: string; lines: string[] } | null>(null)
  const video = useRef<HTMLVideoElement>(null),
    stream = useRef<MediaStream | null>(null),
    claimed = useRef('')

  const call = useCallback(
    async (path: string, init: RequestInit = {}) => {
      const r = await fetch(`/api/glass/${code}${path}`, { ...init, headers: key ? { 'X-Glass-Key': key } : {} })
      const j = await r.json().catch(() => ({}))
      if (!r.ok) throw new Error(typeof j.detail === 'string' ? j.detail : 'Something went wrong.')
      return j
    },
    [code, key],
  )

  useEffect(() => {
    if (DEMO || code.length !== 6 || key || claimed.current === code) return
    claimed.current = code
    const old = store.get(`glass-${code}`)
    if (old) {
      setKey(old)
      return
    }
    call('/claim', { method: 'POST' })
      .then((r) => {
        store.set(`glass-${code}`, r.key)
        setKey(r.key)
      })
      .catch((e) => {
        setMsg({ title: 'Not connected', lines: [e.message] })
        setCode('')
      })
  }, [code, key, call])
  useEffect(() => {
    if (!key) return
    const get = () =>
      call('/view')
        .then(setV)
        .catch((e) => {
          setMsg({ title: 'Disconnected', lines: [e.message] })
          setKey(null)
          setCode('')
        })
    get()
    const id = setInterval(get, 2500)
    return () => clearInterval(id)
  }, [key, call])
  const stop = () => {
    stream.current?.getTracks().forEach((t) => t.stop())
    stream.current = null
  }
  useEffect(() => stop, [])

  const open = async () => {
    try {
      stream.current = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment', width: { ideal: 1920 } } })
      setScreen('camera')
      setTimeout(() => {
        if (video.current) video.current.srcObject = stream.current
      })
    } catch {
      // Meta only gives the camera to approved web apps, so fall back to opening it on the phone
      await call('/command?name=capture', { method: 'POST' }).catch(() => {})
      setScreen('sent')
    }
  }
  const shoot = () => {
    const el = video.current!,
      c = document.createElement('canvas')
    c.width = el.videoWidth
    c.height = el.videoHeight
    c.getContext('2d')!.drawImage(el, 0, 0)
    stop()
    setScreen('busy')
    c.toBlob(
      async (b) => {
        const f = new FormData()
        f.append('photo', b!, 'glasses.jpg')
        try {
          const r = await call('/photo', { method: 'POST', body: f })
          setMsg(
            r.stored
              ? { title: 'Photo saved', lines: [`Grade ${r.grade}. Trace it on your phone.`] }
              : { title: 'Retake', lines: r.problems },
          )
        } catch (e) {
          setMsg({ title: 'Not saved', lines: [(e as Error).message] })
        }
        setScreen('home')
      },
      'image/jpeg',
      0.94,
    )
  }
  const action = (id: string) => {
    if (id === 'ok') return setMsg(null)
    if (id === 'photo') {
      setMsg(null)
      return void open()
    }
    if (id === 'shoot') return shoot()
    if (id === 'back') {
      stop()
      return setScreen('home')
    }
    if (id === 'signs') return setScreen('signs')
  }
  let hud: HudView
  if (!key && !msg)
    return (
      <GlassFrame>
        <CodeEntry code={code} setCode={setCode} />
      </GlassFrame>
    )
  if (msg)
    hud = {
      title: msg.title,
      lines: msg.lines,
      tone: /saved$/.test(msg.title) && !/^Not/.test(msg.title) ? 'ok' : 'bad',
      actions: [...(msg.title === 'Retake' ? [{ id: 'photo', label: 'Retake' }] : []), { id: 'ok', label: 'OK' }],
    }
  else if (screen === 'signs')
    hud = {
      title: 'Before you leave',
      tone: 'alert',
      lines: ['Confused or very drowsy?', 'Mottled, ashen or blue skin?', 'Breathing 25 or more?', 'Any yes: emergency care.'],
      actions: [{ id: 'back', label: 'Back' }],
    }
  else if (screen === 'busy') hud = { title: 'Checking the photo', lines: [], actions: [] }
  else if (screen === 'sent')
    hud = { title: 'Use your phone', lines: ['The camera is opening there.'], actions: [{ id: 'back', label: 'Back' }] }
  else if (screen === 'camera')
    return (
      <GlassFrame>
        <video ref={video} autoPlay playsInline muted className="hud-video" />
        <Hud
          autoFocus
          v={{
            title: 'Marker flat, hold still',
            lines: [],
            actions: [
              { id: 'shoot', label: 'Take' },
              { id: 'back', label: 'Back' },
            ],
          }}
          onAction={action}
        />
      </GlassFrame>
    )
  else if (v?.current) {
    const c = v.current,
      alarm = c.action === 'emergency' || c.action === 'urgent'
    hud = {
      title: `${v.code}, ${v.site.toLowerCase()}`,
      big: alarm ? (c.action === 'emergency' ? '999' : 'Urgent') : c.area_cm2 ? c.area_cm2.toFixed(1) : `Grade ${c.grade}`,
      unit: !alarm && c.area_cm2 ? 'cm²' : undefined,
      tone: alarm ? 'alert' : c.grade === 'C' ? 'bad' : 'ok',
      lines: alarm
        ? [c.action === 'emergency' ? 'High-risk sign recorded.' : 'Needs a clinician today.']
        : [...c.problems, ...c.discrepancies].slice(0, 2),
      actions: [{ id: 'signs', label: 'Red flags' }],
    }
  } else
    hud = {
      title: v ? `${v.code}, ${v.site.toLowerCase()}` : 'Connecting',
      big: v?.last ? v.last.area_cm2.toFixed(1) : undefined,
      unit: v?.last ? 'cm² last visit' : undefined,
      lines: [],
      actions: [
        { id: 'photo', label: 'Take photo' },
        { id: 'signs', label: 'Red flags' },
      ],
    }
  return (
    <GlassFrame>
      <Hud autoFocus v={hud} onAction={action} />
    </GlassFrame>
  )
}

const GlassFrame = ({ children }: { children: React.ReactNode }) => (
  <main className="glass-page">
    <div className="glass-root">{children}</div>
  </main>
)

/** Up and down change the letter, Enter accepts it. Normally skipped, because the QR link carries the code. */
function CodeEntry({ code, setCode }: { code: string; setCode: (c: string) => void }) {
  const [i, setI] = useState(0)
  const [draft, setDraft] = useState('')
  useEffect(() => {
    const on = (e: KeyboardEvent) => {
      if (e.key === 'ArrowUp') setI((k) => (k + 1) % ABC.length)
      else if (e.key === 'ArrowDown') setI((k) => (k - 1 + ABC.length) % ABC.length)
      else if (e.key === 'ArrowLeft' || e.key === 'Backspace') setDraft((d) => d.slice(0, -1))
      else if (e.key === 'Enter' || e.key === 'ArrowRight') setDraft((d) => (d + ABC[i]).slice(0, 6))
      else if (e.key.length === 1 && ABC.includes(e.key.toUpperCase())) setDraft((d) => (d + e.key.toUpperCase()).slice(0, 6))
      else return
      e.preventDefault()
    }
    addEventListener('keydown', on)
    return () => removeEventListener('keydown', on)
  }, [i])
  useEffect(() => {
    if (draft.length === 6) setCode(draft)
  }, [draft, setCode])
  if (DEMO)
    return (
      <div className="hud">
        <p className="hud-title">Needs the server</p>
        <div className="hud-body">
          <p>Pairing glasses is switched off in the online demo. The landing page has a version you can try.</p>
        </div>
      </div>
    )
  return (
    <div className="hud">
      <p className="hud-title">{code.length === 6 ? 'Connecting' : 'Code from your phone'}</p>
      <div className="hud-body">
        <p className="hud-code num">{(draft + ABC[i]).slice(0, 6).padEnd(6, '·')}</p>
        <p>Up and down to change, pinch to accept.</p>
      </div>
    </div>
  )
}
