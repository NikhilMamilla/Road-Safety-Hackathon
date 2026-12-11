"""Rule table (config/interventions.yaml): observed pattern -> candidate measure.

Only rules whose every condition holds are output, each with the numbers that triggered it. A triggered
rule is a recommendation for a site visit, not a model-proven effect.
"""

from __future__ import annotations

import operator
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from nearmiss.closepass import passed_type
from nearmiss.exposure import SERIOUS_MODERATE
from nearmiss.hotspots import Grid

DEFAULT_RULES_PATH = Path(__file__).resolve().parents[2] / "config" / "interventions.yaml"
OPS = {">=": operator.ge, ">": operator.gt, "<=": operator.le, "<": operator.lt, "==": operator.eq}
HEAVY = ("bus", "heavy", "medium")
STATUS = "recommendation, not model-proven"


def load_rules(path: str | Path | None = None) -> list[dict]:
    with Path(path or DEFAULT_RULES_PATH).open(encoding="utf-8") as fh:
        rules = yaml.safe_load(fh)["rules"]
    for r in rules:
        missing = {"id", "trigger", "measure", "rationale", "reference", "status"} - set(r)
        if missing:
            raise ValueError(f"rule {r.get('id')}: missing {sorted(missing)}")
        if r["status"] != STATUS:
            raise ValueError(f"rule {r['id']}: status must be '{STATUS}'")
        for c in r["trigger"]:
            if c["op"] not in OPS:
                raise ValueError(f"rule {r['id']}: unknown op {c['op']}")
    return rules


def speed_diff_ms(events: pd.DataFrame, tracks: pd.DataFrame, dt: float) -> np.ndarray:
    """|speed_a - speed_b| at the event's reference time, from the tracks' speed_ms (NaN if not found)."""
    if len(events) == 0:
        return np.array([], float)
    key = tracks["track_id"].to_numpy(np.int64) * (1 << 32) + np.rint(tracks["t"].to_numpy() / dt).astype(np.int64)
    spd = pd.Series(tracks["speed_ms"].to_numpy(float), index=key)
    spd = spd[~spd.index.duplicated()]
    k = np.rint(events["t_at_ttc_min"].to_numpy(float) / dt).astype(np.int64)
    va = spd.reindex(events["a_id"].to_numpy(np.int64) * (1 << 32) + k).to_numpy()
    vb = spd.reindex(events["b_id"].to_numpy(np.int64) * (1 << 32) + k).to_numpy()
    return np.abs(va - vb)


def site_stats(events: pd.DataFrame, grid: Grid, close_pass_m: float) -> tuple[dict, dict]:
    """The metrics the rules refer to, plus the location (cell) behind the cell-based ones.

    Needs the events' `speed_diff_ms` column (see speed_diff_ms) for p85_speed_diff_kmh.
    """
    tw = events[events["involves_two_wheeler"].to_numpy(bool)]
    sev = tw["severity"].to_numpy(object)
    cell = grid.index(tw["x"], tw["y"])
    serious_cells = pd.Series(cell[sev == "serious"]).value_counts()
    n_serious = int((sev == "serious").sum())
    lat = tw["lateral_clearance_min_m"].to_numpy(float)
    close = lat < close_pass_m
    heavy = np.isin(passed_type(tw), HEAVY) & close
    cm = pd.Series(cell[tw["conflict_type"].isin(["crossing", "merging_diverging"]).to_numpy()]).value_counts()
    sm = np.isin(sev, SERIOUS_MODERATE)
    sd = tw["speed_diff_ms"].to_numpy(float)[sm] * 3.6 if "speed_diff_ms" in tw else np.array([])
    sd = sd[np.isfinite(sd)]
    ped = events["involves_pedestrian_or_bicycle"].to_numpy(bool) & events["severity"].isin(SERIOUS_MODERATE)

    def where(c) -> dict | None:
        if c is None:
            return None
        ix, iy = divmod(int(c), grid.ny)
        return {"ix": ix, "iy": iy, "x_min": grid.x0 + ix * grid.cell, "y_min": grid.y0 + iy * grid.cell}

    stats = {
        "n_serious_tw": n_serious,
        "top_cell_serious_share": float(serious_cells.iloc[0] / n_serious) if n_serious else 0.0,
        "n_close_pass_tw": int(close.sum()),
        "close_pass_heavy_share": float(heavy.sum() / close.sum()) if close.any() else 0.0,
        "max_cell_crossing_merging": int(cm.iloc[0]) if len(cm) else 0,
        "n_serious_moderate_tw": int(sm.sum()),
        "p85_speed_diff_kmh": float(np.percentile(sd, 85)) if sd.size else 0.0,
        "n_serious_moderate_ped_bicycle": int(ped.sum()),
    }
    locations = {
        "top_cell_serious_share": where(serious_cells.index[0] if len(serious_cells) else None),
        "max_cell_crossing_merging": where(cm.index[0] if len(cm) else None),
    }
    return stats, locations


def evaluate(rules: list[dict], stats: dict, locations: dict | None = None) -> list[dict]:
    """Rules whose every condition holds, with the evidence attached."""
    out = []
    for r in rules:
        conds = r["trigger"]
        unknown = [c["metric"] for c in conds if c["metric"] not in stats]
        if unknown:
            raise KeyError(f"rule {r['id']}: unknown metric(s) {unknown}; known: {sorted(stats)}")
        if all(OPS[c["op"]](stats[c["metric"]], c["value"]) for c in conds):
            loc = next((locations[c["metric"]] for c in conds if (locations or {}).get(c["metric"])), None)
            out.append(
                {
                    "id": r["id"],
                    "measure": " ".join(r["measure"].split()),
                    "rationale": " ".join(r["rationale"].split()),
                    "reference": r["reference"],
                    "status": r["status"],
                    "evidence": [
                        {"metric": c["metric"], "value": stats[c["metric"]], "op": c["op"], "threshold": c["value"]}
                        for c in conds
                    ],
                    "location": loc,
                }
            )
    return out
