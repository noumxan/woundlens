import { useEffect, useRef, useState } from 'react'
import { api } from '../api'
import type { Assessment, Pt } from '../types'

export function Camera({ last, onShot, onClose }: { last?: Assessment; onShot: (b: Blob) => void; onClose: () => void }) {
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
