"""Load open Delhi/Noida UAV trajectory CSVs into the tidy `tracks` table."""

from __future__ import annotations

import argparse
import json
import logging
import re
from pathlib import Path

import numpy as np
import pandas as pd

from nearmiss.config import Config, HeadingCfg, load_config
from nearmiss.geometry import resolve_footprint
from nearmiss.quality import quality_report
from nearmiss.resample import resample_tracks
from nearmiss.schema import VType, validate_tracks

log = logging.getLogger(__name__)

# normalised header (lower case, unit in [..] removed) -> internal name
_HEADERS = {
    "track id": "track_id",
    "type": "type_raw",
    "track width": "w",
    "track length": "l",
    "x": "x",
    "y": "y",
    "speed": "speed_kmh",
    "tan. acc.": "tan_acc",
    "lat. acc.": "lat_acc",
    "time": "t",
    "angle": "angle",
}
_REQUIRED = ["track_id", "type_raw", "x", "y", "speed_kmh", "t"]
_NUMERIC = ["track_id", "w", "l", "x", "y", "speed_kmh", "tan_acc", "lat_acc", "t", "angle"]
_NA = ["", "NA", "N/A", "NaN", "nan", "NULL", "null", "-", "--"]

TYPE_MAP = {
    "motorcycle": VType.TWO_WHEELER,
    "tuk-tuk": VType.THREE_WHEELER,
    "car": VType.CAR,
    "medium vehicle": VType.MEDIUM,
    "heavy vehicle": VType.HEAVY,
    "bus": VType.BUS,
    "bicycle": VType.BICYCLE,
    "pedestrian": VType.PEDESTRIAN,
}


class UnknownVehicleTypeError(ValueError):
    """The file contains a Type value that is not in TYPE_MAP."""


def _norm_header(name: str) -> str:
    name = name.lstrip("\ufeff")
    return re.sub(r"\s+", " ", re.sub(r"\[.*?\]", "", name)).strip().lower()


def _sniff(path: Path) -> tuple[str, str]:
    """Delimiter and decimal mark. The files are not consistent: NDA is ';', DEL5 is ','."""
    with path.open(encoding="utf-8-sig", errors="replace") as fh:
        head, first = fh.readline(), fh.readline()
    sep = ";" if head.count(";") > head.count(",") else ","
    return sep, ("," if sep == ";" and re.search(r"\d,\d", first) else ".")


def load_site(path: str | Path, heading: HeadingCfg | None = None) -> pd.DataFrame:
    """Read one trajectory CSV into a raw table sorted by (track_id, t).

    Columns: track_id, vtype, w, l, t, x, y, speed_ms, heading_rad (+ tan_acc, lat_acc if present).
    w and l are NaN when the file has no size columns. heading_rad comes from the Angle column
    (wrapped to [-pi, pi]) or, if absent, is derived from motion. Rows with missing/non-numeric
    required fields are dropped and counted in df.attrs["load"]. Raises UnknownVehicleTypeError.
    """
    path = Path(path)
    sep, decimal = _sniff(path)
    df = pd.read_csv(
        path,
        sep=sep,
        decimal=decimal,
        skipinitialspace=True,
        usecols=lambda c: _norm_header(c) in _HEADERS,
        na_values=_NA,
        encoding="utf-8-sig",
        low_memory=False,
    )
    df = df.rename(columns={c: _HEADERS[_norm_header(c)] for c in df.columns})
    missing = [c for c in _REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"{path.name}: missing required columns {missing}; found {list(df.columns)}")

    n_read = len(df)
    for col in _NUMERIC:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    df["type_raw"] = df["type_raw"].astype("string").str.strip()

    need = ["track_id", "x", "y", "speed_kmh", "t", "type_raw"]
    bad = df[need].isna().any(axis=1) | ~np.isfinite(df[["track_id", "x", "y", "speed_kmh", "t"]]).all(axis=1)
    bad |= df["speed_kmh"] < 0
    bad |= df["track_id"] != df["track_id"].round()
    n_bad = int(bad.sum())
    if n_bad:
        log.warning("%s: dropped %d of %d rows with missing/invalid fields", path.name, n_bad, n_read)
    df = df[~bad].copy()

    keys = df["type_raw"].str.lower()
    unknown = sorted(set(df.loc[~keys.isin(TYPE_MAP), "type_raw"]))
    if unknown:
        raise UnknownVehicleTypeError(f"{path.name}: unknown vehicle type(s) {unknown}; known: {sorted(TYPE_MAP)}")
    df["vtype"] = keys.map(lambda k: TYPE_MAP[k].value).astype(object)
    df["track_id"] = df["track_id"].astype("int64")
    df["speed_ms"] = df["speed_kmh"] / 3.6
    for col in ("w", "l"):
        if col not in df.columns:
            df[col] = np.nan
    df = df.sort_values(["track_id", "t"], kind="stable").reset_index(drop=True)

    n_undetermined = 0
    if "angle" in df.columns and df["angle"].notna().all():
        df["heading_rad"] = np.arctan2(np.sin(df["angle"]), np.cos(df["angle"]))
        source = "angle column"
    else:
        h = heading or HeadingCfg()
        df["heading_rad"], n_undetermined = derive_heading(
            df["track_id"].to_numpy(),
            df["x"].to_numpy(float),
            df["y"].to_numpy(float),
            h.half_window,
            h.min_disp_m,
        )
        source = "derived from motion"
        if n_undetermined:
            log.warning("%s: %d rows of never-moving tracks have no heading; set to 0", path.name, n_undetermined)

    cols = ["track_id", "vtype", "w", "l", "t", "x", "y", "speed_ms", "heading_rad"]
    cols += [c for c in ("tan_acc", "lat_acc") if c in df.columns]
    out = df[cols]
    out.attrs["load"] = {
        "file": path.name,
        "rows_read": n_read,
        "rows_dropped_bad": n_bad,
        "heading_source": source,
        "rows_heading_undetermined": n_undetermined,
        "delimiter": sep,
        "decimal": decimal,
    }
    return out


def derive_heading(track_id, x, y, half_window: int, min_disp: float) -> tuple[np.ndarray, int]:
    """Heading from a central difference over +-half_window samples within each track.

    Where the vehicle moved less than min_disp the previous valid heading is held (leading rows
    take the next valid one). Rows of a track that never moves get 0.0 and are counted.
    Input must be sorted by (track_id, time).
    """
    n = len(x)
    i = np.arange(n)
    cut = np.flatnonzero(np.diff(track_id)) + 1
    st, en = np.r_[0, cut], np.r_[cut, n]
    lo, hi = np.repeat(st, en - st), np.repeat(en, en - st) - 1
    j0, j1 = np.maximum(i - half_window, lo), np.minimum(i + half_window, hi)
    dx, dy = x[j1] - x[j0], y[j1] - y[j0]
    valid = np.hypot(dx, dy) >= min_disp
    raw = np.arctan2(dy, dx)
    prev = np.maximum.accumulate(np.where(valid, i, -1))
    nxt = np.minimum.accumulate(np.where(valid, i, n)[::-1])[::-1]
    has_prev, has_next = prev >= lo, nxt <= hi
    src = np.clip(np.where(has_prev, prev, nxt), 0, n - 1)
    ok = has_prev | has_next
    return np.where(ok, raw[src], 0.0), int((~ok).sum())


def site_metadata(tracks: pd.DataFrame, site: str = "") -> dict:
    """Summary of a tidy table: name, duration, track counts per vtype, coordinate ranges."""
    per_track = tracks.groupby("track_id")["vtype"].first()
    return {
        "site": site,
        "duration_s": float(tracks["t"].max() - tracks["t"].min()),
        "n_tracks": int(per_track.size),
        "counts_per_vtype": {k: int(v) for k, v in per_track.value_counts().sort_index().items()},
        "x_range": [float(tracks["x"].min()), float(tracks["x"].max())],
        "y_range": [float(tracks["y"].min()), float(tracks["y"].max())],
    }


def load_tracks(path: str | Path, config: Config | None = None, site: str | None = None) -> pd.DataFrame:
    """CSV -> tidy `tracks` DataFrame (columns per nearmiss.schema.TRACK_COLUMNS), validated.

    Site metadata, resampling stats and the quality report are attached as
    `tracks.attrs["site"]`; they are lost if you copy columns into a new frame.
    """
    cfg = config or load_config()
    path = Path(path)
    raw = load_site(path, cfg.heading)
    from_file = float(((raw["w"] > 0) & (raw["l"] > 0)).mean()) if len(raw) else 0.0
    raw["w"], raw["l"] = resolve_footprint(raw["w"], raw["l"], raw["vtype"], cfg.footprint_fallback)
    tracks, rstats = resample_tracks(raw, cfg.resample.dt, cfg.resample.min_track_s)
    if tracks.empty:
        raise ValueError(f"{path.name}: no tracks left after resampling ({rstats})")
    validate_tracks(tracks, cfg.resample.dt)
    name = site or path.stem
    meta = site_metadata(tracks, name)
    quality = quality_report(raw, tracks, cfg.quality, cfg.resample.min_track_s)
    meta.update(load=raw.attrs["load"], resample=rstats, quality=quality)
    # either way the boxes are per-class constants, not measured vehicles (docs/DATA.md)
    meta["footprint"] = {
        "source": "class default (file size columns)"
        if from_file == 1.0
        else "class default (config footprint_fallback)"
        if from_file == 0.0
        else "class default (file size columns, config fallback for some rows)",
        "share_rows_from_file": round(from_file, 5),
    }
    tracks.attrs["site"] = meta
    return tracks


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Load a trajectory CSV and print its site metadata as JSON.")
    ap.add_argument("path", type=Path)
    ap.add_argument("--config", type=Path, default=None)
    ap.add_argument("--site", default=None)
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    tracks = load_tracks(args.path, load_config(args.config), args.site)
    print(json.dumps(tracks.attrs["site"], indent=2))


if __name__ == "__main__":
    main()
