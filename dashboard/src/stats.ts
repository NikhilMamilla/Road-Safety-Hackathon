import type { Index, Site } from './types'

/** Sites in rank order, grouped into chains whose neighbouring intervals overlap. */
export function tieGroups(ranking: Index['ranking']): string[][] {
  const tied = new Set(ranking.adjacent_overlapping_pairs.map(([a, b]) => `${a}|${b}`))
  const groups: string[][] = []
  for (const s of ranking.by_risk_score) {
    const g = groups.at(-1)
    if (g && (tied.has(`${g.at(-1)}|${s}`) || tied.has(`${s}|${g.at(-1)}`))) g.push(s)
    else groups.push([s])
  }
  return groups
}

/** "1", "2", "3-6 tied" */
export function rankLabels(ranking: Index['ranking']): Record<string, string> {
  const out: Record<string, string> = {}
  let r = 1
  for (const g of tieGroups(ranking)) {
    for (const s of g) out[s] = g.length > 1 ? `${r}–${r + g.length - 1} tied` : `${r}`
    r += g.length
  }
  return out
}

export function robustness(sites: Site[]) {
  const tests = sites.flatMap((s) => (s.sensitivity.variants ?? []).filter((v) => v.variant !== 'baseline').map((v) => ({ site: s.site, ...v })))
  const ratios = sites.flatMap((s) => {
    const base = s.sensitivity.variants?.find((v) => v.variant === 'baseline')?.n_serious
    return base ? s.sensitivity.variants!.map((v) => v.n_serious / base) : []
  })
  return {
    total: tests.length,
    held: tests.filter((t) => t.ranking_stable).length,
    failed: tests.filter((t) => !t.ranking_stable),
    top3AlwaysInTop10: tests.length > 0 && tests.every((t) => t.top3_in_variant_top_k === 3),
    tauMin: Math.min(...tests.map((t) => t.kendall_tau)),
    tauMax: Math.max(...tests.map((t) => t.kendall_tau)),
    countMin: Math.min(...ratios),
    countMax: Math.max(...ratios),
  }
}

/** Sites where overlapping default boxes make up a large part of serious+moderate events. */
export const OVERLAP_NOTICE = 0.3
