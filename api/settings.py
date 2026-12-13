"""Settings from environment variables (see .env.example in api/). No secrets are needed."""

from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _int(name: str, default: int) -> int:
    v = os.environ.get(name, "").strip()
    return int(v) if v else default


def _list(name: str, default: str = "") -> list[str]:
    return [s.strip() for s in os.environ.get(name, default).split(",") if s.strip()]


@dataclass(frozen=True)
class Settings:
    results_dir: Path = field(
        default_factory=lambda: Path(os.environ.get("NEARMISS_RESULTS_DIR", ROOT / "data" / "sample" / "results"))
    )
    cors_origins: list[str] = field(default_factory=lambda: _list("API_CORS_ORIGINS"))
    max_upload_mb: int = field(default_factory=lambda: _int("API_MAX_UPLOAD_MB", 50))
    rate_limit_per_min: int = field(default_factory=lambda: _int("API_RATE_LIMIT_PER_MIN", 0))  # 0 = off
    analyze_max_seconds: int = field(default_factory=lambda: _int("API_ANALYZE_MAX_SECONDS", 300))
    analyze_max_rows: int = field(default_factory=lambda: _int("API_ANALYZE_MAX_ROWS", 1_000_000))
    analyze_timeout_s: int = field(default_factory=lambda: _int("API_ANALYZE_TIMEOUT_S", 300))
    max_concurrent_jobs: int = field(default_factory=lambda: _int("API_MAX_CONCURRENT_JOBS", 1))
    max_queued_jobs: int = field(default_factory=lambda: _int("API_MAX_QUEUED_JOBS", 4))
    max_kept_jobs: int = field(default_factory=lambda: _int("API_MAX_KEPT_JOBS", 20))
    jobs_dir: Path = field(
        default_factory=lambda: Path(os.environ.get("API_JOBS_DIR", Path(tempfile.gettempdir()) / "nearmiss_jobs"))
    )
    cache_max_age_s: int = field(default_factory=lambda: _int("API_CACHE_MAX_AGE_S", 300))
    page_max: int = field(default_factory=lambda: _int("API_PAGE_MAX", 1000))
    log_level: str = field(default_factory=lambda: os.environ.get("API_LOG_LEVEL", "INFO"))
