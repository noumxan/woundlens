import { Five } from '../ui/Five'
import { AnimatePresence, motion, useScroll, useSpring, useTransform } from 'motion/react'
import { type CSSProperties, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { byCode, data } from '../demo/data'
import { review } from '../demo/safety'
import { DEMO } from '../api'
import { CountUp, ease, Icon, Logo, Phone, Rise, Segmented } from '../ui/bits'
import { Hud, type HudView } from '../ui/Hud'
import { Lens } from '../ui/Lens'
import { DotPiles, phi } from '../ui/Certainty'
import { Heart } from '../ui/Heart'
import { Rings } from '../ui/Rings'
import { Seam } from '../ui/Seam'
import { Tissue } from '../ui/Tissue'
import { SafetyBanner } from '../ui/Safety'
import { Trend } from '../ui/Trend'

const joan = byCode('WL-0021'),
  marcus = byCode('WL-0034')

/** Progress down the page, drawn as a row of stitches. */
function Thread() {
  const { scrollYProgress } = useScroll()
  const y = useSpring(scrollYProgress, { stiffness: 120, damping: 30 })
  const clip = useTransform(y, (v) => `inset(0 0 ${100 - v * 100}% 0)`)
  return (
    <div className="thread" aria-hidden="true">
      <i />
      <motion.i className="on" style={{ clipPath: clip }} />
    </div>
  )
}

function Doubled() {
  const [mode, setMode] = useState<'with' | 'without'>('without')
  const t0 = new Date(marcus.assessments[0].taken_on).getTime()
  const pts = marcus.assessments.map((a, i) => ({
    label: `Visit ${i + 1}`,
    day: (new Date(a.taken_on).getTime() - t0) / 864e5,
    area: a.measurement?.area_cm2 ?? null,
    grade: a.quality.grade,
    comparable: a.comparability?.label !== 'not_comparable',
  }))
  const last = marcus.assessments[3],
    prev = marcus.assessments[2],
    on = mode === 'with'
  return (
    <div className="split">
      <div>
        <Segmented
          label="Compare with and without WoundLens"
          value={mode}
          onChange={setMode}
          options={[
            ['without', 'Without checks'],
            ['with', 'With WoundLens'],
          ]}
        />
        <p className="figure">
          {on ? <>{prev.measurement!.area_cm2.toFixed(1)}</> : <CountUp value={last.measurement!.area_cm2} />}
          <small>cm²</small>
        </p>
        <AnimatePresence mode="wait" initial={false}>
          <motion.div
            key={mode}
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -8 }}
            transition={{ duration: 0.3, ease }}
          >
            <p className="lead">
              {on
                ? 'The last size it will stand behind. The new photo is held back.'
                : 'It looks like the wound more than doubled in a week.'}
            </p>
            <ul className="rows">
              {on ? (
                <>
                  <li>
                    <span>Marker angle</span>
                    <b className="tag not_comparable">
                      <Icon name="cross" size={17} />
                      {last.quality.marker!.tilt_deg.toFixed(0)}° off
                    </b>
                  </li>
                  <li>
                    <span>Compared with last visit</span>
                    <b className="tag not_comparable">
                      <Icon name="cross" size={17} />
                      Not comparable
                    </b>
                  </li>
                  <li>
                    <span>Next step</span>
                    <b>Retake the photo</b>
                  </li>
                </>
              ) : (
                <>
                  <li>
                    <span>Marker angle</span>
                    <b>Not checked</b>
                  </li>
                  <li>
                    <span>Change since last visit</span>
                    <b>+{Math.round((last.measurement!.area_cm2 / prev.measurement!.area_cm2 - 1) * 100)}%</b>
                  </li>
                  <li>
                    <span>Next step</span>
                    <b>False alarm</b>
                  </li>
                </>
              )}
            </ul>
          </motion.div>
        </AnimatePresence>
      </div>
      <Trend points={pts} evidence={on} truth={5.6} height={400} />
    </div>
  )
}

const STEPS = [
  ['Photo', 'Last visit’s outline floats on the camera, so the angle matches.'],
  ['Check', 'Focus, light, angle, distance and marker. Fail one and it asks for a retake.'],
  ['Trace', 'The model suggests the edge. The nurse decides.'],
  ['Look', 'Signs of infection, ticked at the bedside.'],
  ['Measure', 'Vital signs in, NEWS2 out.'],
  ['Hand over', 'One message, built only from what was recorded.'],
] as const

function VisitDemo() {
  const [i, setI] = useState(0)
  const [auto, setAuto] = useState(true)
  const box = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!auto || matchMedia('(prefers-reduced-motion: reduce)').matches) return
    let seen = false
    const io = new IntersectionObserver(([x]) => {
      seen = x.isIntersecting
    })
    io.observe(box.current!)
    const id = setInterval(() => seen && setI((k) => (k + 1) % STEPS.length), 3400)
    return () => {
      clearInterval(id)
      io.disconnect()
    }
  }, [auto])
  const a = joan.assessments[4],
    before = joan.assessments[3]
  const poly = before.measurement!.polygon.map((p) => p.join(',')).join(' ')
  const screen = [
    <div className="ps cam" key="0">
      <img src={a.image.url} alt="" />
      <svg viewBox={`0 0 ${a.image.width} ${a.image.height}`} preserveAspectRatio="xMidYMid slice">
        <polygon points={poly} fill="none" stroke="#fff" strokeWidth="5" strokeDasharray="16 12" />
      </svg>
      <p>Match the outline from {'last visit'}</p>
      <i className="shutter" />
    </div>,
    <div className="ps" key="1">
      <h3>Photo check</h3>
      <p className="big-grade">A</p>
      <ul>
        {a.quality.checks.map((c, k) => (
          <motion.li
            key={c.name}
            initial={{ opacity: 0, x: -8 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ delay: 0.15 + k * 0.14 }}
          >
            <Icon name="check" size={17} />
            {c.name[0].toUpperCase() + c.name.slice(1)}
          </motion.li>
        ))}
      </ul>
    </div>,
    <div className="ps cam" key="2">
      <img src={a.image.url} alt="" />
      <svg viewBox={`0 0 ${a.image.width} ${a.image.height}`} preserveAspectRatio="xMidYMid slice">
        <motion.path
          d={'M' + a.measurement!.polygon.map((p) => p.join(' ')).join('L') + 'Z'}
          fill="rgba(16,170,176,.22)"
          stroke="#fff"
          strokeWidth="6"
          initial={{ pathLength: 0, fillOpacity: 0 }}
          animate={{ pathLength: 1, fillOpacity: 1 }}
          transition={{ duration: 1.5, ease: 'easeInOut' }}
        />
      </svg>
      <p>{a.measurement!.area_cm2.toFixed(1)} cm²</p>
    </div>,
    <div className="ps" key="3">
      <h3>What do you see?</h3>
      <div className="chips">
        {['Redness', 'Warmth', 'Swelling', 'Pus', 'Smell', 'New pain'].map((c, k) => (
          <motion.span
            className="chip"
            key={c}
            animate={k < 2 ? { backgroundColor: '#10303c', color: '#fff' } : {}}
            transition={{ delay: 0.7 + k * 0.5 }}
          >
            {c}
          </motion.span>
        ))}
      </div>
    </div>,
    <div className="ps" key="4">
      <h3>Vital signs</h3>
      <dl>
        {[
          ['Breathing', '18'],
          ['Oxygen', '97%'],
          ['Pulse', '94'],
          ['Systolic', '124'],
          ['Temp', '37.8°'],
        ].map(([k, v], n) => (
          <motion.div key={k} initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 0.12 * n }}>
            <dt>{k}</dt>
            <dd>{v}</dd>
          </motion.div>
        ))}
      </dl>
      <p className="ps-foot">NEWS2 score 1</p>
    </div>,
    <div className="ps alert" key="5">
      <h3>Urgent review today</h3>
      <p>Redness and warmth, with a pulse of 94.</p>
      <motion.span
        className="btn sm"
        initial={{ opacity: 0, y: 14 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.6, ease }}
      >
        <Icon name="copy" size={17} />
        Copy handover
      </motion.span>
    </div>,
  ]
  return (
    <div className="split phone-split" ref={box}>
      <Phone label={`Phone preview, step ${i + 1}: ${STEPS[i][0]}`}>
        <AnimatePresence mode="popLayout" initial={false}>
          <motion.div
            key={i}
            className="ps-wrap"
            initial={{ x: '60%', opacity: 0 }}
            animate={{ x: 0, opacity: 1 }}
            exit={{ x: '-30%', opacity: 0 }}
            transition={{ duration: 0.55, ease }}
          >
            {screen[i]}
          </motion.div>
        </AnimatePresence>
      </Phone>
      <ol className="steps">
        {STEPS.map(([t, d], k) => (
          <li key={t} className={k === i ? 'on' : ''}>
            <button
              type="button"
              aria-current={k === i ? 'step' : undefined}
              onClick={() => {
                setAuto(false)
                setI(k)
              }}
            >
              <b>{t}</b>
              <span>{d}</span>
            </button>
          </li>
        ))}
      </ol>
    </div>
  )
}

const RANGES = {
  resp_rate: ['Breathing rate', 8, 34, 1, '/min'],
  pulse: ['Pulse', 45, 145, 1, 'bpm'],
  systolic: ['Systolic pressure', 75, 180, 1, 'mmHg'],
  temp: ['Temperature', 34.5, 40.5, 0.1, '°C'],
} as const

function RedFlags() {
  const [v, setV] = useState({ resp_rate: 16, pulse: 78, systolic: 126, temp: 36.8 })
  const [signs, setSigns] = useState<string[]>(['erythema'])
  const s = review({ signs, red_flags: [], spo2: 97, acvpu: 'A', ...v }, data.options)
  const pick = { erythema: 'Redness', warmth: 'Warmth', pus: 'Pus', spreading_redness: 'Redness over 2 cm', fever: 'Fever' }
  return (
    <div className="split">
      <div className="controls">
        <div className="chips" role="group" aria-label="Signs of infection">
          {Object.entries(pick).map(([k, l]) => (
            <button
              key={k}
              type="button"
              className="chip"
              aria-pressed={signs.includes(k)}
              onClick={() => setSigns(signs.includes(k) ? signs.filter((x) => x !== k) : [...signs, k])}
            >
              {l}
            </button>
          ))}
        </div>
        {(Object.keys(RANGES) as (keyof typeof RANGES)[]).map((k) => {
          const [name, lo, hi, step, unit] = RANGES[k]
          return (
            <label key={k} className="slide">
              <span>{name}</span>
              <output className="num">
                {k === 'temp' ? v[k].toFixed(1) : v[k]}
                <small>{unit}</small>
              </output>
              <input
                type="range"
                min={lo}
                max={hi}
                step={step}
                value={v[k]}
                style={{ '--p': `${((v[k] - lo) / (hi - lo)) * 100}%` } as CSSProperties}
                onChange={(e) => setV({ ...v, [k]: +e.target.value })}
              />
            </label>
          )
        })}
        <p className="small">Oxygen 97% and alert, held steady for this demo.</p>
      </div>
      <div className="safety-stage">
        <Heart
          bpm={v.pulse}
          breaths={v.resp_rate}
          tone={s.action === 'emergency' ? '#b3261e' : s.action === 'urgent' ? '#96590a' : '#0a5f7d'}
        />
        <SafetyBanner s={s} />
      </div>
    </div>
  )
}

const HUD: Record<string, HudView> = {
  home: {
    title: 'WL-0021, left lower leg',
    big: '5.4',
    unit: 'cm² last visit',
    lines: [],
    actions: [
      { id: 'blur', label: 'Take photo' },
      { id: 'signs', label: 'Red flags' },
    ],
  },
  blur: {
    title: 'Photo not saved',
    big: 'Retake',
    tone: 'bad',
    lines: ['Too blurred to trace.', 'Hold still, marker flat.'],
    actions: [
      { id: 'good', label: 'Retake' },
      { id: 'home', label: 'Back' },
    ],
  },
  good: {
    title: 'Photo saved',
    big: 'Grade A',
    tone: 'ok',
    lines: ['Sharp, square-on, marker found.', 'Trace it on your phone.'],
    actions: [{ id: 'home', label: 'Done' }],
  },
  signs: {
    title: 'Before you leave',
    lines: ['Confused or very drowsy?', 'Mottled, ashen or blue skin?', 'Breathing 25 or more?', 'Any yes: emergency care.'],
    tone: 'alert',
    actions: [{ id: 'home', label: 'Back' }],
  },
}

function Glasses() {
  const [k, setK] = useState('home')
  return (
    <div className="glasses">
      <img src={joan.assessments[4].image.url} alt="" />
      <div className="glasses-view">
        <AnimatePresence mode="wait" initial={false}>
          <motion.div
            key={k}
            initial={{ opacity: 0, scale: 0.97 }}
            animate={{ opacity: 1, scale: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.22 }}
          >
            <Hud v={HUD[k]} onAction={setK} />
          </motion.div>
        </AnimatePresence>
      </div>
    </div>
  )
}

const f = (x: number | undefined | null) => (x == null ? 'n/a' : x.toFixed(2))

function Scores() {
  const m = data.models
  const rows: [string, string, string, string][] = []
  const now = m.boundary?.new,
    then = m.boundary?.old
  if (now) {
    rows.push([
      'Finds the edge on photos from elsewhere',
      `Dice ${f(now.held_out.medetec.dice_mean)}`,
      `${now.held_out.medetec.n} photos from a source it never trained on. The first model managed ${f(then.held_out.medetec.dice_mean)}`,
      'Medetec',
    ])
    rows.push([
      'And on US foot ulcers',
      `Dice ${f(now.held_out.fuseg.dice_mean)}`,
      `${now.held_out.fuseg.n} held-out photos. Slightly down from ${f(then.held_out.fuseg.dice_mean)}, the price of working in more places`,
      'FUSeg',
    ])
    rows.push([
      'Still weaker on darker skin',
      `${f(now.by_skin_tone_all_sources.darker.dice_mean)} vs ${f(now.by_skin_tone_all_sources.lighter.dice_mean)}`,
      `Darker against lighter. It was ${f(then.by_skin_tone_all_sources.darker.dice_mean)} before the new photos. A gap to close, not to hide`,
      'Three sources',
    ])
    rows.push([
      'Knows when it is wrong',
      `AUROC ${f(now.self_check.auroc)}`,
      'Spotting outlines that miss the mark',
      'FUSeg, LUTSeg',
    ])
  }
  if (m.quality)
    rows.push([
      'Spots an unusable photo',
      `${Math.round(m.quality.classical_thresholds.balanced_accuracy * 100)}%`,
      'Balanced accuracy on photos with added faults',
      'FUSeg',
    ])
  if (m.phantom)
    rows.push([
      'Measures area',
      `${m.phantom.area.pose.mape.toFixed(1)}% off`,
      `Average error over ${m.phantom.area.n} rendered phantoms`,
      'Synthetic',
    ])
  if (m.certainty)
    rows.push([
      'Calls a change that isn’t there',
      `${(m.certainty.false_change_rate.certainty * 100).toFixed(1)}%`,
      `Against ${(m.certainty.false_change_rate.ten_percent_rule * 100).toFixed(1)}% for a plain “over 10%” rule`,
      'Synthetic',
    ])
  if (m.tissue)
    rows.push([
      'Names the tissue',
      `Dice ${f(m.tissue.test.lutseg.mean_dice)}`,
      `${m.tissue.n.test.lutseg} photos from Colombia. Rough, so it never drives a prompt`,
      'LUTSeg',
    ])
  return (
    <div className="scores">
      {rows.map(([a, b, c, d], i) => (
        <Rise key={a} delay={i * 0.06}>
          <div className="score">
            <h3>{a}</h3>
            <p className="score-n num">{b}</p>
            <p className="small">{c}</p>
            <p className="small src">{d}</p>
          </div>
        </Rise>
      ))}
    </div>
  )
}

function Certain() {
  const [drop, setDrop] = useState(8)
  const c = data.models.certainty
  const sd = 0.052
  const a = 8,
    b = a * (1 - drop / 100)
  const p = phi((a - b) / Math.hypot(a * sd, b * sd))
  const says = p >= 0.95 ? 'It really is smaller.' : 'Too close to call.'
  return (
    <div className="split">
      <DotPiles a={a} b={b} sd={sd} labels={['Last visit', 'This visit']} />
      <div>
        <p className="figure">
          {p > 0.99 ? '>99' : Math.round(p * 100)}
          <small>% sure it shrank</small>
        </p>
        <p className="lead strong" aria-live="polite">
          {says}
        </p>
        <label className="slide">
          <span>Measured change</span>
          <output className="num">
            {drop ? `−${drop}` : 0}
            <small>%</small>
          </output>
          <input
            type="range"
            min="0"
            max="35"
            value={drop}
            style={{ '--p': `${(drop / 35) * 100}%` } as CSSProperties}
            onChange={(e) => setDrop(+e.target.value)}
          />
        </label>
        {c && (
          <p className="small">
            On {c.n_photos} rendered phantoms where nothing had changed, a plain “over 10%” rule raised a false alarm{' '}
            {(c.false_change_rate.ten_percent_rule * 100).toFixed(0)}% of the time. This raised one{' '}
            {(c.false_change_rate.certainty * 100).toFixed(0)}% of the time.
          </p>
        )}
      </div>
    </div>
  )
}

const C = {
  night: '#0b3a4a',
  gauze: '#f5efe2',
  mint: '#d8ece4',
  drape: '#0f5a53',
  curtain: '#cfe5ea',
  chart: '#fdfbf5',
  blush: '#f8ddd3',
  dark: '#081c26',
  white: '#ffffff',
}

export default function Landing() {
  return (
    <div className="landing">
      <Thread />
      <section className="hero">
        <Tissue />
        <header>
          <Logo />
          <Link className="btn sm glassy" to="/patients">
            Open the app
          </Link>
        </header>
        <div className="hero-copy">
          <motion.h1 initial={{ opacity: 0, y: 34 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 1, ease }}>
            Is it really <em>healing?</em>
          </motion.h1>
          <motion.p
            className="lead"
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 1, delay: 0.15, ease }}
          >
            WoundLens tells a nurse what changed, how sure it is, and when a photo can’t be trusted.
          </motion.p>
          <motion.div
            className="cta"
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 1, delay: 0.28, ease }}
          >
            <Link className="btn primary" to="/try">
              Try a visit
              <Icon name="arrow" />
            </Link>
            {!DEMO && (
              <Link className="btn glassy" to={matchMedia('(pointer: coarse)').matches ? '/test' : '/cards'}>
                <Icon name="camera" />
                Test it on your phone
              </Link>
            )}
          </motion.div>
        </div>
        <p className="hero-hint">Press the skin to open a wound. Watch the cells close it.</p>
      </section>
      <Seam from={C.night} to={C.gauze} />

      <section className="sec bg-gauze" id="problem">
        <Rise>
          <h2>
            The wound got smaller. The photo said it <em>doubled.</em>
          </h2>
        </Rise>
        <Rise delay={0.1}>
          <p className="lead gap">
            The printed scale marker curled around a curved heel, so every measurement came out too big. The number alone gives no
            hint.
          </p>
        </Rise>
        <Doubled />
      </section>
      <Seam from={C.gauze} to={C.chart} flip />

      <section className="sec bg-chart">
        <Rise>
          <h2>
            Five clinicians. One wound. Five <em>sizes.</em>
          </h2>
        </Rise>
        <Five />
      </section>
      <Seam from={C.chart} to={C.mint} />

      <section className="sec bg-mint">
        <Rise>
          <h2>
            Healing, or just a <em>shaky hand?</em>
          </h2>
          <p className="lead gap">
            No two tracings match. WoundLens re-measures each photo 400 times with realistic errors, then asks whether the change
            survives.
          </p>
        </Rise>
        <Certain />
      </section>
      <Seam from={C.mint} to={C.drape} />

      <section className="sec split wide-right bg-drape">
        <Rise>
          <h2>
            One printed square. Real <em>centimetres.</em>
          </h2>
          <p className="lead gap">
            The marker gives scale, camera angle and lighting in one go. Move the lens to see what the software sees.
          </p>
        </Rise>
        <Rise delay={0.1}>
          <Lens a={joan.assessments[1]} alt="Rendered phantom of a leg wound beside a printed square marker" />
        </Rise>
      </section>
      <Seam from={C.drape} to={C.curtain} flip />

      <section className="sec bg-curtain">
        <Rise>
          <h2>
            One visit, start to finish. <em>Gloves on.</em>
          </h2>
        </Rise>
        <VisitDemo />
      </section>
      <Seam from={C.curtain} to={C.chart} />

      <section className="sec bg-chart">
        <Rise>
          <h2>
            A camera can’t see sepsis. So it <em>asks.</em>
          </h2>
          <p className="lead gap">
            Published NICE and NEWS2 criteria, applied to what the nurse finds. It says why, and it never treats a missing reading
            as normal.
          </p>
        </Rise>
        <RedFlags />
      </section>
      <Seam from={C.chart} to={C.blush} flip />

      <section className="sec split bg-blush">
        <Rise>
          <h2>
            Read a wound like the rings of a <em>tree.</em>
          </h2>
          <p className="lead gap">Every visit leaves a ring. Press play to replay a month of healing.</p>
        </Rise>
        <Rise delay={0.1}>
          <Rings visits={joan.assessments} />
        </Rise>
      </section>
      <Seam from={C.blush} to={C.dark} />

      <section className="sec dark">
        <Rise>
          <h2>
            Hands full? <em>Look up.</em>
          </h2>
          <p className="lead gap">
            A companion view for Meta Ray-Ban Display. A few words at a time, and no patient name on the lens. Try it with the
            arrow keys and Enter.
          </p>
        </Rise>
        <Glasses />
      </section>
      <Seam from={C.dark} to={C.white} flip />

      <section className="sec">
        <Rise>
          <h2>
            Tested, with the weak results <em>left in.</em>
          </h2>
        </Rise>
        <Scores />
        <div className="end">
          <Link className="btn primary" to="/patients">
            Open the app
            <Icon name="arrow" />
          </Link>
          <Link className="btn ghost" to="/lab">
            Try the models
          </Link>
        </div>
      </section>

      <footer className="foot">
        <Logo />
        <p className="small">
          A final-year research prototype by Noumaan Syed, Birmingham City University. Fictional patients and rendered wounds. Not
          a medical device and not for clinical use. Not affiliated with or endorsed by the NHS.
        </p>
      </footer>
    </div>
  )
}
