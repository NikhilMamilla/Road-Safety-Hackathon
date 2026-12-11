# nearmiss â€” two-wheeler near-miss analytics (Part 1: data foundation)

Road Safety Hackathon 2027 (IIT Madras CoERS / RBG Labs), theme 2: protecting two-wheeler riders.
Part 1 loads open UAV vehicle-trajectory data from Delhi/NCR and Noida into one clean, validated,
0.1 s-resampled table. Part 2 computes surrogate safety measures (2-D TTC, PET, DRAC, two-wheeler
lateral clearance) and turns them into one conflict event per pair encounter. Part 3 (analytics,
pipeline) builds on the events table. **Nothing here is validated against crashes.**

## Install

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e ".[dev]"                                 # Python 3.11+
```

## Get data (CC BY 4.0, from Zenodo)

```bash
python scripts/download_data.py --list      # sites and file sizes
python scripts/download_data.py DEL5        # 28 MB; also DEL4 34 MB, NDA1 33 MB, NDA2 37 MB, DEL3 215 MB, DEL2 495 MB
```

Resumable, size- and MD5-checked, writes `data/raw/<site>/`, prints licence and citation. See
[docs/DATA.md](docs/DATA.md) for what the files contain and how they differ.

## Use

```python
from nearmiss.io import load_tracks
tracks = load_tracks("data/raw/DEL5/DEL_5.csv")      # config defaults to config/default.yaml
print(tracks.attrs["site"])                          # site metadata, resample stats, quality report
```

or `python -m nearmiss.io data/raw/NDA1/NDA_1.csv` to print the metadata as JSON.

### The `tracks` table (the contract for Parts 2 and 3)

One row per track per timestep, sorted by `(track_id, t)`:

| column | type | meaning |
|---|---|---|
| `track_id` | int | track identifier within a site |
| `vtype` | str | `two_wheeler, car, three_wheeler, bus, heavy, medium, bicycle, pedestrian` |
| `w`, `l` | float, m | footprint width / length (**class defaults, not measured**) |
| `t` | float, s | multiple of 0.1, common to all tracks |
| `x`, `y` | float, m | local site coordinates (may be negative) |
| `speed_ms` | float, m/s | speed |
| `heading_rad` | float | direction of travel, counter-clockwise from +x, in [-pi, pi] |

`nearmiss.schema.validate_tracks(df)` enforces this. Site metadata (`site, duration_s, n_tracks,
counts_per_vtype, x_range, y_range`, plus `load`, `resample`, `quality`) is in `tracks.attrs["site"]`
and `nearmiss.io.site_metadata(tracks)`. Pandas keeps `attrs` through most operations but not when you
build a new frame; keep the metadata dict if you need it later.

### Modules

`io` (load, type map, heading), `resample` (0.1 s grid, no extrapolation, circular heading),
`geometry` (oriented rectangles, minimum distance, point-in-polygon), `schema` (validation),
`config` (typed `config/default.yaml`), `quality` (per-site data-quality report); Part 2:
`kinematics` (smoothed velocity, heading), `pairs` (candidate pairs), `metrics` (TTC, PET, DRAC,
lateral clearance), `conflicts` (events, CLI).

## Detect conflicts (Part 2)

```bash
pip install -e ".[dev,io]"     # io = pyarrow (parquet) + psutil (peak memory)
python -m nearmiss.conflicts --site DEL5 --data data/raw/DEL5 --out results/DEL5/events.parquet
```

Writes `events.parquet` and `events.csv` and prints events by severity and type, events per hour,
runtime and peak memory (DEL5: 2,871 events from 1.1 h of video in 72 s, 393 MB). In Python:
`nearmiss.conflicts.detect_conflicts(tracks, config)`. Definitions, assumptions, results and failure
modes are in [docs/METRICS.md](docs/METRICS.md). Every threshold is in `config/default.yaml`;
`Config.with_overrides({"metrics": {"footprint_scale": 1.2}})` gives a modified copy.

## Test

```bash
pytest -q
ruff check .
```

Fixtures in `tests/fixtures/` are tiny hand-made **synthetic** files, not real data.

## Honest limits

- Footprints are per-class defaults (and absent from DEL4/DEL5); distances to a vehicle edge are only as good as those boxes. Event counts are very sensitive to them (DEL5 serious events: 216 / 479 / 869 at footprint scale 0.8 / 1.0 / 1.2).
- Heading is the dataset's `Angle` where present; otherwise derived from motion (checked against the real `Angle` on NDA_1: median error 0.001 rad on moving vehicles), and is unreliable for near-stationary vehicles.
- Quality flags (ID switches, duplicates) are heuristics, not ground truth.
- Midblock sites in Delhi/NCR only; very few pedestrians. DEL5 is one-direction traffic, so it has no crossing conflicts.
- Thresholds (TTC 1.5/3 s, PET 1/2 s, DRAC 3.35 m/s², close pass 0.5 m) are literature-style or analyst choices, not calibrated to Indian traffic.

## Data credit

Ali, Rao, Bhaskar, Chatterjee, *Microscopic Vehicle Trajectories from Heterogeneous and Area-Based
Traffic*, Zenodo (CC BY 4.0); paper arXiv:2512.11898. Exact DOIs are printed by the download script.

Code: MIT, see [LICENSE](LICENSE).
