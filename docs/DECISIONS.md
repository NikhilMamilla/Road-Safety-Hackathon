# Decisions: video pipeline and API

One line per decision, newest last. Reasons are in VIDEO_PIPELINE.md where longer.

| Date | Decision | Why |
|---|---|---|
| 2026-12-11 | Each clip is evaluated against both direction files of its recording (Del2: DEL2+DEL3, Del4: DEL4+DEL5, NDA: NDA_1+NDA_2), each aligned separately. | Each CSV covers one carriageway; the clips show both. |
| 2026-12-11 | Frame times come from decoder timestamps, never index / fps. | The clips are variable-frame-rate screen recordings (16-64 ms gaps). |
| 2026-12-11 | Stabilise to frame 0, not frame-to-frame. | No accumulated drift; measured drift is 6-10 px. |
| 2026-12-11 | Time offset and calibration are found from the data (x-t correlation + robust similarity), not from the Del2 player clock. | The clock is available for one clip only and refers to a 52:35 file while DEL2 is 63:09 long; a data-driven method also works for the other two clips. The clock is used as an independent check. |
| 2026-12-11 | Detector: CenterNet-style centre points, ResNet-18, trained on pseudo-labels from the aligned CSVs, leave-one-clip-out. | Off-the-shelf COCO models find ~10 % of vehicles on this view; licence-safe aerial weights do not exist; the engine uses class-default footprints, so centres and classes are all it needs. |
| 2026-12-11 | No SAHI tiling. | 1080p frames fit on a 4 GB GPU whole at stride 2. |
| 2026-12-11 | Final calibration fit uses shadow-free blobs. | Shadowed blob centres were biased by about 1 m on Del4. |
| 2026-12-11 | Video tracks reach the engine through a dataset-format CSV and `nearmiss.io.load_tracks`. | Same footprints, heading derivation, resampling, quality report and validation as the CSV path; no engine change. |
| 2026-12-11 | My tests live in `tests/video/` and `tests/apitests/` (not `tests/api/`, which would shadow the `api` package) and skip when OpenCV, PyTorch or FastAPI are missing. | CI installs only `.[dev,io,plots]`; the CI change is requested in CHANGE_REQUESTS.md. |
| 2026-12-12 | Alignment candidates are compared by a truncated cost over all video points and found by translation voting, not by the median residual of matched pairs. | The matched median accepted a wrong Del4 fit in which about 2 vehicles per frame matched (see VIDEO_PIPELINE.md section 4). |
| 2026-12-12 | Two direction files with separate metric frames but one image (Del4) share one scale in the vote. | Each file alone has a time-scale ridge (DEL4: near-equal peaks at 9.8 and 11.0 px/m); opposite traffic tilts the ridges oppositely. |
| 2026-12-12 | Pixels to metres: similarity plus image-space terms (two tilt terms, one radial lens term, one aspect term), shared by all files of a clip. Replaces the plain similarity of 2026-12-11. | The plain similarity left errors of up to about 10 m at one edge of Del4 (tilt) and up to about 1.5 m across Del2's carriageways (aspect). After the fit, binned residuals are within about 0.2 m along the frame. The aspect term differs in sign between clips, so it is documented as an empirical correction. |
| 2026-12-12 | Every alignment reports reference coverage within 1 m. | A check that does not depend on how the fit was chosen; it separates the wrong Del4 fit (13 %) from correct ones (about 50 %). |
| 2026-12-12 | Repeated frames (screen-recorder repeats) are skipped by the CLI and the evaluation. | A repeat shows a stale picture under a new timestamp. Detected by < 0.2 % of pixels changing (measured: repeats <= 0.04 %, new frames >= 1 %). |
| 2026-12-12 | Training: 2,500 iterations of 8 crops, batches prepared in threads. | About 1,000 highly redundant frames; preparation and the GPU step each took about 0.35 s per batch and now overlap. |
| 2026-12-12 | Training augmentation: log-uniform scale 0.75-1.33 (was +-10 %), per-channel gain, saturation, occasional blur. | On a clip it had not seen, the first model was under-confident (Del4 two-wheeler recall 0.30 at score 0.45, against 0.98 for a model that had seen Del4). On the same 150 Del4 frames the new augmentation raises the best two-wheeler F1 from 0.81 to 0.91. |
| 2026-12-12 | Each held-out clip's score threshold is the best mean two-wheeler F1 on the other clips; the shipped model uses the best over all three. The same threshold starts and leads tracks. | A threshold fitted on the test clip would flatter the result; a fixed 0.45 was far from the best operating point on unseen flights. |
| 2026-12-12 | Low-score detections only extend confirmed tracks. | Road texture on NDA's shoulder gave dense low-score peaks that confirmed tracks born from one stray high-score detection. |
| 2026-12-12 | Fragmentation is reported as distinct video ids per reference vehicle, next to the id-switch count. | Two overlapping tracks alternating on one vehicle inflate the switch count at every alternation; the engine's per-two-wheeler rate depends on the number of distinct ids instead. |
| 2026-12-12 | A full-length simulation (published trajectories plus the measured video errors) complements the 18 s engine comparison. | 18 s holds too few events to compare hotspot rankings or site rates; the simulation is labelled as such everywhere. |
