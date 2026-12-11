# nearmiss: two-wheeler near-miss analytics

Road Safety Hackathon 2027 (IIT Madras CoERS / RBG Labs), theme 2: protecting two-wheeler riders.

The engine works on open UAV trajectories from Delhi/NCR and Noida (six sites). It:
- detects near-miss conflicts using 2-D TTC, PET, DRAC and two-wheeler lateral clearance;
- normalises them by exposure;
- maps hotspots and tests whether their ranking survives changed assumptions (sensitivity) and
  resampling (reliability);
- writes a frozen, schema-validated JSON contract for the API and dashboard.

**Nothing here is validated against crashes.** Vehicle boxes are class defaults, so absolute counts are
not a headline. The headline is the *ranking* of hotspots and sites, and how stable it is.

## Quick start (clean clone to results in 5 commands, no data download)

```bash
git clone https://github.com/NikhilMamilla/Road-Safety-Hackathon.git
cd Road-Safety-Hackathon
pip install -c constraints.txt -e ".[dev,io,plots]"  # Python 3.11+; a venv is recommended
python -m nearmiss.pipeline --sample --out results/sample   # committed 120 s NDA_1 excerpt -> JSON
pytest -q                                              # about 2 minutes; raw-data tests skip
```

The `--sample` run takes a few seconds and writes the full JSON contract to `results/sample/`. The same
files are already committed in [data/sample/results/](data/sample/results/). Real sites:

```bash
python scripts/download_data.py DEL5                   # or NDA1 NDA2 DEL4 DEL3 DEL2 (28-495 MB)
python -m nearmiss.pipeline --site DEL5                # -> results/DEL5/*.json, results/sites.json
python -m nearmiss.pipeline --all --with-robustness --keep-going   # all six sites + sensitivity suite (slow)
```

With Docker (no Python needed): `docker compose run --rm test` runs the tests, and
`docker compose --profile pipeline run --rm pipeline` runs the sample pipeline into `./results/sample`.
Other targets: `make setup test lint data sample pipeline robustness docker-build docker-test`.

## Results on the six sites

These come from `python -m nearmiss.pipeline --all --with-robustness` and are tabulated by
`scripts/results_tables.py`. Full tables are in [docs/VALIDATION.md](docs/VALIDATION.md).

| Site | min | two-wheeler events/h (95% CI) | serious+moderate per 1,000 two-wheelers (95% CI) | rank | hotspot ranking stable under | split-half ρ |
|---|---|---|---|---|---|---|
| DEL2 | 63 | 41,431 (35,148–48,454) | 8,782 (7,299–10,325) | 1 | 9 of 10 variants | 0.95 |
| DEL3 | 63 | 9,338 (8,611–10,239) | 1,614 (1,493–1,739) | 2 | 10 of 10 | 0.88 |
| DEL4 | 67 | 2,875 (2,569–3,245) | 1,193 (1,056–1,361) | 3–6 tied | 10 of 10 | 0.76 |
| NDA_2 | 41 | 3,830 (3,288–4,310) | 1,183 (998–1,391) | 3–6 tied | 10 of 10 | 0.68 |
| NDA_1 | 41 | 3,886 (3,414–4,428) | 938 (811–1,077) | 3–6 tied | 10 of 10 | 0.73 |
| DEL5 | 67 | 2,576 (2,189–2,970) | 897 (785–1,012) | 3–6 tied | 10 of 10 | 0.74 |

- **What holds:**
  - DEL2 and DEL3 are separable from the rest and from each other.
  - DEL4, NDA_2, NDA_1 and DEL5 form one chain of overlapping CIs. Treat them as tied.
  - Hotspot rankings survive 59 of 60 site × assumption variants, and every baseline top-3 cell stays
    in the top-10 under every variant.
- **What does not hold:**
  - Absolute counts. Serious events range from 0.42× to 2.96× baseline across variants.
  - DEL2's magnitude. It is 38% footprint-overlap events from packed queues, though it stays rank 1
    without them.
  - An exact top-10 order from about 40–60 min of video.

![site ranking](docs/figures/site_ranking.png)
![sensitivity](docs/figures/sensitivity.png)

More figures (per-site hotspot maps, road profiles, minutes-needed, pass clearance) are in
[docs/figures/](docs/figures/). They are drawn only from the JSON by `scripts/make_figures.py`.

## Outputs (the interface for the API and dashboard)

`results/<site>/` holds `site`, `conflicts`, `hotspots`, `tracks`, `closepass`, `sensitivity`,
`reliability`, `quality` and `interventions` (all `.json`). `results/` also holds `sites.json` and
`manifest.json`. Every file is validated against [docs/schema/](docs/schema/), and
[docs/SCHEMA.md](docs/SCHEMA.md) describes each field.

## Documentation

- [docs/SCHEMA.md](docs/SCHEMA.md): the JSON contract.
- [docs/METHODS.md](docs/METHODS.md): exposure, hotspots, close passes, sensitivity, reliability, risk
  score, interventions.
- [docs/METRICS.md](docs/METRICS.md): TTC, PET, DRAC, lateral clearance, event rules.
- [docs/VALIDATION.md](docs/VALIDATION.md): known-answer tests, sensitivity, reliability, failure
  cases, labelling.
- [docs/LIMITATIONS.md](docs/LIMITATIONS.md): what the numbers cannot tell you.
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): the data flow, plus how a CCTV/video deployment would
  feed the same table.
- [docs/DATA.md](docs/DATA.md): the sites, formats, quality and citation.

## Install

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -c constraints.txt -e ".[dev,io,plots]"   # Python 3.11+; pinned versions
```

`constraints.txt` pins the exact versions CI and the Docker image use. Drop `-c constraints.txt` to take
the newest versions allowed by `pyproject.toml`.

## Get data (CC BY 4.0, from Zenodo)

```bash
python scripts/download_data.py --list      # sites and file sizes
python scripts/download_data.py DEL5        # 28 MB; also DEL4 34 MB, NDA1 33 MB, NDA2 37 MB, DEL3 215 MB, DEL2 495 MB
```

Resumable, size- and MD5-checked, writes `data/raw/<site>/`, prints licence and citation. See
[docs/DATA.md](docs/DATA.md) for what the files contain and how they differ.

## Use the library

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
lateral clearance), `conflicts` (events, CLI); Part 3: `exposure`, `hotspots`, `closepass`,
`sensitivity`, `reliability`, `interventions`, `counterfactual` (stretch), `validation`, `export`,
`pipeline`. Responsibilities: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Detect conflicts only (Part 2 CLI)

```bash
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

## Honest limits (full list: [docs/LIMITATIONS.md](docs/LIMITATIONS.md))

- Footprints are per-class defaults (and absent from DEL4/DEL5); distances to a vehicle edge are only as good as those boxes. Event counts are very sensitive to them (DEL5 serious events: 216 / 479 / 869 at footprint scale 0.8 / 1.0 / 1.2).
- Heading is the dataset's `Angle` where present; otherwise derived from motion (checked against the real `Angle` on NDA_1: median error 0.001 rad on moving vehicles), and is unreliable for near-stationary vehicles.
- Quality flags (ID switches, duplicates) are heuristics, not ground truth.
- Midblock sites in Delhi/NCR only; very few pedestrians. DEL5 is one-direction traffic, so it has no crossing conflicts.
- Thresholds (TTC 1.5/3 s, PET 1/2 s, DRAC 3.35 m/s², close pass 0.5 m) are literature-style or analyst choices, not calibrated to Indian traffic.

## Data credit

Ali, Rao, Bhaskar, Chatterjee, *Microscopic Vehicle Trajectories from Heterogeneous and Area-Based
Traffic*, Zenodo (CC BY 4.0); paper arXiv:2512.11898. The citation block with record ids is in
[docs/DATA.md](docs/DATA.md); `python scripts/download_data.py --list` prints each record's DOI.
Every output here is derived from those data.

Code: MIT, see [LICENSE](LICENSE).
