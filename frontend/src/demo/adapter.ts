/** Answers API calls from bundled fictional data, so the app can be explored without a server. Changes last until the page is reloaded. */
import type { Analysis, Assessment, Episode, Observations, PatientRow, Profile, Pt, Suggestion } from '../types'
import { data } from './data'
import { review } from './safety'

const area = (p: Pt[]) =>
  Math.abs(
    p.reduce((s, q, i) => {
      const n = p[(i + 1) % p.length]
      return s + q[0] * n[1] - n[0] * q[1]
    }, 0),
  ) / 2
const episodes: Episode[] = structuredClone(data.episodes)
const today = () => new Date().toISOString().slice(0, 10)
let current: Assessment | null = null
let sample = 0
let ratio = 1
const nope = (m: string) => {
  throw new Error(m)
}

function find(id: number): Assessment {
  return episodes.flatMap((e) => e.assessments).find((a) => a.id === id) ?? nope('Not found.')
}
export const samples: { name: string; image: string; analysis: Analysis; cm2_per_px: number; tap: Suggestion }[] = data.samples
export const pickSample = (i: number) => {
  sample = i
}

export async function demo(path: string, init: RequestInit & { json?: unknown } = {}): Promise<unknown> {
  await new Promise((r) => setTimeout(r, 180))
  const [p] = path.split('?'),
    m = init.method ?? 'GET',
    id = +(p.match(/\d+/)?.[0] ?? 0)
  if (p === '/auth/login' || p === '/auth/me') {
    const user = { id: 1, name: 'Maya Patel', email: 'maya@demo', role: 'nurse' }
    return p === '/auth/me' ? user : { access_token: 'demo', user }
  }
  if (p === '/patients')
    return data.patients.map((x: PatientRow) => ({
      ...x,
      episodes: x.episodes.map((row) => {
        const e = episodes.find((q) => q.id === row.id)!
        const l = e.assessments[e.assessments.length - 1]
        return {
          ...row,
          visits: e.assessments.length,
          last_on: l.taken_on,
          last_grade: l.quality.grade,
          safety: l.safety.action,
          areas: e.assessments.map((a) => a.measurement?.area_cm2 ?? null),
          grades: e.assessments.map((a) => a.quality.grade),
        }
      }),
    }))
  if (p === '/models') return data.models
  if (p === '/nursing/options') return data.nursing
  if (p.endsWith('/profile')) {
    const e = episodes.find((q) => q.id === id)!
    e.profile = init.json as Profile
    return structuredClone(e)
  }
  if (p.endsWith('/record')) return structuredClone(Object.assign(find(id), init.json))
  if (p === '/safety/options') return data.options
  if (/^\/episodes\/\d+$/.test(p)) return structuredClone(episodes.find((e) => e.id === id) ?? nope('Not found.'))
  if (p.endsWith('/outline')) return structuredClone(samples[sample].tap)
  if (p === '/lab/analyse') return structuredClone(samples[sample].analysis)
  if (/^\/episodes\/\d+\/assessments$/.test(p) && m === 'POST') {
    const e = episodes.find((q) => q.id === id)!,
      f = init.body as FormData,
      s = samples[sample],
      prev = e.assessments.filter((x) => x.taken_on !== today() && x.quality.grade !== 'C').at(-1)!
    ratio = s.cm2_per_px
    const obs: Observations = { signs: [], red_flags: [] }
    current = {
      id: 9000 + Math.floor(performance.now()),
      episode_id: id,
      taken_on: today(),
      compared_with: prev.id,
      exudate: String(f.get('exudate')),
      pain: f.get('pain') ? +String(f.get('pain')) : null,
      pain_unable: f.get('pain_unable') === 'true',
      notes: '',
      author: 'Maya Patel',
      image: { id: 0, url: s.image, width: s.analysis.width, height: s.analysis.height },
      quality: s.analysis.quality,
      suggestion: s.analysis.suggestion,
      measurement: null,
      observations: obs,
      safety: review(obs, data.options),
      discrepancies: [],
      comparability:
        s.analysis.quality.grade === 'C'
          ? {
              label: 'not_comparable',
              reasons: s.analysis.quality.checks
                .filter((c) => c.level === 'fail')
                .map((c) => ({ level: 'not_comparable', text: c.message })),
            }
          : {
              label: 'comparable',
              reasons: [],
            },
    }
    e.assessments = [...e.assessments.filter((a) => a.taken_on !== current!.taken_on), current]
    return structuredClone(current)
  }
  if (p.endsWith('/boundary')) {
    const a = find(id),
      poly = init.json as { polygon: Pt[]; source: string }
    if (!a.quality.marker)
      nope('No scale marker in this photo, so an area cannot be calculated. Retake it with the marker in view.')
    a.measurement = {
      polygon: poly.polygon,
      area_cm2: Math.round(area(poly.polygon) * ratio * 100) / 100,
      method: 'pose',
      source: poly.source,
    }
    return { assessment: structuredClone(a), indicators: [] }
  }
  if (p.endsWith('/observations')) {
    const a = find(id),
      o = init.json as Observations
    a.observations = o
    a.safety = review(o, data.options)
    a.discrepancies = []
    if (o.ruler_length && o.ruler_width && a.measurement) {
      const x = (Math.PI / 4) * o.ruler_length * o.ruler_width,
        k = a.measurement.area_cm2 / x
      if (k < 0.55 || k > 1.9)
        a.discrepancies.push({
          code: 'D2',
          title: 'Ruler and photo sizes do not match',
          text: `${o.ruler_length} by ${o.ruler_width} cm suggests about ${x.toFixed(1)} cm², but the photo gives ${a.measurement.area_cm2.toFixed(1)} cm².`,
          action: 'Check for a typing slip, or a marker that was not flat.',
        })
    }
    if (a.exudate === 'none' && o.signs.includes('pus'))
      a.discrepancies.push({
        code: 'D6',
        title: 'Exudate and signs disagree',
        text: 'Exudate is recorded as none, but purulent discharge is ticked.',
        action: 'Correct one of them.',
      })
    return structuredClone(a)
  }
  if (p.endsWith('/handover')) {
    const a = find(id),
      e = episodes.find((x) => x.id === a.episode_id)!,
      s = a.safety
    const text = [
      `S: ${{ emergency: 'Possible sepsis. ', urgent: 'Patient needs urgent review. ', complete: 'Possible wound infection, observations incomplete. ', review: 'Possible wound infection. ', none: 'Routine wound update. ' }[s.action]}${e.patient.code}, ${e.patient.name}, ${e.site}, seen today.`,
      `B: ${e.assessments.length} assessments on record.`,
      `A: Area ${a.measurement ? a.measurement.area_cm2.toFixed(1) + ' cm²' : 'not measured'} (photo grade ${a.quality.grade}). Exudate ${a.exudate}. ${s.infection.found.length ? 'Signs: ' + s.infection.found.join(', ').toLowerCase() + '.' : 'No infection signs recorded.'} ${s.news2.score === null ? 'NEWS2 not available, observations incomplete.' : `NEWS2 ${s.news2.score}.`}`,
      `R: ${s.action === 'none' ? 'Continue the current plan.' : s.text}`,
    ].join('\n')
    return { text }
  }
  return nope('This needs the WoundLens server. It is switched off in the online demo.')
}
