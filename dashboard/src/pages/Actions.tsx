import { Link } from 'react-router'
import { useMetas } from '../data'
import { dec, label, siteName } from '../format'
import type { Counterfactual as Run, Index } from '../types'
import { Empty, Status } from '../ui'

export function Interventions({ index }: { index: Index }) {
  const { metas, error } = useMetas(index)
  return (
    <>
      <section>
        <h1>What to check on site</h1>
        <p className="lede">Simple written rules turn measured patterns into candidate measures. <strong>Every item is a recommendation, not model-proven:</strong> no measure's effect has been estimated, and guideline references are still to be verified.</p>
      </section>
      {!metas ? <Status error={error} /> : metas.map(({ name, meta }) => (
        <section key={name} className="grid g39">
          <div><h2><Link to={`/sites/${name}`}>{siteName(name)}</Link></h2></div>
          <div>
            {!meta.interventions.triggered.length && <Empty>No rule fired for this site.</Empty>}
            {meta.interventions.triggered.map((t) => (
              <article key={t.id} className="item">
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

const kmh = (v: number) => Math.round(v)
const signed = (v: number) => `${v > 0 ? '+' : v < 0 ? '−' : ''}${Math.abs(Math.round(v * 10) / 10)}`

/** Rows are speed caps, columns are box sizes. No colour for direction: a cap can also add conflicts. */
function Scenarios({ scenarios }: { scenarios: NonNullable<Run['scenarios']> }) {
  const caps = [...new Set(scenarios.map((x) => x.cap_fraction))].sort((a, b) => b - a)
  const scales = [...new Set(scenarios.map((x) => x.footprint_scale))].sort((a, b) => a - b)
  return (
    <div className="scroll" tabIndex={0} role="region" aria-label="Counterfactual scenarios">
      <table>
        <caption className="small" style={{ textAlign: 'left' }}>Change in serious + moderate two-wheeler events in the top cell, with 95% CI. * = the interval excludes 0.</caption>
        <thead>
          <tr><th>Speed cap</th>{scales.map((k) => <th key={k} className="r">Box scale {k.toFixed(1)}</th>)}</tr>
        </thead>
        <tbody>
          {caps.map((cap) => (
            <tr key={cap}>
              <th scope="row">{Math.round(cap * 100)}% of p85 · {kmh(scenarios.find((x) => x.cap_fraction === cap)!.cap_kmh)} km/h</th>
              {scales.map((k) => {
                const x = scenarios.find((v) => v.cap_fraction === cap && v.footprint_scale === k)
                if (!x) return <td key={k} className="r">–</td>
                const [lo, hi] = x.change_in_cell_ci95
                const clear = lo > 0 || hi < 0
                const body = `${signed(x.change_in_cell)} (${signed(lo)} to ${signed(hi)})${clear ? ' *' : ''}`
                return <td key={k} className="r">{clear ? <strong>{body}</strong> : body}</td>
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function CounterfactualSite({ name, run: c }: { name: string; run: Run }) {
  const t = c.serious_moderate_tw
  const cell = c.top_hotspot
  return (
    <section className="grid g39 site-cf">
      <div>
        <h2><Link to={`/sites/${name}`}>{siteName(name)}</Link>{!c.scenarios && c.cap_kmh !== undefined && `: cap ${kmh(c.cap_kmh)} km/h`}</h2>
        <p className="label accent-text">{c.label}</p>
        {cell && <p className="small">Top hotspot cell: x {cell.x_min}–{cell.x_max} m, y {cell.y_min}–{cell.y_max} m.</p>}
        {c.cap_definition && <p className="small">{c.cap_definition}</p>}
        {c.assumptions && <p className="small">{c.assumptions}</p>}
      </div>
      <div className="stack">
        {c.subset_check?.match === false && (
          <p role="alert" className="notice">
            Warning: the reduced run does not reproduce the full run in this cell ({c.subset_check.subset_in_cell} against {c.subset_check.full_run_in_cell} events). Treat these results with caution.
          </p>
        )}
        {t && (
          <p className="tab">
            Serious + moderate two-wheeler events, tracks within 30 m of the zone: {t.observed_all} observed, {t.counterfactual_all} modelled. Inside the zone: {t.observed_in_zone} → {t.counterfactual_in_zone}.
            {c.n_tracks_slowed !== undefined && ` Tracks slowed: ${c.n_tracks_slowed}.`}
          </p>
        )}
        {c.scenarios && <Scenarios scenarios={c.scenarios} />}
        {c.statement && <p className="small">{c.statement}</p>}
      </div>
    </section>
  )
}

export function Counterfactual({ index }: { index: Index }) {
  const { metas, error } = useMetas(index)
  const runs = metas?.filter((m) => m.meta.counterfactual)
  return (
    <>
      <section>
        <h1>What if speeds were capped in one zone?</h1>
        <p className="lede">For each site, the model caps speeds in the top hotspot cell and re-counts the conflict events.</p>
        <p className="notice"><strong>Model-based first-order estimate, not an observed effect.</strong> Paths stay the same, only speeds above the cap are reduced, and nobody else reacts.</p>
      </section>
      {!runs ? <section><Status error={error} /></section> : !runs.length ? (
        <section>
          <>
            <Empty>No counterfactual run is included in this dataset, so there is no number to show.</Empty>
            <p>The engine can produce one from the raw trajectories:</p>
            <pre className="scroll" tabIndex={0}><code>python -m nearmiss.pipeline --site DEL5 --with-counterfactual</code></pre>
            <p className="small">It writes <code>results/DEL5/counterfactual.json</code>, which this page shows after a data rebuild.</p>
          </>
        </section>
      ) : runs.map(({ name, meta }) => <CounterfactualSite key={name} name={name} run={meta.counterfactual!} />)}
    </>
  )
}
