import { useWidth } from '../charts'
import { int, label, siteName } from '../format'
import { robustness } from '../stats'
import type { Index, Meta } from '../types'
import { useMetas } from '../data'
import { Empty, Fig, Stat, Status } from '../ui'

function Curve({ meta, name }: { meta: Meta; name: string }) {
  const [ref, W] = useWidth(360)
  const m = meta.reliability.minutes_needed
  if (!m?.curve.length) return <p>{siteName(name)}: not enough video for a curve.</p>
  const H = 150, base = H - 20
  const maxMin = Math.max(35, ...m.curve.map((p) => p.minutes))
  const x = (v: number) => 28 + (v / maxMin) * (W - 40)
  const y = (v: number) => base - v * (base - 8)
  const last = m.curve.at(-1)!
  return (
    <div ref={ref}>
      <p className="label">{siteName(name)} · split-half ρ {meta.reliability.split_half?.spearman_mean.toFixed(2)}</p>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${name}: top-10 agreement is ${Math.round(last.mean_top_k_overlap * 100)}% at ${last.minutes} minutes`}>
        <line className="axis" x1={28} x2={W} y1={base} y2={base} />
        <line x1={28} x2={W} y1={y(m.target_mean_top_k_overlap)} y2={y(m.target_mean_top_k_overlap)} stroke="var(--text-2)" strokeDasharray="4 4" />
        <text x={0} y={y(m.target_mean_top_k_overlap) + 4}>{Math.round(m.target_mean_top_k_overlap * 100)}%</text>
        <text x={0} y={base}>0</text>
        <path d={m.curve.map((p, i) => `${i ? 'L' : 'M'}${x(p.minutes)} ${y(p.mean_top_k_overlap)}`).join('')} fill="none" stroke="var(--text)" strokeWidth={2} />
        <circle cx={x(last.minutes)} cy={y(last.mean_top_k_overlap)} r={4} fill="var(--accent)" />
        <text className="strong" x={x(last.minutes)} y={y(last.mean_top_k_overlap) - 8} textAnchor="end">{Math.round(last.mean_top_k_overlap * 100)}% at {int(last.minutes)} min</text>
        <text x={W} y={H - 4} textAnchor="end">minutes of video per half →</text>
      </svg>
    </div>
  )
}

export default function Robustness({ index }: { index: Index }) {
  const { metas, error } = useMetas(index)
  const r = robustness(index.sites)
  const computed = index.sites.filter((s) => s.sensitivity.status === 'computed')
  const names = (computed[0]?.sensitivity.variants ?? []).map((v) => v.variant).filter((v) => v !== 'baseline')
  return (
    <>
      <section>
        <h1>Stable ranking, unstable counts</h1>
        <p>We changed one assumption at a time, ran detection again and asked one question: <strong>do the same places still come out on top?</strong> Counts change a lot, because a slightly bigger box touches more neighbours. The order of places mostly does not, because every place changes together.</p>
        {r.total > 0 && (
          <div className="grid g3">
            <Stat small accent value={`${r.held} / ${r.total}`} caption="site × assumption tests with a stable hotspot ranking" />
            <Stat small value={`${r.tauMin.toFixed(2)}–${r.tauMax.toFixed(2)}`} caption="Kendall τ against the baseline ranking (1 = same order)" />
            <Stat small value={`${r.countMin.toFixed(2)}×–${r.countMax.toFixed(2)}×`} caption="serious-event count against baseline" />
          </div>
        )}
      </section>
      <section>
        <Fig label="FIG. 07 / Assumption × site: Kendall τ, ✓ stable, ✕ not stable">
          {!computed.length ? <Empty>The robustness suite was not run for this dataset.</Empty> : (
            <div className="scroll" tabIndex={0} role="region" aria-label="Robustness matrix">
              <table>
                <thead><tr><th>Changed assumption</th>{computed.map((s) => <th key={s.site} className="r">{siteName(s.site)}</th>)}</tr></thead>
                <tbody>
                  {names.map((n) => (
                    <tr key={n}>
                      <td>{label(n)}</td>
                      {computed.map((s) => {
                        const v = s.sensitivity.variants!.find((x) => x.variant === n)
                        if (!v) return <td key={s.site} className="r">–</td>
                        return (
                          <td key={s.site} className={v.ranking_stable ? 'r' : 'r accent-text'} title={`top-10 overlap ${v.top_k_overlap}`}>
                            {v.kendall_tau.toFixed(2)} {v.ranking_stable ? '✓' : <strong>✕ top-10 {v.top_k_overlap}</strong>}
                          </td>
                        )
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <p className="small">Pass rule (our choice): {computed[0]?.sensitivity.stability_rule}.</p>
        </Fig>
      </section>
      <section>
        <Fig label="FIG. 08 / Does more video give the same top 10? Two disjoint samples of one recording">
          {!metas ? <Status error={error} /> : (
            <div className="grid g3">{metas.map((m) => <Curve key={m.name} {...m} />)}</div>
          )}
          <p className="small">Dashed line: 80% agreement. Where the curve stays below it, an exact top-10 order is not reliable from this much video, so we report the top 3 or the top 10 as a set.</p>
        </Fig>
      </section>
    </>
  )
}
