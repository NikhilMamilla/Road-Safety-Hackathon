# Deployment path: from a drone flight to a ranked list of places

Who this is for: a road authority or traffic police unit deciding whether to pilot the engine, and the
engineers who would run it. Numbers marked **measured** come from runs in this repository
(`results/video_eval/*/metrics.json`, `run.json`); numbers marked **estimate** are planning figures
with the reasoning shown, not measurements.

## 1. What goes in, what comes out

| | |
|---|---|
| Input | Top-down (nadir) video of a road segment, 1080p or better, 25-30 fps, 20-60 minutes per site and time window. The pipeline was developed on 150 m altitude footage (about 10 px per metre). |
| Calibration | 4+ ground control points (pixel and metre coordinates, e.g. lane-marking corners measured on site or read from a georeferenced orthophoto), spread over the whole analysed area; they give a homography, which absorbs camera tilt. A single known distance (pixels per metre) is only safe for a camera that is exactly vertical: on the Del4 sample the camera tilt (about 6 degrees, estimated assuming a typical 80-85 degree lens) put the frame edge up to 10 m off. Format: `nearmiss_video/run.py` docstring. |
| Output | A trajectory table in the dataset's format, read by the engine's own loader; then the engine's conflict events, hotspot ranking, robustness tests and intervention recommendations (docs/SCHEMA.md), served by the API (docs/API.md). |

Commands:

```bash
python -m nearmiss_video.run --video site.mp4 --out out/site --calibration calib.json --device cuda --engine
uvicorn api.app:app            # serves out/... when RESULTS_DIR points there
```

## 2. Who runs it

- **Flight:** a drone operator contracted by the authority, or its own trained staff. Flights over
  Indian roads fall under the Drone Rules, 2021 (registration, remote pilot certificate, airspace zone
  check on the Digital Sky platform); the current rules must be checked before a pilot.
- **Processing:** one workstation with a consumer GPU, or a cloud GPU instance. No internet access is
  needed at processing time; the API runs in the provided container.
- **Use of results:** the road safety cell of the authority, who receive the top-3 places per site with
  their conflict types and the recommended (not model-proven) interventions.

## 3. Throughput and cost

Measured on the development laptop (NVIDIA RTX 3050 Ti Laptop GPU, 4 GB; Intel i7-11800H; 16 GB RAM):

| Mode | Frames/s processed (measured) | 1 hour of 30 fps video takes (derived) | Peak GPU memory (measured) | Peak RAM (measured) |
|---|---|---|---|---|
| GPU, every frame | 4.9 | about 6 h | 662 MB | 1.9 GB |
| GPU, `--fast` (10 frames per second of video) | 4.9 | about 2 h | 662 MB | 1.8 GB |
| CPU only, `--fast` | 0.48 | about 21 h | - | 2.1 GB |
| CPU only, every frame | 0.48 | about 62 h | - | 2.1 GB |

Measured with `python -m nearmiss_video.run --clip Del4` on the 19 s Del4 sample (every frame: 488
frames in 113 s wall clock, of which detection 59 s and frame registration 36 s; `--fast`: 182
frames in 47 s). "1 hour takes" is 108,000 frames (every frame) or 36,000 frames (`--fast`) divided by
the measured rate. The laptop GPU is the slow part of this set-up: **estimate**, a current desktop or
cloud GPU with several times its throughput would bring `--fast` close to real time; frame
registration (about 70 ms per frame on the CPU at full rate) would then dominate and can run at lower
resolution or on every second frame.

The engine needs positions every 0.1 s, so `--fast` is the production setting; its accuracy cost
(small: section 7 of VIDEO_EVALUATION.md) is measured, not assumed. Storage: the published trajectory CSVs
are 27-36 MB per recording for DEL4, DEL5, NDA_1 and NDA_2, and 205 MB (DEL3) and 472 MB (DEL2, with
long congested periods) for the busier road (measured file sizes); raw video is the large item and need not be kept after processing.

## 4. Privacy

At 150 m and about 10 px per metre, a number plate (about 0.5 x 0.1 m) covers about 5 x 1 pixels and a
face less than one pixel: individuals and vehicles cannot be identified from the footage. The pipeline
keeps only anonymous track ids, classes and positions. Raw video can be deleted after processing.

## 5. Pilot plan (estimate of effort, to be agreed with the authority)

| Phase | What | Output | Effort (estimate) |
|---|---|---|---|
| 0. Site check | Pick 3-5 midblock sites with two-wheeler complaints or crash history; check airspace; survey 4-6 control points per site. | Calibration files | 1 day per site |
| 1. Local validation | One flight per site; hand-label two minutes of each video (centre and class of every vehicle, every 0.5 s) and score the detector on it, exactly as in VIDEO_EVALUATION.md. | Detection recall and precision at the pilot's own sites | 1 person-day per site |
| 2. Retrain if needed | If two-wheeler recall is below the evaluation's, add the hand labels to training (`nearmiss_video/train.py`). | Site-adapted model | 1-2 days |
| 3. Measurement | Two flights per site (peak and off-peak), 30-60 min each. | Engine results per site | Processing as in section 3 |
| 4. Review | Compare the top-3 places with police crash records and a site visit. This is the first check of the engine against crashes; until then results are proactive indicators, not crash predictions. | Go / no-go for a wider rollout | 1-2 weeks |
| 5. Before and after | After an intervention, fly again at the same times of day and compare conflict rates with the engine's robustness tests. | Observed change in conflicts (not crashes) | Repeat phase 3 |

## 6. Limits a pilot must know

- **The detector was trained on three 18-second clips** from Delhi/NCR, daytime, dry, one altitude.
  Training augments scale over 0.75-1.33 (about 8-16 px/m) and colour, but night, rain, heavy compression, roads not running across
  the frame, and other road layouts are untested: phase 1 exists to measure this before results are
  used.
- **Measured error rates and failure cases** are in VIDEO_EVALUATION.md and `docs/video_failure_cases/`.
  Occlusion under trees and flyovers, and dense queues, are the main sources of missed vehicles.
- **Calibration error goes straight into gaps and speeds.** A 1 % scale error is a 1 % speed error.
  Control points should cover the whole analysed area.
- **Midblock only so far.** The engine's conflict types include crossing and merging, but junctions
  were not part of the recordings used.
- **Oblique CCTV** needs a homography calibration (supported by `--calibration` with 4+ points) and has
  occlusion between vehicles that a nadir view does not; not evaluated here.
