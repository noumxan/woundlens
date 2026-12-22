import raw from './fixtures.json'
import type { Analysis, Episode, NursingOptions, PatientRow, SafetyOptions, Suggestion } from '../types'

/** Fictional patients and rendered phantoms, exported from the real backend by tools/export_demo.py. */
export const data = raw as unknown as {
  episodes: Episode[]
  patients: PatientRow[]
  options: SafetyOptions
  nursing: NursingOptions
  models: any
  samples: { name: string; image: string; analysis: Analysis; cm2_per_px: number; tap: Suggestion }[]
}
export const byCode = (code: string) => data.episodes.find((e) => e.patient.code === code)!
