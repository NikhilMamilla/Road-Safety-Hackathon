"""The tidy `tracks` table that Parts 2 and 3 consume, and its validator."""

from __future__ import annotations

import math
from enum import StrEnum

import numpy as np
import pandas as pd


class VType(StrEnum):
    TWO_WHEELER = "two_wheeler"
    CAR = "car"
    THREE_WHEELER = "three_wheeler"
    BUS = "bus"
    HEAVY = "heavy"
    MEDIUM = "medium"
    BICYCLE = "bicycle"
    PEDESTRIAN = "pedestrian"


# column -> kind: "i" integer, "f" float, "s" string
TRACK_COLUMNS: dict[str, str] = {
    "track_id": "i",
    "vtype": "s",
    "w": "f",
    "l": "f",
    "t": "f",
    "x": "f",
    "y": "f",
    "speed_ms": "f",
    "heading_rad": "f",
}


class SchemaError(ValueError):
    """Raised by validate_tracks; the message lists every problem found."""


def validate_tracks(df: pd.DataFrame, dt: float = 0.1, tol: float = 1e-6) -> pd.DataFrame:
    """Check `df` against the tidy-table contract and return it unchanged.

    Rules: exact columns with the right dtype kinds, no NaN/inf, vtype in VType, w and l > 0,
    speed_ms >= 0, heading_rad in [-pi, pi], t a multiple of `dt`, and rows sorted by
    (track_id, t) with no duplicate (track_id, t). Raises SchemaError listing all violations.
    """
    problems: list[str] = []
    missing = [c for c in TRACK_COLUMNS if c not in df.columns]
    if missing:
        raise SchemaError(f"missing columns: {missing}")
    if len(df) == 0:
        raise SchemaError("table has no rows")

    for col, kind in TRACK_COLUMNS.items():
        s = df[col]
        ok = {
            "i": pd.api.types.is_integer_dtype(s),
            "f": pd.api.types.is_float_dtype(s),
            "s": pd.api.types.is_string_dtype(s) or s.dtype == object,
        }[kind]
        if not ok:
            problems.append(f"{col}: dtype {s.dtype} is not {dict(i='int', f='float', s='str')[kind]}")
    if problems:  # value checks below assume the dtypes are right
        raise SchemaError("; ".join(problems))

    for col in ("w", "l", "t", "x", "y", "speed_ms", "heading_rad"):
        bad = int((~np.isfinite(df[col].to_numpy())).sum())
        if bad:
            problems.append(f"{col}: {bad} non-finite values")

    bad_types = sorted(set(df["vtype"].astype(str)) - {v.value for v in VType})
    if bad_types:
        problems.append(f"vtype: unknown values {bad_types}")
    for col in ("w", "l"):
        n = int((df[col] <= 0).sum())
        if n:
            problems.append(f"{col}: {n} values <= 0")
    n = int((df["speed_ms"] < 0).sum())
    if n:
        problems.append(f"speed_ms: {n} negative values")
    n = int((df["heading_rad"].abs() > math.pi + 1e-9).sum())
    if n:
        problems.append(f"heading_rad: {n} values outside [-pi, pi]")

    steps = df["t"].to_numpy() / dt
    n = int((np.abs(steps - np.round(steps)) > tol / dt).sum())
    if n:
        problems.append(f"t: {n} values are not multiples of {dt}")

    ids, t = df["track_id"].to_numpy(), df["t"].to_numpy()
    same = ids[1:] == ids[:-1]
    if (ids[1:] < ids[:-1]).any() or (same & (t[1:] <= t[:-1])).any():
        problems.append("rows must be sorted by (track_id, t) with unique (track_id, t)")
    elif df.duplicated(["track_id", "t"]).any():  # same id reappearing later in the table
        problems.append("rows must be sorted by (track_id, t) with unique (track_id, t)")

    if problems:
        raise SchemaError("; ".join(problems))
    return df
