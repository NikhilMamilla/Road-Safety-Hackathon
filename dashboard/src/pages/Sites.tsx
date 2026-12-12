import { Link } from 'react-router'
import { SiteRankStrip } from '../charts'
import { int, mins, pct, siteName } from '../format'
import { rankLabels } from '../stats'
import type { Index } from '../types'
import { Fig, Q } from '../ui'

export default function Sites({ index }: { index: Index }) {
  const ranks = rankLabels(index.ranking)
  const by = new Map(index.sites.map((s) => [s.site, s]))
  return (
    <>
      <section>
        <h1>Compare the recordings</h1>
        <p>{index.ranking.statement}</p>
        <Fig label="FIG. 02 / Conflict events per 1,000 two-wheelers">
          <SiteRankStrip index={index} />
        </Fig>
      </section>
      <section>
        <div className="scroll" tabIndex={0} role="region" aria-label="Site comparison table">
          <table>
            <thead>
              <tr><th>Site</th><th>Rank</th><th className="r">Recording</th><th className="r">Two-wheelers</th><th className="r">Events per 1,000 (95% CI) <Q /></th><th className="r">Close passes per 1,000 <Q /></th><th className="r">Overlapping-box share</th></tr>
            </thead>
            <tbody>
              {index.ranking.by_risk_score.map((name) => {
                const s = by.get(name)!
                return (
                  <tr key={name}>
                    <td><Link to={`/sites/${name}`}>{siteName(name)}</Link></td>
                    <td>{ranks[name]}</td>
                    <td className="r">{s.duration_s < 600 ? `${Math.round(s.duration_s)} s` : mins(s.duration_s)}</td>
                    <td className="r">{int(s.n_two_wheelers)}</td>
                    <td className="r">{int(s.risk_score)} ({int(s.risk_score_ci95[0])}–{int(s.risk_score_ci95[1])})</td>
                    <td className="r">{int(s.close_passes_per_1000_two_wheelers)}</td>
                    <td className="r">{pct(s.aggregates.overlapShare)}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
        <p className="small">Midblock road sections in Delhi/NCR, one recording each, time of day unknown. Some recordings may be simultaneous parts of one flight, so they may not be independent sites.</p>
      </section>
    </>
  )
}
