import QRCode from 'qrcode'
import { useEffect, useState } from 'react'
import cards from '../samples.json'
import { Icon, Logo } from '../ui/bits'

/** Shown on a laptop or tablet, so a phone has something safe to photograph. */
export default function Cards() {
  const [i, setI] = useState(0)
  const [qr, setQr] = useState('')
  const go = (d: number) => setI((n) => (n + d + cards.length) % cards.length)
  useEffect(() => {
    QRCode.toDataURL(`${location.origin}${location.pathname}#/test`, { margin: 1, width: 360, color: { dark: '#10303c' } }).then(
      setQr,
    )
    const key = (e: KeyboardEvent) => {
      if (e.key === 'ArrowRight') go(1)
      if (e.key === 'ArrowLeft') go(-1)
    }
    addEventListener('keydown', key)
    return () => removeEventListener('keydown', key)
  }, [])
  const c = cards[i]
  return (
    <div className="cards">
      <header className="bar">
        <Logo />
        <a className="small" href="samples/cards.pdf" target="_blank" rel="noreferrer">
          Print the cards
        </a>
      </header>
      <main>
        <img className="card-shot" src={`samples/${c.id}.jpg`} alt={`Sample card ${c.id}, rendered`} width="960" height="720" />
        <aside>
          <h1>
            Card <em>{c.id}</em>
          </h1>
          <div className="chips">
            <button className="btn ghost sm" onClick={() => go(-1)}>
              Back
            </button>
            <button className="btn primary sm" onClick={() => go(1)}>
              Next card
              <Icon name="arrow" />
            </button>
          </div>
          {qr && <img src={qr} alt="QR code that opens the phone test" width="170" height="170" />}
          <p>Scan this with your phone, then photograph the card.</p>
          <p className="small">Turn the screen brightness up. All {cards.length} cards are computer-made.</p>
        </aside>
      </main>
    </div>
  )
}
