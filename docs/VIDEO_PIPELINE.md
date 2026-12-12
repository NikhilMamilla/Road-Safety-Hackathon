# Video to trajectories: design

Owner: Sathwik. Code: `src/nearmiss_video/` (a separate package that depends on `nearmiss`; the engine
is not modified). Results of the evaluation are in [VIDEO_EVALUATION.md](VIDEO_EVALUATION.md) once
measured; this page is the design and the reasons behind it.

## 1. Question

Judges ask "who deploys this, with what input?". The engine needs a tidy trajectory table. Today that
table comes from trajectories that the dataset authors extracted with commercial software (Data from
Sky). This pipeline produces the same table from raw top-down video with open components, and
measures how much worse it is, both as trajectories and as what the engine concludes from them.

## 2. What the input actually is (observed, not assumed)

| | Del2.mp4 | Del4.mp4 | NDA.mp4 |
|---|---|---|---|
| resolution | 1920 x 1080 | 1920 x 1080 | 1920 x 1080 |
| duration, frames | 18.25 s, 548 | 19.23 s, 493 | 18.18 s, 462 |
| frame gaps (min / median / max) | 16.6 / 33.3 / 50.1 ms | 16.5 / 33.3 / 56.2 ms | 16.7 / 33.4 / 63.8 ms |
| repeated frames | 3 | 5 | 21 |
| drift of the view (max corner shift) | 6.2 px | 6.1 px | 10.3 px |
| trajectory files covering the view | DEL2 + DEL3 | DEL4 + DEL5 | NDA_1 + NDA_2 |

Findings that shaped the design:

1. **The clips are screen recordings of a media player, not drone files.** A mouse cursor is visible in
   all three, and Del2 shows the player's control bar (file title `M2_Min63`, position 00:10:34 to
   00:10:52 of a 52:35 file). Consequences: the frame rate is variable (frame index / fps is wrong by
   up to ~30 ms), some frames repeat, the image has been rescaled from the original 4K-class footage,
   and screen-fixed overlays must be masked. Every frame therefore carries its decoder timestamp, and
   the overlay rectangles are listed in `nearmiss_video/clips.py`.
2. **Each clip shows both carriageways and service roads; each CSV covers one direction.** DEL2
   (y -17..15 m) and DEL3 (y 15..52 m) share one coordinate frame and meet at y ~ 15 m; NDA_1
   (y 40..81) and NDA_2 (y -10..40) meet at y = 40. They are the two directions of one recording,
   which answers the open question in DATA.md for these two pairs. DEL4 and DEL5 each start at y ~ 0,
   so their frames are separate and the pairing is not confirmed by coordinates. Service-road traffic is
   in no CSV, so detections there are outside the reference and are excluded by a region mask.
3. **Which part of the recording is shown is not documented.** The Zenodo record says only "sample
   video clips of the datasets being released"; the paper (arXiv:2512.11898, read on arxiv.org) does
   not describe them. The time offset is therefore found from the data (section 4).
4. **Scale.** 150 m altitude, about 180-200 m of road across 1920 px: about 10 px per metre. A
   motorcycle is about 20 x 8 px, a car about 45 x 20 px.
5. **Off-the-shelf detectors do not work on this view.** A COCO-trained Faster R-CNN (torchvision,
   ResNet-50 FPN v2) on a 1000 x 450 px Del4 crop with about 30 vehicles, at 1x, 2x and 3x upscaling:
   1 "car" and 5-7 "cell phone" boxes, i.e. 3 of ~30 vehicles found, mostly mislabelled. COCO has
   almost no nadir imagery.

## 3. Pipeline

```
video --(decode, true timestamps)--> frames
      --(stabilise to frame 0: ORB + RANSAC similarity, overlays masked)--> reference pixels
      --(detector: per-class centre heatmaps)--> points + class + score
      --(tracker: ByteTrack-style, constant-velocity Kalman in metres)--> tracks in metres
      --(dataset-format CSV --> nearmiss.io.load_tracks)--> tidy table, validated
      --> nearmiss engine (unchanged)
```

### 3.1 Stabilisation
Each frame is registered to frame 0 (not to the previous frame, so error does not accumulate) with
ORB features and a RANSAC similarity. Vehicles are moving outliers; overlays are masked because
screen-fixed pixels would pull the estimate towards "no motion". Measured: no failed registrations,
150-950 inliers per frame, maximum drift 6-10 px (0.6-1.0 m), rotation below 0.16 deg, scale change
below 0.4 %. Without it, positions would carry up to 1 m of slowly varying error.

### 3.2 Detection: a centre-point detector trained on pseudo-labels
- **Model.** A small CenterNet-style network: ResNet-18 backbone (torchvision, ImageNet weights) with
  a U-Net-style decoder to stride 2, one heatmap per vehicle class and a sub-pixel offset. It predicts
  where a vehicle's centre is and what class it is, not a box.
- **Why points, not boxes.** The engine never uses a measured box: footprints are per-class defaults
  (docs/DATA.md), so the only things the detector must get right are the centre and the class. On a
  nadir view at a fixed altitude, size is nearly constant per class, so box regression adds no
  information and is the hardest part to learn for 20 px objects. Stride 2 keeps a motorcycle at about
  10 x 4 output cells.
- **Training data.** No suitably licensed aerial vehicle detector exists for this (see section 6). The
  dataset's own trajectories, once aligned to the video (section 4), say where every vehicle in the
  reference carriageways is in every frame: those are the labels. The CSVs and the clips are both
  CC BY 4.0, so the model is CC BY 4.0-derived and needs only attribution. Pixels outside the
  reference carriageways (service roads, verges) are ignored in the loss, because unlabelled vehicles
  there would otherwise be taught as background.
- **Honest split.** Leave-one-clip-out: the model scored on Del4 never saw Del4 (trained on Del2 and
  NDA), and so on for each clip. Within-clip splits leak, because the same vehicles stay in view for
  most of an 18 s clip.
- **Augmentation for new flights.** The three flights differ in altitude (10.1-12.0 px/m), light and
  compression. With only +-10 % scale jitter, a model scored on a clip it had not seen was badly
  under-confident (on Del4, two-wheeler recall 0.30 at score 0.45, against 0.98 for a model that had
  seen Del4), so training now uses log-uniform scale jitter of 0.75-1.33, per-channel gain (white
  balance), saturation, exposure and occasional blur. The before/after numbers are in
  VIDEO_EVALUATION.md.
- **Operating threshold chosen on other clips.** The score above which a detection counts (and can
  start a track) is chosen per held-out clip as the value with the best two-wheeler F1 on the *other*
  clips, each scored by its own held-out model, so no clip's threshold is tuned on that clip. The
  shipped model uses the value that is best over all three.
- **No tiling needed.** At 1080p the whole frame fits in 4 GB of VRAM in half precision at stride 2, so
  SAHI-style slicing (which exists to stop 4K frames from being downscaled) would only add seams.
  Training uses 512 px crops. Frames are uploaded as 8-bit and normalised on the GPU.

### 3.3 Tracking
ByteTrack-style two-stage association (Zhang et al., 2022, implemented here, not imported): a
constant-velocity Kalman filter per track **in metres** (so gates are physical: a motorcycle cannot
move 3 m in 33 ms), high-score detections associated first, low-score detections then offered to the
remaining *confirmed* tracks (a new track must earn confirmation from high-score hits: otherwise road
texture on a verge, which gives dense low-score peaks, confirmed tracks born from one stray
high-score blip; measured on the saved detections at threshold 0.30, this removes 22 of 195 video
tracks and 11 % of the false positives on NDA, and raises Del4's MOTA from 0.69 to 0.72; most of NDA's
remaining false positives are detections above the threshold, see VIDEO_EVALUATION.md),
class-aware distance gates, and lost tracks kept for up to 1.5 s so a vehicle passing
under a tree or a sign keeps its id. Stationary vehicles are not a special case because the detector
sees them (unlike background subtraction). Variable frame gaps are handled by using the real dt.

### 3.4 Pixels to metres
- **Used for the evaluation:** a similarity transform (scale, rotation, translation, reflection) fitted
  to the published trajectories (section 4). Accuracy is reported as the residual between detected
  centres and reference positions, and the fit is cross-checked: DEL2 and DEL3 (and NDA_1 and NDA_2)
  share one frame, so two independent fits must agree.
- **A similarity plus image-space terms for camera tilt and lens.** The design first assumed a plain
  similarity ("nadir from 150 m, perspective is small") and planned to test it on the residual
  pattern. The test failed on Del4: reference positions fell short by up to about 10 m towards one
  edge of the frame, on both carriageways. A camera tilted even 2 degrees off vertical changes the
  scale by several per cent across this field of view, so the model is now a homography (similarity
  plus two perspective terms p1, p2) with one radial lens term k1, the image-space terms shared by all
  files of a clip because they belong to the camera, not to a file (section 4). On Del4 the fit came
  out as almost pure tilt (p1 = 0.11, k1 about 0); for a typical 80-85 degree lens (the lens is not documented) that is a tilt of about 6 degrees, a scale change of about 20 % from one edge to the other.
- **For a new deployment** there is no reference CSV. Options, in order of preference: surveyed ground
  control points (4+ points, e.g. lane-marking corners measured on site or from a georeferenced
  orthophoto); for a drone, altitude and camera field of view from the flight log (needs the exact
  camera model; not available for these clips); for CCTV, a 4-point homography from clicked points
  with known distances. See [DEPLOYMENT_PATH.md](DEPLOYMENT_PATH.md).

### 3.5 Output table
Tracks are written as a CSV in the dataset's own format (Track ID, Type, x, y, Speed, Time; no size or
Angle columns) and read back with the unchanged `nearmiss.io.load_tracks`. That gives: footprints
from the engine's class defaults (`footprint_fallback`, never per-vehicle sizes), heading derived from
motion by the engine's own routine, the 0.1 s grid, the quality report and `validate_tracks`. Speed
is the engine's Savitzky-Golay speed computed on the tracked positions.

## 4. Alignment of video to the published trajectories

Unknowns: the time offset (18 s inside a 41-67 min recording), the playback rate, and the
pixel-to-metre similarity. Found from the data in three steps (`nearmiss_video/align.py`):

1. **Moving blobs** (difference from the clip's median background on stabilised frames) give a
   detector-independent bootstrap.
2. **Coarse search in time-space.** Each moving vehicle draws a streak in an x-t image. For each
   candidate scale (7-14 px/m), x-flip and traffic direction, the video's x-t image is correlated with
   the whole recording's x-t image by FFT; the peak gives the time offset and the along-road offset
   together, and streak slopes (speeds) only line up at the correct scale.
3. **Translation vote over time, scale and reflection** (`vote_search`). The x-t peak is only
   approximate: in steady traffic a time error trades against an along-road shift and a scale change.
   Around it (+-6 s, +-20 % scale), every pair of a video point and a reference position at the same
   instant votes for the translation that would superimpose them; the placement that explains the most
   video points wins. When a clip's two direction files have **separate** metric frames (Del4: DEL4
   and DEL5), they still show one image, so one scale is imposed: the one that maximises the summed
   vote of both files. Opposite traffic trades time against scale in opposite directions, so the sum
   has one peak where each file alone has a ridge.
4. **Tilt, lens and aspect** (`fit_image_terms`). Two perspective terms, one radial term and one
   aspect term (a different scale across than along the frame) per clip, fitted by robust least
   squares (Huber) jointly with each file's similarity, re-pairing points at shrinking gates (6 m to
   1 m). The aspect term came out with different signs on different clips (table below), so it is an
   empirical correction, not one physical cause; without it, lateral errors reached about 1.5 m across
   Del2's carriageways. Shared-frame clips fit them on both directions at once, starting from the file
   with the clearer coarse peak, so a file with an ambiguous fit of its own cannot bias them.
5. **Refinement.** Mutual nearest neighbours between video points and reference positions at the
   matched instant, a robust (Huber-weighted) similarity fit with shrinking gates, then a fine search
   of the time offset (10 ms steps) and playback rate. Candidates are compared by a **truncated cost**
   (every video point pays its distance to the nearest reference position, capped at 1 m), not by the
   median residual of the matched pairs. The fit uses **shadow-free** blobs (pixels brighter than the
   road or of a different colour): blobs that include the cast shadow have centres pulled about 1 m
   towards the shadow.
6. **Checks reported with every alignment:** matched residual; **coverage** (share of reference
   vehicles inside the frame with a video point within 1 m; about one half when right, limited by the
   blob detector, which misses dark, queued and shaded vehicles); the runner-up of the vote more than
   1 s away; agreement of independent fits (time offset, scale) between the two files of a clip.

**A failure on the way, kept for the record.** The first Del4 fit selected the time offset by the
median residual of matched pairs. It settled where about 2 vehicles per frame matched: the median
residual (0.50 m) looked as good as on the other clips, but overlays put many reference vehicles on
empty road, the two files of the same image disagreed on scale (11.3 against 9.6 px/m) and coverage
was 13 % against about 50 % on the other clips. Following the two buses by eye and by colour
segmentation confirmed which carriageway is which file and a scale of about 10 px/m (the bus length
in pixels agrees). The vote, the shared scale and the truncated cost (steps 3 and 5) fixed the time;
the frame edges were still off by up to 10 m until the tilt terms (step 4) were added. A residual
table with a 3 m matching gate had made that error look like a 1-2.5 m wave, because pairs further
off are dropped: overlays across the full frame width are the check that showed it. The coverage
check (step 6) would have caught the first failure automatically. Final numbers for all six
files are in VIDEO_EVALUATION.md.

**Final alignments** (from `data/raw/video_work/<clip>/align_*.json`; a clip whose two files share a
frame is fitted once on both):

| Clip | Reference file(s) | Clip starts at (s of file) | Rate | px/m at centre | Tilt p1 / p2 | Lens k1 | Aspect | Median residual (m) | RMSE (m) | Matched points | Coverage within 1 m |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Del2 | DEL2+DEL3 | 634.63 | 1.0000 | 11.03 | +0.002 / -0.076 | -0.004 | +0.097 | 0.39 | 0.50 | 45,676 | 0.48 |
| Del4 | DEL4 | 1247.82 | 1.0000 | 10.14 | +0.111 / -0.106 | -0.009 | -0.198 | 0.20 | 0.34 | 6,135 | 0.64 |
| Del4 | DEL5 | 1247.80 | 1.0000 | 10.13 | +0.111 / -0.106 | -0.009 | -0.198 | 0.30 | 0.42 | 3,980 | 0.63 |
| NDA | NDA_1+NDA_2 | 934.83 | 0.9925 | 12.04 | +0.012 / -0.066 | -0.007 | +0.062 | 0.33 | 0.45 | 10,883 | 0.79 |

Independent checks: Del2's start (634.6 s) matches the media player's clock visible in the clip
(00:10:34 = 634 s); DEL4 and DEL5, fitted with separate similarities, agree on the start to 0.02 s
and on the scale to 0.2 %; NDA_1 and NDA_2 fitted separately agreed on the start to 0.2 s and on the
scale to 1 %. Median residuals binned along the frame (160-240 px bins) are within about 2 px
(0.2 m) in every bin after the fit; with a plain similarity they reached 5 px (Del2), 8 px (NDA) and
more than 26 px on Del4 (the binning uses a 3 m matching gate, which drops larger errors; overlays
showed up to about 100 px). Binned across the frame they are within about 2.5 px where most vehicles are, and up to
5 px (Del2) and 9 px (NDA, about 0.75 m) in the outermost bins, which hold service-road and roadside
points near the image edge. Residuals are against the
moving-blob points used for the fit, not against the detector: detector accuracy is in
VIDEO_EVALUATION.md.
## 5. Evaluation plan (all against the published trajectories, on the aligned clips)

- Detection precision and recall by vehicle type (two-wheelers separately), class-aware centre gates,
  inside the reference carriageways only.
- Tracking: share of reference tracks mostly tracked, ID switches per reference track, fragmentation.
- Position error (RMSE, m) and speed error (m/s) on matched points.
- **Engine agreement:** run the unchanged engine on (a) the reference tracks and (b) the video tracks
  for the same 18 s and region; compare conflicts found, hotspot top-3/top-10 overlap and Kendall tau.
  18 s is far too short for a meaningful hotspot ranking (the engine's own reliability analysis needs
  tens of minutes), so this is reported as what it is. To answer the real question, whether this level
  of error would preserve the ranking over a full recording, the measured error rates (missed
  detections, position noise, ID switches) are injected into the full-length reference trajectories
  and the engine is re-run. That is labelled a simulation calibrated on measured errors. Result
  (`docs/VIDEO_EVALUATION.md` section 5.2): hotspot cells within a site partly survive, but the
  per-1,000-two-wheelers rate does not. Noise inflates it, fragmentation deflates it, and the site
  ranking changes.
- Failure cases with frames in `docs/video_failure_cases/`.

## 6. Alternatives considered and rejected

| Option | Why not |
|---|---|
| Ultralytics YOLOv8/11 | AGPL-3.0: any network service using it must publish its source under AGPL, which is incompatible with the repository's MIT licence for a deployable service. |
| COCO-pretrained detectors as is (Faster R-CNN, RT-DETR, YOLOX) | Measured on Del4: 3 of ~30 vehicles found. Kept as a baseline, not as the detector. |
| Models trained on VisDrone, UAVDT or DOTA | The datasets' terms are academic/non-commercial; derived weights are not safe for a road-authority deployment. |
| SAHI-style tiled inference | Solves downscaling of 4K frames; these clips are 1080p and fit whole on the GPU at stride 2. |
| Background subtraction as the detector | Misses stationary and queued vehicles (DEL2 is congested for its first ~35 minutes, about 2 m/s, and the Del2 clip falls in that period); merges vehicles with their shadows. Used only for alignment. |
| Box detector with per-vehicle sizes | The engine uses class-default footprints by design; measured sizes would make video and CSV results incomparable. |
| Plain similarity calibration (the first design) | Rejected after testing: a drone camera a few degrees off vertical gives a scale change of several per cent or more across the frame; on Del4 this was up to 10 m at the edge. Tilt and lens terms are fitted instead (section 3.4). |
| Training and testing on the same clip | Leaks: the same vehicles are in view for most of each clip. Leave-one-clip-out instead. |

## 7. Licences
Recorded in [THIRD_PARTY.md](THIRD_PARTY.md).
