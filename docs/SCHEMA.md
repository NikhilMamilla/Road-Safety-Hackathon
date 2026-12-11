# JSON contract (schema_version 1.1.0, frozen)

The API and dashboard read **only** these files. The machine-readable definitions are in
[`docs/schema/*.schema.json`](schema/) (JSON Schema draft 2020-12, `additionalProperties: false`). Every
output is validated against them when it is written and again in the tests. If a field has to change,
bump `schema_version` and say so in this file. Never change a field silently.

**Changelog.**
- **1.1.0** (additive, backwards-compatible). `counterfactual.json` gains optional top-hotspot fields
  (`top_hotspot`, `cap_definition`, `speed_p85_kmh`, `n_speed_samples`, `zone_pad_m`,
  `subset_radius_m`, `n_tracks_simulated`, `subset_check`, `ci_method`, `scenarios`, `statement`).
  The pipeline writes the file with `--with-counterfactual`, and `manifest.json` lists it when present.
  Every schema now accepts `schema_version` "1.0.0" or "1.1.0", so files written under 1.0.0 still
  validate. No field was removed, renamed or retyped.
- **1.0.0**: first frozen contract.

To start building without the raw data, use [`data/sample/results/`](../data/sample/results/). It is
the full set of files for a 120 s excerpt of NDA_1 (real data, labelled `NDA_1_sample`).

## Conventions

- **Units:** metres, seconds, m/s, m/s². The only exception is `speed_kmh` in `tracks.json`.
- **Coordinates:** `x`, `y` are the dataset's own local metric frame for each site. They are not
  latitude/longitude, and frames differ between sites.
- **Missing values:** `null` means "none within the horizon" or "not applicable". For example,
  `ttc_min_s` is null when the pair never closed within 6 s. JSON never contains `NaN` or `Infinity`.
- **Rounding:** floats are rounded to 4 decimals, or 2 in `tracks.json`.
- **Determinism:** two runs on the same input and code produce byte-identical files. The only exception
  is `manifest.generated_at`.
- **Severity:** `serious` / `moderate` / `minor` use literature-style thresholds: TTC below 1.5 / 3 s,
  or PET below 1 / 2 s. `severity_data_driven` uses the site's own TTC percentiles (5th / 15th). Both
  are uncalibrated.
- **Headline population:** events involving a two-wheeler. Fields prefixed `all_` count every event.

## Layout

```
results/
  manifest.json          index: sites, files, git commit, config hash, data licence and citation
  sites.json             every site: rates, risk score with 95% CI, site ranking
  <site>/                DEL2 DEL3 DEL4 DEL5 NDA_1 NDA_2 (sample: NDA_1_sample)
    site.json            this site's row of sites.json (ranks null; sites.json fills them)
    conflicts.json       one record per conflict event
    hotspots.json        5 m grid cells + profile along the road
    tracks.json          downsampled trajectories for replay (2 Hz)
    closepass.json       two-wheeler lateral-clearance profile
    sensitivity.json     robustness suite (status "not_run" unless run with --with-robustness)
    reliability.json     bootstrap CIs, split-half, minutes-needed curve
    quality.json         data quality and coverage
    interventions.json   rules that fired, with evidence
    counterfactual.json  optional: speed caps at the top hotspot (pipeline --with-counterfactual)
    run_log.json         timings and memory: NOT part of the contract, not deterministic
```

## Files

### manifest.json
`schema_version`, `generated_at` (UTC, ISO 8601), `git_commit`, `config_hash` (hashes the config and
rule table), `package_version`, `sites` (list), `files` (site → paths relative to the results folder),
`data_licence` ("CC BY 4.0"), `data_citation`, `sample_note` (null except for the sample), `disclaimer`.

### sites.json
- `risk_score_definition`: a string. Show it next to any risk number.
- `sites[]`: one object per site:
  - `site`, `duration_s`, `n_tracks`, `n_two_wheelers`, `counts_by_vtype` (vtype → tracks), `vehicle_hours`.
  - `n_events`: two-wheeler events. `n_events_all`: every pair.
  - `events_per_hour`, `events_per_hour_ci95` ([low, high]).
  - `serious_moderate_per_1000_two_wheelers`, `close_passes_per_1000_two_wheelers`.
  - `risk_score`: equal to `serious_moderate_per_1000_two_wheelers`. Also `risk_score_ci95`.
  - `risk_rank`: 1 = highest score. `risk_rank_lower_ci`: the rank by the lower CI bound.
  - `data_quality_flags` (strings).
- `site_ranking`:
  - `by_risk_score` and `by_lower_ci` (lists of sites), `same_order_on_lower_ci`.
  - `overlapping_ci_pairs`, `adjacent_overlapping_pairs`.
  - `statement`: say plainly whether the ranking is separable.

### conflicts.json
`n_conflicts` and `conflicts[]`. Each conflict has:

| field | meaning |
|---|---|
| `conflict_id` | 12 hex characters: a stable hash of site, the two track ids and `t_start` |
| `site`, `t_start`, `t_end` | site, plus the event window in seconds of recording time |
| `a_id`, `b_id`, `a_type`, `b_type` | track ids and vtypes; `a` is the two-wheeler (if both or neither are, the lower id) |
| `involves_two_wheeler`, `involves_pedestrian_or_bicycle` | booleans |
| `ttc_min_s`, `t_at_ttc_min` | minimum 2-D TTC (null = none) and the reference time |
| `pet_s` | post-encroachment time (null = none) |
| `drac_max_ms2` | maximum deceleration rate to avoid the crash |
| `lateral_clearance_min_m` | two-wheeler passes only (null otherwise) |
| `gap_min_m` | minimum footprint gap (≤ 0 = footprints overlapped) |
| `rel_speed_at_ttc_min_ms`, `speed_diff_ms` | relative velocity magnitude, and the speed difference \|v_a − v_b\|, at the reference time |
| `approach_angle_deg` | angle between the two headings |
| `x`, `y` | event position: the midpoint of the two centres at the reference time |
| `conflict_type` | `following`, `side_by_side`, `merging_diverging`, `crossing` or `opposing` |
| `severity`, `severity_data_driven` | `serious`, `moderate` or `minor` |
| `quality_flags` | any of `stationary_involved`, `short_track`, `possible_id_switch`, `heading_derived`, `footprints_overlap` |

### hotspots.json
- Header fields:
  - `cell_m`, `x_range`, `y_range`, `grid` {`x0`, `y0`, `nx`, `ny`}.
  - `weights` (serious/moderate/minor), `weights_note`, `min_passes`.
- `cells[]`: only cells that hold at least one event, sorted by `rank` (null ranks last). Each cell has:
  - `ix`, `iy`, `x_min`, `y_min`: the cell spans [x_min, x_min + cell_m) by [y_min, y_min + cell_m).
  - Headline (two-wheeler) counts: `n_events`, `n_serious`, `n_moderate`, `n_close_pass`.
  - `score`: severity-weighted. `rank`: 1 = worst; null if the cell has no two-wheeler events.
  - `passes`: distinct tracks through the cell. `track_seconds`.
  - `score_per_100_passes` and `rank_per_100_passes`: null when passes < `min_passes`.
  - `all_n_events`, `all_score`.
- `axis`: `origin`, `direction` (a unit vector), `segment_m`. The coordinate along the road is
  s = (p − origin) · direction.
- `profile[]`: every segment along that axis. Each has `s_start_m`, `s_end_m`, the same headline
  counts, `score`, `passes`, `score_per_100_passes` and `all_n_events`. Plot it as a risk-along-the-road
  chart.

### tracks.json
- Header fields: `dt_s` (0.5), `x_range`, `y_range`, `n_tracks_total`, `n_tracks_in_conflicts`,
  `n_tracks_sampled_other`, `pts_fields` = [t_s, x_m, y_m, speed_kmh].
- `tracks[]`: `id`, `type`, `w`, `l` (footprint in metres), `in_conflict`, and `pts` (a list of
  [t, x, y, speed_kmh]).
- Contents: every track that appears in a conflict, plus a fixed-seed random sample of 300 others for
  context. Heading is not stored: draw boxes along the direction of travel, taken from consecutive
  points. Size: about 0.08 MB for the 2-minute sample. Full-site sizes are listed in the README results
  table.

### closepass.json
- Settings and notes: `population`, `thresholds_m` [0.5, 1.0] with `thresholds_note` ("uncalibrated"),
  `bins_m` (histogram edges), `speed_bands_ms` (labels), `speed_note`.
- Overall: `n_passes`, `histogram` {`counts` per bin, `n_above_last_edge`, `n`}, `below_threshold`
  {"0.5": n, "1": n}.
- Breakdowns: `by_passed_type` and `by_speed_band`, each a map to {`histogram`, `below_threshold`}, and
  `by_conflict_type`, a map to `below_threshold`.

### sensitivity.json
Either `{status: "not_run", reason}` or `status: "computed"`.

A computed file has these fields:
- `time_slice_s`, `duration_s`, `population`, `cell_m`, `min_cell_events`, `top_k`, `stability_rule`.
- `variants[]`: one per variant, with:
  - `variant`, `kind`, `value`.
  - Counts: `n_events`, `n_serious`, `n_moderate`, `n_minor`.
  - Rank agreement: `n_cells_compared`, `kendall_tau`, `spearman_rho`, `top_k_overlap`,
    `top3_in_variant_top_k`, `top3_in_variant_top3`.
  - `ranking_stable`.
- `verdict` and `unstable_variants`.
- `plot_data`: {`cells` (the baseline top 20), `x_min`, `y_min`, `scores_by_variant` (variant → one
  score per cell)}.

Show the `verdict` prominently. When it says NOT stable, the dashboard must not present a single
ranking as settled.

### reliability.json
- Settings: `block_s`, `n_blocks`, `recording_minutes`, `seed`, `n_boot`.
- `rates`: {`events_per_hour`, `serious_moderate_per_1000_two_wheelers`,
  `close_passes_per_1000_two_wheelers`}, each {`value`, `ci95`}.
- `hotspot_rank_ci[]`: for the top 20 cells, `ix`, `iy`, `x_min`, `y_min`, `rank`, `rank_ci95`, and
  `p_in_top_k` (the bootstrap probability of being in the top 10).
- `split_half`: `n_split`, `n_cells`, `spearman_mean`, `spearman_p5_p95`,
  `spearman_brown_full_length`, `top_k_overlap_mean`.
- `minutes_needed`: `target_mean_top_k_overlap`, `top_k`, `curve[]` {`minutes`, `mean_top_k_overlap`},
  `minutes_to_target` (null = not reached), `statement`.

### quality.json
- Durations and track counts: `duration_s`, `tracks_kept`, `tracks_raw`, `tracks_dropped_short`,
  `rows_dropped_bad`, `counts_by_vtype`.
- Tracking problems: `id_switch_suspects` {`n_suspected_pairs`, `n_tracks_involved`}, `teleports`.
- Sampling and sources: `sampling_step_s`, `resample_dt_s`, `heading_source`, `footprint_source`
  (always a class default; the text says from where).
- `coverage_statement` ("recording length X min, daytime/evening unknown ...") and
  `data_quality_flags`, `resample`.
- There is no time-of-day field: the data contain none, so nothing may be ranked by time of day.

### interventions.json
- Header fields: `status_note`, `n_rules_evaluated`, `stats` (every metric the rules use).
- `triggered[]`: one entry per rule that fired, with:
  - `id`, `measure`, `rationale`.
  - `reference`: "to be verified before citation".
  - `status`: "recommendation, not model-proven".
  - `evidence[]`: {`metric`, `value`, `op`, `threshold`}.
  - `location`: a cell, or null.

### counterfactual.json (optional)
- `label`: always "model-based first-order estimate, not an observed effect". Show it next to every
  number from this file.
- 1.0.0 fields, which hold the primary scenario (cap 60% of p85, footprint scale 1.0):
  - `zone`, `cap_kmh`, `n_tracks_slowed`;
  - `serious_moderate_tw`: {`observed_all`, `counterfactual_all`, `change_all`, `observed_in_zone`,
    `counterfactual_in_zone`, `change_in_zone`}. For top-hotspot runs, `_all` covers the tracks within
    `subset_radius_m` of the zone, not the whole site;
  - `assumptions`.
- 1.1.0 fields (top-hotspot runs; see [COUNTERFACTUAL.md](COUNTERFACTUAL.md)):
  - `top_hotspot`: {`ix`, `iy`, `x_min`, `x_max`, `y_min`, `y_max`}, the rank-1 cell of `hotspots.json`.
  - `cap_definition`, `speed_p85_kmh`, `n_speed_samples`. The cap is a fraction of the 85th-percentile
    speed in that cell.
  - `zone_pad_m`, `subset_radius_m`, `n_tracks_simulated`.
  - `subset_check`: {`full_run_in_cell`, `subset_in_cell`, `match`}. It shows that re-simulating only
    the nearby tracks reproduces the full run's count in the cell.
  - `ci_method`.
  - `scenarios[]`: one per (`footprint_scale` 0.8/1.0/1.2) × (`cap_fraction` 0.8/0.6/0.4). Each has
    `cap_kmh`, `n_tracks_slowed`, `observed_in_cell`, `counterfactual_in_cell`, `change_in_cell`,
    `change_in_cell_ci95` [lo, hi], `pct_change_in_cell` (null if 0 observed), the same three for
    `_in_zone`, and `observed_subset`, `counterfactual_subset`.
  - `statement`: plain-language verdict on sign consistency and whether the CIs exclude zero.
