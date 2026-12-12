export type Severity = 'serious' | 'moderate' | 'minor'

export interface Variant {
  variant: string
  n_serious: number
  kendall_tau: number
  top_k_overlap: number
  top3_in_variant_top_k: number
  ranking_stable: boolean
}
export interface Sensitivity {
  status: 'computed' | 'not_run'
  reason?: string
  verdict?: string
  stability_rule?: string
  variants?: Variant[]
}
export interface Site {
  site: string
  duration_s: number
  n_tracks: number
  n_two_wheelers: number
  counts_by_vtype: Record<string, number>
  n_events: number
  events_per_hour: number
  events_per_hour_ci95: [number, number]
  serious_moderate_per_1000_two_wheelers: number
  close_passes_per_1000_two_wheelers: number
  risk_score: number
  risk_score_ci95: [number, number]
  risk_rank: number
  data_quality_flags: string[]
  aggregates: { total: number; bySeverity: Record<Severity, number>; byType: Record<string, number>; overlapShare: number }
  pages: number
  shown: number
  coverage: string
  sensitivity: Sensitivity
}
export interface Index {
  kind: 'SAMPLE' | 'SIX-SITE RESULTS'
  manifest: { generated_at: string; git_commit: string; config_hash: string; data_citation: string; disclaimer: string; sample_note: string | null }
  definition: string
  ranking: { by_risk_score: string[]; adjacent_overlapping_pairs: [string, string][]; statement: string }
  sites: Site[]
  gallery: string[]
}
export interface Cell {
  ix: number; iy: number; x_min: number; y_min: number
  n_events: number; n_serious: number; n_moderate: number; n_close_pass: number
  score: number; rank: number | null; passes: number
}
export interface Segment { s_start_m: number; s_end_m: number; score: number; n_events: number; passes: number }
export interface Histogram { counts: number[]; n_above_last_edge: number; n: number }
export interface Scenario {
  footprint_scale: number; cap_fraction: number; cap_kmh: number; n_tracks_slowed: number
  observed_in_cell: number; counterfactual_in_cell: number; change_in_cell: number; change_in_cell_ci95: [number, number]
  pct_change_in_cell: number | null; observed_in_zone: number; counterfactual_in_zone: number; change_in_zone: number
  change_in_zone_ci95: [number, number]; observed_subset: number; counterfactual_subset: number
}
/** Schema 1.0.0 fields, plus the 1.1.0 additions as optional. */
export interface Counterfactual {
  label: string; assumptions?: string; cap_kmh?: number; n_tracks_slowed?: number
  zone?: Record<string, number>; serious_moderate_tw?: Record<string, number>
  top_hotspot?: { ix: number; iy: number; x_min: number; x_max: number; y_min: number; y_max: number }
  cap_definition?: string; speed_p85_kmh?: number; n_speed_samples?: number; zone_pad_m?: number
  subset_radius_m?: number; n_tracks_simulated?: number; ci_method?: string; statement?: string
  subset_check?: { full_run_in_cell: number; subset_in_cell: number; match: boolean }
  scenarios?: Scenario[]
}
export interface Meta {
  hotspots: { cell_m: number; x_range: [number, number]; y_range: [number, number]; cells: Cell[]; profile: Segment[] }
  closepass: {
    bins_m: number[]; n_passes: number; histogram: Histogram; below_threshold: Record<string, number>
    by_passed_type: Record<string, { histogram: Histogram; below_threshold: Record<string, number> }>
  }
  reliability: {
    status: string
    split_half?: { spearman_mean: number; top_k_overlap_mean: number }
    minutes_needed?: { curve: { minutes: number; mean_top_k_overlap: number }[]; target_mean_top_k_overlap: number; statement: string }
    hotspot_rank_ci?: { x_min: number; y_min: number; rank: number; rank_ci95: [number, number]; p_in_top_k: number }[]
  }
  interventions: {
    status_note: string
    triggered: { id: string; measure: string; rationale: string; reference: string; status: string; evidence: { metric: string; value: number; op: string; threshold: number }[]; location: { x_min?: number; y_min?: number } | null }[]
  }
  counterfactual: null | Counterfactual
  quality: { coverage_statement: string; heading_source: string; footprint_source: string }
}
export interface EventRow {
  conflict_id: string; severity: Severity; conflict_type: string; b_type: string; a_type: string
  t_start: number; t_end: number; t_at_ttc_min: number; ttc_min_s: number | null; pet_s: number | null
  drac_max_ms2: number | null; lateral_clearance_min_m: number | null; gap_min_m: number | null
  x: number; y: number; quality_flags: string[]
}
/** points are [t_s, x_m, y_m, speed_kmh] */
export interface Clip { type: string; w: number; l: number; pts: [number, number, number, number][] }
