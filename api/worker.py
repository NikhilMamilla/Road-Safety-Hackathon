"""Analysis worker, run in its own process by api.jobs (so a timeout can kill it cleanly).

    python -m api.worker <input.csv> <out_dir> <site> <max_seconds>

Truncates the input to its first <max_seconds> of trajectory time, runs the unchanged engine (every
step except the slow sensitivity suite), validates every document against docs/schema and writes
<out_dir>/bundle.json.
"""

from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

import pandas as pd

REQUIRED = {"track id", "type", "x", "y", "speed", "time"}


def norm(h: str) -> str:
    h = h.lstrip("﻿")
    return re.sub(r"\s+", " ", re.sub(r"\[.*?\]", "", h)).strip().lower()


def sniff_sep(header_line: str) -> str:
    return ";" if header_line.count(";") > header_line.count(",") else ","


def truncate(src: Path, dst: Path, max_seconds: float) -> dict:
    """Keep rows within the first max_seconds of the file's own time column (format kept as is)."""
    with src.open(encoding="utf-8-sig", errors="strict") as fh:
        head = fh.readline()
    sep = sniff_sep(head)
    df = pd.read_csv(src, sep=sep, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    tcol = next(c for c in df.columns if norm(c) == "time")
    t = pd.to_numeric(df[tcol].str.replace(",", ".", regex=False).str.strip(), errors="coerce")
    keep = t <= t.min() + max_seconds
    df[keep].to_csv(dst, sep=sep, index=False)
    return {"rows_in": int(len(df)), "rows_kept": int(keep.sum()), "t_min": float(t.min()), "t_max": float(t.max())}


def run(src: Path, out: Path, site: str, max_seconds: float) -> dict:
    from nearmiss import export as X  # noqa: PLC0415
    from nearmiss.config import load_config  # noqa: PLC0415
    from nearmiss.io import load_tracks  # noqa: PLC0415
    from nearmiss_video.engine import run_engine  # noqa: PLC0415

    t0 = time.perf_counter()
    out.mkdir(parents=True, exist_ok=True)
    cut = out / "input_truncated.csv"
    trunc = truncate(src, cut, max_seconds)
    cfg = load_config()
    tracks = load_tracks(cut, cfg, site)
    run_engine(tracks, site, out, cfg)
    bundle = {}
    for name in (*X.SITE_FILES, "interventions"):
        p = out / site / f"{name}.json"
        if p.exists():
            bundle[name] = json.loads(p.read_text(encoding="utf-8"))
    meta = {"truncation": trunc, "runtime_s": round(time.perf_counter() - t0, 2)}
    (out / "bundle.json").write_text(json.dumps({"meta": meta, "bundle": bundle}), encoding="utf-8")
    return meta


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    src, out, site, max_s = Path(argv[0]), Path(argv[1]), argv[2], float(argv[3])
    try:
        print(json.dumps(run(src, out, site, max_s)))
        return 0
    except Exception as exc:  # noqa: BLE001 - reported to the job as a message
        (Path(out) / "error.txt").write_text(f"{type(exc).__name__}: {exc}", encoding="utf-8")
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
