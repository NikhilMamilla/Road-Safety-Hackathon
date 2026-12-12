# API service

A FastAPI service that serves the engine's frozen JSON contract and can run the engine on an uploaded
trajectory file. It is the deployable backend: a road authority's systems (or a dashboard) can pull
results from it over HTTP. The public dashboard does not need it; it reads static JSON.

Code: `api/`. Tests: `tests/apitests/`. Licences of what it adds: [THIRD_PARTY.md](THIRD_PARTY.md).

## Run

```bash
pip install -e . && pip install -r api/requirements.txt
uvicorn api.app:app --port 8000                       # serves data/sample/results by default
NEARMISS_RESULTS_DIR=results uvicorn api.app:app      # a full pipeline output instead
```

Interactive docs: http://127.0.0.1:8000/docs (OpenAPI at `/openapi.json`; response schemas are the files in
`docs/schema/`, so the contract has one source).

Docker (non-root, read-only filesystem, healthcheck on `/health`):

```bash
docker compose -f api/compose.yaml up --build api                       # sample results
RESULTS_DIR=../results docker compose -f api/compose.yaml up --build api  # real sites
```

Configuration is by environment variable only; every value is optional and none is secret. See
[`api/.env.example`](../api/.env.example).

## Endpoints

| Method and path | Returns | Schema |
|---|---|---|
| `GET /health` | status, version, number of sites, pending jobs | - |
| `GET /manifest` | `manifest.json` | `manifest` |
| `GET /sites` | `sites.json` (rates, risk score with CI, ranking statement) | `sites` |
| `GET /sites/{site}` | that site's row | `site` |
| `GET /sites/{site}/conflicts` | filtered, paginated conflicts | `conflicts_page` (items: `conflicts`) |
| `GET /sites/{site}/hotspots` | grid cells and profile | `hotspots` |
| `GET /sites/{site}/tracks?t0&t1&ids` | replay tracks, optionally cut to a time window and/or ids | `tracks` |
| `GET /sites/{site}/closepass` | lateral clearance profile | `closepass` |
| `GET /sites/{site}/quality` | data quality and coverage | `quality` |
| `GET /sites/{site}/robustness` | `{site, sensitivity, reliability}` | `robustness` |
| `GET /sites/{site}/interventions` | rules that fired, with evidence | `interventions` |
| `GET /methods` | definitions (thresholds read from the engine config) and the limitations page | - |
| `POST /analyze` | 202 + job; multipart `file` (CSV) and optional `site` name | `job` |
| `GET /jobs/{id}` | job status; when done, the full JSON bundle (one key per contract file) | `job` |

### Conflicts filters
`severity` (repeatable: serious, moderate, minor), `conflict_type` (repeatable), `two_wheeler_only`,
`t0`/`t1` (on `t_start`, `t0 <= t_start < t1`), `sort` = `t_start` | `ttc_min_s` | `severity`,
`order` = `asc` | `desc`, `limit` (1-1000), `offset`. The order is total and stable: ties are broken by
`conflict_id`, and a null TTC always sorts last.

### Upload format for `/analyze`
A CSV in the dataset's format: header with at least `Track ID`, `Type`, `x [m]`, `y [m]`,
`Speed [km/h]`, `Time [s]` (`;` or `,` separated; optional `Track Width`, `Track Length`, `Angle`). Types
as in the dataset (`Motorcycle`, `Car`, `Tuk-Tuk`, `Bus`, `Heavy Vehicle`, `Medium Vehicle`, `Bicycle`,
`Pedestrian`). The video pipeline writes exactly this format (`results/video_eval/<clip>/video_tracks.csv`).

Caps (environment): upload size (50 MB), rows (1,000,000), trajectory time analysed (first 300 s), wall
clock per job (300 s, then the worker process is killed), one job at a time and at most 4 queued (429
beyond). The engine runs in a separate process, so a slow or failing job never blocks the API.

## Errors and safety

- 404 for an unknown site or job. Site names are checked against the folders that actually hold a
  `site.json` before any path is built, so `..` and encoded traversal attempts cannot reach other files
  (tested). Job ids must be 32 hex characters.
- 422 for invalid parameters (unknown severity, `t1 < t0`, page too large, non-integer ids) and for
  uploads that are not UTF-8 CSV with the required columns.
- 413 for bodies above the upload limit (checked from `Content-Length` and again while streaming).
- 429 when the optional per-IP rate limit (`API_RATE_LIMIT_PER_MIN`) or the job queue is full. The
  limiter is in-process; behind several replicas use the proxy's limiter instead.
- CORS only for origins listed in `API_CORS_ORIGINS`.
- Every response carries `X-Request-ID`; every request is logged as one JSON line (method, path, status,
  duration, client).
- Static results carry an `ETag` and `Cache-Control: public, max-age=300`; `If-None-Match` gives 304.

## Tests

`pytest tests/apitests` (37 tests): every endpoint, every error above, the ETag round trip, CORS, the
rate limit, and a real `/analyze` job on the committed sample, with every response validated against
its JSON Schema. Load test numbers are in the next section.

## Load test (measured)

See the table filled from `python -m api.loadtest` below.
