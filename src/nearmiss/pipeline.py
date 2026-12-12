"""End-to-end pipeline: CSV -> results/<site>/*.json (the frozen contract) + results/sites.json + manifest.json.

    python -m nearmiss.pipeline --site DEL5
    python -m nearmiss.pipeline --all --with-robustness
    python -m nearmiss.pipeline --sample            # the committed NDA_1 excerpt -> data/sample/results/

Steps: load, quality, detect, exposure, hotspots, closepass, interventions, reliability, [sensitivity], export.
Timings and peak memory go to results/<site>/run_log.json (not part of the contract: not deterministic).
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from pathlib import Path

from nearmiss import export as X
from nearmiss.closepass import closepass_profile
from nearmiss.config import Config, load_config
from nearmiss.conflicts import _peak_memory_mb, detect_conflicts
from nearmiss.counterfactual import top_hotspot_counterfactual
from nearmiss.exposure import exposure
from nearmiss.hotspots import hotspot_cells, longitudinal_profile
from nearmiss.interventions import evaluate, load_rules, site_stats, speed_diff_ms
from nearmiss.io import load_tracks
from nearmiss.reliability import reliability
from nearmiss.sensitivity import sensitivity

log = logging.getLogger("nearmiss.pipeline")
ROOT = Path(__file__).resolve().parents[2]
# site -> data/raw sub-folder; --all runs them in this order (smallest first)
SITES = {"DEL5": "DEL5", "NDA_1": "NDA1", "NDA_2": "NDA2", "DEL4": "DEL4", "DEL3": "DEL3", "DEL2": "DEL2"}
SAMPLE_SITE = "NDA_1_sample"
SAMPLE_CSV = ROOT / "data" / "sample" / "NDA_1_first120s.csv"
SAMPLE_NOTE = (
    "SAMPLE: derived from the first 120 s of NDA_1 (Ali et al., Zenodo, CC BY 4.0, arXiv:2512.11898). "
    "Real data, a short excerpt: rates, rankings and intervals from 2 minutes are not meaningful."
)


class PipelineError(RuntimeError):
    """A failure with an actionable message for the user."""


def find_csv(site: str, data_root: Path) -> Path:
    if site == SAMPLE_SITE:
        if not SAMPLE_CSV.exists():
            raise PipelineError(f"sample file {SAMPLE_CSV} is missing: restore it with `git checkout data/sample`")
        return SAMPLE_CSV
    if site not in SITES:
        raise PipelineError(f"unknown site {site!r}; known: {', '.join(SITES)}")
    d = data_root / SITES[site]
    csvs = sorted(d.glob("*.csv")) if d.is_dir() else []
    if len(csvs) != 1:
        raise PipelineError(
            f"{site}: expected exactly one CSV in {d}, found {len(csvs)}. "
            f"Download it with `python scripts/download_data.py {SITES[site]}` (see README)."
        )
    return csvs[0]


class _Timer:
    def __init__(self, site: str):
        self.site, self.t, self.steps = site, time.perf_counter(), {}

    def __call__(self, step: str) -> None:
        now = time.perf_counter()
        self.steps[step] = round(now - self.t, 2)
        self.t = now
        log.info("%s: %-13s %6.1f s  peak %4.0f MB", self.site, step, self.steps[step], _peak_memory_mb())


def run_site(
    site: str,
    cfg: Config,
    out_root: Path,
    data_root: Path,
    rules: list[dict],
    with_robustness: bool = False,
    time_slice_s: float | None = None,
    with_counterfactual: bool = False,
) -> dict:
    """Run every step for one site and write its JSON files. Returns its sites.json row."""
    tm = _Timer(site)
    out = out_root / site
    csv = find_csv(site, data_root)
    tracks = load_tracks(csv, cfg, site)
    tm("load+quality")
    dt = cfg.resample.dt
    events = detect_conflicts(tracks, cfg.with_overrides({"pairs": {"all_pairs": True}}))
    events["speed_diff_ms"] = speed_diff_ms(events, tracks, dt)
    det_summary = events.attrs.get("summary", {})
    tm("detect")
    close_m = cfg.metrics.lateral.close_pass_lateral_m
    exp = exposure(tracks, events, close_m, dt)
    tm("exposure")
    cells, grid = hotspot_cells(events, tracks, cfg.hotspots, close_m, dt)
    profile, axis = longitudinal_profile(events, tracks, cfg.hotspots, close_m)
    tm("hotspots")
    cp = closepass_profile(events, cfg.closepass)
    tm("closepass")
    stats, loc = site_stats(events, grid, close_m)
    triggered = evaluate(rules, stats, loc)
    tm("interventions")
    rel = reliability(events, tracks, cfg, grid)
    tm("reliability")
    if with_robustness:
        sens = sensitivity(tracks, cfg, events, time_slice_s, out / "robustness_cache")
        sens_runtime = {r["variant"]: r.pop("runtime_s") for r in sens["variants"]}
        sens = {**X._head(site), "status": "computed", **sens}
        tm("sensitivity")
    else:
        sens, sens_runtime = X.not_run(site, "run with --with-robustness"), {}

    if with_counterfactual:
        cf = top_hotspot_counterfactual(tracks, events, cells, grid.cell, cfg, site, out / "cf_checkpoint")
        tm("counterfactual")

    quality = X.quality_doc(site, tracks, cfg)
    row = X.site_row(site, exp, rel, quality)
    docs = {
        "site": row,
        "conflicts": X.conflicts_doc(site, events),
        "hotspots": X.hotspots_doc(site, cells, grid, profile, axis, cfg),
        "tracks": X.tracks_doc(site, tracks, events, cfg),
        "closepass": {**X._head(site), **cp},
        "sensitivity": sens,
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
    if with_counterfactual:
        docs["counterfactual"] = cf
    sizes = {}
    for name, doc in docs.items():
        safe = X.clean(doc, 2 if name == "tracks" else 4)
        X.validate(name, safe)
        sizes[f"{name}.json"] = X.write_json(
            out / f"{name}.json", doc, 2 if name == "tracks" else 4, compact=name in ("tracks", "conflicts")
        )
    tm("export")
    X.write_json(
        out / "run_log.json",
        {
            "site": site,
            "csv": csv.name,
            "timings_s": tm.steps,
            "sensitivity_runtime_s": sens_runtime,
            "peak_memory_mb": _peak_memory_mb(),
            "file_bytes": sizes,
            "detection_summary": det_summary,
        },
    )
    log.info(
        "%s: %d events (%d two-wheeler); files %s",
        site,
        exp["n_events_all"],
        exp["n_events"],
        {k: f"{v / 1e6:.2f} MB" for k, v in sizes.items()},
    )
    return row


def write_index(out_root: Path, cfg: Config, rules: list[dict], sample_note: str | None = None) -> dict:
    """sites.json and manifest.json from every results/<site>/site.json present."""
    rows = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(out_root.glob("*/site.json"))]
    if not rows:
        raise PipelineError(f"no results/<site>/site.json under {out_root}: run a site first")
    sites = X.sites_doc(rows)
    X.validate("sites", X.clean(sites))
    X.write_json(out_root / "sites.json", sites)
    optional = ("counterfactual",)  # written only with --with-counterfactual
    files = {
        r["site"]: [f"{r['site']}/{n}.json" for n in X.SITE_FILES]
        + [f"{r['site']}/{n}.json" for n in optional if (out_root / r["site"] / f"{n}.json").exists()]
        for r in rows
    }
    man = X.manifest_doc([r["site"] for r in rows], X.config_hash(cfg, rules), files, sample_note)
    X.validate("manifest", X.clean(man))
    X.write_json(out_root / "manifest.json", man)
    return sites


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Run the near-miss pipeline and write the JSON contract.")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--site", choices=list(SITES), help="one site")
    g.add_argument("--all", action="store_true", help="all six sites")
    g.add_argument("--sample", action="store_true", help="the committed NDA_1 excerpt -> data/sample/results")
    ap.add_argument("--with-robustness", action="store_true", help="also run the sensitivity suite (slow)")
    ap.add_argument(
        "--with-counterfactual",
        action="store_true",
        help="also run the speed-cap counterfactual on the top hotspot (model-based first-order estimate; slow)",
    )
    ap.add_argument("--time-slice-s", type=float, default=None, help="sensitivity on the first N s only (fast CI)")
    ap.add_argument("--data-root", type=Path, default=ROOT / "data" / "raw")
    ap.add_argument(
        "--out", type=Path, default=None, help="results root (default results/, sample: data/sample/results)"
    )
    ap.add_argument("--config", type=Path, default=None)
    ap.add_argument("--keep-going", action="store_true", help="with --all: continue after a failing site")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("nearmiss.quality").setLevel(logging.WARNING)

    cfg = load_config(args.config)
    rules = load_rules()
    sites = [SAMPLE_SITE] if args.sample else list(SITES) if args.all else [args.site]
    out = args.out or (ROOT / "data" / "sample" / "results" if args.sample else ROOT / "results")
    t0 = time.perf_counter()
    failed = {}
    for s in sites:
        try:
            run_site(
                s, cfg, out, args.data_root, rules, args.with_robustness, args.time_slice_s, args.with_counterfactual
            )
        except (PipelineError, MemoryError, ValueError, KeyError) as e:
            msg = f"{type(e).__name__}: {e}"
            if isinstance(e, MemoryError):
                msg += " (not enough RAM: close other programs or run the site alone)"
            log.error("%s FAILED: %s", s, msg)
            failed[s] = msg
            if not args.keep_going:
                break
    if len(failed) < len(sites):
        sites_doc = write_index(out, cfg, rules, SAMPLE_NOTE if args.sample else None)
        print(json.dumps(sites_doc["site_ranking"], indent=1))
    print(f"done in {time.perf_counter() - t0:.0f} s, peak memory {_peak_memory_mb():.0f} MB; results in {out}")
    if failed:
        print("FAILED: " + json.dumps(failed, indent=1), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
