/** Browser copy of backend/app/safety.py, for the offline demo and the landing page.
 *  safety.test.ts checks it against cases exported from the Python version. */
import type { Observations, Safety, SafetyOptions } from '../types'

const NAMES: Record<string, string> = {
  resp_rate: 'breathing rate',
  spo2: 'oxygen saturation',
  systolic: 'systolic blood pressure',
  pulse: 'pulse',
  temp: 'temperature',
  acvpu: 'alertness',
}
const band = (x: number, steps: [number, number][]) => steps.find(([limit]) => x <= limit)![1]

export function review(o: Observations, opt: SafetyOptions): Safety {
  const found = Object.fromEntries(
    Object.entries(opt.signs).map(([s, g]) => [
      s,
      Object.entries(g)
        .filter(([k]) => o.signs.includes(k))
        .map(([, l]) => l),
    ]),
  )
  const stage = found.systemic.length
    ? 'systemic'
    : found.spreading.length
      ? 'spreading'
      : found.overt.length + found.covert.length >= 2
        ? 'local'
        : 'none'

  const high: string[] = [],
    moderate: string[] = []
  for (const f of o.red_flags) (opt.red_flags[f].level === 'high' ? high : moderate).push(opt.red_flags[f].label)
  if (o.acvpu && o.acvpu !== 'A' && !o.red_flags.includes('altered_mental_state')) high.push('Not fully alert, or newly confused')
  const { pulse: p, resp_rate: r, systolic: s, temp: t, usual_systolic: usual } = o
  if (p != null) {
    if (p > 130) high.push(`Pulse ${p}, over 130`)
    else if (p >= 91) moderate.push(`Pulse ${p}, between 91 and 130`)
  }
  if (r != null) {
    if (r >= 25) high.push(`Breathing rate ${r}, 25 or more`)
    else if (r >= 21) moderate.push(`Breathing rate ${r}, between 21 and 24`)
  }
  if (s != null) {
    if (s <= 90) high.push(`Systolic ${s}, 90 or less`)
    else if (usual != null && usual - s > 40) high.push(`Systolic ${s}, more than 40 below the usual ${usual}`)
    else if (s <= 100) moderate.push(`Systolic ${s}, between 91 and 100`)
  }
  if (t != null && t < 36) moderate.push(`Temperature ${t.toFixed(1)}, under 36`)
  if (o.signs.includes('breakdown') || o.signs.includes('pus')) moderate.push('Wound breakdown or discharge')
  const missing = ['resp_rate', 'pulse', 'systolic', 'temp', 'acvpu']
    .filter((k) => o[k as keyof Observations] == null)
    .map((k) => NAMES[k])
  const level = high.length ? 'high' : moderate.length ? 'moderate' : missing.length ? 'incomplete' : 'low'

  const parts: Record<string, number> = {}
  if (r != null)
    parts.resp_rate = band(r, [
      [8, 3],
      [11, 1],
      [20, 0],
      [24, 2],
      [999, 3],
    ])
  if (o.spo2 != null) {
    const x = o.spo2
    parts.spo2 = o.spo2_scale2
      ? o.on_oxygen || x <= 92
        ? band(x, [
            [83, 3],
            [85, 2],
            [87, 1],
            [92, 0],
            [94, 1],
            [96, 2],
            [100, 3],
          ])
        : 0
      : band(x, [
          [91, 3],
          [93, 2],
          [95, 1],
          [100, 0],
        ])
    parts.oxygen = o.on_oxygen ? 2 : 0
  }
  if (s != null)
    parts.systolic = band(s, [
      [90, 3],
      [100, 2],
      [110, 1],
      [219, 0],
      [999, 3],
    ])
  if (p != null)
    parts.pulse = band(p, [
      [40, 3],
      [50, 1],
      [90, 0],
      [110, 1],
      [130, 2],
      [999, 3],
    ])
  if (t != null)
    parts.temp = band(Math.round(t * 10) / 10, [
      [35, 3],
      [36, 1],
      [38, 0],
      [39, 1],
      [99, 2],
    ])
  if (o.acvpu != null) parts.acvpu = o.acvpu === 'A' ? 0 : 3
  const gaps = ['resp_rate', 'spo2', 'systolic', 'pulse', 'temp', 'acvpu']
    .filter((k) => o[k as keyof Observations] == null)
    .map((k) => NAMES[k])
  const score = gaps.length ? null : Object.values(parts).reduce((a, b) => a + b, 0)
  const b = score === null ? null : score >= 7 ? 'high' : score >= 5 ? 'medium' : 'low'
  const red = Object.values(parts).includes(3),
    suspected = stage !== 'none'

  let action: Safety['action'] = 'none',
    text = Object.values(found).flat().length
      ? 'One possible sign recorded. Not enough on its own, so look again next visit.'
      : 'No infection signs recorded.'
  if (level === 'high')
    [action, text] = [
      'emergency',
      'Meets a NICE high-risk criterion. If sepsis is suspected, arrange emergency care now, usually by 999 ambulance.',
    ]
  else if (b === 'medium' || b === 'high' || (red && suspected))
    [action, text] = [
      'urgent',
      'Vital signs are in the NEWS2 urgent range. Get an urgent clinical review and follow your local deterioration pathway.',
    ]
  else if (suspected && level === 'moderate')
    [action, text] = [
      'urgent',
      'Possible infection with a NICE moderate to high-risk criterion. Needs a clinician today. If it cannot be diagnosed and treated safely at home, refer as an emergency.',
    ]
  else if (suspected && missing.length)
    [action, text] = ['complete', `Possible infection. Record ${missing.join(', ')} before you leave.`]
  else if (suspected)
    [action, text] = ['review', 'Possible wound infection. Ask for a wound review and give safety-netting advice.']
  return {
    action,
    text,
    infection: { stage, found: Object.values(found).flat() },
    sepsis: { level, high, moderate, missing },
    news2: { score, parts, missing: gaps, single_red: red, band: b },
    notice: 'A prompt, not a diagnosis. It never rules sepsis out. If you are worried, escalate.',
  }
}
