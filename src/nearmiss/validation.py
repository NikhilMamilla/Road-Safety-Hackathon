"""Validation without crash data: event plots, the failure-case gallery and the manual-label sheet.

Plots need matplotlib (pip install -e ".[plots]"). Label scoring needs nothing extra.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from nearmiss.geometry import rect_corners

# heuristic -> caption. Selection rules are in failure_cases().
FAILURE_KINDS = {
    "possible_id_switch": "A track in this pair ends or starts abruptly next to another track: the tracker may have "
    "swapped or broken an id, so the 'conflict' may be one vehicle meeting itself or a ghost.",
    "parallel_constant_clearance": "Side-by-side for a long time at an almost constant lateral clearance: riding in "
    "parallel, which is normal in dense traffic. Flagged by the close-pass rule, but is it a near miss?",
    "stationary_adjacent": "One vehicle is (almost) stationary: a queue or a parked vehicle. TTC and clearance to a "
    "standing vehicle may not mean danger, and its heading is held from earlier motion.",
    "very_short_track": "A track shorter than 3 s: its speed and heading come from very few points, so its metrics "
    "are the least reliable.",
}


def failure_cases(events: pd.DataFrame, per_kind: int = 5, parallel_min_s: float = 3.0) -> pd.DataFrame:
    """Up to `per_kind` events per heuristic (most severe first, then earliest), one row each with `kind`."""
    flags = events["quality_flags"].map(lambda f: set(f) if not isinstance(f, str) else set(f.split("|")))
    dur = events["t_end"] - events["t_start"]
    masks = {
        "possible_id_switch": flags.map(lambda f: "possible_id_switch" in f),
        "parallel_constant_clearance": (events["conflict_type"] == "side_by_side")
        & (dur >= parallel_min_s)
        & np.isfinite(events["lateral_clearance_min_m"].astype(float)),
        "stationary_adjacent": flags.map(lambda f: "stationary_involved" in f),
        "very_short_track": flags.map(lambda f: "short_track" in f),
    }
    order = {"serious": 0, "moderate": 1, "minor": 2}
    out, used = [], set()
    for kind, m in masks.items():
        sel = events[m.to_numpy(bool) & ~events["conflict_id"].isin(used).to_numpy()]
        sel = sel.assign(_o=sel["severity"].map(order)).sort_values(["_o", "t_start", "conflict_id"]).head(per_kind)
        used |= set(sel["conflict_id"])
        out.append(sel.drop(columns="_o").assign(kind=kind))
    return pd.concat(out, ignore_index=True) if out else events.head(0).assign(kind=[])


def plot_event(
    tracks: pd.DataFrame, ev: dict, path: Path, caption: str = "", pad_s: float = 3.0, margin_m: float = 8.0
) -> Path:
    """Both trajectories around the event, footprints at the reference time, and the key metrics.

    The view is zoomed to the two paths over the event window plus `margin_m`, so the interaction is legible.
    """
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    t0, t1, tr = ev["t_start"] - pad_s, ev["t_end"] + pad_s, ev.get("t_at_ttc_min", ev["t_start"])
    fig, ax = plt.subplots(figsize=(7.5, 5.2), dpi=90)
    others = tracks[(tracks["t"] == round(tr, 1)) & ~tracks["track_id"].isin([ev["a_id"], ev["b_id"]])]
    for _, o in others.iterrows():
        c = rect_corners(o["x"], o["y"], o["heading_rad"], o["w"], o["l"])
        ax.fill(c[..., 0], c[..., 1], color="0.85", zorder=1)
    xs, ys = [float(ev["x"])], [float(ev["y"])]
    for tid, color, role in ((ev["a_id"], "tab:blue", "a"), (ev["b_id"], "tab:orange", "b")):
        g = tracks[(tracks["track_id"] == tid) & tracks["t"].between(t0, t1)]
        if g.empty:
            continue
        xs += [g["x"].min(), g["x"].max()]
        ys += [g["y"].min(), g["y"].max()]
        ax.plot(g["x"], g["y"], color=color, lw=1.2, zorder=2)
        ax.plot(g["x"].iat[0], g["y"].iat[0], "o", color=color, ms=3)
        now = g.iloc[(g["t"] - tr).abs().argmin()]
        c = rect_corners(now["x"], now["y"], now["heading_rad"], now["w"], now["l"])
        label = f"{role}: {g['vtype'].iat[0]} #{tid}, {now['speed_ms'] * 3.6:.0f} km/h at ref. time"
        ax.fill(c[..., 0], c[..., 1], color=color, alpha=0.6, zorder=3, label=label)
    ax.plot(ev["x"], ev["y"], "kx", ms=8, zorder=4)
    # widen the shorter span to the axes' shape so equal aspect fills the frame
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    hx, hy = (max(xs) - min(xs)) / 2 + margin_m, (max(ys) - min(ys)) / 2 + margin_m
    pos = ax.get_position()
    r = (pos.height * fig.get_figheight()) / (pos.width * fig.get_figwidth())
    hx, hy = max(hx, hy / r), max(hy, hx * r)
    ax.set_xlim(cx - hx, cx + hx)
    ax.set_ylim(cy - hy, cy + hy)
    ax.set_aspect("equal", adjustable="box")
    ax.set_xlabel("x (m)")
    ax.set_ylabel("y (m)")
    ax.legend(loc="best", fontsize=8, title="dot = start of path; x = event position", title_fontsize=7)

    def f(v, unit):
        return "none" if v is None or (isinstance(v, float) and not np.isfinite(v)) else f"{v:.2f} {unit}"

    ax.set_title(
        f"{ev['site']} {ev['conflict_id']}  {ev['severity']} / {ev['conflict_type']}  "
        f"t={ev['t_start']:.1f}-{ev['t_end']:.1f} s\n"
        f"TTCmin {f(ev['ttc_min_s'], 's')}  PET {f(ev['pet_s'], 's')}  lat {f(ev['lateral_clearance_min_m'], 'm')}  "
        f"gap {f(ev.get('gap_min_m'), 'm')}",
        fontsize=9,
    )
    if caption:
        fig.text(0.01, 0.005, caption, fontsize=7, wrap=True, va="bottom")
        fig.subplots_adjust(bottom=0.2)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path)
    plt.close(fig)
    return path


# ---------------------------------------------------------------- manual labels
LABELS = ("yes", "no", "unsure")  # yes = a genuine near miss / conflict a road-safety analyst would count


def stratified_sample(events: pd.DataFrame, n: int, seed: int) -> pd.DataFrame:
    """About n events, spread evenly over (site, severity) strata, fixed seed."""
    groups = list(events.groupby(["site", "severity"], sort=True))
    per = max(1, int(np.ceil(n / max(len(groups), 1))))
    rng = np.random.default_rng(seed)
    parts = [g.iloc[np.sort(rng.choice(len(g), size=min(per, len(g)), replace=False))] for _, g in groups]
    out = pd.concat(parts, ignore_index=True) if parts else events.head(0)
    if len(out) > n:
        out = out.iloc[np.sort(rng.choice(len(out), size=n, replace=False))]
    return out.reset_index(drop=True)


def cohen_kappa(a: list[str], b: list[str]) -> float | None:
    """Cohen's kappa of two raters over the same items (categories = union of labels used)."""
    if len(a) != len(b) or not a:
        return None
    cats = sorted(set(a) | set(b))
    idx = {c: i for i, c in enumerate(cats)}
    m = np.zeros((len(cats), len(cats)))
    for x, y in zip(a, b, strict=True):
        m[idx[x], idx[y]] += 1
    n = m.sum()
    po = np.trace(m) / n
    pe = float((m.sum(0) * m.sum(1)).sum() / n**2)
    return 1.0 if pe == 1.0 else float((po - pe) / (1 - pe))


def score_labels(sheet_a: pd.DataFrame, sheet_b: pd.DataFrame) -> dict:
    """Precision of the detector per labeller (yes / (yes + no), 'unsure' excluded) and Cohen's kappa.

    Only rows labelled by both are compared; labels are case-insensitive. Precision is NOT recall: missed
    conflicts cannot be measured from a sample of detected events.
    """

    def norm(s: pd.DataFrame) -> pd.Series:
        lab = s.set_index("event_id")["label"].fillna("").astype(str).str.strip().str.lower()
        bad = sorted(set(lab[lab != ""]) - set(LABELS))
        if bad:
            raise ValueError(f"labels must be one of {LABELS}; found {bad}")
        return lab[lab != ""]

    a, b = norm(sheet_a), norm(sheet_b)
    both = a.index.intersection(b.index)

    def prec(s: pd.Series) -> float | None:
        y, n = int((s == "yes").sum()), int((s == "no").sum())
        return y / (y + n) if y + n else None

    agree = a[both] == b[both]
    return {
        "n_labelled_a": int(len(a)),
        "n_labelled_b": int(len(b)),
        "n_both": int(len(both)),
        "precision_a": prec(a),
        "precision_b": prec(b),
        "precision_consensus": prec(a[both][agree]),
        "raw_agreement": float(agree.mean()) if len(both) else None,
        "cohen_kappa": cohen_kappa(list(a[both]), list(b[both])),
    }
