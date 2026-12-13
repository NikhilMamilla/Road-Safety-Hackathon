"""FastAPI service over the engine's JSON contract.

    uvicorn api.app:app --port 8000          # NEARMISS_RESULTS_DIR picks the results folder

Read endpoints serve the frozen files (validated against docs/schema) with ETags; POST /analyze runs
the engine on an uploaded trajectory CSV as a background job. See docs/API.md.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import tempfile
import time
import uuid
from collections import defaultdict, deque
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response

from api import __version__
from api import schemas as S
from api.jobs import JobManager, QueueFull
from api.settings import ROOT, Settings
from api.store import SITE_RE, NotFound, ResultsStore

log = logging.getLogger("api")
SEVERITY_ORDER = {"serious": 0, "moderate": 1, "minor": 2}
Severity = Literal["serious", "moderate", "minor"]
ConflictType = Literal["following", "side_by_side", "merging_diverging", "crossing", "opposing"]
REQUIRED_COLUMNS = {"track id", "type", "x", "y", "speed", "time"}


class JsonLogFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        base = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"),
            "level": record.levelname,
            "msg": record.getMessage(),
        }
        base.update(getattr(record, "extra_fields", {}))
        return json.dumps(base)


def _setup_logging(level: str) -> None:
    if not any(isinstance(h.formatter, JsonLogFormatter) for h in log.handlers):
        h = logging.StreamHandler()
        h.setFormatter(JsonLogFormatter())
        log.addHandler(h)
    log.setLevel(level)
    log.propagate = False


def _norm(h: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"\[.*?\]", "", h.lstrip("﻿"))).strip().lower()


def _contract_response(name_or_schema, description: str = "OK") -> dict:
    schema = S.contract(name_or_schema) if isinstance(name_or_schema, str) else name_or_schema
    return {200: {"description": description, "content": {"application/json": {"schema": S.openapi_schema(schema)}}}}


ERRORS = {404: {"description": "Not found"}, 422: {"description": "Invalid parameters"}}


def create_app(settings: Settings | None = None) -> FastAPI:
    s = settings or Settings()
    _setup_logging(s.log_level)
    store = ResultsStore(s.results_dir)
    jobs = JobManager(s)
    app = FastAPI(
        title="nearmiss API",
        version=__version__,
        description="Two-wheeler near-miss analytics: the engine's frozen JSON contract over HTTP, and on-demand "
        "analysis of uploaded trajectories. Results are surrogate safety measures, not crash predictions "
        "(see /methods).",
    )
    app.state.settings, app.state.store, app.state.jobs = s, store, jobs
    if s.cors_origins:
        app.add_middleware(
            CORSMiddleware, allow_origins=s.cors_origins, allow_methods=["GET", "POST"], allow_headers=["*"]
        )
    hits: dict[str, deque] = defaultdict(deque)

    @app.middleware("http")
    async def guard_and_log(request: Request, call_next):
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:16]
        t0 = time.perf_counter()
        client = request.client.host if request.client else "-"
        cl = request.headers.get("content-length")
        if cl and cl.isdigit() and int(cl) > s.max_upload_mb * 2**20 + 65536:
            resp = JSONResponse({"detail": f"request body larger than {s.max_upload_mb} MB"}, status_code=413)
        elif s.rate_limit_per_min > 0 and _limited(hits[client], s.rate_limit_per_min):
            resp = JSONResponse({"detail": "rate limit exceeded"}, status_code=429, headers={"Retry-After": "60"})
        else:
            resp = await call_next(request)
        resp.headers["X-Request-ID"] = rid
        log.info(
            "request",
            extra={
                "extra_fields": {
                    "request_id": rid,
                    "method": request.method,
                    "path": request.url.path,
                    "status": resp.status_code,
                    "ms": round(1000 * (time.perf_counter() - t0), 1),
                    "client": client,
                }
            },
        )
        return resp

    @app.exception_handler(NotFound)
    async def not_found(_: Request, exc: NotFound):
        return JSONResponse({"detail": str(exc)}, status_code=404)

    def cached(request: Request, body: bytes) -> Response:
        etag = '"' + hashlib.sha256(body).hexdigest()[:32] + '"'
        headers = {"ETag": etag, "Cache-Control": f"public, max-age={s.cache_max_age_s}"}
        if request.headers.get("if-none-match") == etag:
            return Response(status_code=304, headers=headers)
        return Response(body, media_type="application/json", headers=headers)

    def as_json(obj) -> bytes:
        return json.dumps(obj, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

    # ------------------------------------------------------------------------------- reads
    @app.get("/health", tags=["service"])
    def health():
        return {"status": "ok", "version": __version__, "n_sites": len(store.sites()), "jobs_pending": jobs.pending()}

    @app.get("/manifest", tags=["results"], responses={**_contract_response("manifest"), **ERRORS})
    def manifest(request: Request):
        return cached(request, store.top("manifest")[0])

    @app.get("/sites", tags=["results"], responses={**_contract_response("sites"), **ERRORS})
    def sites(request: Request):
        return cached(request, store.top("sites")[0])

    @app.get("/sites/{site}", tags=["results"], responses={**_contract_response("site"), **ERRORS})
    def site(request: Request, site: str):
        return cached(request, store.doc(site, "site")[0])

    @app.get(
        "/sites/{site}/conflicts", tags=["results"], responses={**_contract_response(S.conflicts_page()), **ERRORS}
    )
    def conflicts(
        request: Request,
        site: str,
        severity: Annotated[list[Severity] | None, Query()] = None,
        conflict_type: Annotated[list[ConflictType] | None, Query()] = None,
        two_wheeler_only: bool = False,
        t0: Annotated[float | None, Query(description="t_start >= t0 (s)")] = None,
        t1: Annotated[float | None, Query(description="t_start < t1 (s)")] = None,
        sort: Literal["t_start", "ttc_min_s", "severity"] = "t_start",
        order: Literal["asc", "desc"] = "asc",
        limit: Annotated[int, Query(ge=1)] = 100,
        offset: Annotated[int, Query(ge=0)] = 0,
    ):
        if limit > s.page_max:
            raise HTTPException(422, f"limit must be <= {s.page_max}")
        if t0 is not None and t1 is not None and t1 < t0:
            raise HTTPException(422, "t1 must be >= t0")
        _, doc = store.doc(site, "conflicts")
        rows = doc["conflicts"]
        if severity:
            rows = [r for r in rows if r["severity"] in severity]
        if conflict_type:
            rows = [r for r in rows if r["conflict_type"] in conflict_type]
        if two_wheeler_only:
            rows = [r for r in rows if r["involves_two_wheeler"]]
        if t0 is not None:
            rows = [r for r in rows if r["t_start"] >= t0]
        if t1 is not None:
            rows = [r for r in rows if r["t_start"] < t1]
        rev = order == "desc"

        def key(r):  # nulls (no TTC) always last; conflict_id makes the order total and stable
            if sort == "ttc_min_s":
                v = r["ttc_min_s"]
                return (v is None, (-v if rev else v) if v is not None else 0.0, r["conflict_id"])
            if sort == "severity":
                v = SEVERITY_ORDER[r["severity"]]
                return (False, -v if rev else v, r["conflict_id"])
            return (False, -r["t_start"] if rev else r["t_start"], r["conflict_id"])

        rows = sorted(rows, key=key)
        page = {
            "schema_version": doc["schema_version"],
            "site": site,
            "n_total": len(rows),
            "offset": offset,
            "limit": limit,
            "sort": f"{sort} {order}",
            "filters": {
                "severity": severity,
                "conflict_type": conflict_type,
                "two_wheeler_only": two_wheeler_only,
                "t0": t0,
                "t1": t1,
            },
            "conflicts": rows[offset : offset + limit],
        }
        return cached(request, as_json(page))

    @app.get("/sites/{site}/hotspots", tags=["results"], responses={**_contract_response("hotspots"), **ERRORS})
    def hotspots(request: Request, site: str):
        return cached(request, store.doc(site, "hotspots")[0])

    @app.get("/sites/{site}/tracks", tags=["results"], responses={**_contract_response("tracks"), **ERRORS})
    def tracks(
        request: Request,
        site: str,
        t0: float | None = None,
        t1: float | None = None,
        ids: Annotated[str | None, Query(description="comma-separated track ids, at most 500")] = None,
    ):
        if t0 is not None and t1 is not None and t1 < t0:
            raise HTTPException(422, "t1 must be >= t0")
        raw, doc = store.doc(site, "tracks")
        if t0 is None and t1 is None and ids is None:
            return cached(request, raw)
        want = None
        if ids is not None:
            try:
                want = {int(x) for x in ids.split(",") if x.strip()}
            except ValueError:
                raise HTTPException(422, "ids must be comma-separated integers") from None
            if len(want) > 500:
                raise HTTPException(422, "at most 500 ids")
        lo = float("-inf") if t0 is None else t0
        hi = float("inf") if t1 is None else t1
        out = []
        for tr in doc["tracks"]:
            if want is not None and tr["id"] not in want:
                continue
            pts = [p for p in tr["pts"] if lo <= p[0] <= hi]
            if pts:
                out.append({**tr, "pts": pts})
        return cached(request, as_json({**doc, "tracks": out}))

    @app.get("/sites/{site}/closepass", tags=["results"], responses={**_contract_response("closepass"), **ERRORS})
    def closepass(request: Request, site: str):
        return cached(request, store.doc(site, "closepass")[0])

    @app.get("/sites/{site}/quality", tags=["results"], responses={**_contract_response("quality"), **ERRORS})
    def quality(request: Request, site: str):
        return cached(request, store.doc(site, "quality")[0])

    @app.get("/sites/{site}/robustness", tags=["results"], responses={**_contract_response(S.robustness()), **ERRORS})
    def robustness(request: Request, site: str):
        sens = store.doc(site, "sensitivity")[1]
        rel = store.doc(site, "reliability")[1]
        return cached(request, as_json({"site": site, "sensitivity": sens, "reliability": rel}))

    @app.get(
        "/sites/{site}/interventions", tags=["results"], responses={**_contract_response("interventions"), **ERRORS}
    )
    def interventions(request: Request, site: str):
        return cached(request, store.doc(site, "interventions")[0])

    @app.get("/methods", tags=["service"])
    def methods(request: Request):
        return cached(request, as_json(_methods(store)))

    # -------------------------------------------------------------------------------- jobs
    @app.post("/analyze", tags=["analysis"], status_code=202, responses={413: {}, 422: {}, 429: {}})
    async def analyze(
        file: Annotated[UploadFile, File(description="trajectory CSV in the dataset format")],
        site: Annotated[str, Form(description="name for the result, [A-Za-z0-9_-]{1,64}")] = "upload",
    ):
        if not SITE_RE.match(site):
            raise HTTPException(422, "site must match [A-Za-z0-9_-]{1,64}")
        name = Path(file.filename or "").name
        if not name.lower().endswith((".csv", ".txt")):
            raise HTTPException(422, "upload a .csv file")
        limit = s.max_upload_mb * 2**20
        fd, tmp_name = tempfile.mkstemp(suffix=".csv", dir=jobs.dir)
        os.close(fd)  # reopened below; an open handle would lock the file on Windows and leak elsewhere
        tmp = Path(tmp_name)
        size, lines, first = 0, 0, b""
        try:
            with tmp.open("wb") as fh:
                while chunk := await file.read(1 << 20):
                    size += len(chunk)
                    if size > limit:
                        raise HTTPException(413, f"file larger than {s.max_upload_mb} MB")
                    if not first:
                        first = chunk[:4096]
                    lines += chunk.count(b"\n")
                    fh.write(chunk)
            _check_header(first)
            if lines - 1 > s.analyze_max_rows:
                raise HTTPException(422, f"file has more than {s.analyze_max_rows} rows")
            if lines < 2:
                raise HTTPException(422, "file has no data rows")
            job = jobs.submit(tmp, name, site)
        except QueueFull as exc:
            tmp.unlink(missing_ok=True)
            raise HTTPException(429, str(exc)) from None
        except HTTPException:
            tmp.unlink(missing_ok=True)
            raise
        return JSONResponse(job, status_code=202, headers={"Location": f"/jobs/{job['job_id']}"})

    @app.get("/jobs/{job_id}", tags=["analysis"], responses={**_contract_response(S.JOB), 404: {}})
    def job(job_id: str):
        j = jobs.get(job_id)
        if j is None:
            raise HTTPException(404, "unknown job")
        return j

    return app


def _check_header(first: bytes) -> None:
    try:
        head = first.decode("utf-8-sig").splitlines()[0]
    except (UnicodeDecodeError, IndexError):
        raise HTTPException(422, "file must be UTF-8 text with a header row") from None
    sep = ";" if head.count(";") > head.count(",") else ","
    cols = {_norm(c) for c in head.split(sep)}
    missing = REQUIRED_COLUMNS - cols
    if missing:
        raise HTTPException(422, f"missing required columns: {sorted(missing)} (dataset format, see docs/API.md)")


def _limited(q: deque, per_min: int) -> bool:
    now = time.monotonic()
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= per_min:
        return True
    q.append(now)
    return False


def _methods(store: ResultsStore) -> dict:
    """Definitions with the thresholds read from the engine's config, and the limitations page."""
    from nearmiss.config import load_config  # noqa: PLC0415

    cfg = load_config()
    sev, c = cfg.conflicts.severity, cfg.conflicts
    lim_path = ROOT / "docs" / "LIMITATIONS.md"
    limitations = []
    if lim_path.exists():
        text = lim_path.read_text(encoding="utf-8")
        for m in re.finditer(r"^\d+\.\s+\*\*(.+?)\*\*\s*(.*?)(?=^\d+\.\s|\Z)", text, re.M | re.S):
            limitations.append({"title": m.group(1).strip(), "text": re.sub(r"\s+", " ", m.group(2)).strip()})
    risk_def = None
    try:
        risk_def = store.top("sites")[1].get("risk_score_definition")
    except NotFound:
        pass
    return {
        "definitions": {
            "ttc": "Time to collision: time until two oriented vehicle footprints touch if both keep their current "
            f"velocity; searched up to {cfg.metrics.ttc_horizon_s} s.",
            "pet": "Post-encroachment time: time between one road user leaving a 0.5 m cell and the other entering it.",
            "drac": "Deceleration rate to avoid the crash (m/s^2) at the current closing speed and gap.",
            "lateral_clearance": "Minimum side gap between a passing two-wheeler and the vehicle it passes.",
            "severity": f"serious: TTC < {sev.serious_ttc_s} s or PET < {sev.serious_pet_s} s; moderate: TTC < "
            f"{sev.moderate_ttc_s} s or PET < {sev.moderate_pet_s} s; otherwise minor. Literature-style, not "
            "calibrated to Indian traffic.",
            "drac_threshold_ms2": c.drac_threshold_ms2,
            "close_pass_m": cfg.metrics.lateral.close_pass_lateral_m,
            "risk_score": risk_def,
            "footprints": "Per-class default vehicle sizes, not measured per vehicle.",
        },
        "headline": "Rankings of places and their stability, not absolute counts. No crash validation exists.",
        "limitations": limitations,
        "documents": ["docs/METRICS.md", "docs/METHODS.md", "docs/LIMITATIONS.md", "docs/VALIDATION.md"],
    }


app = create_app()
