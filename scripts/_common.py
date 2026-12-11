"""Shared by the validation scripts: load a site's tracks and its exported conflicts."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from nearmiss.config import load_config
from nearmiss.io import load_tracks
from nearmiss.pipeline import ROOT, find_csv


def site_data(site: str, results: Path, data_root: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    p = results / site / "conflicts.json"
    if not p.exists():
        raise SystemExit(f"{p} not found: run `python -m nearmiss.pipeline --site {site}` first")
    ev = pd.DataFrame(json.loads(p.read_text(encoding="utf-8"))["conflicts"])
    for c in ("ttc_min_s", "pet_s", "lateral_clearance_min_m", "gap_min_m"):
        ev[c] = ev[c].astype(float)  # null -> NaN; plots print "none"
    return load_tracks(find_csv(site, data_root), load_config(), site), ev


__all__ = ["ROOT", "site_data"]
