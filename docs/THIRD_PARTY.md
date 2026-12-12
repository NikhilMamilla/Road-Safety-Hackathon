# Third-party components (video pipeline and API)

Only components added by `src/nearmiss_video/` and `api/` are listed; the engine's own dependencies
are in `pyproject.toml`. Versions are the ones the measurements were made with.

| Name | Version | Licence | Use |
|---|---|---|---|
| PyTorch (`torch`) | 2.14.1+cu126 | BSD-3-Clause | detector training and inference |
| torchvision | 0.29.1+cu126 | BSD-3-Clause | ResNet-18 backbone; COCO Faster R-CNN baseline only |
| ResNet-18 ImageNet weights (`ResNet18_Weights.IMAGENET1K_V1`) | torchvision 0.29 | BSD-3-Clause (torchvision); weights trained on ImageNet, whose terms restrict the images, not model use | backbone initialisation |
| Faster R-CNN ResNet-50 FPN v2 COCO weights | torchvision 0.29 | BSD-3-Clause (torchvision); trained on COCO (images under Flickr terms) | off-the-shelf baseline only, not shipped in the pipeline |
| OpenCV (`opencv-python-headless`) | 5.1.0.95 | Apache-2.0 | video decoding, ORB features, RANSAC, drawing |
| SciPy | (engine dependency) | BSD-3-Clause | FFT correlation, Hungarian assignment, filters |
| psutil | 7.2.2 (engine `io` extra) | BSD-3-Clause | peak RAM in `run.json`; optional, skipped if absent |
| FastAPI | 0.168.0 | MIT | HTTP service in `api/` |
| Starlette | 1.10.0 (FastAPI dependency) | BSD-3-Clause | ASGI framework under FastAPI |
| uvicorn | 0.56.0 | BSD-3-Clause | ASGI server for `api/` |
| python-multipart | 0.0.34 | Apache-2.0 | file uploads in `api/` |
| httpx | 0.29.0 | BSD-3-Clause | API test client and `api/loadtest.py` |

## Data

| Name | Licence | Use |
|---|---|---|
| Sample video clips, Zenodo record 20276268 (Del2.mp4, Del4.mp4, NDA.mp4), Ali, Rao, Bhaskar, Chatterjee | CC BY 4.0 | input video; training and evaluation |
| Microscopic Vehicle Trajectories, Zenodo records 17745348, 17845856, 17948345, 19699751, 19699810 | CC BY 4.0 | reference trajectories; pseudo-labels for the detector |

The trained detector weights are derived from these CC BY 4.0 data and carry the same attribution
requirement. They are not committed (size); `python -m nearmiss_video.train` rebuilds them.

## Methods credited

- ByteTrack association logic: Y. Zhang et al., "ByteTrack: Multi-Object Tracking by Associating Every
  Detection Box", ECCV 2022. Re-implemented here; no code copied.
- CenterNet-style centre heatmaps: X. Zhou, D. Wang, P. Krähenbühl, "Objects as Points", 2019.
  Re-implemented here; no code copied.
- Umeyama similarity estimation: S. Umeyama, IEEE TPAMI 13(4), 1991.

## Rejected for licence reasons

- Ultralytics YOLO (AGPL-3.0).
- Weights trained on VisDrone, UAVDT or DOTA (non-commercial dataset terms).
