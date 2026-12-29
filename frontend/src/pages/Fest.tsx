import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import rounds from '../fest.json'
import { Icon, Logo } from '../ui/bits'

const KEY = 'woundlens-fest'
const IDLE = 75_000
const CHOICES = [
  ['smaller', 'Smaller'],
  ['same', 'About the same'],
  ['larger', 'Bigger'],
] as const
const TRUTH: Record<string, string> = { smaller: 'It shrank.', same: 'It hardly changed.', larger: 'It grew.' }
const APP: Record<string, string> = {
  smaller: 'smaller',
  larger: 'bigger',
  uncertain: 'too close to call',
  retake: 'retake the photo, this one cannot be measured',
}
type Tally = { players: number; right: number; asked: number }
const load = (): Tally => {
  try {
    return JSON.parse(localStorage.getItem(KEY) ?? '') as Tally
  } catch {
    return { players: 0, right: 0, asked: 0 }
  }
}
const appRight = (r: (typeof rounds)[number]) => r.app === r.truth || (r.app === 'uncertain' && r.truth === 'same')

/** A stall game. It runs with no connection, and keeps only three totals on this device: no names, no answers. */
export default function Fest() {
  const [i, setI] = useState(-1)
  const [guess, setGuess] = useState('')
  const [right, setRight] = useState(0)
  const [tally, setTally] = useState(load)
  const r = rounds[i]
  const done = i >= rounds.length

  useEffect(() => {
    rounds.forEach((x) => 'ab'.split('').forEach((k) => (new Image().src = `fest/${x.id}${k}.jpg`)))
  }, [])
  useEffect(() => {
    if (i < 0) return
    const t = setTimeout(() => {
      setI(-1)
      setGuess('')
    }, IDLE) // someone walked away, so be ready for the next person
    return () => clearTimeout(t)
  }, [i, guess])

  const keep = (t: Tally) => {
    setTally(t)
    try {
      localStorage.setItem(KEY, JSON.stringify(t))
    } catch {
      /* the totals then last until the page closes */
    }
  }
  const start = () => {
    setRight(0)
    setGuess('')
    setI(0)
  }
  const pick = (g: string) => {
    setGuess(g)
    if (g === r.truth) setRight(right + 1)
  }
  const next = () => {
    if (i + 1 === rounds.length)
      keep({ players: tally.players + 1, right: tally.right + right, asked: tally.asked + rounds.length })
    setGuess('')
    setI(i + 1)
  }
  const refused = rounds.filter((x) => x.app === 'retake').length
  const app = rounds.filter(appRight).length

  return (
    <div className="visit fest">
      <header className="bar">
        <Logo />
        <Link to="/cards" className="small">
          Try it on your phone
        </Link>
      </header>
      <main>
        {i < 0 && (
          <>
            <h1>
              Is it <em>healing?</em>
            </h1>
            <p className="lead">
              Two photos of the same wound, a few weeks apart. Say if it got smaller. {rounds.length} rounds, one minute.
            </p>
            <p className="small">Every wound here is computer-made.</p>
            <div className="v-foot">
              <button className="btn primary" onClick={start}>
                Start
                <Icon name="arrow" />
              </button>
            </div>
            {tally.players > 0 && (
              <p className="small">
                {tally.players} {tally.players === 1 ? 'person has' : 'people have'} played here. They got{' '}
                {Math.round((tally.right / tally.asked) * 100)}% right.
              </p>
            )}
          </>
        )}
        {r && (
          <>
            <p className="small num">
              Round {i + 1} of {rounds.length}
            </p>
            <h1>
              {guess ? (
                TRUTH[r.truth]
              ) : (
                <>
                  Did it get <em>smaller?</em>
                </>
              )}
            </h1>
            <div className="pair">
              {['a', 'b'].map((k, n) => (
                <figure key={k}>
                  <img src={`fest/${r.id}${k}.jpg`} alt={n ? 'Later photo of the wound' : 'Earlier photo of the wound'} />
                  <figcaption>
                    {n ? 'Later' : 'Earlier'}
                    {guess && <b className="num"> {r.true[n].toFixed(1)} cm²</b>}
                  </figcaption>
                </figure>
              ))}
            </div>
            {!guess ? (
              <div className="picks">
                {CHOICES.map(([k, label]) => (
                  <button key={k} className="btn ghost" onClick={() => pick(k)}>
                    {label}
                  </button>
                ))}
              </div>
            ) : (
              <div role="status" className="reveal">
                <p className="verdict-line">{guess === r.truth ? 'You got it.' : 'The photo fooled you.'}</p>
                <p>
                  WoundLens said: <b>{APP[r.app]}</b>.
                </p>
                {r.reasons.map((x) => (
                  <p key={x} className="small">
                    {x}
                  </p>
                ))}
                <button className="btn primary" onClick={next}>
                  {i + 1 === rounds.length ? 'See your score' : 'Next'}
                  <Icon name="arrow" />
                </button>
              </div>
            )}
          </>
        )}
        {done && (
          <>
            <h1>
              You got {right} of <em>{rounds.length}.</em>
            </h1>
            <p className="lead">
              WoundLens got {app}, and asked for a new photo {refused === 1 ? 'once' : `${refused} times`} instead of guessing.
            </p>
            <p>
              Moving the phone changes how big a wound looks. WoundLens uses the printed square to undo that, then says how sure
              it is.
            </p>
            <div className="v-foot">
              <button className="btn primary" onClick={() => setI(-1)}>
                Next player
                <Icon name="arrow" />
              </button>
              <button
                className="btn ghost"
                onClick={() => confirm('Clear the totals on this device?') && keep({ players: 0, right: 0, asked: 0 })}
              >
                Clear totals
              </button>
            </div>
          </>
        )}
      </main>
    </div>
  )
}
