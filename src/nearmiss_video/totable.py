"""Tracker output -> the engine's tidy `tracks` table, through the engine's own loader.

The tracks are written as a CSV in the dataset's format (Track ID; Type; x; y; Speed; Time, no size or
Angle columns) and read back with the unchanged `nearmiss.io.load_tracks`, so the video path gets
exactly the CSV path's treatment: class-default footprints (`footprint_fallback`), heading derived
from motion, the 0.1 s grid, the quality report and `validate_tracks`. Speed is the engine's own
Savitzky-Golay speed (`nearmiss.kinematics.add_kinematics`) on the tracked positions.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

# engine vtype -> the dataset's Type text (inverse of nearmiss.io.TYPE_MAP)
DATASET_TYPE = {
    "two_wheeler": "Motorcycle",
    "three_wheeler": "Tuk-Tuk",
    "car": "Car",
    "medium": "Medium Vehicle",
    "heavy": "Heavy Vehicle",
    "bus": "Bus",
    "bicycle": "Bicycle",
    "pedestrian": "Pedestrian",
}


def raw_table(tracks) -> pd.DataFrame:
    """Matched-frame positions of tracker output: track_id, vtype, t, x, y (seconds of video time)."""
    rows = []
    for tr in tracks:
        for t, x, y, _ in tr.history:
            rows.append((tr.tid, tr.vtype, t, x, y))
    return pd.DataFrame(rows, columns=["track_id", "vtype", "t", "x", "y"])


def to_dataset_csv(raw: pd.DataFrame, path: str | Path, config=None, t_shift: float = 0.0) -> Path:
    """Write tracker positions as a dataset-format CSV; speed from the engine's smoothing.

    `t_shift` is added to every time (e.g. the CSV time of video time 0, to compare with a reference).
    """
    from nearmiss.config import load_config  # noqa: PLC0415
    from nearmiss.kinematics import add_kinematics  # noqa: PLC0415
    from nearmiss.resample import resample_tracks  # noqa: PLC0415

    cfg = config or load_config()
    r = raw.copy()
    r["t"] = r["t"] + t_shift
    r["w"] = r["l"] = 1.0  # placeholders: footprints come from the loader's class defaults
    r["speed_ms"] = 0.0
    r["heading_rad"] = 0.0
    grid, _ = resample_tracks(r, cfg.resample.dt, cfg.resample.min_track_s)
    if grid.empty:
        raise ValueError("no track is long enough for the 0.1 s grid (min_track_s)")
    kin = add_kinematics(grid, cfg.kinematics, cfg.resample.dt)
    out = pd.DataFrame(
        {
            "Track ID": kin["track_id"].astype(int),
            "Type": kin["vtype"].map(DATASET_TYPE),
            "x [m]": kin["x"].round(4),
            "y [m]": kin["y"].round(4),
            "Speed [km/h]": (kin["speed_s"] * 3.6).round(4),
            "Time [s]": kin["t"].round(3),
        }
    )
    if out["Type"].isna().any():
        raise ValueError(f"unknown vtype(s): {sorted(set(kin.loc[out['Type'].isna(), 'vtype']))}")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(path, sep=";", index=False, lineterminator="\n")
    return path


def load_video_tracks(path: str | Path, site: str, config=None) -> pd.DataFrame:
    """Read a video-derived CSV with the engine's loader (validated tidy table with attrs)."""
    from nearmiss.config import load_config  # noqa: PLC0415
    from nearmiss.io import load_tracks  # noqa: PLC0415

    return load_tracks(path, config or load_config(), site)


def footprints_match_engine(tracks: pd.DataFrame, config=None) -> bool:
    """True when every row's (w, l) is the engine's class default for its vtype."""
    from nearmiss.config import load_config  # noqa: PLC0415

    fb = (config or load_config()).footprint_fallback
    exp_w = tracks["vtype"].map(lambda v: fb[v].w).to_numpy(float)
    exp_l = tracks["vtype"].map(lambda v: fb[v].l).to_numpy(float)
    return bool(np.allclose(tracks["w"], exp_w) and np.allclose(tracks["l"], exp_l))
