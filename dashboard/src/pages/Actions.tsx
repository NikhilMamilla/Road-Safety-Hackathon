import { Link } from 'react-router'
import { useMetas } from '../data'
import { dec, label, siteName } from '../format'
import type { Index } from '../types'
import { Empty, Status } from '../ui'

export function Interventions({ index }: { index: Index }) {
  const { metas, error } = useMetas(index)
  return (
    <>
      <section>
        <h1>What to check on site</h1>
        <p>Simple written rules turn measured patterns into candidate measures. <strong>Every item is a recommendation, not model-proven:</strong> no measure's effect has been estimated, and guideline references are still to be verified.</p>
      </section>
      {!metas ? <Status error={error} /> : metas.map(({ name, meta }) => (
        <section key={name} className="grid g39">
          <div><h2><Link to={`/sites/${name}`}>{siteName(name)}</Link></h2></div>
          <div>
            {!meta.interventions.triggered.length && <Empty>No rule fired for this site.</Empty>}
            {meta.interventions.triggered.map((t) => (
              <article key={t.id} style={{ borderTop: '1px solid var(--rule)', padding: '12px 0' }}>
                <h3>{t.measure}</h3>
                <p>{t.rationale}</p>
                <p className="tab small">Evidence: {t.evidence.map((e) => `${label(e.metric)} = ${dec(e.value, Number.isInteger(e.value) ? 0 : 3)} (rule: ${e.op} ${e.threshold})`).join('; ')}</p>
                <p className="label accent-text">{t.status} · reference {t.reference}</p>
              </article>
            ))}
          </div>
        </section>
      ))}
    </>
  )
}

export function Counterfactual({ index }: { index: Index }) {
  const { metas, error } = useMetas(index)
  const runs = metas?.filter((m) => m.meta.counterfactual)
  return (
    <>
      <section>
        <h1>What if speeds were capped in one zone?</h1>
        <p className="notice"><strong>Model-based first-order estimate, not an observed effect.</strong> Paths stay the same, only speeds above the cap are reduced, and nobody else reacts.</p>
      </section>
      <section>
        {!runs ? <Status error={error} /> : !runs.length ? (
          <>
            <Empty>No counterfactual run is included in this dataset, so there is no number to show.</Empty>
            <p>The engine can produce one from the raw trajectories:</p>
            <pre className="scroll" tabIndex={0}><code>python -m nearmiss.counterfactual --site DEL5 --cap-kmh 30 --zone X_MIN X_MAX Y_MIN Y_MAX</code></pre>
            <p className="small">It writes <code>results/DEL5/counterfactual.json</code>, which this page shows after a data rebuild.</p>
          </>
        ) : runs.map(({ name, meta }) => {
          const c = meta.counterfactual!
          return (
            <article key={name}>
              <h2>{siteName(name)}: cap {c.cap_kmh} km/h</h2>
              <p className="label accent-text">{c.label}</p>
              <p className="tab">Serious + moderate two-wheeler events: {c.serious_moderate_tw.observed_all} observed, {c.serious_moderate_tw.counterfactual_all} modelled. Inside the zone: {c.serious_moderate_tw.observed_in_zone} → {c.serious_moderate_tw.counterfactual_in_zone}. Tracks slowed: {c.n_tracks_slowed}.</p>
              <p className="small">{c.assumptions}</p>
            </article>
          )
        })}
      </section>
    </>
  )
}
