"""Markdown tables for docs/COUNTERFACTUAL.md, straight from results/<site>/counterfactual.json.

    python scripts/counterfactual_tables.py results            # all sites found under results/
    python scripts/counterfactual_tables.py data/sample/results/NDA_1_sample/counterfactual.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SITE_ORDER = ["DEL2", "DEL3", "DEL4", "NDA_2", "NDA_1", "DEL5"]


def signed(v: float) -> str:
    """+3, -2 or 0 with a true minus sign."""
    r = round(v)
    return f"+{r:,}" if r > 0 else (f"\u2212{abs(r):,}" if r < 0 else "0")


def cell_text(obs: int, cf: int, change: float, ci: list[float]) -> str:
    """'61 -> 42 (-19; -30 to -9)', in bold when the 95% interval excludes zero."""
    s = f"{obs:,} \u2192 {cf:,} ({signed(change)}; {signed(ci[0])} to {signed(ci[1])})"
    return f"**{s}**" if ci[0] > 0 or ci[1] < 0 else s


def grid(doc: dict, kind: str) -> str:
    """One table: rows are caps, columns are footprint scales. kind is 'cell' or 'zone'."""
    sc = doc["scenarios"]
    caps = sorted({x["cap_fraction"] for x in sc}, reverse=True)
    scales = sorted({x["footprint_scale"] for x in sc})
    rows = ["| cap | " + " | ".join(f"footprint \u00d7{k:.1f}" for k in scales) + " |", "|---|" + "---|" * len(scales)]
    for cap in caps:
        first = next(x for x in sc if x["cap_fraction"] == cap)
        cells = []
        for k in scales:
            x = next(v for v in sc if v["cap_fraction"] == cap and v["footprint_scale"] == k)
            obs, cf = x[f"observed_in_{kind}"], x[f"counterfactual_in_{kind}"]
            cells.append(cell_text(obs, cf, x[f"change_in_{kind}"], x[f"change_in_{kind}_ci95"]))
        rows.append(f"| {cap:.0%} of p85 ({first['cap_kmh']:.0f} km/h) | " + " | ".join(cells) + " |")
    return "\n".join(rows)


def site_section(site: str, doc: dict) -> str:
    h, chk = doc["top_hotspot"], doc["subset_check"]
    return "\n".join([
        f"### {site}",
        "",
        f"Top cell x {h['x_min']:g}\u2013{h['x_max']:g} m, y {h['y_min']:g}\u2013{h['y_max']:g} m. "
        f"p85 speed {doc['speed_p85_kmh']:.1f} km/h from {doc['n_speed_samples']:,} position samples. "
        f"{doc['n_tracks_simulated']:,} tracks re-simulated. Subset check: {chk['subset_in_cell']} events in the cell "
        f"against {chk['full_run_in_cell']} in the full run ({'match' if chk['match'] else 'MISMATCH'}).",
        "",
        "Top cell, serious + moderate two-wheeler events, observed \u2192 modelled (change; 95% CI):",
        "",
        grid(doc, "cell"),
        "",
        "Whole zone (the cell padded by 10 m), same events:",
        "",
        grid(doc, "zone"),
        "",
        f"Stated by the run: {doc['statement']}",
    ])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("path", type=Path, help="a results folder or one counterfactual.json")
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")  # arrows and minus signs on a cp1252 console
    if a.path.is_file():
        docs = {a.path.parent.name: json.loads(a.path.read_text(encoding="utf-8"))}
    else:
        docs = {s: json.loads((a.path / s / "counterfactual.json").read_text(encoding="utf-8"))
                for s in SITE_ORDER if (a.path / s / "counterfactual.json").exists()}
    if not docs:
        print("no counterfactual.json found", file=sys.stderr)
        return 1
    print("\n\n".join(site_section(s, d) for s, d in docs.items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
