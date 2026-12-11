# Methods (Part 3: analytics)

The safety measures and event construction (TTC, DRAC, PET, lateral clearance, severity, conflict
types) are defined in [METRICS.md](METRICS.md). This page defines what is computed from the events. All
parameters are in `config/default.yaml`; the values below are the defaults. Limits:
[LIMITATIONS.md](LIMITATIONS.md). Output format: [SCHEMA.md](SCHEMA.md).

**Headline population.** The headline is events involving a two-wheeler (theme 2). For the pipeline run,
detection includes every vehicle pair (`pairs.all_pairs` is forced on), so that "all events" exists as
a comparison. The two-wheeler subset is identical to a two-wheeler-only run, because the same pairs and
the same metrics are used. The only differences:
- `severity_data_driven`: its percentiles are taken over all events.
- Event totals: `n_events_all` counts every pair.

Part 2 numbers were two-wheeler-only runs.

**Detection in time windows.** Detection runs in 600 s windows, each with 30 s of context on both sides.
An event belongs to the window whose core contains its `t_start`. The data-driven percentiles are
recomputed over the whole site afterwards. Kinematics are computed once on whole tracks, because a held
heading or a stationary state depends on motion before the window. (A first version cut the tracks
themselves and lost 28 of DEL5's 2,871 events.) On DEL5 (2,871 events) and NDA_1 (2,677) the windowed
run gives the same event ids and metrics as one pass. Two synthetic tests pin this down: encounters that
straddle window borders, and a vehicle that stopped long before a border.

## 1. Exposure (`exposure.py`)
Per site:
- `n_two_wheelers`: unique two-wheeler track ids.
- `vehicle_hours`: Σ over all tracks of their observed time.
- `events_per_hour`: two-wheeler events divided by the recording duration.
- `serious_moderate_per_1000_two_wheelers`: serious + moderate two-wheeler events per 1,000 two-wheeler
  tracks.
- `close_passes_per_1000_two_wheelers`: two-wheeler events with a minimum lateral clearance below
  0.5 m, per 1,000 two-wheeler tracks.

## 2. Hotspots (`hotspots.py`)
**Grid.**
- Square cells of 5 m. The origin is ⌊min x / 5⌋·5 (and the same for y) over the site's tracks, so
  every run on a site shares one grid.
- Each event sits in the cell of its (x, y).

**Severity-weighted score.** Σ weights over a cell's two-wheeler events: serious 3, moderate 2,
minor 1. **The weights are analyst choices.**

**Rank.**
- `rank` = 1 for the highest score. Ties are broken by more serious events, then by cell id.
- Cells without two-wheeler events get no rank.

**Coverage.**
- `passes`: the number of distinct tracks (any vehicle) with at least one 0.1 s sample in the cell.
- `track_seconds`: the time spent in the cell.
- `score_per_100_passes` = 100 · score / passes, only for cells with at least 20 passes.
- `rank_per_100_passes` ranks those cells.

The raw rank says where conflicts concentrate. The per-pass rank says where a passing vehicle is most
likely to be involved.

**Longitudinal profile.**
- The dominant flow axis is the principal eigenvector of the covariance of all track positions. Its
  sign is chosen so that it points towards +x.
- s = (p − mean) · axis.
- Segments are 10 m long and cover the full observed range, including empty segments. Each segment has
  the same counts, plus `passes` and `score_per_100_passes`.

## 3. Close-pass profile (`closepass.py`)
**Population.** Two-wheeler events with a measured lateral clearance, that is, a same-direction pass
while the footprints were alongside (METRICS.md). These are *detected events*, not all overtakes.

**Outputs.**
- A histogram of the minimum clearance, with edges 0, 0.25, 0.5, 0.75, 1, 1.5, 2, 3 m and an overflow
  count.
- Counts below **0.5 m** and **1.0 m**. These are uncalibrated analyst thresholds.
- Breakdowns of both by:
  - Vehicle passed: the other road user, or `two_wheeler` if both are two-wheelers.
  - Relative-speed band: 0-2, 2-5, 5-10, ≥10 m/s, taken at the event's reference timestep.
  - Conflict type.

## 4. Sensitivity suite (`sensitivity.py`)
**Variants.** Each re-runs detection on two-wheeler pairs, with one assumption changed from the
baseline:
- `footprint_scale` 0.8, 0.9, 1.1, 1.2.
- Smoothing window ×0.5 and ×1.5 (0.35 s and 1.05 s).
- Gaussian position noise σ = 0.05 m and 0.10 m, added to x and y. Each variant has a fixed seed.

**TTC severity thresholds ×0.8 and ×1.2.** These re-classify the baseline events rather than
re-detecting. The event set is gated by `ttc_minor_s` = 3 s, which these variants do not move.

**Comparison with the baseline.**
- Counts by severity.
- Rank agreement of cell scores over the cells with at least 5 baseline headline events: Kendall τ and
  Spearman ρ. A cell missing from a variant scores 0.
- `top_k_overlap`: |baseline top-10 ∩ variant top-10| / 10.
- `top3_in_variant_top_k` and `top3_in_variant_top3`: how many of the baseline's 3 worst cells survive.

**Stability rule (analyst choice).** "Stable" means τ ≥ 0.6 **and** top-10 overlap ≥ 0.7. The
`verdict` names every variant that fails it.

**Resuming and time-slicing.** Runs are cached per variant in `results/<site>/robustness_cache/`, keyed
by the config hash and the time slice, so an interrupted run resumes where it stopped.
`--time-slice-s N` restricts the suite to the first N seconds for fast CI runs.

## 5. Reliability (`reliability.py`)
**Blocks.** The recording is cut into 60 s blocks:
- Events go to a block by `t_start`.
- Two-wheeler tracks go to a block by their first timestamp.
- The last block has its true length.

**Block bootstrap.**
- 500 resamples of blocks with replacement, seed 20270102.
- Rates are ratio estimators: Σ events / Σ time, and Σ events / Σ two-wheelers.
- 95% intervals are the 2.5th and 97.5th percentiles of the resampled rates.
- Hotspot ranks: each resample re-ranks every cell. The output gives the 95% rank interval and
  P(in top 10) for the baseline's top 20 cells.

**Split-half.** 200 random splits of the blocks into halves. For each split:
- Spearman ρ between the two halves' cell scores, over the cells with at least 5 events.
- The top-10 overlap between the halves.

The output also gives the Spearman-Brown projection to full length, 2ρ/(1+ρ). Treat it as indicative:
ρ is a rank correlation.

**Minutes needed.**
- For m = 1, 2, … up to half the recording: draw two *disjoint* random sets of m blocks, 100 times.
- Record the mean top-10 overlap between them.
- `minutes_to_target` is the first m at which the mean overlap reaches 0.8; null if never reached.

Independent sub-samples can be at most half the recording long, so a 41-67 minute site can test only up
to 20-33 minutes. Anything beyond that would be extrapolation, which is not done.

## 6. Site risk score and site ranking (`export.sites_doc`)
`risk_score` = serious + moderate two-wheeler events per 1,000 two-wheeler tracks, with the bootstrap
95% CI from §5.

**Ranking.** Sites are ranked by the point value (1 = highest) and also by the lower CI bound.
- `overlapping_ci_pairs` lists every pair of sites whose intervals overlap.
- If adjacent sites in the ranking overlap, the statement says the ranking is **not separable** for
  them.

**Why it is not an absolute safety measure.**
- It counts surrogate events between class-default boxes. Absolute counts move 2-4× for ±20% box
  size.
- Its thresholds are uncalibrated.
- Its denominator counts track ids, not exposure time.
- It has never been checked against crashes.

It is a screening index for comparing sites under identical assumptions.

## 7. Interventions (`interventions.py`, `config/interventions.yaml`)
**Metrics.** Computed from the two-wheeler events:
- `n_serious_tw`.
- `top_cell_serious_share`: the share of serious events in the busiest serious cell.
- `n_close_pass_tw`.
- `close_pass_heavy_share`: the share of close passes (< 0.5 m) where the vehicle passed is a bus,
  heavy or medium vehicle.
- `max_cell_crossing_merging`: the largest number of crossing or merging events in one cell.
- `n_serious_moderate_tw`.
- `p85_speed_diff_kmh`: the 85th percentile of |speed_a − speed_b| at the reference time, over serious
  and moderate events.
- `n_serious_moderate_ped_bicycle`: serious and moderate events involving a pedestrian or bicycle, from
  all events.

**Rules.** A rule fires when all its conditions hold. Only rules that fire are output, each with the
metric values, the thresholds and, for cell-based rules, the cell. Every rule carries
`reference: to be verified before citation` and `status: recommendation, not model-proven`. The
thresholds are analyst choices.

## 8. Counterfactual (`counterfactual.py`, stretch)
**What it does.**
- Inside a chosen rectangle, every movement faster than the cap is slowed to the cap by stretching time
  along the unchanged path.
- The rest of the track is delayed by the time lost.
- Tracks are re-gridded to 0.1 s and detection is re-run.

**Output.** The change in serious + moderate two-wheeler events, overall and inside the zone.

**Assumptions.** Nobody else reacts, and volumes are unchanged. The result is labelled
**"model-based first-order estimate, not an observed effect"** in the code, the JSON and here.

## 9. Validation tooling (`validation.py`, `scripts/`)
See [VALIDATION.md](VALIDATION.md):
- The failure-case heuristics.
- The stratified label sheet.
- Scoring: precision = yes / (yes + no) per labeller and by consensus, and Cohen's κ between two
  labellers.
