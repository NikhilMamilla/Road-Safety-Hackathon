# Change requests

## From the dashboard (Mukundh)

None of these change the schema. They are about what the release contains.

### 1. Include a counterfactual run in the results release

- **What:** run `python -m nearmiss.counterfactual` for at least one site and add
  `results/<site>/counterfactual.json` to the next release zip.
- **Why:** neither the release nor the sample has one, so the Counterfactual page can only show an
  empty state. The page already renders the file if it exists.
- **Schema:** unchanged (`docs/schema/counterfactual.schema.json`).
- **Needs a decision:** which site, zone and speed cap. The dashboard does not choose them.

### 2. Align the release commit id

- **What:** the release notes say the results were produced at commit `4485c5c`;
  `results/manifest.json` inside the zip says `d3debd6`.
- **Why:** judges may check reproducibility. Either note or regenerate.
- **Schema:** unchanged.

### 3. Optional: replay-ready fields

- **What:** per-event heading and 10 Hz positions for the top events.
- **Why:** replay uses 2 Hz `tracks.json`, so heading and the live values are browser estimates.
- **Proposed (only if wanted):** new file `replay.json`:
  `{conflict_id: {"a": [[t, x, y, speed_kmh, heading_rad]], "b": [...]}}`.

## From the video pipeline and API (Sathwik, branch feat/api-video)

Things my work needs in files I do not own. Each has what, why and the exact proposal. Kumar decides; I
have a workaround in place for each, so nothing is blocked.

### CR-1 CI: run the API and video tests
**What.** CI installs only `.[dev,io,plots]`, so `tests/apitests` and the OpenCV-based video tests skip.
**Why.** They should run on every pull request; the pure-numpy video tests already run.
**Proposal** (`.github/workflows/ci.yml`, after the existing install step):
```yaml
      - run: pip install -r api/requirements.txt opencv-python-headless
```
No GPU or PyTorch is needed: tests that need PyTorch skip when it is absent.

### CR-2 pyproject: optional extras for the API and the video pipeline
**What.** Add two extras so `pip install -e ".[api]"` / `".[video]"` work.
**Why.** Today the dependencies are listed in `api/requirements.txt` and in docs/VIDEO_PIPELINE.md.
**Proposal** (`[project.optional-dependencies]`):
```toml
api = ["fastapi>=0.115", "uvicorn>=0.30", "python-multipart>=0.0.9", "httpx>=0.27"]
video = ["opencv-python-headless>=4.9", "torch>=2.3", "torchvision>=0.18"]
```
and, so `api/` is importable under plain `pytest` without my `tests/apitests/conftest.py`:
```toml
[tool.pytest.ini_options]
pythonpath = ["."]
```

### CR-3 Root compose: an `api` service
**What.** Expose the API from the root `docker-compose.yml`.
**Why.** One `docker compose up api` for the jury demo.
**Workaround now.** `docker compose -f docker-compose.yml -f api/compose.yaml up api`.
**Proposal:** add the `api` service from `api/compose.yaml` (build context `.`, dockerfile
`api/Dockerfile`, `./results:/data/results:ro`, port 8000, read-only, tmpfs `/tmp`, user 1000).

### CR-4 Pipeline: run on any CSV
**What.** `python -m nearmiss.pipeline --csv PATH --name NAME` (and `run_site(..., csv=PATH)`).
**Why.** `run_site` only accepts the six named sites, so the video pipeline and the API's `/analyze`
cannot reuse it. `nearmiss_video/engine.py` repeats the same sequence of engine calls; with this option
it would shrink to one call and could not drift from the pipeline.
**Proposal.** In `run_site`, take an optional `csv: Path | None`; when given, skip `find_csv`. In
`main`, add `--csv` and `--name` (mutually exclusive with `--site/--all/--sample`).

### CR-5 Schema files for the API envelopes
**What.** Add `docs/schema/conflicts_page.schema.json`, `robustness.schema.json` and `job.schema.json`.
**Why.** Two endpoints return envelopes around contract files (pagination; sensitivity + reliability),
and `/jobs` has its own document. They are defined in `api/schemas.py`, validated in the tests and
published in OpenAPI, but they belong next to the other schemas. The contract files themselves are not
changed, so `schema_version` stays 1.0.0.
**Proposal.** Export them with `python -c "import json, api.schemas as S; ..."` (the dicts in
`api/schemas.py` are already JSON Schema 2020-12) and list them in SCHEMA.md under "API envelopes".

### CR-6 DATA.md / LIMITATIONS.md: DEL2+DEL3, DEL4+DEL5 and NDA_1+NDA_2 are one recording each
**What.** The open question in DATA.md ("may be simultaneous parts of one recording") is answered for
two pairs.
**Evidence.**
- DEL2 (y -17..15 m) and DEL3 (y 15..52 m) share one coordinate frame and meet at y ~ 15 m; NDA_1
  (y 40..81) and NDA_2 (y -10..40) meet at y = 40.
- The Del2 sample clip shows both carriageways at once. Aligning the clip to DEL3 alone gives a clock
  offset of 634.7 s; the media player visible in the clip reads 10:34 (634 s) at its first frame. Both
  directions are drawn correctly with that one offset and one transform (see VIDEO_EVALUATION.md).
- DEL4 and DEL5 have separate coordinate frames (each starts at y ~ 0), but the Del4 sample clip
  shows both carriageways, and aligning it to each file independently gives clip starts of 1247.82 s
  (DEL4) and 1247.80 s (DEL5) with scales within 0.2 %: the same recording, filmed at the same time.
**Why it matters.** The site ranking treats six sites; DEL2 and DEL3 (and NDA_1 and NDA_2, and DEL4
and DEL5) are the two directions of one road at the same time, not independent sites. The ranking table and the "only DEL2 and
DEL3 are clearly separate" sentence should say so.
**Proposal.** Replace the "Same-length recordings" paragraph in DATA.md with the evidence above, and
add to LIMITATIONS item 3: "DEL2/DEL3, DEL4/DEL5 and NDA_1/NDA_2 are the two directions of one
recording each."

### CR-7 Paper statistics: check the column alignment before quoting
Text extraction of arXiv:2512.11898 Table 2 places "11.22 km/h" next to the label DEL_3, but the DEL3
file's median speed is 9.5 m/s (34 km/h) and DEL2's is 3.7 m/s (13 km/h): in the extracted text the
labels follow their numbers, so the low-speed row is probably DEL_2. Check against the PDF before any
deck or README quotes per-site speeds from the paper.
