// Turns the engine's JSON contract into small static files under public/data/.
// Input: $NM_RESULTS, else ../data/results_release/results, else ../data/sample/results.
import { cpSync, existsSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { COLS } from '../src/cols.js'

export const PAGE = 500
const QUOTA = { serious: 1200, moderate: 500, minor: 300 }
const TOP_N = 2000
const PAD_S = 3
export { COLS }

const SEV = { serious: 0, moderate: 1, minor: 2 }
const nullsLast = (v) => v ?? Infinity

/** Most severe first; overlap-flagged events after clean ones of the same severity. */
export function rankEvents(events) {
  const key = (e) => [SEV[e.severity], e.quality_flags.length ? 1 : 0, nullsLast(e.ttc_min_s), nullsLast(e.pet_s)]
  return [...events].sort((a, b) => {
    const ka = key(a), kb = key(b)
    for (let i = 0; i < ka.length; i++) if (ka[i] !== kb[i]) return ka[i] < kb[i] ? -1 : 1
    return a.conflict_id < b.conflict_id ? -1 : 1
  })
}

/** Quota per severity (so filters have something to show), topped up to TOP_N, in rank order. */
export function selectTop(events, quota = QUOTA, n = TOP_N) {
  const ranked = rankEvents(events)
  const left = { ...quota }
  const take = new Set()
  for (const e of ranked) if (left[e.severity] > 0 && take.size < n) { take.add(e); left[e.severity]-- }
  for (const e of ranked) if (take.size < n) take.add(e)
  return ranked.filter((e) => take.has(e))
}

export function aggregate(events) {
  const bySeverity = { serious: 0, moderate: 0, minor: 0 }
  const byType = {}
  let sm = 0, smOverlap = 0
  for (const e of events) {
    bySeverity[e.severity]++
    byType[e.conflict_type] = (byType[e.conflict_type] ?? 0) + 1
    if (e.severity !== 'minor') { sm++; if (e.quality_flags.includes('footprints_overlap')) smOverlap++ }
  }
  return { total: events.length, bySeverity, byType, overlapShare: sm ? smOverlap / sm : 0 }
}

export function clip(track, t0, t1) {
  const pts = track.pts.filter((p) => p[0] >= t0 && p[0] <= t1).map((p) => p.slice(0, 4))
  return { type: track.type, w: track.w, l: track.l, pts }
}

function build() {
  const root = resolve(dirname(fileURLToPath(import.meta.url)), '..')
  const release = join(root, '../data/results_release/results')
  const input = process.env.NM_RESULTS ?? (existsSync(join(release, 'sites.json')) ? release : join(root, '../data/sample/results'))
  const out = join(root, 'public/data')
  const read = (...p) => JSON.parse(readFileSync(join(input, ...p), 'utf8'))
  const maybe = (...p) => (existsSync(join(input, ...p)) ? read(...p) : null)
  const write = (path, obj) => {
    const f = join(out, path)
    mkdirSync(dirname(f), { recursive: true })
    writeFileSync(f, JSON.stringify(obj))
  }
  rmSync(out, { recursive: true, force: true })

  const manifest = read('manifest.json')
  const sitesDoc = read('sites.json')
  const sites = []
  for (const row of sitesDoc.sites) {
    const id = row.site
    const all = read(id, 'conflicts.json').conflicts
    const tw = all.filter((e) => e.involves_two_wheeler)
    const agg = aggregate(tw)
    const top = selectTop(tw)
    const tracks = new Map(read(id, 'tracks.json').tracks.map((t) => [t.id, t]))
    const pages = Math.ceil(top.length / PAGE)
    for (let i = 0; i < pages; i++) {
      const slice = top.slice(i * PAGE, (i + 1) * PAGE)
      write(`${id}/events-${i}.json`, slice.map((e) => COLS.map((c) => e[c])))
      const clips = {}
      for (const e of slice) {
        const a = tracks.get(e.a_id), b = tracks.get(e.b_id)
        if (a && b) clips[e.conflict_id] = [clip(a, e.t_start - PAD_S, e.t_end + PAD_S), clip(b, e.t_start - PAD_S, e.t_end + PAD_S)]
      }
      write(`${id}/replay-${i}.json`, clips)
    }
    const quality = read(id, 'quality.json')
    const sensitivity = read(id, 'sensitivity.json')
    delete sensitivity.plot_data
    write(`${id}/meta.json`, {
      hotspots: read(id, 'hotspots.json'),
      closepass: read(id, 'closepass.json'),
      reliability: read(id, 'reliability.json'),
      interventions: read(id, 'interventions.json'),
      counterfactual: maybe(id, 'counterfactual.json'),
      quality,
    })
    sites.push({ ...row, aggregates: agg, pages, shown: top.length, coverage: quality.coverage_statement, sensitivity })
  }

  const gallerySrc = join(root, '../docs/failure_cases')
  const gallery = existsSync(gallerySrc) ? readdirSync(gallerySrc).filter((f) => f.endsWith('.png')) : []
  for (const f of gallery) cpSync(join(gallerySrc, f), join(out, 'gallery', f))

  write('index.json', {
    kind: manifest.sample_note ? 'SAMPLE' : 'SIX-SITE RESULTS',
    manifest: { ...manifest, files: undefined },
    definition: sitesDoc.risk_score_definition,
    ranking: sitesDoc.site_ranking,
    sites,
    gallery,
  })
  console.log(`data: ${sites.length} site(s) from ${input}`)
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? '').href) build()
