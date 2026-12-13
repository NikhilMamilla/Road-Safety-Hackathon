"""Cache the published trajectory CSVs as tidy parquet tables (the reference for alignment/evaluation).

    python -m nearmiss_video.groundtruth DEL4 DEL5

Uses the unchanged `nearmiss.io.load_tracks`, so the reference goes through the same loader,
footprint defaults, resampling and validation as the engine's own input.
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
GT_DIR = RAW / "video_work" / "gt"
SUBDIR = {"DEL2": "DEL2", "DEL3": "DEL3", "DEL4": "DEL4", "DEL5": "DEL5", "NDA_1": "NDA1", "NDA_2": "NDA2"}


def csv_path(site: str, raw: Path = RAW) -> Path:
    csvs = sorted((raw / SUBDIR[site]).glob("*.csv"))
    if len(csvs) != 1:
        raise FileNotFoundError(
            f"{site}: expected one CSV in {raw / SUBDIR[site]}; run `python scripts/download_data.py {SUBDIR[site]}`"
        )
    return csvs[0]


def load(site: str, gt_dir: Path = GT_DIR) -> pd.DataFrame:
    """The cached tidy table of a site, building the cache on first use."""
    p = gt_dir / f"{site}.parquet"
    if not p.exists():
        build(site, gt_dir)
    return pd.read_parquet(p)


def build(site: str, gt_dir: Path = GT_DIR) -> Path:
    from nearmiss.io import load_tracks  # noqa: PLC0415

    gt_dir.mkdir(parents=True, exist_ok=True)
    tr = load_tracks(csv_path(site), site=site)
    out = gt_dir / f"{site}.parquet"
    tr.reset_index(drop=True).to_parquet(out)
    return out


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("sites", nargs="*", help=f"any of {', '.join(SUBDIR)}; default: all six")
    args = ap.parse_args(argv)
    bad = [s for s in args.sites if s not in SUBDIR]
    if bad:
        ap.error(f"unknown site(s) {bad}; choose from {list(SUBDIR)}")
    for s in args.sites or list(SUBDIR):
        t0 = time.perf_counter()
        print(f"{s}: {build(s)} ({time.perf_counter() - t0:.0f} s)", flush=True)


if __name__ == "__main__":
    main()
