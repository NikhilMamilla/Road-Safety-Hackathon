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

`python -m api.loadtest` cycles through the read endpoints the dashboard calls (health, sites, site,
hotspots, two conflict queries, a 30 s track window, close-pass), 20 s per run. Served data: the
engine's full output for DEL4 (`python -m nearmiss.pipeline --site DEL4`: 67 min, 3,082 tracks;
`conflicts.json` 2.9 MB and `tracks.json` 3.2 MB), so payloads and filtering are realistic, not the
small committed sample. Server and load generator ran on the same laptop (Intel i7-11800H, 8 cores,
Windows 11, Python 3.11, uvicorn without a proxy), so these are lower bounds for a dedicated server.

Single requests, no load (median of 10):

| Endpoint | Median latency | Response size |
|---|---|---|
| `/health`, `/sites`, `/sites/DEL4`, `/hotspots`, `/closepass` | 2.2-2.6 ms | 0.06-32 KB |
| `/conflicts?limit=100` | 7.7 ms | 54 KB |
| `/conflicts?severity=serious&two_wheeler_only=true&sort=ttc_min_s&limit=50` | 6.1 ms | 29 KB |
| `/tracks?t0=0&t1=30` | 13.0 ms | 24 KB |

Under load (no errors in any run):

| Server | Load generators x connections | Requests/s | Latency p50 / p95 / p99 |
|---|---|---|---|
| 1 worker (the container's default) | 1 x 16 | 111 | 84 / 428 / 696 ms |
| 1 worker | 1 x 64 | 92 | 522 / 1,886 / 3,016 ms |
| 1 worker | 4 x 16 | 229 | 288 / 430 / 500 ms |
| 4 workers | 1 x 16 | 115 | 77 / 405 / 677 ms |
| 4 workers | 4 x 16 | 366 | 94 / 530 / 820 ms |

Reading it: a single load generator saturates first (one Python process: 4 workers did not help it), so
the server's capacity shows only with four generators: about 230 requests/s for one worker and 370 for
four, on a laptop that was also running the generators. **Estimate:** a dashboard page makes a handful
of requests, so one worker should serve tens of people clicking through pages at the same time.

**Why one worker by default.** The `/analyze` job registry and the optional rate limiter live in the
process: with several workers, `GET /jobs/{id}` can reach a worker that does not know the job (404).
For read-heavy deployments, run read-only replicas with `--workers N` (uvicorn also reads
`WEB_CONCURRENCY`) behind a proxy and route `/analyze` and `/jobs` to a single instance.
