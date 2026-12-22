import { expect, test } from 'vitest'
import cases from './safety-cases.json'
import { review } from './safety'
import type { Observations, SafetyOptions } from '../types'

test('matches the Python version on every exported case', () => {
  const opt = cases.options as unknown as SafetyOptions
  for (const c of cases.cases) expect(review(c.input as unknown as Observations, opt)).toEqual(c.output)
  expect(cases.cases.length).toBeGreaterThan(1000)
})
