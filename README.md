# nearmiss — two-wheeler near-miss analytics (Part 1: data foundation)

Road Safety Hackathon 2027 (IIT Madras CoERS / RBG Labs), theme 2: protecting two-wheeler riders.
This part loads open UAV vehicle-trajectory data from Delhi/NCR and Noida and produces one clean,
validated, 0.1 s-resampled table. Surrogate safety measures (Part 2) and analytics/pipeline (Part 3)
build on it. Nothing here estimates risk yet.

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
`config` (typed `config/default.yaml`), `quality` (per-site data-quality report).

## Test

```bash
pytest -q
ruff check .
```

Fixtures in `tests/fixtures/` are tiny hand-made **synthetic** files, not real data.

## Honest limits

- Footprints are per-class defaults (and absent from DEL files); distances to a vehicle edge are only as good as those boxes.
- Heading is the dataset's `Angle` where present; otherwise derived from motion (checked against the real `Angle` on NDA_1: median error 0.001 rad on moving vehicles), and is unreliable for near-stationary vehicles.
- Quality flags (ID switches, duplicates) are heuristics, not ground truth.
- Midblock sites in Delhi/NCR only; very few pedestrians.

## Data credit

Ali, Rao, Bhaskar, Chatterjee, *Microscopic Vehicle Trajectories from Heterogeneous and Area-Based
Traffic*, Zenodo (CC BY 4.0); paper arXiv:2512.11898. Exact DOIs are printed by the download script.

Code: MIT, see [LICENSE](LICENSE).
