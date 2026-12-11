# Data notes

Source: Zenodo, CC BY 4.0. Authors: Yawar Ali, K. Ramachandra Rao, Ashish Bhaskar, Niladri Chatterjee
(IIT Delhi / QUT). Paper: arXiv:2512.11898. Drone footage (150 m altitude, ~180 m of road) converted
to vehicle trajectories at an urban midblock location; heterogeneous, weakly lane-based traffic.

| Site | Zenodo record | File | Size |
|---|---|---|---|
| DEL2 | 17745348 | `Micropscopic Vehicle Trajectories.csv` (+ Readme.txt) | 495 MB |
| DEL3 | 17845856 | `MVT_DEL 3.csv` | 215 MB |
| DEL4 | 17948345 | `DEL_4.csv` | 34 MB |
| DEL5 | 19699751 | `DEL_5.csv` | 28 MB |
| NDA1, NDA2 | 19699810 | `NDA_1.csv`, `NDA_2.csv` | 33 + 37 MB |

Record ids are from the task brief and were all confirmed against the Zenodo API (licence `cc-by-4.0`).
All six files were downloaded and loaded with the unchanged Part 1 loader (`scripts/site_check.py`).

### How to cite the data (use this block in the app, the slides and any report)

> Ali, Yawar; Rao, K Ramachandra; Bhaskar, Ashish; Chatterjee, Niladri. *Microscopic Vehicle
> Trajectories from Heterogeneous and Area-Based Traffic.* Zenodo, records 17745348 (DEL2), 17845856
> (DEL3), 17948345 (DEL4), 19699751 (DEL5), 19699810 (NDA_1, NDA_2), each with DOI
> 10.5281/zenodo.<record>. Licence: CC BY 4.0. Associated paper: arXiv:2512.11898.

Title, authors and DOIs were checked against the Zenodo API with `--list` for DEL3 and DEL4; the record
years shown there were 2025. Before printing a year, confirm it for each record.

- **Licence:** CC BY 4.0. Reuse and redistribution are allowed with attribution.
- **Changes:** the data are processed by this project (resampled, filtered, conflicts derived), so every
  derived output must say "derived from" the dataset. `results/manifest.json` carries the same text in
  `data_citation`.
- **Exact titles, years and DOIs:** run `python scripts/download_data.py --list` to print the citation
  line for each record from the Zenodo API. Copy them from there rather than from memory.
- **Committed sample:** `data/sample/` holds a 120 s excerpt of NDA_1, rows unchanged, labelled
  "derived from NDA_1, CC BY 4.0, Ali et al.".

## Per-site load check (observed, default config)

| Site | Delimiter | Size / heading columns | Step (s) | Rows | Tracks in / kept / dropped < 1 s | Duration (s) | Load time, peak RAM |
|---|---|---|---|---|---|---|---|
| DEL2 | `;` | size + Angle (+ 7 gate/displacement columns, ignored) | 0.1001 | 3,511,482 | 9256 / 9248 / 8 | 3789.5 | 118 s, 1.5 GB |
| DEL3 | `;` | size + Angle (+ 7 gate/displacement columns, ignored) | 0.1001 | 1,501,737 | 8695 / 8672 / 23 | 3789.5 | 86 s |
| DEL4 | `,` | **none**: heading derived from motion, footprint from fallback | 0.1001 | 572,539 | 3108 / 3082 / 26 | 4011.5 | 14 s |
| DEL5 | `,` | **none**: heading derived from motion, footprint from fallback | 0.1001 | 467,290 | 2556 / 2502 / 54 | 4011.5 | 9 s, 0.3 GB |
| NDA1 | `;` | size + Angle | 0.099175 | 320,860 | 2797 / 2784 / 13 | 2479.8 | 6 s, 0.3 GB |
| NDA2 | `;` | size + Angle | 0.099175 | 363,227 | 2310 / 2250 / 60 | 2479.8 | 14 s |

Tracks kept per vehicle type:

| Site | two_wheeler | car | three_wheeler | medium | heavy | bus | bicycle | pedestrian |
|---|---|---|---|---|---|---|---|---|
| DEL2 | 3110 | 3820 | 1365 | 731 | 37 | 135 | 3 | 47 |
| DEL3 | 2634 | 3835 | 1194 | 777 | 83 | 149 | 0 | 0 |
| DEL4 | 1158 | 1364 | 362 | 118 | 32 | 23 | 21 | 4 |
| DEL5 | 1103 | 893 | 273 | 137 | 36 | 20 | 39 | 1 |
| NDA1 | 1080 | 1142 | 349 | 66 | 88 | 6 | 11 | 42 |
| NDA2 | 857 | 843 | 235 | 86 | 121 | 8 | 20 | 80 |

No format needed a loader change. DEL2 (495 MB) loads in one pass on an 8-core laptop with 6.3 GB RAM
(peak 1.5 GB), so no chunked loading was added; a machine with less than ~3 GB free would need it.
No teleports in any site. Suspected ID-switch pairs: DEL2 76, DEL3 12, DEL4 8, DEL5 4, NDA1 2, NDA2 10.

**Same-length recordings.** DEL2 and DEL3 both last 3789.5 s; DEL4 and DEL5 both 4011.5 s. In the
first 60 s they share no (t, x, y) points (DEL2/DEL3 cover different y ranges, -13..14 m and 16..48 m;
DEL4/DEL5 share 2 of ~10,000), so they are not copies, but they may be simultaneous parts of one
recording (e.g. two carriageways). Confirm with the authors before pooling them as independent sites.

## File formats differ between sites (observed)

| | NDA files, DEL2, DEL3 | DEL4, DEL5 |
|---|---|---|
| delimiter | `;` | `,` |
| size columns | yes (class constants) | **no** |
| heading | `Angle [rad]`, 0..2pi | **no** |
| Type text | leading space (` Motorcycle`) | leading space |
| sample step | 0.099175 s (NDA), 0.1001 s (DEL) | 0.1001 s |

The loader sniffs the delimiter (and a decimal comma), normalises headers (units stripped, case
folded), ignores unknown columns (DEL2/DEL3 gate, displacement and travelled-distance columns), and
treats `NA`, blank and `-` as missing. Required: Track ID, Type, x, y, Speed, Time. Optional: Track
Width/Length, Angle. Missing columns are never invented: heading is derived from motion and the
footprint comes from the documented per-class fallback.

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
