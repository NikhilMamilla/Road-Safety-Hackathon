# Architecture

## Data flow

```mermaid
flowchart LR
    subgraph IN["Input"]
        Z["Zenodo CSVs<br/>DEL2-5, NDA_1-2<br/>scripts/download_data.py"]
        V["Future: CCTV / drone video<br/>detector + tracker + calibration"]
    end
    subgraph P1["Part 1: data foundation"]
        IO["io.load_site<br/>sniff format, map vtypes,<br/>heading from Angle or motion"]
        RS["resample<br/>common 0.1 s grid"]
        Q["quality<br/>teleports, ID switches,<br/>gaps, duplicates"]
        T[("tidy tracks table<br/>schema.validate_tracks")]
    end
    subgraph P2["Part 2: safety metrics"]
        K["kinematics<br/>Savitzky-Golay v, a, heading"]
        PR["pairs<br/>KD-tree within 25 m"]
        M["metrics<br/>2-D TTC, DRAC, PET,<br/>lateral clearance"]
        C["conflicts<br/>events, severity, type<br/>(600 s windows)"]
    end
    subgraph P3["Part 3: analytics and export"]
        E["exposure"]
        H["hotspots<br/>5 m grid + road profile"]
        CP["closepass"]
        RL["reliability<br/>block bootstrap"]
        SN["sensitivity<br/>re-detection under<br/>changed assumptions"]
        IV["interventions<br/>config/interventions.yaml"]
        X["export<br/>JSON Schema validated"]
    end
    J[("results/*.json<br/>frozen contract")]
    API["API (teammate)"]
    UI["Dashboard (teammate)"]

    Z --> IO
    V -. "same table" .-> T
    IO --> RS --> T
    IO --> Q --> T
    T --> K --> PR --> M --> C
    C --> E & H & CP & RL & IV
    T --> SN
    C --> SN
    E & H & CP & RL & SN & IV --> X --> J --> API --> UI
```

`nearmiss.pipeline` runs the steps in this order for each site: load (with quality), detect, exposure,
hotspots, closepass, interventions, reliability, sensitivity (optional), export. It writes timings and
peak memory to `results/<site>/run_log.json`.

## Module responsibilities

| Module | Responsibility | Main entry point |
|---|---|---|
| `io` | Reads a site CSV (two formats), maps vehicle types, derives heading where the file has none, records the footprint source | `load_tracks(path, cfg, site)` |
| `resample` | Puts every track on a common 0.1 s grid without extrapolating; interpolates heading on the circle | `resample_tracks` |
| `schema` | Defines and validates the tidy table (`track_id, vtype, w, l, t, x, y, speed_ms, heading_rad`) | `validate_tracks` |
| `quality` | Heuristic quality report: teleports, suspected ID switches, gaps, duplicates | `quality_report` |
| `config` | Typed config from `config/default.yaml`; `with_overrides` makes variants | `load_config` |
| `geometry` | Oriented rectangles, gaps between rectangles, nearest points | `rect_corners`, `nearest_points` |
| `kinematics` | Smoothed velocity and acceleration, and a heading held when the vehicle is stationary | `add_kinematics` |
| `pairs` | Candidate pairs within 25 m per timestep (KD-tree in time chunks), with exclusions counted | `generate_pairs` |
| `metrics` | Exact 2-D TTC between rectangles, DRAC, PET on a 0.5 m raster, lateral clearance | `ttc_2d`, `pet_from_rasters` |
| `conflicts` | Pair-timesteps to events, severity, conflict type, deterministic ids; time-windowed for memory | `detect_conflicts` |
| `exposure` | Two-wheeler counts, vehicle-hours, rates per hour and per 1,000 two-wheelers | `exposure` |
| `hotspots` | Grid cells with coverage-normalised scores and ranks; profile along the principal flow axis | `hotspot_cells`, `longitudinal_profile` |
| `closepass` | Distribution of two-wheeler minimum lateral clearance, broken down by vehicle passed, speed band and type | `closepass_profile` |
| `sensitivity` | Re-detection under changed footprints, smoothing, noise and thresholds; rank stability | `sensitivity` |
| `reliability` | Block bootstrap CIs, split-half reliability, minutes-needed curve | `reliability` |
| `interventions` | Numeric rule triggers, plus the evidence that made each rule fire | `site_stats`, `evaluate` |
| `counterfactual` | Stretch: speed cap in a zone, then re-detection (a first-order estimate) | `counterfactual` |
| `validation` | Failure-case selection, event plots, label sampling, precision and Cohen's kappa | `failure_cases`, `score_labels` |
| `export` | JSON builders, rounding and null handling, schema validation, manifest | `validate`, `write_json` |
| `pipeline` | CLI that orchestrates the steps, logging and error messages | `python -m nearmiss.pipeline` |

**Design rule:** every threshold lives in `config/default.yaml` or `config/interventions.yaml`. Every
output is validated against `docs/schema/` before it is written. The analytics modules are pure
functions of the events and tracks tables, so they work the same on any source that fills the tidy
table.

## Feeding the same table from CCTV or video (described, not built)

The engine starts at the tidy tracks table. Anything that produces that table can reuse Parts 2 and 3
unchanged. A fixed-camera deployment would need four stages:

1. **Detection.** An object detector finds each road user in every frame, as an image box and a class.
   The classes must map onto the eight vtypes; Indian classes such as auto-rickshaw, e-rickshaw and
   tempo need training data. *Error sources:*
   - Missed detections: small two-wheelers, occlusion by buses, night time, rain, glare.
   - Wrong classes.
   - Box jitter.
2. **Tracking.** A multi-object tracker links detections over time into tracks with stable ids.
   *Error sources:*
   - ID switches in dense, weaving traffic. These are the main cause of false conflicts; the quality
     report's `possible_id_switch` flag exists for this.
   - Fragmented tracks, which give short-track artefacts.
   - Merged ids for riders who travel side by side.
3. **Calibration to metres.** A homography from the image plane to the road plane, measured from at
   least four surveyed ground points (lane markings, kerbs), turns pixels into metres. A road-user
   position is the bottom centre of its box, not the box centre. *Error sources:*
   - Homography error, which grows with distance from the camera.
   - Lens distortion, unless corrected first.
   - Vehicle height: the visible bottom edge of a bus is not its ground contact point.
   - A non-planar road.
   - Camera shake.
   - A footprint taken from the image box, which mixes height and length when viewed obliquely.
4. **Resampling and validation.** Feed the result through `resample_tracks` and `validate_tracks`, then
   run the quality report unchanged.

**What changes downstream:**
- Position noise from video is typically larger than from 150 m nadir drone footage, so the
  sensitivity suite's noise variants become the main robustness check.
- `noise_sigma_m` should be raised to the measured calibration error.
- The footprint source becomes "estimated from detection", and its uncertainty should be propagated
  the way the footprint-scale sensitivity does here.

Before any of this is used for decisions, compare it against a short drone recording of the same site.
