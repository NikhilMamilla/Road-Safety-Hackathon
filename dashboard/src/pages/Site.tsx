import { useEffect, useMemo, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router'
import { ClosePass, HotspotMap, RoadProfile } from '../charts'
import { load, toEvent, useData } from '../data'
import { int, label, mins, pct, siteName } from '../format'
import { Replay } from '../replay'
import { OVERLAP_NOTICE, rankLabels } from '../stats'
import { ConflictTable, type SortKey, sortRows } from '../table'
import type { Clip, EventRow, Index, Meta, Site } from '../types'
import { Empty, Fig, Q, Stat, Status } from '../ui'

type Row = EventRow & { page: number }

/** Pages of events arrive one by one, so the first rows show without waiting for all. */
function useEvents(site: string, pages: number) {
  const [state, setState] = useState<{ rows: Row[]; error?: string }>({ rows: [] })
  useEffect(() => {
    let live = true
    ;(async () => {
      const rows: Row[] = []
      for (let p = 0; p < pages && live; p++) {
        const raw = await load<unknown[][]>(`${site}/events-${p}.json`)
        rows.push(...raw.map((r) => ({ ...toEvent(r), page: p })))
        if (live) setState({ rows: [...rows] })
      }
    })().catch((e: Error) => live && setState({ rows: [], error: e.message }))
    return () => { live = false }
  }, [site, pages])
  return state
}

export default function SitePage({ index }: { index: Index }) {
  const { id = '' } = useParams()
  const site = index.sites.find((s) => s.site === id)
  if (!site) return <section><h1>No site called {id}</h1><p><Link to="/sites">See the sites in this dataset</Link></p></section>
  return <SiteDetail key={id} index={index} site={site} />
}

function SiteDetail({ index, site }: { index: Index; site: Site }) {
  const id = site.site
  const meta = useData<Meta>(`${id}/meta.json`)
  const events = useEvents(id, site.pages)
  const [params, setParams] = useSearchParams()
  const set = (changes: Record<string, string | null>) => setParams((p) => {
    const n = new URLSearchParams(p)
    for (const [key, value] of Object.entries(changes)) {
      if (value) n.set(key, value)
      else n.delete(key)
    }
    return n
  }, { replace: true, preventScrollReset: true })

  const sev = params.get('severity'), type = params.get('type'), other = params.get('other'), cell = params.get('cell')
  const sort = params.get('sort') as SortKey | null
  const dir = params.get('dir') === 'desc' ? -1 : 1
  const cellM = meta.data?.hotspots.cell_m
  const picked = meta.data?.hotspots.cells.find((c) => `${c.ix},${c.iy}` === cell)

  const rows = useMemo(() => {
    const f = events.rows.filter((e) =>
      (!sev || e.severity === sev) && (!type || e.conflict_type === type) && (!other || e.b_type === other) &&
      (!picked || !cellM || (e.x >= picked.x_min && e.x < picked.x_min + cellM && e.y >= picked.y_min && e.y < picked.y_min + cellM)))
    return sort ? sortRows(f, sort, dir) : f
  }, [events.rows, sev, type, other, picked, cellM, sort, dir])

  const wanted = params.get('c')
  // opens on a readable example: serious, no quality flags, not already touching
  const example = rows.find((e) => e.severity === 'serious' && !e.quality_flags.length && (e.ttc_min_s ?? 0) >= 0.5)
  const current = events.rows.find((e) => e.conflict_id === wanted) ?? example ?? rows[0]
  const clips = useData<Record<string, [Clip, Clip]>>(current ? `${id}/replay-${current.page}.json` : null)
  const step = (d: 1 | -1) => {
    const i = rows.findIndex((e) => e.conflict_id === current?.conflict_id)
    const next = rows[Math.max(0, Math.min(rows.length - 1, i + d))]
    if (next) set({ c: next.conflict_id })
  }

  const options = (key: string, value: string | null, values: string[], name: string) => (
    <label className="label">{name}{' '}
      <select value={value ?? ''} onChange={(e) => set({ [key]: e.target.value || null, c: null })}>
        <option value="">All</option>
        {values.map((v) => <option key={v} value={v}>{label(v)}</option>)}
      </select>
    </label>
  )
  const agg = site.aggregates
  const m = meta.data

  return (
    <>
      <section>
        <p className="label"><Link to="/sites">Sites</Link> / {siteName(id)} · <span className="badge" title={site.coverage}>{site.duration_s < 600 ? `${Math.round(site.duration_s)} s` : mins(site.duration_s)} recording · time of day unknown</span></p>
        <h1>{siteName(id)}: rank {rankLabels(index.ranking)[id]}</h1>
        <div className="grid g3">
          <Stat small accent value={int(site.risk_score)} caption={<>conflict events per 1,000 two-wheelers, 95% CI {int(site.risk_score_ci95[0])}–{int(site.risk_score_ci95[1])} <Q /></>} />
          <Stat small value={int(site.n_two_wheelers)} caption={`two-wheelers among ${int(site.n_tracks)} tracked road users`} />
          <Stat small value={int(agg.total)} caption={<>two-wheeler events detected: {int(agg.bySeverity.serious)} serious, {int(agg.bySeverity.moderate)} moderate, {int(agg.bySeverity.minor)} minor. Counts move with box size. <Q /></>} />
        </div>
        {agg.overlapShare > OVERLAP_NOTICE && <p className="notice">Inflated: {pct(agg.overlapShare)} of serious + moderate events here come from overlapping default boxes in dense traffic. Read the rank, not the size.</p>}
        {site.sensitivity.status === 'computed' ? <p className="small">Robustness: {site.sensitivity.verdict}.</p> : <p className="notice">Robustness not run for this dataset: do not treat these rankings as settled.</p>}
      </section>

      {!m ? <div style={{ minHeight: '100vh' }}><Status error={meta.error} /></div> : (
        <>
          <section>
            <Fig label="FIG. 03 / Where conflicts concentrate">
              <HotspotMap hotspots={m.hotspots} selected={cell} onSelect={(c) => set({ cell: c, c: null })} />
              <p className="small">Read the top 3 (or the top 10 as a set), not an exact order. Positions are the site's local metres, not map coordinates. <Q /></p>
            </Fig>
          </section>
          <section className="grid g2">
            <Fig label="FIG. 04 / Risk along the road"><RoadProfile profile={m.hotspots.profile} /></Fig>
            <div>
              <p className="label">What the engine suggests checking here</p>
              {m.interventions.triggered.length
                ? <ul>{m.interventions.triggered.map((t) => <li key={t.id}>{t.measure}</li>)}</ul>
                : <p>No rule fired.</p>}
              <p className="small">Recommendation, not model-proven. <Link to="/interventions">Evidence</Link></p>
            </div>
          </section>
          <section>
            <Fig label={`FIG. 05 / Two-wheeler side clearance, ${int(m.closepass.n_passes)} detected passes`}>
              <ClosePass data={m.closepass} />
              <p className="small">Orange bars are under 0.5 m, an uncalibrated threshold. These are detected conflict events, not all overtakes. <Q /></p>
            </Fig>
          </section>
        </>
      )}

      <section id="replay">
        <p className="label">FIG. 06 / Replay a conflict</p>
        <p className="small">
          The {int(site.shown)} most severe of {int(agg.total)} two-wheeler events, events with overlapping boxes listed last within each severity. The replay opens on the first serious event with no quality flags and a TTC of at least 0.5 s.
          {events.rows.length < site.shown && ` Loading ${int(events.rows.length)} of ${int(site.shown)}…`}
        </p>
        <div className="grid g57">
          <div style={{ minWidth: 0 }}>
            {!current ? (events.error ? <Status error={events.error} /> : events.rows.length ? <Empty>No conflict matches these filters.</Empty> : <Status />)
              : clips.data?.[current.conflict_id]
                ? <Replay key={current.conflict_id} event={current} clips={clips.data[current.conflict_id]} onStep={step} />
                : clips.data ? <Empty>No replay stored for this event.</Empty> : <Status error={clips.error} />}
          </div>
          <div style={{ minWidth: 0 }}>
            <div className="controls">
              {options('severity', sev, ['serious', 'moderate', 'minor'], 'Severity')}
              {options('type', type, Object.keys(agg.byType).sort(), 'Type')}
              {options('other', other, [...new Set(events.rows.map((e) => e.b_type))].sort(), 'Other user')}
              {cell && <button onClick={() => set({ cell: null, c: null })}>Clear hotspot filter</button>}
              <span className="label" role="status">{int(rows.length)} rows</span>
            </div>
            <ConflictTable rows={rows} selected={current?.conflict_id ?? null} onSelect={(c) => set({ c })} sort={sort} dir={dir}
              onSort={(k) => set({ sort: k, dir: sort === k && dir === 1 ? 'desc' : 'asc' })} />
          </div>
        </div>
      </section>
    </>
  )
}
