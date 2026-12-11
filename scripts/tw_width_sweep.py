"""Two-wheeler width sweep: scale ONLY the two-wheeler footprint width (other classes at class default) and
check how counts, hotspot-rank stability and the site ranking respond. No factor is claimed to be "correct".

    python scripts/tw_width_sweep.py [--sites DEL5 NDA_1 ...] [--factors 0.6 0.7 0.8 0.9 1.0]

Re-runs detection per factor on the full recording (resumable: variants are cached in
results/<site>/robustness_cache/ next to the default suite). Writes results/tw_width_sweep.json (a validation
artefact, not part of the JSON contract) and prints markdown tables for docs/VALIDATION.md.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from _common import ROOT, site_data
from nearmiss.config import load_config
from nearmiss.export import write_json
from nearmiss.sensitivity import sensitivity, tw_width_variants

ORDER = ["DEL5", "NDA_1", "NDA_2", "DEL4", "DEL3", "DEL2"]  # smallest first


def site_ranks(scores: dict[str, float]) -> dict[str, int]:
    return {s: i + 1 for i, s in enumerate(sorted(scores, key=lambda s: (-scores[s], s)))}


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--sites", nargs="+", default=ORDER)
    ap.add_argument("--factors", nargs="+", type=float, default=[0.6, 0.7, 0.8, 0.9, 1.0])
    ap.add_argument("--results", type=Path, default=ROOT / "results")
    ap.add_argument("--data-root", type=Path, default=ROOT / "data" / "raw")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg = load_config()
    sites_doc = json.loads((args.results / "sites.json").read_text(encoding="utf-8"))
    n_tw = {s["site"]: s["n_two_wheelers"] for s in sites_doc["sites"]}
    published = {s["site"]: s["risk_score"] for s in sites_doc["sites"]}
    variants = tw_width_variants(args.factors)
    out = {"factors": args.factors, "note": "Only two-wheeler width is scaled; length and other classes unchanged. "
           "No factor is claimed to be the correct size.", "sites": {}}
    for site in args.sites:
        tracks, ev = site_data(site, args.results, args.data_root)
        res = sensitivity(tracks, cfg, ev, cache_dir=args.results / site / "robustness_cache", variant_list=variants)
        rows = []
        for r in res["variants"]:
            factor = 1.0 if r["kind"] == "baseline" else r["value"]
            rows.append({k: r[k] for k in ("n_events", "n_serious", "n_moderate", "kendall_tau", "spearman_rho",
                                           "top_k_overlap", "top3_in_variant_top_k", "top3_in_variant_top3",
                                           "ranking_stable", "n_cells_compared")}
                        | {"factor": factor,
                           "risk_score": 1000 * (r["n_serious"] + r["n_moderate"]) / n_tw[site]})
        base = next(r for r in rows if r["factor"] == 1.0)
        # consistency: the baseline must reproduce the published risk score
        assert abs(base["risk_score"] - published[site]) < 0.06, (site, base["risk_score"], published[site])
        out["sites"][site] = sorted(rows, key=lambda r: r["factor"])
        write_json(args.results / "tw_width_sweep.json", out)
    done = [s for s in ORDER if s in out["sites"]]
    out["site_rank_by_factor"] = {
        f"{f:g}": site_ranks({s: next(r["risk_score"] for r in out["sites"][s] if r["factor"] == f) for s in done})
        for f in sorted(args.factors)
    }
    write_json(args.results / "tw_width_sweep.json", out)

    lines = ["| Site | width factor | events | serious | moderate | per 1,000 2W | Kendall τ | top-10 overlap "
             "| top-3 in top-10 | stable | site rank |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for s in done:
        for r in out["sites"][s]:
            tau = "–" if r["kendall_tau"] is None else f"{r['kendall_tau']:.2f}"
            rank = out["site_rank_by_factor"][f"{r['factor']:g}"][s]
            lines.append(
                f"| {s} | {r['factor']:g} | {r['n_events']:,} | {r['n_serious']:,} | {r['n_moderate']:,} "
                f"| {r['risk_score']:,.0f} | {tau} | {r['top_k_overlap']:.1f} | {r['top3_in_variant_top_k']}/3 "
                f"| {'yes' if r['ranking_stable'] else '**NO**'} | {rank} |"
            )
    sys.stdout.reconfigure(encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
