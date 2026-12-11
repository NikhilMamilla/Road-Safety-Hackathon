"""The frozen JSON contract: results/<site>/*.json, results/sites.json and results/manifest.json.

Schemas: docs/schema/*.schema.json (see docs/SCHEMA.md). Every file carries `schema_version`. Infinity and
NaN are written as null so the files are valid JSON. Floats are rounded (4 decimals; tracks.json: 2) so
two runs on the same input give byte-identical files apart from manifest.generated_at.
"""

from __future__ import annotations

import hashlib
import json
import math
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from nearmiss import __version__
from nearmiss.config import Config

SCHEMA_VERSION = "1.0.0"
SCHEMA_DIR = Path(__file__).resolve().parents[2] / "docs" / "schema"
SITE_FILES = (
    "site",
    "conflicts",
    "hotspots",
    "tracks",
    "closepass",
    "sensitivity",
    "reliability",
    "quality",
    "interventions",
)
CONFLICT_FIELDS = [
    "conflict_id",
    "site",
    "t_start",
    "t_end",
    "a_id",
    "b_id",
    "a_type",
    "b_type",
    "involves_two_wheeler",
    "involves_pedestrian_or_bicycle",
    "ttc_min_s",
    "t_at_ttc_min",
    "pet_s",
    "drac_max_ms2",
    "lateral_clearance_min_m",
    "gap_min_m",
    "rel_speed_at_ttc_min_ms",
    "speed_diff_ms",
    "approach_angle_deg",
    "x",
    "y",
    "conflict_type",
    "severity",
    "severity_data_driven",
    "quality_flags",
]
DATA_LICENCE = "CC BY 4.0"
DATA_CITATION = (
    "Ali, Y., Rao, K. R., Bhaskar, A., Chatterjee, N. Microscopic Vehicle Trajectories from Heterogeneous and "
    "Area-Based Traffic. Zenodo (records 17745348, 17845856, 17948345, 19699751, 19699810), CC BY 4.0. "
    "Paper: arXiv:2512.11898. Derived outputs; exact DOIs: docs/DATA.md."
)
RISK_SCORE_DEFINITION = (
    "risk_score = serious + moderate events involving a two-wheeler per 1,000 two-wheeler tracks, "
    "with a 95% block-bootstrap interval (60 s blocks). It is a relative screening index for comparing sites "
    "under identical assumptions, NOT an absolute safety measure: it depends on class-default footprints "
    "(serious counts change up to 4x for +-20% box size), uncalibrated thresholds, and has not been validated "
    "against crashes."
)


def clean(obj, nd: int = 4):
    """JSON-safe copy: numpy -> python, NaN/inf -> None, floats rounded to `nd` decimals."""
    if isinstance(obj, dict):
        return {str(k): clean(v, nd) for k, v in obj.items()}
    if isinstance(obj, list | tuple | set | np.ndarray | pd.Index):
        return [clean(v, nd) for v in obj]
    if obj is None or obj is pd.NA:
        return None
    if isinstance(obj, bool | np.bool_):
        return bool(obj)
    if isinstance(obj, int | np.integer):
        return int(obj)
    if isinstance(obj, float | np.floating):
        f = float(obj)
        return round(f, nd) + 0.0 if math.isfinite(f) else None  # + 0.0 turns -0.0 into 0.0
    return obj


def write_json(path: Path, obj, nd: int = 4, compact: bool = False) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(
        clean(obj, nd),
        ensure_ascii=False,
        separators=(",", ":") if compact else None,
        indent=None if compact else 1,
        allow_nan=False,
    )
    path.write_text(text + "\n", encoding="utf-8", newline="\n")  # LF on every OS: byte-identical output
    return path.stat().st_size


def schema(name: str) -> dict:
    return json.loads((SCHEMA_DIR / f"{name}.schema.json").read_text(encoding="utf-8"))


def validate(name: str, obj) -> None:
    """Raise jsonschema.ValidationError if `obj` (already JSON-safe) breaks docs/schema/<name>.schema.json."""
    import jsonschema

    jsonschema.validate(obj, schema(name), cls=jsonschema.Draft202012Validator)


def config_hash(cfg: Config, rules: list | None = None) -> str:
    payload = cfg.model_dump_json() + json.dumps(rules or [], sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()[:16]


def git_commit() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=10,
            cwd=Path(__file__).resolve().parent,
        )
        return out.stdout.strip() if out.returncode == 0 else "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def _head(site: str) -> dict:
    return {"schema_version": SCHEMA_VERSION, "site": site}


def conflicts_doc(site: str, events: pd.DataFrame) -> dict:
    ev = events.copy()
    if "speed_diff_ms" not in ev:
        ev["speed_diff_ms"] = np.nan
    ev = ev[CONFLICT_FIELDS].astype({"quality_flags": object})
    ev["quality_flags"] = ev["quality_flags"].map(list)
    return {**_head(site), "n_conflicts": len(ev), "conflicts": ev.to_dict(orient="records")}


def hotspots_doc(site: str, cells: pd.DataFrame, grid, profile: pd.DataFrame, axis, cfg: Config) -> dict:
    hc = cfg.hotspots
    cols = [
        "ix",
        "iy",
        "x_min",
        "y_min",
        "n_events",
        "n_serious",
        "n_moderate",
        "n_close_pass",
        "score",
        "rank",
        "passes",
        "track_seconds",
        "score_per_100_passes",
        "rank_per_100_passes",
        "all_n_events",
        "all_score",
    ]
    pcols = [
        "s_start_m",
        "s_end_m",
        "n_events",
        "n_serious",
        "n_moderate",
        "n_close_pass",
        "score",
        "passes",
        "score_per_100_passes",
        "all_n_events",
    ]
    return {
        **_head(site),
        "population": "events involving a two-wheeler (headline); all_* = every event",
        "cell_m": grid.cell,
        "x_range": [grid.x0, grid.x0 + grid.nx * grid.cell],
        "y_range": [grid.y0, grid.y0 + grid.ny * grid.cell],
        "grid": {"x0": grid.x0, "y0": grid.y0, "nx": grid.nx, "ny": grid.ny},
        "weights": dict(hc.weights),
        "weights_note": "severity weights are analyst choices, not from literature",
        "min_passes": hc.min_passes,
        "cells": cells[cols].astype(object).where(cells[cols].notna(), None).to_dict(orient="records"),
        "axis": {"origin": list(axis.origin), "direction": list(axis.direction), "segment_m": hc.segment_m},
        "profile": profile[pcols].astype(object).where(profile[pcols].notna(), None).to_dict(orient="records"),
    }


def tracks_doc(site: str, tracks: pd.DataFrame, events: pd.DataFrame, cfg: Config) -> dict:
    """Tracks in any stored conflict plus a fixed-seed sample of others, sampled at cfg.export.tracks_hz."""
    ec, dt = cfg.export, cfg.resample.dt
    step = max(1, round(1 / (ec.tracks_hz * dt)))
    involved = set(events["a_id"].astype(int)) | set(events["b_id"].astype(int))
    ids = np.unique(tracks["track_id"].to_numpy())
    others = np.array(sorted(set(ids.tolist()) - involved), dtype=np.int64)
    rng = np.random.default_rng(ec.seed)
    pick = (
        set(rng.choice(others, size=min(ec.other_tracks, len(others)), replace=False).tolist())
        if len(others)
        else set()
    )
    keep = involved | pick
    k = np.rint(tracks["t"].to_numpy() / dt).astype(np.int64)
    tr = tracks[(k % step == 0) & tracks["track_id"].isin(keep).to_numpy()]
    out = []
    for tid, g in tr.groupby("track_id", sort=True):
        pts = np.column_stack([g["t"], g["x"], g["y"], g["speed_ms"] * 3.6]).round(ec.decimals)
        out.append(
            {
                "id": int(tid),
                "type": g["vtype"].iat[0],
                "w": float(g["w"].iat[0]),
                "l": float(g["l"].iat[0]),
                "in_conflict": int(tid) in involved,
                "pts": pts.tolist(),
            }
        )
    return {
        **_head(site),
        "dt_s": step * dt,
        "x_range": [float(tracks["x"].min()), float(tracks["x"].max())],
        "y_range": [float(tracks["y"].min()), float(tracks["y"].max())],
        "n_tracks_total": int(len(ids)),
        "n_tracks_in_conflicts": len(involved),
        "n_tracks_sampled_other": len(pick),
        "pts_fields": ["t_s", "x_m", "y_m", "speed_kmh"],
        "tracks": out,
    }


def quality_doc(site: str, tracks: pd.DataFrame, cfg: Config) -> dict:
    m = tracks.attrs.get("site", {})
    q, rs, ld = m.get("quality", {}), m.get("resample", {}), m.get("load", {})
    minutes = m.get("duration_s", float(tracks["t"].max() - tracks["t"].min())) / 60
    ids = q.get("id_switches", {})
    n_tracks = int(tracks["track_id"].nunique())
    flags = []
    if ld.get("heading_source") == "derived from motion":
        flags.append("heading_derived_from_motion")
    if "config" in m.get("footprint", {}).get("source", "config"):
        flags.append("footprints_from_config_defaults")
    if minutes < 60:
        flags.append("recording_under_60_min")
    if n_tracks and ids.get("n_tracks_involved", 0) / n_tracks > 0.01:
        flags.append("id_switch_suspects_over_1pct")
    if q.get("teleports", {}).get("n_events", 0) > 0:
        flags.append("teleports_present")
    return {
        **_head(site),
        "duration_s": m.get("duration_s"),
        "tracks_kept": n_tracks,
        "tracks_raw": q.get("n_tracks_raw"),
        "tracks_dropped_short": q.get("dropped_short", {}).get("n"),
        "rows_dropped_bad": ld.get("rows_dropped_bad"),
        "counts_by_vtype": m.get("counts_per_vtype", {}),
        "id_switch_suspects": {
            "n_suspected_pairs": ids.get("n_suspected_pairs"),
            "n_tracks_involved": ids.get("n_tracks_involved"),
        },
        "teleports": q.get("teleports", {}),
        "sampling_step_s": q.get("sampling", {}).get("nominal_dt_s"),
        "resample_dt_s": cfg.resample.dt,
        "heading_source": ld.get("heading_source"),
        "footprint_source": m.get("footprint", {}).get("source", "class default"),
        "coverage_statement": f"recording length {minutes:.1f} min, daytime/evening unknown; a single recording, "
        "so no day-to-day or time-of-day variation is captured",
        "data_quality_flags": flags,
        "resample": rs,
    }


def not_run(site: str, reason: str) -> dict:
    return {**_head(site), "status": "not_run", "reason": reason}


def site_row(site: str, exp: dict, rel: dict, quality: dict) -> dict:
    r = rel["rates"]["serious_moderate_per_1000_two_wheelers"]
    return {
        **_head(site),
        "duration_s": exp["duration_s"],
        "n_tracks": exp["n_tracks"],
        "n_two_wheelers": exp["n_two_wheelers"],
        "counts_by_vtype": exp["counts_by_vtype"],
        "vehicle_hours": exp["vehicle_hours"],
        "n_events": exp["n_events"],
        "n_events_all": exp["n_events_all"],
        "events_per_hour": exp["events_per_hour"],
        "events_per_hour_ci95": rel["rates"]["events_per_hour"]["ci95"],
        "serious_moderate_per_1000_two_wheelers": exp["serious_moderate_per_1000_two_wheelers"],
        "close_passes_per_1000_two_wheelers": exp["close_passes_per_1000_two_wheelers"],
        "risk_score": exp["serious_moderate_per_1000_two_wheelers"],
        "risk_score_ci95": r["ci95"],
        "risk_rank": None,
        "risk_rank_lower_ci": None,
        "data_quality_flags": quality["data_quality_flags"],
    }


def sites_doc(rows: list[dict]) -> dict:
    """Rank sites (1 = highest risk_score) on the point value and on the lower CI bound; check CI overlap."""
    rows = [{**r, "risk_rank": None, "risk_rank_lower_ci": None} for r in rows]
    scored = [r for r in rows if r["risk_score"] is not None]
    for key, rank_key in (("risk_score", "risk_rank"), ("lo", "risk_rank_lower_ci")):
        val = (lambda r: r["risk_score"]) if key == "risk_score" else (lambda r: r["risk_score_ci95"][0] or 0.0)
        for i, r in enumerate(sorted(scored, key=lambda r: (-val(r), r["site"])), 1):
            r[rank_key] = i
    order = sorted(scored, key=lambda r: r["risk_rank"])
    overlaps = [
        [a["site"], b["site"]]
        for i, a in enumerate(order)
        for b in order[i + 1 :]
        if a["risk_score_ci95"][0] is not None
        and b["risk_score_ci95"][1] is not None
        and a["risk_score_ci95"][0] <= b["risk_score_ci95"][1]
    ]
    adjacent = [
        [a["site"], b["site"]] for a, b in zip(order, order[1:], strict=False) if [a["site"], b["site"]] in overlaps
    ]
    same = [r["site"] for r in order] == [r["site"] for r in sorted(scored, key=lambda r: r["risk_rank_lower_ci"])]
    return {
        "schema_version": SCHEMA_VERSION,
        "risk_score_definition": RISK_SCORE_DEFINITION,
        "sites": sorted(rows, key=lambda r: r["site"]),
        "site_ranking": {
            "by_risk_score": [r["site"] for r in order],
            "by_lower_ci": [r["site"] for r in sorted(scored, key=lambda r: r["risk_rank_lower_ci"])],
            "same_order_on_lower_ci": same,
            "overlapping_ci_pairs": overlaps,
            "adjacent_overlapping_pairs": adjacent,
            "statement": (
                "Every adjacent pair of sites in the ranking has non-overlapping 95% intervals."
                if not adjacent
                else "The site ranking is NOT separable within the 95% intervals for: "
                + "; ".join(f"{a} vs {b}" for a, b in adjacent)
                + ". Treat those sites as tied."
            )
            if len(order) > 1
            else "Only one site: no ranking.",
        },
    }


def manifest_doc(sites: list[str], cfg_hash: str, files: dict, sample_note: str | None = None) -> dict:
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "git_commit": git_commit(),
        "config_hash": cfg_hash,
        "package_version": __version__,
        "sites": sorted(sites),
        "files": files,
        "data_licence": DATA_LICENCE,
        "data_citation": DATA_CITATION,
        "sample_note": sample_note,
        "disclaimer": "Surrogate safety measures from video trajectories; not validated against crashes. "
        "Counts depend on class-default vehicle footprints: compare rankings, not absolute numbers.",
    }
