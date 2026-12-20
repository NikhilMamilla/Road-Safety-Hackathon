import { useEffect } from 'react'
import { useLocation } from 'react-router'
import { label } from '../format'
import { DATA_CREDIT, THRESHOLDS as T } from '../morth'
import type { Index } from '../types'
import { Fig } from '../ui'

const STEPS = [
  ['Trajectories', 'from drone video'],
  ['Clean', '0.1 s grid, flags'],
  ['Measure', 'TTC, PET, DRAC'],
  ['Events', 'severity and type'],
  ['Rank', 'cells, road, sites'],
  ['Stress-test', 'assumptions, data'],
]

const METRICS: [string, string][] = [
  ['Time to collision (TTC)', `Time until the two footprints would touch if both kept their velocity. Serious below ${T.ttcSeriousS} s, moderate below ${T.ttcModerateS} s.`],
  ['Post-encroachment time (PET)', `Time between one road user leaving a spot and the other arriving. Serious below ${T.petSeriousS} s, moderate below ${T.petModerateS} s.`],
  ['DRAC', `Deceleration needed to avoid contact. Flags an event from ${T.dracMs2} m/s².`],
  ['Lateral clearance', `Side gap between a two-wheeler and the vehicle it passes. Close pass below ${T.closePassM} m.`],
]

const LIMITS = [
  'Not validated against crashes. Every measure is a surrogate.',
  'Vehicle boxes are class defaults, not measurements. Absolute counts are very sensitive to them; in packed queues the boxes overlap and count as serious.',
  'One short recording per site, time of day unknown. Some recordings may not be independent of each other.',
  'Midblock sections in Delhi/NCR only: no junctions, signals or rural roads.',
  'Very few pedestrians and cyclists.',
  'TTC assumes constant velocity: it ignores braking and swerving.',
  'Thresholds and weights are literature-style or analyst choices, not calibrated to Indian traffic.',
  'Tracking errors (ID switches, short tracks, stationary vehicles) create false conflicts. They are flagged, not removed.',
  '“Per 1,000 two-wheelers” is a crude exposure measure and is not a probability.',
  'No human labels yet, so detection precision is unmeasured.',
]

export default function Method({ index }: { index: Index }) {
  const { hash } = useLocation()
  useEffect(() => { if (hash) document.getElementById(hash.slice(1))?.scrollIntoView?.() }, [hash])
  return (
    <>
      <section>
        <h1>Method and limitations</h1>
        <Fig label="FIG. 09 / Pipeline">
          <div className="scroll" tabIndex={0} role="region" aria-label="Pipeline diagram">
            <svg viewBox="0 0 980 90" style={{ minWidth: 760 }} role="img" aria-label={`Pipeline: ${STEPS.map((s) => s[0]).join(', then ')}`}>
              {STEPS.map(([h, s], i) => (
                <g key={h}>
                  <rect x={i * 167 + 1} y={14} width={143} height={62} fill="none" stroke={i === 5 ? 'var(--accent)' : 'var(--rule-strong)'} strokeWidth={i === 5 ? 2 : 1} />
                  <text className="strong" x={i * 167 + 9} y={38}>{h}</text>
                  <text x={i * 167 + 9} y={58}>{s}</text>
                  {i < 5 && <path d={`M${i * 167 + 147} 45h18m-5 -4l5 4l-5 4`} fill="none" stroke="var(--text)" />}
                </g>
              ))}
            </svg>
          </div>
        </Fig>
      </section>
      <section>
        <h2>Measures</h2>
        <p className="small">These are established surrogate safety measures from earlier traffic-safety research, not new ones. Thresholds: {T.source}.</p>
        <div className="scroll"><table><tbody>{METRICS.map(([n, d]) => <tr key={n}><td><strong>{n}</strong></td><td>{d}</td></tr>)}</tbody></table></div>
      </section>
      <section id="limitations">
        <h2>Limitations</h2>
        <ol>{LIMITS.map((l) => <li key={l} style={{ maxWidth: '72ch' }}>{l}</li>)}</ol>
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
      <section>
        <h2>Data, licences and team</h2>
        <p>{DATA_CREDIT} Sample drone videos: Zenodo record 20276268, CC BY 4.0.</p>
        <p>Code: MIT. Fonts: Inter, Inter Tight, JetBrains Mono, Instrument Serif (SIL Open Font License).</p>
        <p className="tab small">Results generated {index.manifest.generated_at}, engine commit {index.manifest.git_commit.slice(0, 7)}, config {index.manifest.config_hash}.</p>
        <p>Team: Nikhil Mamilla (owner and team lead, engine and integration) · Sesha Sai Sathwik Poduri (API, video-to-trajectory) · Mukundh Dubasi (dashboard, deck, demo script) · Yagna Sri Hasa Telu (demo video, submission).</p>
      </section>
    </>
  )
}
