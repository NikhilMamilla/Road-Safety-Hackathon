# Video pipeline evaluation

What the video pipeline (docs/VIDEO_PIPELINE.md) gets right and wrong, measured against the published
trajectories on the three sample clips. Every number below comes from
`results/video_eval/<clip>/metrics.json` (not committed: `results/` stays out of git; rerun with the
commands in section 8). Simulated numbers are labelled **simulation**.

## 1. Set-up

- **Clips.** Del2 (548 frames, 18.2 s, congested), Del4 (493 frames, 19.2 s), NDA (462 frames,
  18.2 s), Zenodo 20276268. Repeated frames from the screen recording are skipped (3, 5 and 21).
- **Reference.** The published trajectories of the files each clip shows (Del2: DEL2+DEL3, Del4:
  DEL4+DEL5, NDA: NDA_1+NDA_2), mapped into the video with the alignment of VIDEO_PIPELINE.md
  section 4. Scored inside the area the reference files cover (their carriageways and, for NDA,
  footpaths); vehicles on roads no file covers are neither rewarded nor penalised.
- **Leave-one-clip-out.** Each clip is scored by a detector trained only on the other two clips.
- **Operating threshold, chosen on the other clips.** Each clip's score threshold is the one with the
  best mean two-wheeler F1 on the *other two* clips (each scored by its own held-out model), fixed
  before scoring. Result: Del2 0.35, Del4 0.30, NDA 0.15. The same threshold starts and leads tracks.
- **Matching.** A detection matches a reference vehicle if their centres are within a class gate (1.0 m
  for two-wheelers and three-wheelers, 1.5 m cars, 1.8 m medium, 2.5 m buses), Hungarian assignment
  per frame.
- **Hardware.** Laptop: NVIDIA RTX 3050 Ti Laptop GPU (4 GB), Intel i7-11800H, 16 GB RAM, Windows 11,
  PyTorch 2.14 (CUDA 12.6), half precision on the GPU.

## 2. Results (held-out, threshold chosen on the other clips)

| | Del2 | Del4 | NDA |
|---|---|---|---|
| Threshold (chosen on the other two clips) | 0.35 | 0.30 | 0.15 |
| Reference vehicle-frames | 95,313 | 15,737 | 13,730 |
| **Detection recall / precision** | 0.78 / 0.97 | 0.88 / 0.86 | 0.89 / **0.33** |
| **Two-wheeler recall / precision** | **0.39** / 0.97 | **0.90** / 0.91 | 0.95 / 0.27 |
| Recall: car / three-wheeler / bus | 0.94 / 0.82 / 0.75 | 0.99 / 0.81 / 0.20 | 0.84 / 0.96 / 0.98 |
| Class correct on matched detections | 0.90 | 0.94 | 0.81 |
| Centre error, median / RMSE | 0.31 / 0.42 m | 0.28 / 0.41 m | 0.36 / 0.49 m |
| MOTA | 0.81 | 0.72 | -0.82 |
| Mostly tracked / mostly lost | 78 % / 6 % | 90 % / 2 % | 75 % / 6 % |
| Fragments per reference vehicle | 1.55 | 1.27 | 1.95 |
| ID switches per reference vehicle | 5.3 | 5.0 | 9.2 |
| Position error of tracks, median / RMSE | 0.31 / 0.42 m | 0.28 / 0.42 m | 0.33 / 0.47 m |
| Speed error, median abs / RMSE | 0.17 / 1.0 m/s | 0.26 / 1.7 m/s | 0.47 / 4.6 m/s |
| Speed error, median relative (moving) | 4.2 % | 2.8 % | 5.9 % |

Reading it:

- **Del4 is the clip the pipeline handles as intended:** nine in ten two-wheelers found at 0.91
  precision, 90 % of reference vehicles mostly tracked, positions within about 0.3 m (median).
- **Del2 misses most two-wheelers in the queue.** Precision stays at 0.97, but two-wheeler recall is
  0.39: in the congested carriageway, motorcycles squeezed between cars are missed (failure case 1).
  The model scored on Del2 was trained on Del4 and NDA, which have no comparable queues; at the lowest
  threshold tried (0.15) its two-wheeler recall is still only 0.65.
- **NDA shows the threshold rule failing.** The threshold chosen on Del2 and Del4 (0.15) is far too low
  for the model scored on NDA: it fires on road texture and verges inside NDA's reference area
  (footpaths are included because NDA's files contain pedestrians), so precision is 0.33 and MOTA
  negative. At 0.45-0.55 the same detections give two-wheeler F1 0.84-0.85 (section 3). Each held-out
  model's scores are calibrated differently, so a threshold does not transfer between models; a pilot
  must set it on its own labelled sample (DEPLOYMENT_PATH.md, phase 1).
- **ID switches overstate fragmentation.** Two overlapping tracks alternating on one vehicle count as a
  switch at every alternation; the number of distinct ids per vehicle (1.27-1.95) is the figure that
  matters for counts.
- **Buses on Del4** are mostly missed (0.20): the two models that could score Del4 never saw its blue
  buses (Del2 and NDA buses look different). Buses are a small share of the vehicles.

### Secondary result: one fixed threshold (optimistic)

0.30 is the best mean two-wheeler F1 over all three clips' sweeps, so it was chosen with knowledge of
every clip, including the one being scored. It is reported to show what one sensible fixed setting
gives, not as a held-out result. `results/video_eval_fixed030/`:

| Threshold 0.30 for every clip | Del2 | Del4 | NDA |
|---|---|---|---|
| Detection recall / precision | 0.82 / 0.96 | 0.88 / 0.86 | 0.80 / 0.71 |
| Two-wheeler recall / precision | 0.45 / 0.96 | 0.90 / 0.91 | 0.93 / 0.59 |
| MOTA | 0.81 | 0.72 | -0.04 |
| Mostly tracked / mostly lost | 79 % / 5 % | 90 % / 2 % | 73 % / 8 % |
| Fragments per reference vehicle | 1.58 | 1.35 | 1.72 |
| Reference two-wheeler conflicts found | 91 % | 99 % | 75 % |
| Serious + moderate, reference / video | 170 / 551 | 10 / 65 | 12 / 344 |

Even at 0.30, NDA keeps many false detections (two-wheeler precision 0.59). Del4 at 0.30 is the same
setting as the main run; its tracking numbers differ slightly (fragments 1.35 against 1.27) because
cuDNN's kernel choice in half precision varies between runs and moves a few borderline scores across
the threshold. Differences of this size between reruns are noise.

## 3. Threshold sweeps (held-out models, no tracking)

Two-wheeler recall / precision by score threshold. These are threshold-free in the sense that every
operating point is shown.

| Threshold | Del2 | Del4 | NDA |
|---|---|---|---|
| 0.15 | 0.65 / 0.93 | 0.97 / 0.79 | 0.95 / 0.27 |
| 0.20 | 0.58 / 0.95 | 0.96 / 0.84 | 0.94 / 0.39 |
| 0.25 | 0.51 / 0.96 | 0.94 / 0.88 | 0.94 / 0.49 |
| 0.30 | 0.45 / 0.96 | 0.90 / 0.91 | 0.93 / 0.59 |
| 0.35 | 0.39 / 0.97 | 0.82 / 0.94 | 0.92 / 0.67 |
| 0.40 | 0.34 / 0.97 | 0.72 / 0.96 | 0.90 / 0.74 |
| 0.45 | 0.28 / 0.97 | 0.60 / 0.96 | 0.88 / 0.79 |
| 0.50 | 0.22 / 0.97 | 0.45 / 0.97 | 0.86 / 0.85 |
| 0.55 | 0.15 / 0.98 | 0.29 / 0.97 | 0.82 / 0.89 |
| 0.60 | 0.08 / 0.98 | 0.18 / 0.96 | 0.77 / 0.93 |

The best two-wheeler F1 per clip is at 0.15 or below (Del2, 0.76), 0.25 (Del4, 0.91) and 0.55 (NDA,
0.85).

## 4. What changed the detector: augmentation (before / after)

The first models were trained with +-10 % scale jitter only. On 150 Del4 frames, scored by a model
that never saw Del4, against a model that had (an upper bound, not a result):

| Model | Two-wheeler recall / precision at 0.30 | at 0.45 | Best two-wheeler F1 |
|---|---|---|---|
| Del4 held out, +-10 % scale | 0.74 / 0.83 | 0.30 / 0.94 | 0.81 |
| Del4 held out, scale 0.75-1.33 + colour + blur | 0.94 / 0.89 | 0.64 / 0.94 | 0.91 |
| Trained on Del4 too (upper bound) | 1.00 / 0.96 | 0.98 / 0.98 | - |

The gap to the upper bound is flight-to-flight change (scale, light, compression), not model capacity.

## 5. Downstream: what the errors do to the engine

### 5.1 On the clips (18 s, too short for rankings)

The engine run on the video tracks and on the reference tracks of the same 18-19 s:

| | Del2 | Del4 | NDA |
|---|---|---|---|
| Two-wheeler conflicts, reference / video | 942 / 1,091 | 295 / 441 | 57 / 1,447 |
| Reference two-wheeler conflicts found by the video (within 5 m, +-1 s) | 88 % | 98 % | 84 % |
| Serious + moderate, reference / video | 170 / 463 | 10 / 58 | 12 / 967 |
| Hotspot cells: top-10 overlap / Kendall tau | 0.1 / 0.36 | 0.6 / 0.48 | 0.0 / -0.19 |

Most real conflicts are found, but the video produces extra conflicts and, above all, overstates
severity (3x on Del2, 6x on Del4). NDA's numbers come from the false tracks of section 2.

### 5.2 Full length (simulation)

**Simulation, not a measurement on video.** `python -m nearmiss_video.simulate` takes each site's full
published trajectories (41-67 min) and injects the errors measured above for that site's clip:
position noise at the measured RMSE, the measured mostly-lost share and the measured fragments per
vehicle. The noise is correlated in time; its correlation time is calibrated per clip so that the
simulated median speed error matches the measured one (last column). False tracks are not injected,
so NDA's real behaviour (section 2) would be worse than shown here. Clean and perturbed tables take
the same path as video tracks. Three seeds per site; `results/video_sim/summary.json`. DEL2/DEL3,
DEL4/DEL5 and NDA_1/NDA_2 share their clip's error model.

| Site (errors from) | Corr. time | Two-wheelers, clean / sim | Two-wheeler conflicts per hour, clean / sim | Serious + moderate per 1,000 two-wheelers, clean / sim (3 seeds) | Hotspots top-10 / Kendall tau | Speed error sim / measured (m/s) |
|---|---|---|---|---|---|---|
| DEL2 (Del2) | 4 s | 3,107 / 6,273 | 41,399 / 8,813 | 8,793 / 1,065-1,209 | 0.40 / 0.31 | 0.19 / 0.17 |
| DEL3 (Del2) | 4 s | 2,634 / 3,843 | 9,338 / 5,437 | 1,615 / 1,145-1,165 | 0.73 / 0.64 | 0.19 / 0.17 |
| DEL4 (Del4) | 2 s | 1,158 / 1,651 | 2,873 / 2,189 | 1,193 / 1,130-1,201 | 0.57 / 0.60 | 0.26 / 0.25 |
| DEL5 (Del4) | 2 s | 1,103 / 1,600 | 2,576 / 1,619 | 897 / 824-900 | 0.57 / 0.55 | 0.26 / 0.25 |
| NDA_1 (NDA) | 0.5 s | 1,080 / 1,863 | 3,872 / 1,075 | 934 / 290-311 | 0.27 / 0.46 | 0.50 / 0.47 |
| NDA_2 (NDA) | 0.5 s | 857 / 2,055 | 3,795 / 459 | 1,170 / 107-124 | 0.40 / 0.32 | 0.50 / 0.47 |

Hotspot values are means over the three seeds. **Site ranking** on the headline rate: clean order
DEL2, DEL3, DEL4, NDA_2, NDA_1, DEL5. Across the three seeds the Kendall tau between clean and
simulated site orders is 0.60, 0.33 and 0.20, and the top site stays DEL2 in one seed of three
(DEL4 in the other two). The two NDA sites drop to the bottom in every seed.

**One error at a time** (seed 0, serious + moderate per 1,000 two-wheelers, clean value first):

| Site | Clean | Noise only | Fragmentation only | Lost tracks only |
|---|---|---|---|---|
| DEL2 | 8,793 | 26,669 | 500 | 8,294 |
| DEL4 | 1,193 | 4,408 | 314 | 1,175 |
| NDA_1 | 934 | 3,087 | 95 | 888 |

What this shows:

- **The two main errors push the headline rate in opposite directions, so the rate from video is
  not comparable with the rate from the published trajectories.** Position noise alone raises it
  3-3.7x: noisy positions and speeds make encounters look closer and faster, the same overstatement
  measured on the clips (section 5.1). Fragmentation alone lowers it 4-18x, for two reasons: every
  fragment counts as another two-wheeler in the denominator, and the engine's quality check flags a
  track that ends next to where another starts as a possible ID switch and drops it from pair
  analysis (`pairs.exclude_id_switch_tracks`), so conflicts are lost. That the combination lands near
  the clean value on DEL4/DEL5 is a cancellation, not accuracy.
- Lost tracks barely matter (rate within 6 %, hotspot top-10 0.9-1.0).
- **The rate is most fragile where the tracker fragments most.** NDA (1.95 fragments per vehicle)
  falls 3-10x and its sites move to the bottom of the ranking, which is why the site ranking changes.
- Hotspot cells within a site survive moderately (top-10 overlap 0.27-0.73); noise alone keeps
  more of the ordering (Kendall tau 0.66-0.88) than fragmentation alone (0.25-0.75).
- For a deployment this means: fix the tracker's fragmentation before comparing sites, or
  compare sites only when they are all measured from video with the same pipeline and settings, and
  do not compare video rates with rates from the published trajectories.

## 6. Failure cases (`docs/video_failure_cases/`)

Frames with the most missed reference vehicles per clip. Red ring: reference vehicle not matched
(class label next to it); green dot: detection at the clip's threshold.

1. **Del2, congested queue** (`Del2_t13.10s_missed53.jpg`, `Del2_t03.50s_missed49.jpg`,
   `Del2_t01.13s_missed47.jpg`): the misses are two-wheelers between cars in the stopped queue, often
   half hidden by a car roof or in its shadow, plus a few vehicles under the flyover shadow and trees
   at the edges. Every car in the queue is found. Training data with dense queues is the fix.
2. **Del4, frame edges** (`Del4_t02.00s_missed8.jpg`, `Del4_t08.10s_missed8.jpg`,
   `Del4_t11.52s_missed7.jpg`): vehicles cut by the left and right edges, a three-wheeler next to a
   car, and a medium vehicle detected about 2 m from its reference centre (a miss plus a false
   positive under the 1.8 m gate).
3. **NDA, threshold too low** (`NDA_t04.87s_missed8.jpg`, `NDA_t00.05s_missed7.jpg`,
   `NDA_t13.95s_missed7.jpg`): at 0.15, detections cover trees, verges and the textured shoulder. The
   real misses are vehicles under tree canopy (the carriageways pass under trees) and at the right
   edge, where reference and video positions differ by about 3-4 m along the road (edge of the
   reference's coverage or residual calibration error; not resolved).

## 7. Speed and memory

| Run | Device | Frames/s | Peak memory |
|---|---|---|---|
| Detector, 1080p, every frame (evaluation) | GPU | 10.1 (all three clips) | 470-662 MB VRAM |
| Evaluation `--fast` (frames >= 0.09 s apart) | GPU | 10.1 detector; detection pass (decode, detect, sweep) 31-59 s per clip, against 59-105 s | same |
| CLI `run.py`, every frame (decode, register, detect, track) | GPU | 4.9 (488 frames, 113 s wall clock) | 662 MB VRAM, 1.9 GB RAM |
| CLI `run.py --fast` | GPU | 4.9 (182 frames, 47 s) | 662 MB VRAM, 1.8 GB RAM |
| CLI `run.py --fast` | CPU | 0.48 (182 frames, 391 s) | 2.1 GB RAM |
| CLI `run.py`, every frame, first 5 s | CPU | 0.48 (127 frames, 275 s) | 2.1 GB RAM |

JPEG decoding of the extracted frames adds about 27 ms per frame. The forward pass (about 87 ms at
1088 x 1920) dominates; channels-last memory layout gave no gain on this GPU.

**Accuracy cost of `--fast`** (about 11 of 30 frames/s, thresholds re-chosen on the other clips):

| | Del2 normal / fast | Del4 normal / fast | NDA normal / fast |
|---|---|---|---|
| Two-wheeler recall | 0.39 / 0.39 | 0.90 / 0.83 (threshold 0.30 / 0.35) | 0.95 / 0.94 |
| MOTA | 0.81 / 0.81 | 0.72 / 0.75 | -0.82 / -0.75 |
| Fragments per vehicle | 1.55 / 1.33 | 1.27 / 1.16 | 1.95 / 1.33 |
| Speed error, median abs | 0.17 / 0.17 m/s | 0.26 / 0.24 m/s | 0.47 / 0.42 m/s |

At the same threshold the detections are the same; `--fast` mainly lowers fragmentation (fewer frames
in which two tracks can alternate) and halves the processing time. The Del4 recall difference comes
from the threshold the rule chose (0.35 instead of 0.30), not from the frame rate.

## 8. Reproduce

```bash
python -m nearmiss_video.labels                       # pseudo-labels (needs the CSVs and clips)
for c in Del4 Del2 NDA none; do python -m nearmiss_video.train --holdout $c; done
python -m nearmiss_video.evaluate                     # held-out, thresholds chosen on the other clips
python -m nearmiss_video.evaluate --fast
python -m nearmiss_video.evaluate --threshold 0.3 --out-root results/video_eval_fixed030
python -m nearmiss_video.simulate                     # full-length simulation (CPU, 1 h 43 min with the ablations)
```

## 9. Limits of this evaluation

- Three clips of 18-19 s from one region, daytime, dry: a small, correlated sample. The numbers say
  where the pipeline works and where it fails, not how it would do at a new site; that is what the
  pilot's phase 1 is for.
- The reference is itself an extraction (Data from Sky), not hand-labelled truth; its positions are
  treated as correct.
- Scoring depends on the alignment (VIDEO_PIPELINE.md section 4); its residual (median 0.2-0.4 m) is
  part of every position error above.
