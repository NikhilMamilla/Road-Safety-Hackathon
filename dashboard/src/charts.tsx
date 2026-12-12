import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { int, label, siteName } from './format'
import { rankLabels, tieGroups } from './stats'
import { Q } from './ui'
import type { Cell, Index, Meta } from './types'

/** Draw SVG charts at their real pixel width so text stays legible on narrow screens. */
export function useWidth(initial = 900) {
  const [el, setEl] = useState<HTMLElement | null>(null)
  const [w, setW] = useState(initial)
  useEffect(() => {
    if (!el || typeof ResizeObserver === 'undefined') return
    const ro = new ResizeObserver(([e]) => setW(Math.max(280, e.contentRect.width)))
    ro.observe(el)
    return () => ro.disconnect()
  }, [el])
  return [setEl, w] as const
}

export function SiteRankStrip({ index }: { index: Index }) {
  const [ref, W] = useWidth()
  const byName = new Map(index.sites.map((s) => [s.site, s]))
  const order = index.ranking.by_risk_score
  const ranks = rankLabels(index.ranking)
  const lo = Math.min(...index.sites.map((s) => s.risk_score_ci95[0])) * 0.85
  const hi = Math.max(...index.sites.map((s) => s.risk_score_ci95[1])) * 1.15
  const left = 70, right = W < 560 ? 62 : 150, row = 44
  const x = (v: number) => left + (Math.log(v / lo) / Math.log(hi / lo)) * (W - left - right)
  const ticks = [200, 500, 1000, 2000, 5000, 10000, 20000].filter((t) => t > lo && t < hi)
  const H = order.length * row + 28
  let i = 0
  return (
    <div ref={ref}>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Site ranking. ${order.map((s) => `${s}: ${int(byName.get(s)!.risk_score)} (${ranks[s]})`).join('; ')}`}>
        {ticks.map((t) => (
          <g key={t}>
            <line className="hair" x1={x(t)} x2={x(t)} y1={0} y2={H - 22} />
            <text x={x(t)} y={H - 6} textAnchor="middle">{int(t)}</text>
          </g>
        ))}
        {order.map((name, r) => {
          const s = byName.get(name)!
          const y = r * row + row / 2
          return (
            <g key={name} className="reveal" style={{ animationDelay: `${r * 60}ms` }}>
              <text className="strong" x={0} y={y + 4}>{siteName(name)}</text>
              <line stroke="var(--text)" strokeWidth={1} x1={x(s.risk_score_ci95[0])} x2={x(s.risk_score_ci95[1])} y1={y} y2={y} />
              {s.risk_score_ci95.map((c, k) => <line key={k} stroke="var(--text)" x1={x(c)} x2={x(c)} y1={y - 6} y2={y + 6} />)}
              <rect x={x(s.risk_score) - 5} y={y - 5} width={10} height={10} fill={r === 0 ? 'var(--accent)' : 'var(--text)'} />
              <text className="strong" x={x(s.risk_score)} y={y - 11} textAnchor="middle">{int(s.risk_score)}</text>
            </g>
          )
        })}
        {tieGroups(index.ranking).map((g) => {
          const start = i
          i += g.length
          const y0 = start * row + 10, y1 = i * row - 10, bx = W - right + 12
          return (
            <g key={g[0]}>
              {g.length > 1 && <path d={`M${bx - 6} ${y0}H${bx}V${y1}H${bx - 6}`} fill="none" stroke="var(--rule-strong)" />}
              <text className="strong" x={bx + 8} y={(y0 + y1) / 2 + 4}>{g.length > 1 ? 'TIED' : `RANK ${ranks[g[0]]}`}</text>
              {g.length > 1 && W >= 560 && <text x={bx + 8} y={(y0 + y1) / 2 + 20}>ranks {ranks[g[0]].replace(' tied', '')}</text>}
            </g>
          )
        })}
      </svg>
      <p className="small">
        Conflict events (serious + moderate) per 1,000 two-wheelers, with 95% intervals. Log scale. Not a probability: one rider can be in several events. <Q />{' '}
        {order.map((s) => <Link key={s} to={`/sites/${s}`} style={{ marginRight: 10 }}>{siteName(s)}</Link>)}
      </p>
    </div>
  )
}

const heat = (k: number) =>
  k < 0.5
    ? `color-mix(in oklab, var(--heat-mid) ${Math.round(k * 200)}%, var(--heat-low))`
    : `color-mix(in oklab, var(--heat-high) ${Math.round((k - 0.5) * 200)}%, var(--heat-mid))`

export function HotspotMap({ hotspots, selected, onSelect }: { hotspots: Meta['hotspots']; selected: string | null; onSelect: (cell: string | null) => void }) {
  const [ref, W] = useWidth()
  const { x_range: [x0, x1], y_range: [y0, y1], cell_m, cells } = hotspots
  const gx0 = Math.floor(x0 / cell_m) * cell_m, gx1 = Math.ceil(x1 / cell_m) * cell_m
  const gy0 = Math.floor(y0 / cell_m) * cell_m, gy1 = Math.ceil(y1 / cell_m) * cell_m
  const sx = W / (gx1 - gx0)
  const H = Math.max(150, (gy1 - gy0) * sx)
  const sy = H / (gy1 - gy0)
  const max = Math.max(1, ...cells.map((c) => c.score))
  const key = (c: Cell) => `${c.ix},${c.iy}`
  const top = cells.filter((c) => c.rank !== null && c.rank <= 10)
  return (
    <div ref={ref}>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Hotspot map. Worst cells: ${top.slice(0, 3).map((c) => `rank ${c.rank} at x ${c.x_min} m`).join(', ')}`}>
        <rect width={W} height={H} fill="var(--surface)" />
        {cells.filter((c) => c.score >= max * 0.02).map((c) => (
          <rect key={key(c)} className="cell reveal" style={{ fill: heat(Math.sqrt(c.score / max)), animationDelay: `${Math.min(c.rank ?? 40, 40) * 15}ms` }}
            x={(c.x_min - gx0) * sx} y={H - (c.y_min - gy0 + cell_m) * sy} width={cell_m * sx - 1} height={cell_m * sy - 1}
            stroke={selected === key(c) ? 'var(--text)' : 'none'} strokeWidth={3} onClick={() => onSelect(selected === key(c) ? null : key(c))}>
            <title>{`${c.n_events} events, score ${int(c.score)}${c.rank ? `, rank ${c.rank}` : ''}`}</title>
          </rect>
        ))}
        {top.slice(0, 3).map((c) => {
          const cx = (c.x_min - gx0 + cell_m / 2) * sx, cy = H - (c.y_min - gy0 + cell_m / 2) * sy
          return (
            <g key={key(c)} pointerEvents="none">
              <rect x={cx - 9} y={cy - 9} width={18} height={18} fill="var(--bg)" stroke="var(--text)" />
              <text className="strong" x={cx} y={cy + 4} textAnchor="middle">{c.rank}</text>
            </g>
          )
        })}
      </svg>
      <div className="controls small">
        <span>Severity-weighted score (serious 3, moderate 2, minor 1):</span>
        <span>low</span>
        <span aria-hidden style={{ width: 120, height: 10, background: `linear-gradient(90deg, var(--heat-low), var(--heat-mid), var(--heat-high))` }} />
        <span className="tab">{int(max)}</span>
        <span>{int(gx1 - gx0)} m × {int(gy1 - gy0)} m, {cell_m} m cells{sy / sx > 1.2 ? `; width across the road is drawn ${(sy / sx).toFixed(1)}× stretched` : ''}</span>
      </div>
      <div className="controls">
        <span className="label">Filter table to a top cell:</span>
        {top.map((c) => (
          <button key={key(c)} aria-pressed={selected === key(c)} onClick={() => onSelect(selected === key(c) ? null : key(c))}>#{c.rank}</button>
        ))}
      </div>
    </div>
  )
}

export function RoadProfile({ profile }: { profile: Meta['hotspots']['profile'] }) {
  const [ref, W] = useWidth()
  const H = 180, base = H - 22
  const max = Math.max(1, ...profile.map((p) => p.score))
  const a = profile[0]?.s_start_m ?? 0, b = profile.at(-1)?.s_end_m ?? 1
  const x = (s: number) => ((s - a) / (b - a)) * W
  const y = (v: number) => base - (v / max) * (base - 16)
  const peak = profile.reduce((m, p) => (p.score > m.score ? p : m), profile[0])
  if (!profile.length) return <p>No profile for this site.</p>
  const d = `M0 ${base}${profile.map((p) => `L${x(p.s_start_m)} ${y(p.score)}H${x(p.s_end_m)}`).join('')}L${W} ${base}Z`
  return (
    <div ref={ref}>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Score along the road. Peak ${int(peak.score)} between ${Math.round(peak.s_start_m - a)} and ${Math.round(peak.s_end_m - a)} metres.`}>
        <path d={d} fill="var(--heat-low)" stroke="var(--heat-high)" strokeWidth={1.5} />
        <line className="axis" x1={0} x2={W} y1={base} y2={base} />
        <text className="strong" x={Math.min(x(peak.s_start_m), W - 60)} y={y(peak.score) - 5}>{int(peak.score)}</text>
        <text x={0} y={H - 5}>0 m</text>
        <text x={W} y={H - 5} textAnchor="end">{Math.round(b - a)} m along the road</text>
      </svg>
      <p className="small">Severity-weighted score in each 10 m segment along the main direction of travel.</p>
    </div>
  )
}

/** Share of detected passes per clearance bin, one small histogram per passed vehicle type. */
export function ClosePass({ data }: { data: Meta['closepass'] }) {
  const edges = data.bins_m
  const types = Object.entries(data.by_passed_type).filter(([, v]) => v.histogram.n > 0).sort((a, b) => b[1].histogram.n - a[1].histogram.n)
  const shares = (h: { counts: number[]; n_above_last_edge: number; n: number }) => [...h.counts, h.n_above_last_edge].map((c) => c / h.n)
  const max = Math.max(...types.flatMap(([, v]) => shares(v.histogram)))
  if (!types.length) return <p>No measured passes in this recording.</p>
  return (
    <>
      <div className="grid g3">
        {types.map(([type, v]) => (
          <div key={type}>
            <p className="label">{label(type)} · {int(v.histogram.n)} passes{v.histogram.n < 30 ? ' · too few to compare' : ''}</p>
            <svg viewBox="0 0 360 110" role="img" aria-label={`${label(type)}: ${v.below_threshold['0.5']} of ${v.histogram.n} passes under 0.5 m`}>
              {shares(v.histogram).map((s, i) => (
                <rect key={i} x={i * 45 + 1} width={43} y={90 - (s / max) * 86} height={(s / max) * 86} fill={edges[i] < 0.5 ? 'var(--accent)' : 'var(--muted)'}>
                  <title>{`${edges[i]}${i + 1 < edges.length ? `–${edges[i + 1]}` : '+'} m: ${Math.round(s * 100)}%`}</title>
                </rect>
              ))}
              <line className="axis" x1={0} x2={360} y1={90} y2={90} />
              <text x={0} y={106}>0 m</text>
              <text x={90} y={106} textAnchor="middle">0.5</text>
              <text x={225} y={106} textAnchor="middle">{edges[5]}</text>
              <text x={360} y={106} textAnchor="end">{edges.at(-1)}+ m</text>
            </svg>
          </div>
        ))}
      </div>
      <details>
        <summary className="label">Table view</summary>
        <div className="scroll">
          <table>
            <thead><tr><th>Passed vehicle</th><th className="r">Passes</th><th className="r">Under 0.5 m</th><th className="r">Under 1 m</th></tr></thead>
            <tbody>
              {types.map(([t, v]) => (
                <tr key={t}><td>{label(t)}</td><td className="r">{int(v.histogram.n)}</td><td className="r">{int(v.below_threshold['0.5'])}</td><td className="r">{int(v.below_threshold['1'])}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </>
  )
}
