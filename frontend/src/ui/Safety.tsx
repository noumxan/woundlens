import { AnimatePresence, motion } from 'motion/react'
import type { Discrepancy, Indicator, Safety } from '../types'
import { ease, Icon } from './bits'

export const HEAD: Record<Safety['action'], string> = {
  emergency: 'Emergency care now',
  urgent: 'Urgent review today',
  complete: 'Observations missing',
  review: 'Ask for a wound review',
  none: 'No escalation prompt',
}

export function SafetyBanner({ s, compact }: { s: Safety; compact?: boolean }) {
  const why = [...s.sepsis.high, ...s.sepsis.moderate]
  return (
    <AnimatePresence mode="wait" initial={false}>
      <motion.section
        key={s.action}
        className={`safety ${s.action}`}
        aria-live="polite"
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        exit={{ opacity: 0, y: -8 }}
        transition={{ duration: 0.28, ease }}
      >
        <h3>{HEAD[s.action]}</h3>
        <p>{s.text}</p>
        {!compact && why.length > 0 && (
          <ul>
            {why.map((w) => (
              <li key={w}>{w}</li>
            ))}
          </ul>
        )}
        {!compact && s.infection.found.length > 0 && <p className="faint">Signs: {s.infection.found.join(', ').toLowerCase()}</p>}
        <p className="faint">
          {s.news2.score === null
            ? `NEWS2 needs ${s.news2.missing.length === 6 ? 'a full set of observations' : s.news2.missing.join(', ')}.`
            : `NEWS2 score ${s.news2.score}.`}{' '}
          {s.notice}
        </p>
      </motion.section>
    </AnimatePresence>
  )
}

export const Discrepancies = ({ items }: { items: Discrepancy[] }) => (
  <ul className="findings">
    {items.map((d) => (
      <li key={d.code}>
        <h3>{d.title}</h3>
        <p>{d.text}</p>
        <p className="do">{d.action}</p>
      </li>
    ))}
  </ul>
)

export const IndicatorCard = ({ i }: { i: Indicator }) => (
  <motion.article className={`indicator ${i.state}`} layout>
    <header>
      <h3>{i.title}</h3>
      <span className={`tag ${i.state === 'raised' ? 'caution' : 'not_comparable'}`}>
        <Icon name={i.state === 'raised' ? 'warn' : 'cross'} size={17} />
        {i.state === 'raised' ? 'Review' : 'Not raised, evidence too weak'}
      </span>
    </header>
    <p>{i.explanation}</p>
    {i.evidence.length > 0 && (
      <ul>
        {i.evidence.map((e) => (
          <li key={e}>{e}</li>
        ))}
      </ul>
    )}
    <p className="faint">
      Rule {i.rule}. Basis: {i.basis}. {i.notice}
    </p>
  </motion.article>
)
