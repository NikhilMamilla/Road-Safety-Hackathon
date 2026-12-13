"""Background analysis jobs: a bounded queue, one subprocess per job, hard timeout, old jobs pruned."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from api.settings import ROOT, Settings

JOB_RE = re.compile(r"^[0-9a-f]{32}$")


class QueueFull(RuntimeError):
    pass


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


class JobManager:
    def __init__(self, settings: Settings):
        self.s = settings
        self.dir = Path(settings.jobs_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.pool = ThreadPoolExecutor(max_workers=max(settings.max_concurrent_jobs, 1), thread_name_prefix="job")
        self.lock = threading.Lock()
        self.jobs: dict[str, dict] = {}

    def pending(self) -> int:
        with self.lock:
            return sum(j["status"] in ("queued", "running") for j in self.jobs.values())

    def submit(self, csv_bytes_path: Path, filename: str, site: str) -> dict:
        if self.pending() >= self.s.max_queued_jobs:
            raise QueueFull("too many analysis jobs queued; try again later")
        jid = uuid.uuid4().hex
        jdir = self.dir / jid
        jdir.mkdir()
        dst = jdir / "input.csv"
        shutil.move(str(csv_bytes_path), dst)
        job = {
            "job_id": jid,
            "status": "queued",
            "created_at": _now(),
            "finished_at": None,
            "site": site,
            "input": {
                "filename": filename,
                "bytes": dst.stat().st_size,
                "max_seconds": self.s.analyze_max_seconds,
                "timeout_s": self.s.analyze_timeout_s,
            },
            "error": None,
            "runtime_s": None,
            "result": None,
        }
        with self.lock:
            self.jobs[jid] = job
        self._prune()
        self.pool.submit(self._run, jid)
        return self.public(jid)

    def public(self, jid: str, with_result: bool = True) -> dict:
        with self.lock:
            job = dict(self.jobs[jid])
        if not with_result:
            job["result"] = None
        return job

    def get(self, jid: str) -> dict | None:
        if not JOB_RE.match(jid):
            return None
        with self.lock:
            if jid not in self.jobs:
                return None
        return self.public(jid)

    def _set(self, jid: str, **kw) -> None:
        with self.lock:
            self.jobs[jid].update(kw)

    def _run(self, jid: str) -> None:
        jdir = self.dir / jid
        self._set(jid, status="running")
        t0 = time.perf_counter()
        env = dict(os.environ)
        env["PYTHONPATH"] = os.pathsep.join([str(ROOT), str(ROOT / "src"), env.get("PYTHONPATH", "")])
        cmd = [
            sys.executable,
            "-m",
            "api.worker",
            str(jdir / "input.csv"),
            str(jdir / "out"),
            self.jobs[jid]["site"],
            str(self.s.analyze_max_seconds),
        ]
        try:
            proc = subprocess.run(  # noqa: S603 - fixed command, no shell, arguments we built
                cmd, cwd=ROOT, env=env, capture_output=True, text=True, timeout=self.s.analyze_timeout_s
            )
            if proc.returncode != 0:
                err = (
                    (jdir / "out" / "error.txt").read_text(encoding="utf-8")
                    if (jdir / "out" / "error.txt").exists()
                    else proc.stderr[-2000:]
                )
                self._set(jid, status="failed", error=err.strip() or "analysis failed")
            else:
                data = json.loads((jdir / "out" / "bundle.json").read_text(encoding="utf-8"))
                self._set(jid, status="done", result={**data["bundle"], "_meta": data["meta"]})
        except subprocess.TimeoutExpired:
            self._set(jid, status="failed", error=f"analysis exceeded {self.s.analyze_timeout_s} s and was stopped")
        except Exception as exc:  # noqa: BLE001
            self._set(jid, status="failed", error=f"{type(exc).__name__}: {exc}")
        finally:
            self._set(jid, finished_at=_now(), runtime_s=round(time.perf_counter() - t0, 2))

    def _prune(self) -> None:
        with self.lock:
            done = [j for j in self.jobs.values() if j["status"] in ("done", "failed")]
            done.sort(key=lambda j: j["created_at"])
            drop = done[: max(len(self.jobs) - self.s.max_kept_jobs, 0)]
            for j in drop:
                self.jobs.pop(j["job_id"], None)
        for j in drop:
            shutil.rmtree(self.dir / j["job_id"], ignore_errors=True)
