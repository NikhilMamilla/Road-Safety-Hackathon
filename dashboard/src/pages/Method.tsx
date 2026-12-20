import { useEffect } from 'react'
import { useLocation } from 'react-router'
import { label } from '../format'
import { DATA_CREDIT, THRESHOLDS as T } from '../morth'
import { TEAM, TEAM_NAME } from '../team'
import type { Index } from '../types'

const STEPS = [
  ['Trajectories', 'Positions of every road user, taken from drone video.'],
  ['Clean', 'Resampled to a 0.1 s grid. Doubtful tracks are flagged.'],
  ['Measure', 'TTC, PET and DRAC for every close pair.'],
  ['Events', 'Each pair becomes a serious, moderate or minor event, with a type.'],
  ['Rank', 'Events are summed over cells, along the road and per site.'],
  ['Stress-test', 'Assumptions and data are changed to see what survives.'],
]

const METRICS: [name: string, what: string, serious: string, moderate: string][] = [
  ['Time to collision', 'Time until the two footprints would touch if both kept their velocity.', `below ${T.ttcSeriousS} s`, `below ${T.ttcModerateS} s`],
  ['Post-encroachment time', 'Time between one road user leaving a spot and the other arriving.', `below ${T.petSeriousS} s`, `below ${T.petModerateS} s`],
  ['DRAC', 'Deceleration one road user needs to avoid contact.', `from ${T.dracMs2} m/s²`, ''],
  ['Lateral clearance', 'Side gap between a two-wheeler and the vehicle it passes.', `close pass below ${T.closePassM} m`, ''],
]

const LEAD = 'Not validated against crashes. Every measure here is a surrogate.'
const LIMITS: [group: string, items: string[]][] = [
  ['What the data cannot tell you', [
    'One short recording per site, time of day unknown. Some recordings may not be independent of each other.',
    'Midblock sections in Delhi/NCR only: no junctions, signals or rural roads.',
    'Very few pedestrians and cyclists.',
    'Tracking errors (ID switches, short tracks, stationary vehicles) create false conflicts. They are flagged, not removed.',
    'No human labels yet, so detection precision is unmeasured.',
  ]],
  ['What the method assumes', [
    'Vehicle boxes are class defaults, not measurements. Absolute counts are very sensitive to them; in packed queues the boxes overlap and count as serious.',
    'TTC assumes constant velocity: it ignores braking and swerving.',
    'Thresholds and weights are literature-style or analyst choices, not calibrated to Indian traffic.',
    '“Per 1,000 two-wheelers” is a crude exposure measure and is not a probability.',
  ]],
]

export default function Method({ index }: { index: Index }) {
  const { hash } = useLocation()
  useEffect(() => { if (hash) document.getElementById(hash.slice(1))?.scrollIntoView?.() }, [hash])
  const m = index.manifest
  return (
    <>
      <section>
        <h1>How the ranking is made, and where it stops</h1>
        <p className="lede">Six steps turn drone trajectories into a ranked list of places to check. The last step tries to break the result.</p>
        <ol className="steps" aria-label="Pipeline">
          {STEPS.map(([h, s], i) => (
            <li key={h} className={i === STEPS.length - 1 ? 'last' : undefined}>
              <span className="n">{i + 1}</span>
              <h3>{h}</h3>
              <p>{s}</p>
            </li>
          ))}
        </ol>
      </section>

      <section className="grid g39">
        <div>
          <h2>Four established measures</h2>
          <p className="small">They come from earlier traffic-safety research; none is new. Thresholds are analyst choices, listed in {T.source}.</p>
        </div>
        <dl className="defs">
          {METRICS.map(([name, what, serious, moderate]) => (
            <div key={name}>
              <dt>{name}</dt>
              <dd>
                <p>{what}</p>
                <p className="mono dim">{moderate ? <>Serious {serious} · moderate {moderate}</> : <>Flagged {serious}</>}</p>
              </dd>
            </div>
          ))}
        </dl>
      </section>

      <section id="limitations">
        <h2>Limitations</h2>
        <p className="lede strong-lede">{LEAD}</p>
        <div className="grid g2 limits">
          {LIMITS.map(([group, items]) => (
            <div key={group}>
              <h3>{group}</h3>
              <ul>{items.map((l) => <li key={l}>{l}</li>)}</ul>
            </div>
          ))}
        </div>
      </section>

      {index.gallery.length > 0 && (
        <section>
          <h2>Where the detector is likely wrong</h2>
          <p>Events picked automatically as candidates for error, from DEL5, NDA_1 and NDA_2. They are not confirmed errors.</p>
          <div className="grid g3 gallery">
            {index.gallery.map((f) => {
              const kind = label(f.split(/_(DEL|NDA)/)[0])
              return (
                <figure key={f} className="fig">
                  <a href={`/data/gallery/${f}`}><img src={`/data/gallery/${f}`} alt={`Trajectory plot of a ${kind} case`} loading="lazy" /></a>
                  <figcaption className="label">{kind}</figcaption>
                </figure>
              )
            })}
          </div>
        </section>
      )}

      <section className="grid g39">
        <div>
          <h2>Team and data</h2>
          <p className="small">{TEAM_NAME}</p>
        </div>
        <div className="stack">
          <ul className="people">
            {TEAM.map(([name, role]) => <li key={name}><strong>{name}</strong><span>{role}</span></li>)}
          </ul>
          <dl className="facts">
            <div><dt>Data</dt><dd>{DATA_CREDIT} Sample drone videos: Zenodo record 20276268, CC BY 4.0.</dd></div>
            <div><dt>Licences</dt><dd>Code: MIT. Fonts: Inter, Inter Tight, JetBrains Mono, Instrument Serif (SIL Open Font License).</dd></div>
            <div><dt>This build</dt><dd className="tab">Results generated {m.generated_at}, engine commit {m.git_commit.slice(0, 7)}, config {m.config_hash}.</dd></div>
          </dl>
        </div>
      </section>
    </>
  )
}
