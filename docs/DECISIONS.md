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
| 2026-12-11 | My tests live in `tests/video/` and `tests/api/` and skip when OpenCV, PyTorch or FastAPI are missing. | CI installs only `.[dev,io,plots]`; the CI change is requested in CHANGE_REQUESTS.md. |
