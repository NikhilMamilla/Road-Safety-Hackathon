"""Run the unchanged nearmiss engine on a tidy table from any source and write the JSON contract.

`nearmiss.pipeline.run_site` only accepts the six named sites (it looks their CSV up itself). This is
the same sequence of the same engine functions, starting from a table instead of a site name, so
video-derived tracks produce exactly the files the API and dashboard already read.
(A `--csv` option on the pipeline would remove this copy; requested in docs/CHANGE_REQUESTS.md.)
"""

from __future__ import annotations

import time
from pathlib import Path

import pandas as pd

from nearmiss import export as X
from nearmiss.closepass import closepass_profile
from nearmiss.config import Config, load_config
from nearmiss.conflicts import detect_conflicts
from nearmiss.exposure import exposure
from nearmiss.hotspots import hotspot_cells, longitudinal_profile
from nearmiss.interventions import evaluate, load_rules, site_stats, speed_diff_ms
from nearmiss.reliability import reliability


def detect(tracks: pd.DataFrame, cfg: Config) -> pd.DataFrame:
    """Events over every vehicle pair, as the pipeline does (headline = two-wheeler subset)."""
    events = detect_conflicts(tracks, cfg.with_overrides({"pairs": {"all_pairs": True}}))
    events["speed_diff_ms"] = speed_diff_ms(events, tracks, cfg.resample.dt)
    return events


def run_engine(
    tracks: pd.DataFrame, site: str, out_root: Path, cfg: Config | None = None, rules: list[dict] | None = None
) -> dict:
    """All engine steps except the (slow, optional) sensitivity suite; writes out_root/<site>/*.json."""
    cfg = cfg or load_config()
    rules = load_rules() if rules is None else rules
    t0 = time.perf_counter()
    out = Path(out_root) / site
    dt = cfg.resample.dt
    events = detect(tracks, cfg)
    close_m = cfg.metrics.lateral.close_pass_lateral_m
    exp = exposure(tracks, events, close_m, dt)
    cells, grid = hotspot_cells(events, tracks, cfg.hotspots, close_m, dt)
    profile, axis = longitudinal_profile(events, tracks, cfg.hotspots, close_m)
    cp = closepass_profile(events, cfg.closepass)
    stats, loc = site_stats(events, grid, close_m)
    triggered = evaluate(rules, stats, loc)
    rel = reliability(events, tracks, cfg, grid)
    quality = X.quality_doc(site, tracks, cfg)
    row = X.site_row(site, exp, rel, quality)
    docs = {
        "site": row,
        "conflicts": X.conflicts_doc(site, events),
        "hotspots": X.hotspots_doc(site, cells, grid, profile, axis, cfg),
        "tracks": X.tracks_doc(site, tracks, events, cfg),
        "closepass": {**X._head(site), **cp},
        "sensitivity": X.not_run(site, "not run for video-derived tracks"),
        "reliability": {**X._head(site), "status": "computed", **rel},
        "quality": quality,
        "interventions": {
            **X._head(site),
            "status_note": "recommendation, not model-proven; references to be verified before citation",
            "n_rules_evaluated": len(rules),
            "stats": stats,
            "triggered": triggered,
        },
    }
    for name, doc in docs.items():
        safe = X.clean(doc, 2 if name == "tracks" else 4)
        X.validate(name, safe)
        X.write_json(out / f"{name}.json", doc, 2 if name == "tracks" else 4, compact=name in ("tracks", "conflicts"))
    return {"events": events, "cells": cells, "grid": grid, "exposure": exp, "runtime_s": time.perf_counter() - t0}
