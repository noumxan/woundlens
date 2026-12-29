export type Level = 'pass' | 'warn' | 'fail'
export type Pt = [number, number]
export interface Check {
  name: string
  level: Level
  value: number | null
  unit: string
  message: string
}
export interface Quality {
  grade: 'A' | 'B' | 'C'
  checks: Check[]
  marker: { corners: Pt[]; px_per_mm: number; tilt_deg: number } | null
}
export interface Suggestion {
  polygon: Pt[] | null
  agreement: number
  trusted: boolean
  regions: number
  tissue: Record<string, number> | null
}
export interface Change {
  p_smaller: number
  verdict: 'smaller' | 'larger' | 'uncertain'
  low: number
  high: number
  edge_mm_per_week: number | null
  basis?: 'same_person' | 'same_model' | 'different_people'
}
export interface Forecast {
  days: number[]
  low: number[]
  mid: number[]
  high: number[]
  p_shrinking: number
  halving_days: number | null
}
export interface Comparability {
  label: 'comparable' | 'caution' | 'not_comparable'
  reasons: { level: string; text: string }[]
}
export interface Safety {
  action: 'none' | 'review' | 'complete' | 'urgent' | 'emergency'
  text: string
  notice: string
  infection: { stage: string; found: string[] }
  sepsis: { level: string; high: string[]; moderate: string[]; missing: string[] }
  news2: { score: number | null; parts: Record<string, number>; missing: string[]; single_red: boolean; band: string | null }
}
export interface Discrepancy {
  code: string
  title: string
  text: string
  action: string
}
export interface Bed {
  tissue?: Record<string, number>
  edges?: string | null
  skin?: string[]
  odour?: string | null
  fluid?: string | null
  depth_mm?: number | null
  undermining_mm?: number | null
}
export interface Care {
  dressings?: string[]
  compression?: string | null
  pain_during?: number | null
  actions?: string[]
}
export interface Profile {
  type?: string
  category?: string | null
  abpi?: number | null
  leg?: boolean
  factors?: string[]
  allergies?: string[]
  goal?: string
  dressing_days?: number | null
}
export interface CarePrompt {
  id: string
  level: 'urgent' | 'review' | 'info'
  title: string
  text: string
  source: string
}
export type NursingOptions = Record<
  'types' | 'factors' | 'allergies' | 'dressings' | 'compression' | 'tissue' | 'skin' | 'edges' | 'odour' | 'fluid' | 'actions',
  Record<string, string>
> & { categories: string[] }
export interface Assessment {
  bed?: Bed
  care?: Care
  push?: { score: number; size: number; exudate: number; tissue: number } | null
  id: number
  episode_id: number
  taken_on: string
  exudate: string
  pain: number | null
  pain_unable?: boolean
  notes: string
  author: string
  image: { id: number; url: string; width: number; height: number }
  quality: Quality
  suggestion: Suggestion | null
  measurement: {
    polygon: Pt[]
    area_cm2: number
    length_cm?: number | null
    width_cm?: number | null
    method: string
    source: string
    range90?: [number, number]
    area_low?: number
    area_high?: number
  } | null
  observations: Observations
  safety: Safety
  discrepancies: Discrepancy[]
  comparability?: Comparability | null
  compared_with?: number | null
  change?: Change | null
}
export interface Observations {
  signs: string[]
  red_flags: string[]
  resp_rate?: number | null
  spo2?: number | null
  on_oxygen?: boolean
  spo2_scale2?: boolean
  systolic?: number | null
  usual_systolic?: number | null
  pulse?: number | null
  temp?: number | null
  acvpu?: string | null
  ruler_length?: number | null
  ruler_width?: number | null
}
export interface Indicator {
  rule: string
  state: 'raised' | 'low_confidence'
  title: string
  explanation: string
  evidence: string[]
  basis: string
  notice: string
  rules_version: string
}
export interface Episode {
  id: number
  site: string
  started_on: string
  active: boolean
  patient: { id: number; code: string; name: string; birth_year: number }
  profile: Profile
  prompts: CarePrompt[]
  next_dressing: string | null
  assessments: Assessment[]
  indicators: Indicator[]
  forecast: Forecast | null
  forecast_from: string | null
}
export interface EpisodeRow {
  id: number
  site: string
  active: boolean
  visits: number
  last_on: string | null
  last_grade: string | null
  areas: (number | null)[]
  grades: string[]
  safety: Safety['action']
  raised: number
  type: string
  care: Pick<CarePrompt, 'id' | 'level' | 'title'>[]
  next_dressing: string | null
  low_confidence: number
}
export interface PatientRow {
  id: number
  code: string
  name: string
  birth_year: number
  episodes: EpisodeRow[]
}
export interface User {
  id: number
  name: string
  email: string
  role: 'nurse' | 'specialist' | 'admin'
  workspace?: { name: string; demo: boolean; expires_at: string | null }
}
export interface SafetyOptions {
  signs: Record<string, Record<string, string>>
  red_flags: Record<string, { level: string; label: string }>
}
export interface Analysis {
  width: number
  height: number
  quality: Quality
  suggestion: Suggestion | null
}
