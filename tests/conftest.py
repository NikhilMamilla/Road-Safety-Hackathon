from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from nearmiss.config import load_config

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="session")
def cfg():
    return load_config()


@pytest.fixture
def fixtures() -> Path:
    return FIXTURES


def make_raw(tracks: list[dict]) -> pd.DataFrame:
    """Synthetic raw table (load_site layout). Each dict: id, t (array), x, y, v, h, [vtype, w, l]."""
    frames = []
    for tr in tracks:
        t = np.asarray(tr["t"], float)
        n = len(t)
        frames.append(
            pd.DataFrame(
                {
                    "track_id": np.full(n, tr["id"], dtype="int64"),
                    "vtype": tr.get("vtype", "car"),
                    "w": tr.get("w", 2.0),
                    "l": tr.get("l", 5.0),
                    "t": t,
                    "x": np.broadcast_to(np.asarray(tr["x"], float), n),
                    "y": np.broadcast_to(np.asarray(tr["y"], float), n),
                    "speed_ms": np.broadcast_to(np.asarray(tr.get("v", 0.0), float), n),
                    "heading_rad": np.broadcast_to(np.asarray(tr.get("h", 0.0), float), n),
                }
            )
        )
    return pd.concat(frames, ignore_index=True).sort_values(["track_id", "t"]).reset_index(drop=True)


def cv(id_, vtype, x0, y0, vx, vy, t0=0.0, t1=10.0, w=2.0, l=5.0, heading=None, dt=0.1):  # noqa: E741
    """Tidy rows of a constant-velocity track: position (x0, y0) at t0, valid from t0 to t1 (inclusive)."""
    k = np.arange(round(t0 / dt), round(t1 / dt) + 1)
    t = np.round(k * dt, 9)
    h = np.arctan2(vy, vx) if (vx or vy) else (heading or 0.0)
    return pd.DataFrame(
        {
            "track_id": np.full(len(t), id_, dtype="int64"), "vtype": vtype, "w": float(w), "l": float(l), "t": t,
            "x": x0 + vx * (t - t0), "y": y0 + vy * (t - t0), "speed_ms": float(np.hypot(vx, vy)),
            "heading_rad": float(h) if heading is None else float(heading),
        }
    )


def tidy(*tracks) -> pd.DataFrame:
    return pd.concat(tracks, ignore_index=True).sort_values(["track_id", "t"]).reset_index(drop=True)


def events_table(rows: list[dict], site: str = "SYN") -> pd.DataFrame:
    """SYNTHETIC events table with the Part 2 columns; each dict overrides the defaults below."""
    from nearmiss.conflicts import EVENT_COLUMNS

    base = {
        "site": site, "t_start": 0.0, "t_end": 0.5, "a_id": 1, "b_id": 2, "a_type": "two_wheeler",
        "b_type": "car", "involves_two_wheeler": True, "involves_pedestrian_or_bicycle": False,
        "ttc_min_s": 2.0, "t_at_ttc_min": 0.2, "pet_s": np.inf, "drac_max_ms2": 0.5,
        "lateral_clearance_min_m": np.inf, "rel_speed_at_ttc_min_ms": 3.0, "approach_angle_deg": 5.0,
        "x": 0.0, "y": 0.0, "conflict_type": "following", "severity": "moderate",
        "severity_data_driven": "minor", "gap_min_m": 1.0, "quality_flags": [],
    }
    out = []
    for i, r in enumerate(rows):
        d = {**base, **r}
        d.setdefault("conflict_id", f"syn{i:06d}")
        if "involves_two_wheeler" not in r:
            d["involves_two_wheeler"] = "two_wheeler" in (d["a_type"], d["b_type"])
        d["quality_flags"] = list(d["quality_flags"])
        out.append(d)
    return pd.DataFrame(out, columns=EVENT_COLUMNS)


def grid_tracks(n_tw: int = 4, n_car: int = 2, length_m: float = 100.0, v: float = 10.0) -> pd.DataFrame:
    """SYNTHETIC traffic: vehicles driving along +x on y = 0..(n-1)*1 m, from x = 0 to length_m."""
    parts = []
    t1 = length_m / v
    for i in range(n_tw + n_car):
        vt = "two_wheeler" if i < n_tw else "car"
        w, l = (1.0, 2.5) if vt == "two_wheeler" else (2.0, 5.0)  # noqa: E741
        parts.append(cv(i + 1, vt, 0.0, float(i), v, 0.0, 0.0, t1, w, l))
    return tidy(*parts)
