# Third-party software and data

## Data

The UAV trajectory dataset is by Ali, Rao, Bhaskar and Chatterjee (arXiv 2512.11898), published on
Zenodo under CC BY 4.0. See [DATA.md](DATA.md) for record ids and the attribution text.

## Python packages

Licences are read from each package's installed metadata, at the versions pinned in
`constraints.txt`. Transitive dependencies are pinned there too.

| Package | Version | Licence | Used for |
|---|---|---|---|
| numpy | 2.4.6 | BSD-3-Clause (bundled parts 0BSD, MIT, Zlib, CC0-1.0) | arrays |
| pandas | 3.1.2 | BSD-3-Clause | tables |
| PyYAML | 6.0.4 | MIT | config |
| pydantic | 2.14.4 | MIT | config validation |
| scipy | 1.17.1 | BSD-3-Clause | statistics |
| jsonschema | 4.26.0 | MIT | output validation |
| pyarrow | 26.0.1 | Apache-2.0 | parquet cache |
| psutil | 7.2.2 | BSD-3-Clause | peak-memory report (`io` extra) |
| matplotlib | 3.11.2 | Matplotlib licence (PSF-based) | figures and event plots (`plots` extra) |
| pytest | 9.2.0 | MIT | tests (`dev` extra) |
| ruff | 0.17.7 | MIT | lint (`dev` extra) |

`scripts/label_tool.py` uses only the Python standard library.

## Dashboard and deck (npm and Python)

| Name | Version | Licence | Use |
|---|---|---|---|
| react, react-dom | 19.3.1 | MIT | Dashboard UI |
| react-router | 8.5.4 | MIT | Pages and URL state |
| @fontsource/inter, inter-tight, jetbrains-mono, instrument-serif | 5.3.1 | OFL-1.1 | Self-hosted fonts |
| vite, @vitejs/plugin-react | 8.4.2, 6.3.1 | MIT | Build |
| typescript | 7.0.2 | Apache-2.0 | Type checking |
| vitest, @testing-library/react, jsdom | 5.1.2, 16.3.3, 29.1.1 | MIT | Tests |
| @playwright/test | 1.66.0 | Apache-2.0 | Browser smoke test and screenshots |
| fflate | 0.8.4 | MIT | Unzip the results release in hosted builds |
| @types/react, @types/react-dom, @types/node | 19.3.3, 19.3.0, 26.6.12 | MIT | Types |
| python-pptx | 1.0.2 | MIT | Builds the pitch deck |

## Video pipeline and API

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
| FastAPI | 0.168.0 | MIT | HTTP service in `api/` |
| Starlette | 1.10.0 (FastAPI dependency) | BSD-3-Clause | ASGI framework under FastAPI |
| uvicorn | 0.56.0 | BSD-3-Clause | ASGI server for `api/` |
| python-multipart | 0.0.34 | Apache-2.0 | file uploads in `api/` |
| httpx | 0.29.0 | BSD-3-Clause | API test client and `api/loadtest.py` |
| email-validator | 2.4.0 | Unlicense (public domain) | pulled in by the API stack; the API tests skip without it |

### Data

| Name | Licence | Use |
|---|---|---|
| Sample video clips, Zenodo record 20276268 (Del2.mp4, Del4.mp4, NDA.mp4), Ali, Rao, Bhaskar, Chatterjee | CC BY 4.0 | input video; training and evaluation |
| Microscopic Vehicle Trajectories, Zenodo records 17745348, 17845856, 17948345, 19699751, 19699810 | CC BY 4.0 | reference trajectories; pseudo-labels for the detector |

The trained detector weights are derived from these CC BY 4.0 data and carry the same attribution
requirement. They are not committed (size); `python -m nearmiss_video.train` rebuilds them.

### Methods credited

- ByteTrack association logic: Y. Zhang et al., "ByteTrack: Multi-Object Tracking by Associating Every
  Detection Box", ECCV 2022. Re-implemented here; no code copied.
- CenterNet-style centre heatmaps: X. Zhou, D. Wang, P. Krähenbühl, "Objects as Points", 2019.
  Re-implemented here; no code copied.
- Umeyama similarity estimation: S. Umeyama, IEEE TPAMI 13(4), 1991.

### Rejected for licence reasons

- Ultralytics YOLO (AGPL-3.0).
- Weights trained on VisDrone, UAVDT or DOTA (non-commercial dataset terms).

Dataset reference: Ali, Rao, Bhaskar, Chatterjee, *Microscopic Vehicle Trajectories from Heterogeneous and
Area-Based Traffic*, Zenodo, arXiv:2512.11898, CC BY 4.0.
