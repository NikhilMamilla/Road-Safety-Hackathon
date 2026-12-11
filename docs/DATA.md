# Data notes

Source: Zenodo, CC BY 4.0. Authors: Yawar Ali, K. Ramachandra Rao, Ashish Bhaskar, Niladri Chatterjee
(IIT Delhi / QUT). Paper: arXiv:2512.11898. Drone footage (150 m altitude, ~180 m of road) converted
to vehicle trajectories at an urban midblock location; heterogeneous, weakly lane-based traffic.

| Site | Zenodo record | File | Size | Verified here |
|---|---|---|---|---|
| DEL2 | 17745348 | `Micropscopic Vehicle Trajectories.csv` (+ Readme.txt) | 495 MB | listed only |
| DEL3 | 17845856 | `MVT_DEL 3.csv` | 215 MB | listed only |
| DEL4 | 17948345 | `DEL_4.csv` | 34 MB | listed only |
| DEL5 | 19699751 | `DEL_5.csv` | 28 MB | downloaded, loaded |
| NDA1, NDA2 | 19699810 | `NDA_1.csv`, `NDA_2.csv` | 33 + 37 MB | NDA_1 downloaded, loaded |

Record ids are from the task brief and were all confirmed against the Zenodo API (licence `cc-by-4.0`).
DEL2/3/4 and NDA_2 were not downloaded or loaded in Part 1, so their exact columns are unverified.

## File formats differ between sites (observed)

| | NDA_1.csv | DEL_5.csv |
|---|---|---|
| delimiter | `;` | `,` |
| columns | Track ID, Type, Track Width, Track Length, Avg. Speed, x, y, Speed, Tan. Acc., Lat. Acc., Time, Angle | Track ID, Type, x, y, Speed, Tan. Acc., Lat. Acc., Time |
| size columns | yes (class constants) | **no** |
| heading | `Angle [rad]`, 0..2pi | **no** |
| Type text | leading space (` Motorcycle`) | leading space |
| sample step | 0.099175 s | 0.1001 s |
| size | 2797 tracks, 320,860 rows, 2480 s | 2556 tracks, 467,290 rows, 4011 s |

The loader sniffs the delimiter (and a decimal comma), normalises headers (units stripped, case
folded), ignores unknown columns (e.g. DEL2's reported extras), and treats `NA`, blank and `-` as
missing. Required: Track ID, Type, x, y, Speed, Time. Optional: Track Width/Length, Angle.

## Conventions

- Speed columns are km/h; converted to m/s. Checked on DEL5: implied speed from positions / recorded speed = 0.999.
- `Angle` matches the direction of motion, counter-clockwise from +x: median |angle - atan2(dy, dx)| = 0.003 rad on NDA_1. Stored wrapped to [-pi, pi].
- When `Angle` is missing, heading = direction of the displacement over +-3 raw samples; where the vehicle moved < 0.3 m the last valid heading is held. Against NDA_1's real `Angle`: median error 0.001 rad, 90th percentile 0.005 rad for vehicles above 1 m/s.
- Tracks are sampled every ~0.099-0.100 s at a per-track time offset, so they are linearly interpolated onto a common 0.1 s grid, never beyond a track's first/last sample. Heading is interpolated through its unwrapped angle.
- Coordinates are local metres; NDA_1 has negative x.
- Tracks shorter than 1.0 s (raw first to last sample) are dropped: NDA_1 13 of 2797 (0.47 %), DEL5 54 of 2556 (2.1 %).

## Footprints are class defaults, not measurements

NDA_1's width/length columns are constant per vehicle class (motorcycle and tuk-tuk and bicycle
1.0 x 2.5 m, car 2.0 x 5.0, medium 2.667 x 5.833, heavy 3.333 x 12.5, bus 4.0 x 12.5, pedestrian
0.833 x 0.833). They look padded, but we have not verified how the authors derived them. DEL files
have no size columns, so `config/default.yaml` `footprint_fallback` reuses the NDA_1 constants.
Anything computed from footprints (gaps, time-to-collision with a box) inherits this error, so Part 2
must show sensitivity to it.

## Quality report (what the flags mean)

`quality_report` returns, per site: share of tracks dropped as too short; **teleports** (implied
speed between consecutive samples above 40 m/s); **suspected ID switches** (a track that ends away
from the observed x/y extent and the recording end, followed within 1 s and 5 m by a track that
starts away from the edge; edge margin is 10 m, capped at 10 % of the axis extent); **duplicates**
(repeated (track, time) rows; pairs of tracks within 0.3 m for >= 10 frames); **sampling** (non-positive
or irregular steps, gaps > 0.5 s). These are heuristics: vehicles legitimately enter from side streets,
and the observed-extent test assumes the road spans the frame.

Observed on real data (default settings): no teleports, no duplicate rows, no sampling gaps in either
file. Suspected ID-switch pairs: NDA_1 2, DEL5 4. Overlapping-track pairs: NDA_1 2, DEL5 0.
