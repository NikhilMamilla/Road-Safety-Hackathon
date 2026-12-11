"""Print markdown tables from results/*.json (for docs/VALIDATION.md and the README). Reads only the JSON contract.

python scripts/results_tables.py [--results results]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def load(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def f(v, nd=1):
    return "–" if v is None else f"{v:,.{nd}f}"


def ci(c, nd=1):
    return "–" if not c or c[0] is None else f"{c[0]:,.{nd}f}–{c[1]:,.{nd}f}"


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", type=Path, default=Path(__file__).resolve().parents[1] / "results")
    args = ap.parse_args(argv)
    r = args.results
    sites = load(r / "sites.json")
    out = [
        "### Sites",
        "",
        "| Site | min | 2W tracks | 2W events | events/h (95% CI) | serious+moderate per 1,000 2W (95% CI) "
        "| close passes per 1,000 2W | rank | rank on lower CI |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for s in sorted(sites["sites"], key=lambda s: (s["risk_rank"] or 99, s["site"])):
        out.append(
            f"| {s['site']} | {s['duration_s'] / 60:.0f} | {s['n_two_wheelers']:,} | {s['n_events']:,} "
            f"| {f(s['events_per_hour'], 0)} ({ci(s['events_per_hour_ci95'], 0)}) "
            f"| {f(s['risk_score'])} ({ci(s['risk_score_ci95'])}) | {f(s['close_passes_per_1000_two_wheelers'])} "
            f"| {s['risk_rank']} | {s['risk_rank_lower_ci']} |"
        )
    out += ["", f"Site ranking: {sites['site_ranking']['statement']}", ""]

    # Check, not a contract field: how much of each score rests on events whose class-default footprints overlap
    # (TTC 0 -> serious). Dense queues inflate this; the ranking should survive without them.
    out += [
        "### Footprint-overlap check (serious+moderate two-wheeler events per 1,000 two-wheelers)",
        "",
        "| Site | all events | without footprints_overlap events | share removed | rank without |",
        "|---|---|---|---|---|",
    ]
    rows = []
    for s in sites["sites"]:
        ev = [
            e
            for e in load(r / s["site"] / "conflicts.json")["conflicts"]
            if e["involves_two_wheeler"] and e["severity"] in ("serious", "moderate")
        ]
        keep = sum("footprints_overlap" not in (e["quality_flags"] or []) for e in ev)
        n2w = s["n_two_wheelers"] or 1
        rows.append((s, 1000 * keep / n2w, 1 - keep / max(len(ev), 1)))
    by_clean = {s["site"]: i + 1 for i, (s, _, _) in enumerate(sorted(rows, key=lambda t: -t[1]))}
    for s, clean, share in sorted(rows, key=lambda t: t[0]["risk_rank"] or 99):
        out.append(f"| {s['site']} | {f(s['risk_score'])} | {f(clean)} | {share:.0%} | {by_clean[s['site']]} |")
    out.append("")

    out += ["### Sensitivity (headline = two-wheeler events; rank tests over cells with >= min events)", ""]
    for s in sorted(x["site"] for x in sites["sites"]):
        sens = load(r / s / "sensitivity.json")
        if sens.get("status") != "computed":
            out += [f"**{s}**: sensitivity not run.", ""]
            continue
        out += [
            f"**{s}** ({sens['duration_s'] / 60:.0f} min, {sens['variants'][1]['n_cells_compared']} cells compared"
            f"{', time slice ' + str(sens['time_slice_s']) + ' s' if sens['time_slice_s'] else ''}): "
            f"{sens['verdict']}",
            "",
            "| variant | events | serious | moderate | Kendall τ | Spearman ρ | top-10 overlap "
            "| top-3 in top-10 | top-3 in top-3 | stable |",
            "|---|---|---|---|---|---|---|---|---|---|",
        ]
        for v in sens["variants"]:
            out.append(
                f"| {v['variant']} | {v['n_events']:,} | {v['n_serious']:,} | {v['n_moderate']:,} "
                f"| {f(v['kendall_tau'], 2)} | {f(v['spearman_rho'], 2)} | {v['top_k_overlap']:.1f} "
                f"| {v['top3_in_variant_top_k']}/3 | {v['top3_in_variant_top3']}/3 "
                f"| {'yes' if v['ranking_stable'] else '**NO**'} |"
            )
        out.append("")

    out += [
        "### Reliability (60 s block bootstrap, 500 resamples; split-half 200 repeats)",
        "",
        "| Site | split-half Spearman mean (p5–p95) | Spearman-Brown full length | split-half top-10 overlap "
        "| minutes for 80% top-10 agreement | top-3 cells: rank 95% CI, P(top-10) |",
        "|---|---|---|---|---|---|",
    ]
    for s in sorted(x["site"] for x in sites["sites"]):
        rel = load(r / s / "reliability.json")
        sh, mn = rel["split_half"], rel["minutes_needed"]
        top3 = "; ".join(
            f"#{h['rank']}: {ci(h['rank_ci95'], 0)}, {h['p_in_top_k']:.2f}" for h in rel["hotspot_rank_ci"][:3]
        )
        reach = (
            f(mn["minutes_to_target"], 0)
            if mn["minutes_to_target"] is not None
            else (
                f"not reached in {mn['curve'][-1]['minutes']:.0f} (overlap {mn['curve'][-1]['mean_top_k_overlap']:.2f})"
                if mn["curve"]
                else "–"
            )
        )
        out.append(
            f"| {s} | {f(sh['spearman_mean'], 2)} ({ci(sh['spearman_p5_p95'], 2)}) "
            f"| {f(sh['spearman_brown_full_length'], 2)} | {f(sh['top_k_overlap_mean'], 2)} | {reach} | {top3} |"
        )
    sys.stdout.reconfigure(encoding="utf-8")  # tables contain τ, ρ, –
    print("\n".join(out))


if __name__ == "__main__":
    main()
