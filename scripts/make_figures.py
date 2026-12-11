"""Static figures for the docs and the pitch, built ONLY from the JSON contract in results/.

    python scripts/make_figures.py [--results results] [--out docs/figures]

Exact values for every figure are in the JSON files and in the tables of docs/VALIDATION.md (static figures
have no hover layer). Colours: validated categorical palette (dataviz reference instance, light mode); each
site also has its own marker so identity never rests on colour alone. Output is deterministic (no PNG
metadata timestamps).
"""

from __future__ import annotations

import argparse
import json
import textwrap
from pathlib import Path

import matplotlib
import matplotlib.ticker

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
INK, INK2, GRID, SURFACE = "#191919", "#666666", "#e6e6e6", "#ffffff"
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17"]  # validated, fixed order
MARKERS = ["o", "s", "^", "D", "v", "P"]
SITE_ORDER = ["DEL2", "DEL3", "DEL4", "DEL5", "NDA_1", "NDA_2"]  # colour follows the site, never its rank
BLUES = LinearSegmentedColormap.from_list(
    "seq_blue", ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
)
SAVE = {"dpi": 150, "metadata": {"Software": None}, "facecolor": SURFACE}

plt.rcParams.update(
    {
        "font.size": 9,
        "axes.edgecolor": GRID,
        "axes.labelcolor": INK2,
        "axes.titlecolor": INK,
        "axes.titlesize": 10,
        "axes.titleweight": "bold",
        "xtick.color": INK2,
        "ytick.color": INK2,
        "axes.grid": True,
        "grid.color": GRID,
        "grid.linewidth": 0.6,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "legend.frameon": False,
        "figure.facecolor": SURFACE,
    }
)


def load(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def style(site: str) -> dict:
    i = SITE_ORDER.index(site) if site in SITE_ORDER else len(SITE_ORDER) - 1
    return {"color": SERIES[i], "marker": MARKERS[i]}


def ordered(data: dict) -> list[str]:
    """Known sites in their fixed order (stable colours), then any other site (e.g. the sample)."""
    return [s for s in SITE_ORDER if s in data] + sorted(s for s in data if s not in SITE_ORDER)


def note(fig, text: str) -> None:
    fig.text(0.01, 0.01, text, fontsize=7, color=INK2, va="bottom")


def fig_site_ranking(sites: dict, out: Path) -> None:
    rows = [s for s in sites["sites"] if s["risk_score"] is not None]
    rows.sort(key=lambda s: s["risk_score"])
    fig, ax = plt.subplots(figsize=(6.4, 0.45 * len(rows) + 1.6))
    for i, s in enumerate(rows):
        lo, hi = s["risk_score_ci95"]
        st = style(s["site"])
        ax.plot([lo, hi], [i, i], color=st["color"], lw=2, solid_capstyle="round")
        ax.plot(s["risk_score"], i, st["marker"], color=st["color"], ms=8, mec=SURFACE, mew=1.5)
        ax.text(hi, i, f"  {s['risk_score']:.0f} ({lo:.0f}–{hi:.0f})", va="center", fontsize=8, color=INK)
    ax.set_yticks(range(len(rows)), [s["site"] for s in rows])
    ax.set_xlabel("serious + moderate two-wheeler conflicts per 1,000 two-wheelers (log scale, 95% CI)")
    lo_all = min(s["risk_score_ci95"][0] for s in rows)
    ax.set_xscale("log")  # one dense site is ~8x the rest; log keeps every interval visible
    ax.set_xlim(lo_all / 1.6, max(s["risk_score_ci95"][1] for s in rows) * 2.2)
    ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax.xaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
    ax.grid(axis="y", visible=False)
    ax.set_title("Site screening index (overlapping intervals = not separable)", loc="left")
    note(fig, textwrap.fill(sites["site_ranking"]["statement"], 110))
    fig.tight_layout(rect=(0, 0.08, 1, 1))
    fig.savefig(out / "site_ranking.png", **SAVE)
    plt.close(fig)


def fig_hotspots(site: str, hs: dict, rel: dict, out: Path) -> None:
    g, cell = hs["grid"], hs["cell_m"]
    score = np.zeros((g["ny"], g["nx"]))
    for c in hs["cells"]:
        score[c["iy"], c["ix"]] = c["score"]
    xr, yr = hs["x_range"], hs["y_range"]
    w, h = xr[1] - xr[0], yr[1] - yr[0]
    wide = w > 2.5 * h  # long thin roads: stretch y so cells stay legible (noted on the figure)
    fig, ax = plt.subplots(figsize=(9.0, 3.4 if wide else min(max(9.0 * h / max(w, 1e-9) + 1.4, 3.2), 9.0)))
    masked = np.ma.masked_where(score <= 0, score)
    im = ax.imshow(masked, origin="lower", extent=(xr[0], xr[1], yr[0], yr[1]), cmap=BLUES, zorder=2,
                   interpolation="nearest", aspect="auto" if wide else "equal")
    p_top = {(c["ix"], c["iy"]): c["p_in_top_k"] for c in rel.get("hotspot_rank_ci", [])}
    for c in hs["cells"]:
        if c["rank"] is not None and c["rank"] <= 10:
            stable = p_top.get((c["ix"], c["iy"]), 0) >= 0.9
            ax.text(c["x_min"] + cell / 2, c["y_min"] + cell / 2, str(c["rank"]), ha="center", va="center",
                    fontsize=7, fontweight="bold" if stable else "normal", color="#ffffff" if c["rank"] <= 3 else INK,
                    zorder=3)
    cb = fig.colorbar(im, ax=ax, shrink=0.5 if wide else 0.8, pad=0.3 if wide else 0.01,
                      orientation="horizontal" if wide else "vertical", aspect=40 if wide else 20)
    cb.set_label("severity-weighted score (3/2/1)", color=INK2)
    cb.outline.set_visible(False)
    ax.set_xlabel("x (m, site frame)")
    ax.set_ylabel("y (m)")
    ax.grid(False)
    n_tw = sum(c["n_events"] for c in hs["cells"])
    ax.set_title(f"{site}: two-wheeler conflict hotspots in 5 m cells\n"
                 "numbers = top-10 rank; bold = in the bootstrap top-10 at least 90% of the time", loc="left")
    stretch = " y axis stretched for legibility." if wide else ""
    note(fig, f"{n_tw:,} two-wheeler events.{stretch} Exact values: results/{site}/hotspots.json")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(out / f"hotspots_{site}.png", **SAVE)
    plt.close(fig)


def fig_profiles(data: dict, out: Path) -> None:
    sites = ordered(data)
    fig, axes = plt.subplots(len(sites), 1, figsize=(7.5, 1.5 * len(sites) + 0.8), sharex=False)
    axes = np.atleast_1d(axes)
    for ax, s in zip(axes, sites, strict=True):
        prof = data[s]["hotspots"]["profile"]
        x = [(p["s_start_m"] + p["s_end_m"]) / 2 for p in prof]
        y = [p["score_per_100_passes"] if p["score_per_100_passes"] is not None else np.nan for p in prof]
        st = style(s)
        ax.bar(x, y, width=8.5, color=st["color"], zorder=2)
        ax.set_ylabel(s, rotation=0, ha="right", va="center", color=INK)
        ax.grid(axis="x", visible=False)
    axes[0].set_title("Risk along the road: weighted score per 100 passes, 10 m segments", loc="left")
    axes[-1].set_xlabel("distance along the dominant flow axis (m)")
    note(fig, "Segments with < 20 passes are blank. Values: results/<site>/hotspots.json (profile).")
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(out / "road_profiles.png", **SAVE)
    plt.close(fig)


def fig_sensitivity(data: dict, out: Path) -> None:
    sites = [s for s in ordered(data) if data[s]["sensitivity"].get("status") == "computed"]
    if not sites:
        return
    names = [v["variant"] for v in data[sites[0]]["sensitivity"]["variants"] if v["kind"] != "baseline"]
    y = np.arange(len(names))
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 0.36 * len(names) + 1.9), sharey=True)
    for k, s in enumerate(sites):
        vs = {v["variant"]: v for v in data[s]["sensitivity"]["variants"]}
        base = vs["baseline"]["n_serious"] or 1
        st = style(s)
        off = (k - (len(sites) - 1) / 2) * 0.1
        ratio = [vs[n]["n_serious"] / base for n in names]
        tau = [vs[n]["kendall_tau"] if vs[n]["kendall_tau"] is not None else np.nan for n in names]
        a1.plot(ratio, y + off, st["marker"], color=st["color"], ms=5, ls="none", label=s)
        a2.plot(tau, y + off, st["marker"], color=st["color"], ms=5, ls="none", label=s)
    a1.axvline(1, color=INK2, lw=0.8)
    a1.set_xscale("log", base=2)
    a1.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:g}×"))
    a1.set_xlabel("serious events relative to baseline (log scale)")
    a1.set_title("Counts move a lot ...", loc="left")
    thr = data[sites[0]]["sensitivity"]["stability_rule"]
    a2.axvline(0.6, color=INK2, lw=0.8, ls="--")
    a2.set_xlim(0, 1.02)
    a2.set_xlabel("Kendall τ of hotspot scores vs baseline (dashed: 0.6 threshold)")
    a2.set_title("... does the hotspot ranking?", loc="left")
    a1.set_yticks(y, names)
    a1.invert_yaxis()
    a2.legend(loc="lower left", ncol=3, fontsize=7)
    note(fig, f"Stable = {thr}. Values: results/<site>/sensitivity.json and docs/VALIDATION.md.")
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.savefig(out / "sensitivity.png", **SAVE)
    plt.close(fig)


def fig_minutes(data: dict, out: Path) -> None:
    fig, ax = plt.subplots(figsize=(6.8, 3.6))
    target = None
    for s in ordered(data):
        mn = data[s]["reliability"]["minutes_needed"]
        target = mn["target_mean_top_k_overlap"]
        c = [p for p in mn["curve"] if p["mean_top_k_overlap"] is not None]
        st = style(s)
        ax.plot([p["minutes"] for p in c], [p["mean_top_k_overlap"] for p in c], color=st["color"], lw=2,
                marker=st["marker"], ms=4, markevery=5, label=s)
    if target:
        ax.axhline(target, color=INK2, lw=0.8, ls="--")
    ax.set_ylim(0, 1)
    ax.set_xlabel("minutes of video in each of two independent samples")
    ax.set_ylabel("mean top-10 hotspot overlap")
    ax.set_title("How much video gives a reproducible top-10? (dashed: 80% target)", loc="left")
    ax.legend(ncol=3, fontsize=7, loc="lower right")
    note(fig, "Two disjoint random sets of 60 s blocks, 100 draws per point. Values: results/<site>/reliability.json")
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.savefig(out / "minutes_needed.png", **SAVE)
    plt.close(fig)


def fig_closepass(data: dict, out: Path) -> None:
    sites = ordered(data)
    fig, ax = plt.subplots(figsize=(6.8, 3.6))
    for s in sites:
        cp = data[s]["closepass"]
        edges = np.asarray(cp["bins_m"])
        counts = np.asarray(cp["histogram"]["counts"], float)
        n = max(cp["histogram"]["n"], 1)
        dens = counts / n / np.diff(edges)  # bins are unequal: share per metre, so areas compare honestly
        st = style(s)
        ax.stairs(dens, edges, color=st["color"], lw=2, label=s)
    for t in (0.5, 1.0):
        ax.axvline(t, color=INK2, lw=0.8, ls="--")
    ax.set_xlabel("minimum lateral clearance of a two-wheeler pass (m)")
    ax.set_ylabel("share of passes per metre")
    ax.set_title("Two-wheeler pass clearance (dashed: 0.5 / 1.0 m, uncalibrated)", loc="left")
    ax.legend(ncol=3, fontsize=7)
    note(fig, "Detected events with a measured clearance (not all overtakes); > 3 m not shown. "
              "Values: results/<site>/closepass.json")
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.savefig(out / "closepass.png", **SAVE)
    plt.close(fig)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", type=Path, default=ROOT / "results")
    ap.add_argument("--out", type=Path, default=ROOT / "docs" / "figures")
    args = ap.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    names = ["hotspots", "sensitivity", "reliability", "closepass"]
    data = {
        p.parent.name: {n: load(p.parent / f"{n}.json") for n in names}
        for p in sorted(args.results.glob("*/site.json"))
        if all((p.parent / f"{n}.json").exists() for n in names)  # skip a site still being written
    }
    if (args.results / "sites.json").exists():
        fig_site_ranking(load(args.results / "sites.json"), args.out)
    for s, d in data.items():
        fig_hotspots(s, d["hotspots"], d["reliability"], args.out)
    fig_profiles(data, args.out)
    fig_sensitivity(data, args.out)
    fig_minutes(data, args.out)
    fig_closepass(data, args.out)
    print(f"figures for {sorted(data)} in {args.out}")


if __name__ == "__main__":
    main()
