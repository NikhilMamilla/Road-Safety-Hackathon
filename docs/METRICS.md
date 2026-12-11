# Safety metrics and conflict detection (Part 2)

**Status: not validated against crashes.** Every number below is a surrogate safety measure computed
from drone trajectories. It flags situations that *look* risky under stated assumptions. We have no
crash records for these sites, so we cannot show that more conflicts here mean more crashes. All
thresholds are literature-style defaults or analyst choices, not calibrated to Indian traffic.

Code: `kinematics.py` → `pairs.py` → `metrics.py` → `conflicts.py`. Every threshold is in
`config/default.yaml`; the code holds no tuning constants. Units: m, s, m/s, m/s², radians (degrees
where a name ends in `_deg`). Heading is counter-clockwise from +x.

```
tracks (Part 1, 0.1 s grid)
  └ add_kinematics      smoothed position, velocity, acceleration, trustworthy heading
     └ generate_pairs   vehicle pairs within 25 m at the same timestep (KD-tree, chunked)
        └ pair_metrics  gap, TTC, DRAC, lateral clearance, relative speed, approach angle per pair-timestep
           └ pair_pet   PET per pair from rasterised footprints
              └ build_events  conflicting timesteps -> one event per pair encounter
```

`python -m nearmiss.conflicts --site DEL5 --data data/raw/DEL5 --out results/DEL5/events.parquet`
writes the events (Parquet and CSV) and prints a summary.

## 1. Kinematics (`kinematics.py`)

Positions are never differentiated raw. Each track is smoothed separately, so the filter never
crosses a track boundary (tested).

- **Default: Savitzky–Golay**, window 0.7 s (7 samples at 0.1 s), polynomial order 2. `x_s`, `v`, `a`
  are the filter's 0th, 1st and 2nd derivative (`scipy.signal.savgol_filter`, `mode="interp"` at the
  track ends). It reproduces constant velocity and constant acceleration exactly (tested). Tracks
  shorter than the window use the largest odd window that fits.
- **Fallback: centred moving average** of the positions. The window shrinks symmetrically at the
  ends, which keeps linear motion exact. Velocity and acceleration come from central differences of
  the smoothed path.
- `speed_s = |v|`. A row is **stationary** when `speed_s < min_moving_speed_ms` (0.5 m/s).
- **Heading used by all metrics:** while moving, the velocity direction `atan2(vy, vx)`. While
  stationary, the last moving heading of the same track (`heading_held`). If a track has not moved
  yet, `heading_reliable = False`. Pairs involving such rows are dropped (see §2), so they produce
  no directional metrics and no events.

**Effect of smoothing.** Smoothed speed vs the dataset's own `Speed` column, row by row, moving rows:

| Site | rows | median abs diff | 90th pct | 99th pct | median relative |
|---|---|---|---|---|---|
| DEL5 | 450,724 | 0.015 m/s | 0.094 m/s | 0.84 m/s | 0.15 % |
| NDA_1 | 296,039 | 0.018 m/s | 0.134 m/s | 1.06 m/s | 0.22 % |

Share of rows that are stationary: DEL5 3.1 %, NDA_1 6.1 %. Share that are stationary with no
reliable heading: DEL5 0.17 %, NDA_1 0.70 %.

## 2. Candidate pairs (`pairs.py`)

At every timestep, all vehicle pairs whose smoothed centres are within `pair_radius_m` (25 m). A
`cKDTree` is built per time chunk (`chunk_s`, 600 s) over `(x, y, k * 4 * radius)`. Points from
different timesteps are therefore further apart than the radius, and one query covers the whole
chunk. The result is identical for any chunk size (tested). Filters are applied in order, and each
count is the number of pairs removed at that stage:

1. `all_pairs: false` (default) keeps pairs with at least one `two_wheeler`.
2. `exclude_unreliable_heading` drops pairs where either row is stationary with no reliable heading.
3. `exclude_id_switch_tracks` drops pairs where either track is in Part 1's suspected-ID-switch list.

Pedestrians and bicycles stay in as participants. Events carry `involves_pedestrian_or_bicycle`.
Roles: `a` is the two-wheeler when exactly one is; otherwise the lower track id.

| Site | pairs within 25 m | no two-wheeler | unreliable heading | ID-switch track | kept |
|---|---|---|---|---|---|
| DEL5 | 740,182 | 250,085 | 1,122 | 1,884 | 487,091 |
| NDA_1 | 473,568 | 205,293 | 4,060 | 2,198 | 262,017 |

**Runtime and memory** on an 8-core AMD laptop (6.3 GB RAM, Windows, Python 3.13):

| Stage | DEL5 (2,502 tracks, 4,011 s) | NDA_1 (2,784 tracks, 2,480 s) |
|---|---|---|
| load + resample + quality (Part 1) | ~13 s | ~6 s |
| kinematics | 9.1 s | 11.3 s |
| candidate pairs | 0.5 s | 0.3 s |
| pair metrics | 11.0 s | 3.7 s |
| PET | 15.6 s | 11.5 s |
| events | 0.4 s | 0.2 s |
| **whole CLI run** | **72 s, peak 393 MB** | **37 s, peak 528 MB** |

Peak memory is the process peak working set (`psutil`). Pair metrics run in batches of `batch_size`
pair rows (200,000) to bound memory.

## 3. Metrics (`metrics.py`)

Every function is pure and vectorised. Each vehicle is an oriented rectangle: centre (smoothed
position), heading (§1), and footprint `w × l` multiplied by `footprint_scale` (default 1.0).

### (a) Footprint gap — `footprint_gap`, m
Minimum Euclidean distance between the two rectangles, 0 when they touch or overlap.
Vertex-to-edge distances in both directions plus a separating-axis overlap test.

### (b) Time-to-collision, 2-D — `ttc_2d`, s
The first time `τ` in `[0, ttc_horizon_s]` (6 s) at which the rectangles touch or overlap, if
**both keep their current velocity and their current heading**. Rectangles translate, they do not
rotate. Infinity if they never touch within the horizon.

*Computation (exact, no stepping).* At time τ the rectangles overlap iff the centre offset
`d(τ) = d0 + v_rel τ` lies inside their Minkowski sum. For two rectangles that sum is a convex
polygon whose edge normals are the four rectangle axes. So the overlap interval is the intersection
of four slabs: on axis `n`, `|n·d0 + τ n·v_rel| <= h_a(n) + h_b(n)`, where
`h(n) = l/2 |n·u| + w/2 |n·v|` is the rectangle's half-width along `n` (separating-axis theorem).
TTC is the entry time of that interval.

*Deviation from the brief.* The brief asked for a 0.05 s forward step with a bounding-circle
prefilter and bisection to 0.01 s. The slab solution is exact and cheaper. The stepped method is
kept as the independent test oracle, and they agree to within 0.011 s on 80+ random configurations.
On a 2,832-pair run, stepping missed 7 brief glancing contacts that the exact method caught.

*Already overlapping.* With class-default (padded) footprints, neighbours in dense traffic overlap
without colliding. If the footprints already overlap, TTC = 0 only when the overlap is deepening:
relative velocity points further in along the axis of least penetration. Otherwise TTC = ∞. Such
events carry the `footprints_overlap` quality flag.

*Noise floor.* In the pair-timestep table, TTC (and DRAC) are reported only when the pair is closing
faster than `min_closing_speed_ms` (0.5 m/s). Otherwise they are ∞ (and 0). Without this floor,
velocity noise of ~0.2 m/s between padded neighbours produced "serious" TTC = 0 events.

*Constant-velocity assumption.* It is **pessimistic** when a road user is about to brake, yield or
turn away. The projection predicts a contact the driver was already avoiding, so TTC is too small.
It is **optimistic** when someone is about to swerve or accelerate into the other's path, which the
projection cannot see. Weaving two-wheelers are the main case of the second kind. The 2-D form
still captures lateral cut-ins that a 1-D (collinear) TTC misses entirely (tested).

*Monotone in footprint size* (tested on 200+ random pairs): a larger `footprint_scale` never
increases TTC, except through the overlap rule above, where an overlap created by scaling can turn
a finite TTC into ∞.

### (c) Post-encroachment time — `rasterise_track`, `pet_from_rasters`, s
Concept (Allen et al. 1978, *citation to be verified*): the time between the first road user leaving
a conflict point and the second arriving.

1. Each track's footprint at every 0.1 s sample is rasterised onto a grid of `cell_m` (0.5 m) cells.
   A cell counts as occupied if its centre lies inside the rectangle. Per cell we keep the first and
   last occupied sample time.
2. For each cell both tracks occupied at **different** times: `PET_cell = B.first − A.last` (A left
   first) or the mirror case. Cells occupied by both at the same time are footprint overlap, not an
   encroachment gap, and are not used.
3. Sample correction (`sample_correction: true`): leaving lies in (last, last+dt) and arriving in
   (first−dt, first), so the unbiased estimate subtracts one step `dt`, floored at 0.
4. `PET = min over shared cells`, reported if ≤ `max_s` (5 s), otherwise ∞. The minimising cell
   gives the PET window `[A.last, B.first]`.

*Restrictions, to keep it tractable and meaningful:*
- only pairs that were within 25 m at some timestep;
- the PET window must lie inside that pair's candidate window ± `window_pad_s` (3 s);
- plain following is skipped: pairs whose **90th-percentile** approach angle over the encounter is
  below `following_angle_deg` (10°), unless `include_following: true`. Plain following would yield
  a headway, not a crossing.

*Limitations:*
- Resolution is about one sample step (0.1 s) plus a cell crossing time (0.5 m / speed).
- Footprints at consecutive samples overlap only while speed × 0.1 s < length (about 25 m/s for a
  2.5 m two-wheeler). Faster than that, thin strips of the swept area are missed.
- One vehicle visiting a cell twice is treated as one span.
- On midblock DEL5, traffic is almost all same-direction, so PET exists for only 35 of 5,589 pairs.
  NDA_1 has 877 of 6,923.

### (d) DRAC — `closing_speed_and_gap`, `drac`, m/s²
`closing = (v_a − v_b) · n`, where `n` is the unit vector from the nearest point on A to the nearest
point on B. For rigidly translating convex bodies this is exactly `−d(gap)/dt`. When the footprints
overlap, `n` is the centre-to-centre direction.

- `DRAC_raw = closing² / (2 · gap)` when closing > 0 and gap > 0, else 0.
- `DRAC = closing² / (2 · max(gap, min_gap_m))` when closing > 0, else 0, with `min_gap_m` = 0.1 m.
  This floored value is the one used for detection and in `drac_max_ms2`.
- It assumes constant deceleration that matches speeds exactly at contact. It is 0 below the
  closing-speed noise floor.

Example: closing 5 m/s at a 10 m gap gives 1.25 m/s² (tested).

### (e) Two-wheeler lateral clearance — `lateral_clearance`, m
For pairs with a two-wheeler, `a` (the two-wheeler) is measured in `b`'s frame. Let `dh = h_a − h_b`.

- **Applicable** when `|dh| ≤ same_direction_max_deg` (30°) and `|longitudinal offset| ≤ a's
  longitudinal half-extent + l_b/2 + lat_long_window_m` (2 m), i.e. alongside or about to be.
- `clearance = max(0, |lateral offset| − w_b/2 − (l_a |sin dh| + w_a |cos dh|)/2)`; ∞ where not applicable.
- `close_pass` when `clearance < close_pass_lateral_m` (0.5 m) and the two-wheeler is moving.
  **0.5 m is an uncalibrated analyst choice**, not taken from literature or Indian data.

### (f) Relative speed and approach angle
`rel_speed = |v_a − v_b|`. `approach_angle_deg = |wrap(h_a − h_b)|` in [0°, 180°]: 0 = same direction,
180 = head-on. Both are reported at the event's reference timestep (§4).

## 4. Conflict events (`conflicts.py`)

A pair-timestep is **conflicting** if any of:
- `TTC ≤ ttc_minor_s` (3.0 s);
- `DRAC ≥ drac_threshold_ms2` (3.35 m/s², *literature-style default, citation to be verified*);
- `close_pass`;
- it falls inside the pair's PET window and `PET ≤ pet_minor_s` (2.0 s).

Conflicting timesteps of the same pair merge into one event when consecutive ones are no more than
`merge_gap_s` (0.5 s) apart. A pair has one event per encounter, not one per frame (tested both
ways).

**Reference timestep:** the event row with minimum TTC; if TTC is ∞ throughout, the row with minimum
gap. `t_at_ttc_min`, `rel_speed_at_ttc_min_ms`, `approach_angle_deg`, `x`, `y` (midpoint of the two
centres) and `conflict_type` are taken there. `ttc_min_s`, `drac_max_ms2`,
`lateral_clearance_min_m` and `gap_min_m` are the min/max over the event's rows. `pet_s` is the
pair's PET if its window lies within the event ± `window_pad_s`, else ∞.

**Severity (literature-style defaults, NOT calibrated to Indian traffic):**
- serious if `TTC_min < 1.5 s` or `PET < 1.0 s`;
- moderate if `TTC_min < 3.0 s` or `PET < 2.0 s`;
- otherwise minor. Close-pass-only and DRAC-only events are minor.

**Data-driven severity** (`severity_data_driven`): serious if `TTC_min` ≤ the site's 5th percentile,
moderate if ≤ its 15th percentile, otherwise minor. The percentiles are over the site's events with
finite, **positive** TTC: zero TTC means footprint overlap, and including it collapses the
percentiles to 0 (observed). Both schemes are reported.

**conflict_type** at the reference timestep, by approach angle (config `conflicts.types`):

| approach angle | type |
|---|---|
| ≥ 150° | `opposing` (head-on) |
| 60–150° | `crossing` |
| 30–60° | `merging_diverging` |
| < 30°, footprints overlap along the mean travel direction (`|lon| ≤ (l_a + l_b)/2`) | `side_by_side` (close pass) |
| < 30°, otherwise | `following` (rear-end) |

**quality_flags** per event:

| flag | meaning |
|---|---|
| `stationary_involved` | either vehicle is stationary at the reference timestep |
| `short_track` | either track is shorter than `short_track_s` (3 s) |
| `possible_id_switch` | a track is on Part 1's suspect list; only possible with that exclusion off |
| `heading_derived` | a heading in the event was held from earlier motion rather than measured |
| `footprints_overlap` | the footprints touched or overlapped during the event (gap 0) |

**Conventions for Parts 3 and the dashboard:**
- ∞ means "none / not applicable" in `ttc_min_s`, `pet_s` and `lateral_clearance_min_m`. Map it to
  `null` in JSON. NaN never appears.
- `conflict_id` is the first 12 hex digits of a BLAKE2b hash of `site|min(id)|max(id)|t_start` (to 0.1 s).
- Output is deterministic: same input, identical table (tested).

### Event fields
`conflict_id, site, t_start, t_end, a_id, b_id, a_type, b_type, involves_two_wheeler,
involves_pedestrian_or_bicycle, ttc_min_s, t_at_ttc_min, pet_s, drac_max_ms2,
lateral_clearance_min_m, rel_speed_at_ttc_min_ms, approach_angle_deg, x, y, conflict_type, severity,
severity_data_driven, gap_min_m, quality_flags`.
`gap_min_m` and `severity_data_driven` are additions to the brief.

## 5. Results on real data (default config, two-wheeler pairs only)

| | DEL5 | NDA_1 |
|---|---|---|
| video | 1.11 h, 2,502 tracks | 0.69 h, 2,784 tracks |
| events | 2,871 (2,577 per hour) | 2,677 (3,886 per hour) |
| serious / moderate / minor (literature) | 479 / 510 / 1,882 | 444 / 569 / 1,664 |
| serious / moderate / minor (data-driven) | 201 / 82 / 2,588 | 50 / 58 / 2,569 |
| data-driven TTC thresholds p5 / p15 | 0.04 s / 0.58 s | 0.31 s / 0.87 s |
| following / side_by_side / merging / crossing / opposing | 2,156 / 661 / 9 / 0 / 45 | 1,454 / 131 / 208 / 494 / 390 |
| events with finite TTC / finite PET | 34.1 % / 1.0 % | 22.6 % / 26.3 % |
| events involving pedestrian or bicycle | 225 (7.8 %) | 185 (6.9 %) |
| events with footprints overlapping | 323 (11.3 %) | 46 (1.7 %) |

How to read this:
- **Most events are close passes.** Most minor events have infinite TTC and infinite PET. They are
  two-wheelers passing within 0.5 m (edge to edge) of another vehicle, measured on padded
  class-default footprints (two-wheeler 1.0 × 2.5 m).
- **Footprint size drives the counts.** The DEL5 p5 TTC of 0.04 s shows that many approaches end
  with the boxes almost touching. Part 3 must report sensitivity to `footprint_scale`; see the table
  in §6.
- **Site geometry matters.** DEL5 is a one-direction midblock, so crossing conflicts are absent and
  PET rarely applies. NDA_1 has crossing and opposing movements.

## 6. Footprint sensitivity (quick check)

Footprints are per-class defaults, not measured boxes (DEL4/DEL5 carry no size columns), so they
were scaled with `metrics.footprint_scale` and the CLI re-run. "Serious" is the literature-threshold
class; "close-pass-only" means events flagged only by lateral clearance; the TTC column is the
median of finite per-event minimum TTC.

| Site | Scale | Events | Serious | Close-pass-only | Median min TTC (s) |
|---|---|---|---|---|---|
| DEL5 | 0.8 | 2,497 | 216 | 1,823 | 1.91 |
| DEL5 | 1.0 | 2,871 | 479 | 1,871 | 1.54 |
| DEL5 | 1.2 | 3,142 | 869 | 1,752 | 0.98 |
| NDA_1 | 0.8 | 2,393 | 298 | 1,444 | 2.00 |
| NDA_1 | 1.0 | 2,677 | 444 | 1,512 | 1.83 |
| NDA_1 | 1.2 | 2,897 | 618 | 1,510 | 1.51 |

Total event counts move by about ±10%, but serious counts move by about 2× (NDA_1) to 4× (DEL5)
across ±20% footprint size. In dense traffic, gaps are close to the box size. **Do not quote
absolute serious-conflict counts without this caveat.** Comparisons between sites or periods
under the same footprints are more robust than the absolute numbers. Calibrating boxes from
NDA/DEL2/DEL3 size columns is future work.

## 7. Known failure modes

- **Constant-velocity projection** (§3b): misses imminent swerves and counts avoided conflicts as
  real ones.
- **Class-default footprints.** NDA/DEL2/DEL3 sizes are per-class constants and DEL4/DEL5 use the
  same constants as fallback. They look padded (two-wheeler 1.0 m wide), so gaps are understated.
  Close passes and zero TTC are inflated, and severity shifts up. `footprint_scale` exists so this
  can be bounded (§6).
- **ID switches.** Tracks on Part 1's suspect list are excluded by default (DEL5: 1,884 pair-timesteps,
  NDA_1: 2,198). Undetected switches remain and can create false approaches or cut real ones.
- **0.1 s sampling.** TTC and DRAC are instantaneous and exact for the sampled state. PET and event
  boundaries are quantised to 0.1 s, and thin swept-area strips are missed at very high speed (§3c).
- **Weaving.** Heading follows the smoothed velocity, which lags sudden steering by roughly half the
  smoothing window (0.35 s). A 2-D TTC captures lateral cut-ins, but the constant-heading projection
  still assumes no further rotation.
- **Stationary vehicles.** Rows below 0.5 m/s keep their last moving heading. Vehicles that never
  moved are excluded, so a parked vehicle that someone hits would be missed.
- **Thresholds are not calibrated.** TTC 1.5/3.0 s, PET 1.0/2.0 s and DRAC 3.35 m/s² come from
  literature conventions developed mostly for lane-based, car-dominated traffic. The close-pass
  0.5 m is an analyst choice. The data-driven percentiles are relative to each site, not absolute.
- **Not validated against crashes.** No crash data was used. A ranking by these events is a ranking
  of surrogate risk, not of expected crashes.

## 8. References

- Savitzky, A. and Golay, M. J. E. (1964). Smoothing and differentiation of data by simplified least
  squares procedures. *Analytical Chemistry* 36(8), 1627–1639.
- Allen, B. L., Shin, B. T. and Cooper, P. J. (1978). Analysis of traffic conflicts and collisions
  (post-encroachment time concept). *Citation to be verified.*
- Time-to-collision concept: Hayward (1972). *Citation to be verified.*
- DRAC and the 3.35 m/s² threshold: *citation to be verified.*
- Data: Ali, Rao, Bhaskar, Chatterjee, *Microscopic Vehicle Trajectories from Heterogeneous and
  Area-Based Traffic*, Zenodo, CC BY 4.0; arXiv:2512.11898.
