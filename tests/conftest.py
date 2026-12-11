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
