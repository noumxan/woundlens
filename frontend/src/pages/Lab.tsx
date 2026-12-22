import { useEffect, useState } from 'react'
import { api, DEMO } from '../api'
import { readyToSend } from '../photo'
import { pickSample, samples } from '../demo/adapter'
import type { Analysis, Assessment } from '../types'
import { Grade, Icon } from '../ui/bits'
import { Lens } from '../ui/Lens'

const n2 = (x: number) => x.toFixed(3)
const Table = ({ head, rows }: { head: string[]; rows: (string | number)[][] }) => (
  <div className="scroll">
    <table>
      <thead>
        <tr>
          {head.map((h) => (
            <th key={h} scope="col">
              {h}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <tr key={String(r[0])}>
            {r.map((c, i) =>
              i ? (
                <td key={i} className="num">
                  {c}
                </td>
              ) : (
                <th key={i} scope="row">
                  {c}
                </th>
              ),
            )}
          </tr>
        ))}
      </tbody>
    </table>
  </div>
)

const shares = (t: Record<string, number>) =>
  Object.entries(t)
    .filter(([, v]) => v >= 0.05)
    .sort((a, b) => b[1] - a[1])
    .map(([k, v]) => `${Math.round(v * 100)}% ${k}`)
    .join(', ')

export default function Lab() {
  const [m, setM] = useState<any>(null)
  const [out, setOut] = useState<{ a: Analysis; url: string } | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => {
    api<any>('/models')
      .then(setM)
      .catch((e) => setError(e.message))
  }, [])
  const run = async (file: Blob | null, url: string) => {
    setBusy(true)
    setError('')
    try {
      const f = new FormData()
      if (file) f.append('photo', (await readyToSend(file)).photo, 'photo.jpg')
      setOut({ a: await api<Analysis>('/lab/analyse', { method: 'POST', body: f }), url })
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }
  const sample = async (i: number) => {
    pickSample(i)
    run(DEMO ? null : await (await fetch(samples[i].image)).blob(), samples[i].image)
  }
  const s = out?.a
  const shown =
    s &&
    ({
      id: 0,
      image: { url: out.url, width: s.width, height: s.height },
      quality: s.quality,
      measurement: s.suggestion?.polygon ? { polygon: s.suggestion.polygon, area_cm2: 0 } : null,
    } as unknown as Assessment)
  const g = m?.seg
  return (
    <>
      <header>
        <div>
          <h1>
            Model <em>lab</em>
          </h1>
          <p className="lead">Run the models on a photo. Nothing you upload here is stored.</p>
        </div>
      </header>
      <section className="lab-run">
        <div className="chips">
          {samples.map((x, i) => (
            <button key={x.name} className="chip" disabled={busy} onClick={() => sample(i)}>
              {x.name}
            </button>
          ))}
          {!DEMO && (
            <label className="btn sm primary">
              <Icon name="upload" size={18} />
              Upload a photo
              <input
                className="sr"
                type="file"
                accept="image/jpeg,image/png"
                onChange={(e) => {
                  const f = e.target.files?.[0]
                  if (f) run(f, URL.createObjectURL(f))
                }}
              />
            </label>
          )}
        </div>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        {shown && s && (
          <div className="split wide-left">
            <Lens key={out.url} a={{ ...shown, measurement: null }} alt="Photo being analysed" />
            <div className="now">
              <p className="lead">
                Photo grade <Grade g={s.quality.grade} />
              </p>
              <ul className="checks">
                {s.quality.checks.map((c) => (
                  <li key={c.name} className={c.level}>
                    <Icon name={c.level === 'pass' ? 'check' : c.level === 'warn' ? 'warn' : 'cross'} size={18} />
                    <span>{c.message}</span>
                  </li>
                ))}
              </ul>
              {s.suggestion ? (
                <p>
                  {s.suggestion.polygon
                    ? `Outline found. Self-check ${Math.round(s.suggestion.agreement * 100)}%, ${s.suggestion.trusted ? 'consistent enough to suggest' : 'too inconsistent to suggest'}.`
                    : 'No wound outline found. In a visit, one tap on the wound zooms in and tries again.'}
                </p>
              ) : (
                <p className="small">The boundary model is not installed.</p>
              )}
              {s.suggestion?.tissue && s.suggestion.trusted && (
                <p className="small">Tissue estimate: {shares(s.suggestion.tissue)}. A rough guess.</p>
              )}
            </div>
          </div>
        )}
      </section>
      {m && (
        <div className="lab-tables">
          {g && (
            <section>
              <h2 className="h-sm">Wound edge, photos the model never saw</h2>
              <Table
                head={['Where the photos come from', 'Photos', 'First model', 'New model', '95% interval', 'Badly wrong']}
                rows={(
                  [
                    ['Foot ulcers, US clinic', 'fuseg'],
                    ['Mixed ulcers, outside source', 'medetec'],
                    ['Leprosy ulcers, Colombia', 'lutseg'],
                    ['Home visits, US, rough masks', 'wseg'],
                  ] as const
                ).map(([k, id]) => {
                  const o = m.boundary.old.held_out[id],
                    n = m.boundary.new.held_out[id]
                  return [
                    k,
                    n.n,
                    n2(o.dice_mean),
                    n2(n.dice_mean),
                    n.dice_ci95.map(n2).join(' to '),
                    `${Math.round(n['under_0.5'] * 100)}%`,
                  ]
                })}
              />
              <p className="small">
                Mean Dice, where 1 is a perfect match. The new model gives up a little on the foot photos it was first built for
                and gains a lot everywhere else. It was chosen on separate development photos.
              </p>
              <h3>By skin tone, three sources</h3>
              <Table
                head={['Tone group, estimated from the photo', 'Photos', 'First model', 'New model', '95% interval']}
                rows={['lighter', 'medium', 'darker'].map((k) => {
                  const n = m.boundary.new.by_skin_tone_all_sources[k]
                  return [
                    k[0].toUpperCase() + k.slice(1),
                    n.n,
                    n2(m.boundary.old.by_skin_tone_all_sources[k].dice_mean),
                    n2(n.dice_mean),
                    n.dice_ci95.map(n2).join(' to '),
                  ]
                })}
              />
              <p className="small">
                Darker skin still scores lower. Part of that is the harder sources those photos come from, so the gap is a warning
                and not a clean measurement.
              </p>
              {g.audit && (
                <p className="small">
                  {g.audit.train_images_removed_as_near_duplicates_of_test} training photos were removed because they were
                  near-copies of test photos.
                </p>
              )}
            </section>
          )}
          {m.tap && (
            <section>
              <h2 className="h-sm">One tap on the wound</h2>
              <Table
                head={['Photos', 'Number', 'Automatic', 'After one tap', 'Gain, 95% interval']}
                rows={(
                  [
                    ['Colombia, held out', m.tap.lutseg],
                    ['FUSeg, held out', m.tap.test],
                    ['Medetec, external', m.tap.external],
                  ] as [string, any][]
                ).map(([k, v]) => [
                  k,
                  v.n,
                  n2(v.automatic.dice_mean),
                  n2(v.one_tap.dice_mean),
                  v.gain.dice_ci95.map((x: number) => (x > 0 ? '+' : '') + x.toFixed(3)).join(' to '),
                ])}
              />
              <p className="small">
                Mean Dice on the largest wound in each photo. The taps were simulated near the middle of the wound. Real taps
                still need testing.
              </p>
            </section>
          )}
          {m.quality && (
            <section>
              <h2 className="h-sm">Photo quality</h2>
              <Table
                head={['Method', 'Balanced accuracy', 'AUROC']}
                rows={[
                  ['Hand-set thresholds', m.quality.classical_thresholds],
                  ['Logistic regression', m.quality.logistic_regression],
                  ['Gradient boosting', m.quality.gradient_boosting],
                ].map(([k, v]: any) => [k, n2(v.balanced_accuracy), v.auroc ? n2(v.auroc) : 'n/a'])}
              />
            </section>
          )}
          {m.phantom && (
            <section>
              <h2 className="h-sm">Area measurement</h2>
              <Table
                head={['Method', 'Mean error', 'Worst 5% of photos']}
                rows={[
                  ['Marker scale only', m.phantom.area.scale],
                  ['Marker corners', m.phantom.area.homography],
                  ['Marker 3D pose', m.phantom.area.pose],
                ].map(([k, v]: any) => [k, `${v.mape.toFixed(1)}%`, `over ${v.p95.toFixed(1)}%`])}
              />
              <p className="small">Rendered phantoms, not photographs. Printed phantoms come next.</p>
            </section>
          )}
          {m.certainty && (
            <section>
              <h2 className="h-sm">Change certainty</h2>
              <Table
                head={['When the wound had not changed', 'False alarms']}
                rows={[
                  ['Plain “over 10%” rule', `${(m.certainty.false_change_rate.ten_percent_rule * 100).toFixed(1)}%`],
                  ['Certainty engine', `${(m.certainty.false_change_rate.certainty * 100).toFixed(1)}%`],
                ]}
              />
              <p className="small">
                It caught {Math.round(m.certainty.detects_true_shrinkage['20%'] * 100)}% of real 20% shrinkages and{' '}
                {Math.round(m.certainty.detects_true_shrinkage['10%'] * 100)}% of 10% ones. Its 90% range held the true size{' '}
                {(m.certainty.coverage * 100).toFixed(1)}% of the time, so it is more cautious than it needs to be. Rendered
                phantoms and a simulated hand.
              </p>
            </section>
          )}
          {m.tissue && (
            <section>
              <h2 className="h-sm">Tissue type</h2>
              <Table
                head={['Tissue', 'Colombia, Dice', 'US clinic, Dice', 'Share off by, Colombia']}
                rows={['necrotic', 'slough', 'granulation', 'epithelial'].map((k) => [
                  k[0].toUpperCase() + k.slice(1),
                  n2(m.tissue.test.lutseg[k].dice),
                  m.tissue.test.dfutissue[k] ? n2(m.tissue.test.dfutissue[k].dice) : 'not in set',
                  `${Math.round(m.tissue.test.lutseg.share_error_points[k])} points`,
                ])}
              />
              <p className="small">
                {m.tissue.n.test.lutseg + m.tissue.n.test.dfutissue} test photos. A rough guide only. The nurse’s own record is
                what counts.
              </p>
            </section>
          )}
        </div>
      )}
    </>
  )
}
