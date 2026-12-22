import { motion } from 'motion/react'
import { useEffect, useRef, useState } from 'react'
import { api, DEMO } from '../api'
import sus from '../study-sus.json'
import { ease, Icon, Logo } from '../ui/bits'
import { Trend } from '../ui/Trend'

interface Task {
  id: string
  condition: 'evidence' | 'measurement'
  points: { day: number; area: number; grade?: string; comparable?: boolean }[]
  why: string | null
  done: boolean
}
const OPTIONS = [
  ['improving', 'Getting better'],
  ['worsening', 'Getting worse'],
  ['cannot_tell', 'Cannot tell from this'],
]

export default function Study() {
  const [code, setCode] = useState('')
  const [tasks, setTasks] = useState<Task[] | null>(null)
  const [i, setI] = useState(0)
  const [answer, setAnswer] = useState('')
  const [conf, setConf] = useState(0)
  const [scores, setScores] = useState<number[]>(Array(10).fill(0))
  const [state, setState] = useState<'start' | 'tasks' | 'sus' | 'end'>('start')
  const [error, setError] = useState('')
  const t0 = useRef(0)
  useEffect(() => {
    t0.current = performance.now()
    setAnswer('')
    setConf(0)
  }, [i, state])
  const send = (task: string, condition: string, a: string, confidence?: number) =>
    api('/study', {
      method: 'POST',
      json: { participant: code, task, condition, answer: a, confidence, millis: Math.round(performance.now() - t0.current) },
    })
  const begin = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    try {
      const r = await api<{ tasks: Task[]; sus_done: boolean }>(`/study/${code}`),
        left = r.tasks.filter((x) => !x.done)
      setTasks(left)
      setState(left.length ? 'tasks' : r.sus_done || !sus.ready ? 'end' : 'sus')
    } catch (x) {
      setError((x as Error).message)
    }
  }
  const next = async () => {
    const t = tasks![i]
    try {
      await send(t.id, t.condition, answer, conf)
      setError('')
      if (i + 1 < tasks!.length) setI(i + 1)
      else setState(sus.ready ? 'sus' : 'end')
    } catch (x) {
      setError((x as Error).message)
    }
  }
  const t = tasks?.[i]
  return (
    <div className="visit study">
      <header className="bar">
        <Logo />
        {state === 'tasks' && (
          <span className="small num" style={{ marginLeft: 'auto' }}>
            {i + 1} of {tasks!.length}
          </span>
        )}
      </header>
      <main>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        {state === 'start' && (
          <form className="v-step" onSubmit={begin}>
            <h1>
              Reading wound <em>charts</em>
            </h1>
            <p className="lead">
              You will see eight short charts from made-up patients. For each one, say what you think is happening.
            </p>
            {DEMO ? (
              <p>The study runs on the WoundLens server only.</p>
            ) : (
              <>
                <label className="field">
                  <span>Participant code from the researcher</span>
                  <input
                    className="input"
                    value={code}
                    onChange={(e) => setCode(e.target.value.toUpperCase())}
                    pattern="P[0-9]{2}"
                    placeholder="P01"
                    required
                  />
                </label>
                <button className="btn primary">
                  Start
                  <Icon name="arrow" />
                </button>
              </>
            )}
          </form>
        )}
        {state === 'tasks' && t && (
          <motion.div
            key={t.id}
            className="v-step"
            initial={{ opacity: 0, x: 30 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ duration: 0.35, ease }}
          >
            <h1>
              What is this wound <em>doing?</em>
            </h1>
            <Trend evidence={t.condition === 'evidence'} points={t.points.map((p) => ({ ...p, label: `Day ${p.day}` }))} />
            {t.why && (
              <p className="small">Last photo: {t.why[0].toLowerCase() + t.why.slice(1)}. Hollow points failed a photo check.</p>
            )}
            <div className="chips" role="group" aria-label="Your answer">
              {OPTIONS.map(([k, l]) => (
                <button key={k} className="chip" aria-pressed={answer === k} onClick={() => setAnswer(k)}>
                  {l}
                </button>
              ))}
            </div>
            <div className="field">
              <span>How sure are you? 1 is a guess, 5 is certain.</span>
              <div className="pain">
                {[1, 2, 3, 4, 5].map((k) => (
                  <button key={k} aria-pressed={conf === k} onClick={() => setConf(k)}>
                    {k}
                  </button>
                ))}
              </div>
            </div>
            <div className="v-foot">
              <button className="btn primary" disabled={!answer || !conf} onClick={next}>
                Next
                <Icon name="arrow" />
              </button>
            </div>
          </motion.div>
        )}
        {state === 'sus' && (
          <div className="v-step">
            <h1>
              About the <em>system</em>
            </h1>
            <p className="lead">1 is strongly disagree, 5 is strongly agree.</p>
            {sus.items.map((s, k) => (
              <div className="field" key={k}>
                <span>{s}</span>
                <div className="pain">
                  {[1, 2, 3, 4, 5].map((n) => (
                    <button
                      key={n}
                      aria-label={`${n} for statement ${k + 1}`}
                      aria-pressed={scores[k] === n}
                      onClick={() => setScores(scores.map((x, q) => (q === k ? n : x)))}
                    >
                      {n}
                    </button>
                  ))}
                </div>
              </div>
            ))}
            <div className="v-foot">
              <button
                className="btn primary"
                disabled={scores.includes(0)}
                onClick={() =>
                  send('sus', 'sus', scores.join(','))
                    .then(() => setState('end'))
                    .catch((x) => setError(x.message))
                }
              >
                Finish
              </button>
            </div>
          </div>
        )}
        {state === 'end' && (
          <div className="v-step">
            <h1>
              All done. <em>Thank you.</em>
            </h1>
            <p className="lead">You can close this page.</p>
          </div>
        )}
      </main>
    </div>
  )
}
