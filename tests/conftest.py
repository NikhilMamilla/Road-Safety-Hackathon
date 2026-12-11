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
