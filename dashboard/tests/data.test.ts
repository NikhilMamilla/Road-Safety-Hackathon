// @vitest-environment node
import { execFileSync } from 'node:child_process'
import { existsSync, readFileSync } from 'node:fs'
import { beforeAll, describe, expect, it } from 'vitest'
import { aggregate, clip, rankEvents, selectTop } from '../scripts/build-data.mjs'
import { failures } from '../scripts/contrast.mjs'
import { toEvent } from '../src/data'
import { clock, dec, int } from '../src/format'
import { type Body, estimate, stateAt, ttc } from '../src/geometry'
import { rankLabels, robustness, tieGroups } from '../src/stats'
import { sortRows } from '../src/table'

const ev = (id: string, severity: string, ttc_min_s: number | null, flags: string[] = []) =>
  ({ conflict_id: id, severity, ttc_min_s, pet_s: null, quality_flags: flags, conflict_type: 'following' })

describe('event selection', () => {
  const events = [ev('a', 'minor', null), ev('b', 'serious', 0, ['footprints_overlap']), ev('c', 'serious', 1.2), ev('d', 'moderate', 2)]
  it('lists severity first and overlap-flagged events after clean ones', () => {
    expect(rankEvents(events).map((e) => e.conflict_id)).toEqual(['c', 'b', 'd', 'a'])
  })
  it('keeps a quota for each severity, then fills up', () => {
    expect(selectTop(events, { serious: 1, moderate: 1, minor: 1 }, 3).map((e) => e.conflict_id)).toEqual(['c', 'd', 'a'])
  })
  it('counts severities and the overlap share of serious + moderate', () => {
    const a = aggregate(events)
    expect(a.bySeverity).toEqual({ serious: 2, moderate: 1, minor: 1 })
    expect(a.overlapShare).toBeCloseTo(1 / 3)
  })
  it('cuts a track to the requested window', () => {
    expect(clip({ type: 'car', w: 2, l: 5, pts: [[0, 0, 0, 1], [5, 1, 1, 1], [9, 2, 2, 1]] }, 4, 8).pts).toEqual([[5, 1, 1, 1]])
  })
})

describe('built data equals the engine JSON', () => {
  beforeAll(() => { execFileSync(process.execPath, ['scripts/build-data.mjs'], { env: { ...process.env, NM_RESULTS: '../data/sample/results' } }) })
  const read = (p: string) => JSON.parse(readFileSync(p, 'utf8'))
  it('keeps every site number unchanged', () => {
    const index = read('public/data/index.json')
    const source = read('../data/sample/results/sites.json')
    expect(index.kind).toBe('SAMPLE')
    for (const row of source.sites) expect(index.sites.find((s: { site: string }) => s.site === row.site)).toMatchObject(row)
  })
  it('keeps event values and has a replay clip for each listed event', () => {
    const source = new Map(read('../data/sample/results/NDA_1_sample/conflicts.json').conflicts.map((c: { conflict_id: string }) => [c.conflict_id, c]))
    const clips = read('public/data/NDA_1_sample/replay-0.json')
    const rows = read('public/data/NDA_1_sample/events-0.json').map(toEvent)
    expect(rows.length).toBeGreaterThan(0)
    for (const r of rows) {
      expect(source.get(r.conflict_id)).toMatchObject(r)
      expect(clips[r.conflict_id]).toHaveLength(2)
    }
  })
})

// when the six-site release is present, check the claims shown on screen against it
describe.runIf(existsSync('../data/results_release/results/sites.json'))('six-site release', () => {
  const read = (p: string) => JSON.parse(readFileSync(`../data/results_release/results/${p}`, 'utf8'))
  it('ties four sites and keeps the top two apart', () => {
    const ranking = read('sites.json').site_ranking
    expect(tieGroups(ranking).map((g) => g.length)).toEqual([1, 1, 4])
    expect(rankLabels(ranking).NDA_1).toBe('3–6 tied')
  })
  it('reports 59 of 60 stable tests', () => {
    const sites = read('sites.json').sites.map((s: { site: string }) => ({ ...s, sensitivity: read(`${s.site}/sensitivity.json`) }))
    const r = robustness(sites)
    expect([r.held, r.total, r.top3AlwaysInTop10]).toEqual([59, 60, true])
    expect([r.countMin.toFixed(2), r.countMax.toFixed(2)]).toEqual(['0.42', '2.96'])
  })
})

describe('formatting', () => {
  it('never shows a missing value as zero', () => {
    expect(dec(null)).toBe('–')
    expect(int(8781.7)).toBe('8,782')
    expect(clock(65.4)).toBe('1:05.4')
  })
  it('sorts nulls last in both directions', () => {
    const rows = [ev('a', 'minor', null), ev('b', 'minor', 2), ev('c', 'minor', 1)] as never[]
    const ids = (d: 1 | -1) => sortRows(rows, 'ttc_min_s', d).map((r: { conflict_id: string }) => r.conflict_id)
    expect(ids(1)).toEqual(['c', 'b', 'a'])
    expect(ids(-1)).toEqual(['b', 'c', 'a'])
  })
})

describe('replay geometry (same known answers as the engine tests)', () => {
  const car = (x: number, vx: number, l = 4): Body => ({ x, y: 0, h: 0, w: 2, l, vx, vy: 0 })
  it('rear-end: 10 m gap closing at 5 m/s gives TTC 2 s and DRAC 1.25', () => {
    const e = estimate(car(0, 10), car(14, 5))
    expect(e.gap).toBeCloseTo(10)
    expect(e.ttc).toBeCloseTo(2)
    expect(e.drac).toBeCloseTo(1.25)
  })
  it('has no TTC when the gap is opening', () => {
    expect(estimate(car(0, 5), car(14, 10)).ttc).toBe(Infinity)
    expect(ttc(car(0, 5), car(14, 10))).toBe(Infinity)
  })
  it('interpolates position and keeps heading while stopped', () => {
    const pts: [number, number, number, number][] = [[0, 0, 0, 36], [0.5, 0, 5, 36], [1, 0, 5, 0]]
    expect(stateAt(pts, 0.25)!.y).toBeCloseTo(2.5)
    expect(stateAt(pts, 1)!.h).toBeCloseTo(Math.PI / 2)
    expect(stateAt(pts, 3)).toBeNull()
  })
})

it('every colour token pair meets its contrast floor', () => {
  expect(failures(readFileSync('src/styles.css', 'utf8'))).toEqual([])
})

// the 1.1.0 sample arrives with feat/validation-idea; skipped until it is there
const cfSample = '../data/sample/results/NDA_1_sample/counterfactual.json'
describe.runIf(existsSync(cfSample))('counterfactual sample', () => {
  it('has every cap and box scale the page lays out', () => {
    const c = JSON.parse(readFileSync(cfSample, 'utf8'))
    expect(c.scenarios.length).toBeGreaterThan(0)
    for (const s of c.scenarios) expect(s.change_in_cell_ci95).toHaveLength(2)
  })
})
