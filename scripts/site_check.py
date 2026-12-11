#!/usr/bin/env python
"""Load each downloaded site with the Part 1 loader and print one markdown row of facts per site.

python scripts/site_check.py DEL4 NDA2        # sites under data/raw/<site>/
"""

from __future__ import annotations

import json
import logging
import sys
import time
from pathlib import Path

from nearmiss.io import _norm_header, _sniff, load_tracks


def _peak_mb() -> float:
    try:
        import psutil

        info = psutil.Process().memory_info()
        return getattr(info, "peak_wset", info.rss) / 1e6
    except ImportError:
        return float("nan")


def check(site: str, root: Path = Path("data/raw")) -> dict:
    csv = next(p for p in sorted((root / site).glob("*.csv")))
    sep, _ = _sniff(csv)
    with csv.open(encoding="utf-8-sig") as fh:
        header = [h.strip() for h in fh.readline().rstrip("\r\n").split(sep)]
    t0 = time.perf_counter()
    tracks = load_tracks(csv, site=site)
    meta = tracks.attrs["site"]
    return {
        "site": site,
        "file": csv.name,
        "mb": round(csv.stat().st_size / 1e6, 1),
        "delimiter": sep,
        "columns": header,
        "known_columns": sorted({_norm_header(h) for h in header}),
        "rows_read": meta["load"]["rows_read"],
        "heading_source": meta["load"]["heading_source"],
        "tracks_in": meta["resample"]["n_tracks_in"],
        "tracks_kept": meta["n_tracks"],
        "dropped_short": meta["resample"]["dropped_short"],
        "step_s": meta["quality"]["sampling"]["nominal_dt_s"],
        "duration_s": meta["duration_s"],
        "counts_per_vtype": meta["counts_per_vtype"],
        "load_seconds": round(time.perf_counter() - t0, 1),
        "id_switch_pairs": meta["quality"]["id_switches"]["n_suspected_pairs"],
        "teleports": meta["quality"]["teleports"]["n_events"],
        "peak_memory_mb": round(_peak_mb()),
    }


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    for s in sys.argv[1:]:
        print(json.dumps(check(s)))
