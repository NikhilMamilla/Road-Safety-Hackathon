import { Link } from 'react-router'
import { SiteRankStrip } from '../charts'
import { int, siteName } from '../format'
import { MORTH } from '../morth'
import { OVERLAP_NOTICE, robustness, tieGroups } from '../stats'
import type { Index } from '../types'
import { Fig, Q, Stat } from '../ui'

export default function Overview({ index }: { index: Index }) {
  const r = robustness(index.sites)
  const groups = tieGroups(index.ranking)
  const clear = groups.filter((g) => g.length === 1).map((g) => siteName(g[0]))
  const tied = groups.filter((g) => g.length > 1)
  const first = index.ranking.by_risk_score[0]
  const inflated = index.sites.filter((s) => s.aggregates.overlapShare > OVERLAP_NOTICE)
  const sample = index.kind === 'SAMPLE'
  return (
    <>
      <section>
        <h1>Find where two-wheeler conflicts concentrate, before a crash is recorded</h1>
        <div className="grid g3">
          <Stat accent value={MORTH.twoWheelerShareOfDeaths} caption="of road-crash deaths in India are two-wheeler riders" source={MORTH.source} />
          <Stat value={MORTH.deaths} caption={`people killed in ${MORTH.crashes} crashes, ${MORTH.deathsPerDay} a day`} source={MORTH.source} />
          <p className="quote" style={{ alignSelf: 'center' }}>Crash records arrive after the harm. Near misses can be seen before it.</p>
        </div>
      </section>

      <section className="grid g39">
        <div>
          <h2>{sample ? 'One 2-minute sample' : clear.length ? `${clear.join(' and ')} stand apart` : 'Sites compared'}</h2>
          {tied.map((g) => <p key={g[0]}>{g.map(siteName).join(', ')} are <strong>tied</strong>: their intervals overlap.</p>)}
          {sample && <p>One site cannot be ranked, and two minutes of video give meaningless intervals.</p>}
          {inflated.map((s) => (
            <p key={s.site} className="notice">{siteName(s.site)} is inflated: {Math.round(s.aggregates.overlapShare * 100)}% of its serious + moderate events come from overlapping default boxes. Do not read its size as a real count. <Q /></p>
          ))}
        </div>
        <Fig label="FIG. 01 / Site ranking with 95% intervals">
          <SiteRankStrip index={index} />
        </Fig>
      </section>

      <section>
        <div className="grid g3">
        <div>
          <p className="label">Robustness</p>
          {r.total ? (
            <>
              <Stat small value={`${r.held} of ${r.total}`} caption="tests in which the hotspot ranking held (box size, smoothing, position noise, thresholds)" />
              <p><Link to="/robustness">See every test</Link></p>
            </>
          ) : <p>Not run for this dataset.</p>}
        </div>
        <div>
          <p className="label">Top 3 hotspots</p>
          {r.total ? (
            <Stat small value={r.top3AlwaysInTop10 ? 'Top 3 stay' : 'Not always'} caption={r.top3AlwaysInTop10 ? "Each site's three worst 5 m cells stayed inside its top ten in every test." : "At least one site's top-3 cell left the top ten in some test."} />
          ) : <p>Not tested for this dataset.</p>}
          <p><Link to={`/sites/${first}`}>Open {siteName(first)} and replay a conflict</Link></p>
        </div>
        <div>
          <p className="label">What does not hold</p>
          {r.total ? <Stat small value={`${r.countMin.toFixed(2)}× – ${r.countMax.toFixed(2)}×`} caption="range of serious-event counts across the same tests, against baseline. Counts are not stable, so we do not headline them." /> : <p>Counts depend on default box sizes.</p>}
          <p><Link to="/method#limitations">All limitations</Link>. Nothing is validated against crashes.</p>
        </div>
        </div>
        <p className="small fine">{int(index.sites.reduce((n, s) => n + s.n_two_wheelers, 0))} two-wheeler tracks in {index.sites.length} recording{index.sites.length > 1 ? 's' : ''}. {index.definition}</p>
      </section>
    </>
  )
}
