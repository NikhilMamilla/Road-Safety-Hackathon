"""Build docs/pitch/deck.pptx and NUMBERS.md from the six-site results (docs/design/DECK_DESIGN.md).

    pip install python-pptx
    python docs/pitch/build_deck.py          # needs data/results_release/results (see docs/DASHBOARD.md)

Every result figure is read from JSON here. Cited statistics are the ones in docs/TEAM_BRIEF.md section 2.
"""

# ruff: noqa: E501 -- slide copy and coordinates read better on one line

from __future__ import annotations

import json
import math
from datetime import date
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.dml import MSO_LINE_DASH_STYLE
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

HERE = Path(__file__).resolve().parent
RESULTS = HERE.parents[1] / "data" / "results_release" / "results"

IVORY, CHARCOAL, GREY = "F3EFE6", "151515", "7A756B"
HAIR, ORANGE, ONDARK, DARKRULE = "C9C3B6", "E8572A", "A9A398", "3A3935"
BOLD, BODY, MONO = ("Arial", True), ("Arial", False), ("Courier New", False)
L, W = 0.6, 13.333 - 1.2  # left margin and content width, inches

numbers: list[tuple[str, str, str]] = []


def num(name: str, value: str, source: str) -> str:
    """Record a number shown on a slide, with where it came from."""
    if (name, value, source) not in numbers:
        numbers.append((name, value, source))
    return value


def load(path: str):
    return json.loads((RESULTS / path).read_text(encoding="utf-8"))


def rgb(h: str) -> RGBColor:
    return RGBColor.from_string(h)


def text(s, x, y, w, h, body, size=13, font=BODY, color=CHARCOAL, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP):
    """body: str, or a list of paragraphs, each a str or a list of (str, color) runs."""
    box = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    for i, para in enumerate([body] if isinstance(body, str) else body):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        for chunk, col in [(para, color)] if isinstance(para, str) else para:
            r = p.add_run()
            r.text = chunk
            f = r.font
            f.name, f.bold = font
            f.size, f.color.rgb = Pt(size), rgb(col)
    return box


def label(s, x, y, w, body, color=GREY, align=PP_ALIGN.LEFT):
    return text(s, x, y, w, 0.22, body.upper(), 10, MONO, color, align)


def line(s, x1, y1, x2, y2, color=HAIR, width=0.75, dash=False, arrow=False):
    c = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.shadow.inherit = False
    c.line.color.rgb, c.line.width = rgb(color), Pt(width)
    if dash:
        c.line.dash_style = MSO_LINE_DASH_STYLE.DASH
    if arrow:
        ln = c.line._get_or_add_ln()
        end = ln.makeelement(qn("a:tailEnd"), {"type": "triangle", "w": "med", "len": "med"})
        ln.append(end)
    return c


def rect(s, x, y, w, h, fill=None, outline=None, width=0.75):
    r = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    r.shadow.inherit = False
    if fill:
        r.fill.solid()
        r.fill.fore_color.rgb = rgb(fill)
    else:
        r.fill.background()
    if outline:
        r.line.color.rgb, r.line.width = rgb(outline), Pt(width)
    else:
        r.line.fill.background()
    return r


def new_slide(prs, bg=IVORY):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    s.background.fill.solid()
    s.background.fill.fore_color.rgb = rgb(bg)
    tr = s._element.makeelement(qn("p:transition"), {})
    tr.append(tr.makeelement(qn("p:fade"), {}))
    s._element.append(tr)
    return s


def page(prs, n, section, title, sources, notes):
    s = new_slide(prs)
    label(s, L, 0.28, 6, f"{n:02d} — {section}", CHARCOAL)
    label(s, 13.333 - L - 5, 0.28, 5, "nearmiss / PLACEHOLDER team", GREY, PP_ALIGN.RIGHT)
    line(s, L, 0.62, L + W, 0.62, CHARCOAL, 1)
    text(s, L, 0.84, W, 0.8, title, 34, BOLD)
    line(s, L, 6.82, L + W, 6.82)
    text(s, L, 6.9, 10.4, 0.3, f"Sources: {sources}", 10, BODY, GREY)
    label(s, 13.333 - L - 1.4, 6.92, 1.4, f"{n:02d} / 10" if n <= 10 else "Hidden", GREY, PP_ALIGN.RIGHT)
    s.notes_slide.notes_text_frame.text = notes
    return s


def ruled(s, x, y, w, rows, step, size=13, head_size=16):
    """Items separated by hairlines: bold line, then an optional grey explanation."""
    for i, (head, sub) in enumerate(rows):
        top = y + i * step
        line(s, x, top, x + w, top)
        text(s, x, top + 0.1, w, 0.3, head, head_size, BOLD)
        if sub:
            text(s, x, top + 0.42, w, step - 0.45, sub, size, BODY, GREY)


def build() -> None:
    sites_doc = load("sites.json")
    sites = {s["site"]: s for s in sites_doc["sites"]}
    ranking = sites_doc["site_ranking"]
    sens = {n: load(f"{n}/sensitivity.json")["variants"] for n in sites}
    tests = [v for vs in sens.values() for v in vs if v["variant"] != "baseline"]
    held = sum(v["ranking_stable"] for v in tests)
    ratios = [v["n_serious"] / next(b["n_serious"] for b in vs if b["variant"] == "baseline") for vs in sens.values() for v in vs]
    split = [load(f"{n}/reliability.json")["split_half"]["spearman_mean"] for n in sites]
    del2 = [c for c in load("DEL2/conflicts.json")["conflicts"] if c["involves_two_wheeler"] and c["severity"] != "minor"]
    overlap = sum("footprints_overlap" in c["quality_flags"] for c in del2) / len(del2)

    sens_src = "results/<site>/sensitivity.json → variants[]"
    held_s = num("Stable tests", f"{held} of {len(tests)}", sens_src + ".ranking_stable")
    tau_s = num("Kendall τ range", f"{min(v['kendall_tau'] for v in tests):.2f}–{max(v['kendall_tau'] for v in tests):.2f}", sens_src + ".kendall_tau")
    count_s = num("Serious-count range vs baseline", f"{min(ratios):.2f}× to {max(ratios):.2f}×", sens_src + ".n_serious")
    split_s = num("Split-half Spearman range", f"{min(split):.2f}–{max(split):.2f}", "results/<site>/reliability.json → split_half.spearman_mean")
    over_s = num("DEL2 serious+moderate from overlapping boxes", f"{overlap:.0%}", "results/DEL2/conflicts.json → quality_flags (two-wheeler events)")
    nsites = num("Recordings", str(len(sites)), "results/sites.json → sites[]")
    durations = [s["duration_s"] / 60 for s in sites.values()]
    mins_s = num("Recording length range", f"{min(durations):.0f}–{max(durations):.0f} min", "results/sites.json → duration_s")
    tw_s = num("Two-wheeler tracks", f"{sum(s['n_two_wheelers'] for s in sites.values()):,}", "results/sites.json → n_two_wheelers (sum)")

    report = "MoRTH, Road Accidents in India 2024"
    hl = f"{report}, Highlights, PDF pages 28–29"
    rural = f"{report}, §7.2, PDF page 138"
    morth = {k: num(k, v, src) for k, (v, src) in {
        "Two-wheeler share of deaths": ("46.2%", hl), "Deaths": ("1,77,175", hl), "Crashes": ("4,87,707", hl),
        "Deaths per day": ("about 485", f"{report}, §1.3, PDF page 34"), "Pedestrian share of deaths": ("20.6%", hl),
        "Rural share of crashes": ("62.4%", rural), "Rural share of deaths": ("70.8%", f"{report}, Highlights, PDF page 30; also §7.2, PDF page 138"),
    }.items()}
    runtime = num("Conflict detection run time, DEL5", "72 s", "docs/METRICS.md §2 (8-core laptop, 6.3 GB RAM)")
    memory = num("Peak memory, DEL5", "393 MB", "docs/METRICS.md §2")
    video = num("DEL5 video processed in that run", "1.11 h", "docs/METRICS.md §5")
    bundle = num("Dashboard JavaScript, gzipped", "89 kB", "docs/DASHBOARD.md (vite build output)")

    prs = Presentation()
    prs.slide_width, prs.slide_height = Emu(Inches(13.333)), Emu(Inches(7.5))

    # 1 cover
    s = new_slide(prs, CHARCOAL)
    label(s, L, 0.45, 8, "Road Safety Hackathon 2027 · Theme 2: two-wheeler riders and pedestrians", ONDARK)
    text(s, L, 1.05, 11, 2.2, [[("nearmiss", IVORY), (".", ORANGE)]], 130, BOLD, IVORY)
    line(s, L, 3.65, L + W, 3.65, DARKRULE)
    label(s, L, 3.9, 5, "near · miss / noun", ONDARK)
    text(s, L, 4.25, 5.6, 1.1, "Two road users so close that a small change would have meant contact.", 20, BOLD, IVORY)
    line(s, 7.2, 3.9, 7.2, 5.5, DARKRULE)
    text(s, 7.6, 3.9, 5.1, 1.5, "We rank where two-wheeler conflicts concentrate, before a crash is recorded, and show how far that ranking can be trusted.", 17, BODY, IVORY)
    line(s, L, 6.0, L + W, 6.0, DARKRULE)
    for i, (name, role) in enumerate([("Kumar", "Engine and integration"), ("Sathwik", "API, video-to-trajectory"), ("Mukundh", "Dashboard, video, deck")]):
        x = L + i * 4.1
        text(s, x, 6.2, 3.8, 0.3, name, 14, BOLD, IVORY)
        text(s, x, 6.55, 3.8, 0.3, role, 12, BODY, ONDARK)
    s.notes_slide.notes_text_frame.text = "One line: rank places where two-wheeler conflicts concentrate, and show how far the ranking can be trusted. No crash-reduction claim."

    # 2 problem: split screen, oversized statistic and ruled data table
    s = page(prs, 2, "Problem", "Riders are the largest share of road deaths", "MoRTH, Road Accidents in India 2024",
             f"{morth['Two-wheeler share of deaths']} of deaths are two-wheeler riders; {morth['Deaths']} deaths in {morth['Crashes']} crashes. Source: {report}.")
    text(s, L, 1.9, 6.5, 2.6, morth["Two-wheeler share of deaths"], 150, BOLD, ORANGE)
    text(s, L, 4.55, 5.6, 0.9, "of road-crash deaths in India in 2024 were two-wheeler riders", 17, BOLD)
    line(s, 7.15, 1.85, 7.15, 6.5)
    label(s, 7.5, 1.85, 5, "FIG. A — India, 2024")
    line(s, 7.5, 2.15, L + W, 2.15, CHARCOAL, 1.25)
    rows = [(morth["Deaths"], "people killed"), (morth["Crashes"], "road crashes"), (morth["Deaths per day"].replace("about ", "~"), "deaths a day"),
            (morth["Pedestrian share of deaths"], "of deaths are pedestrians"), (morth["Rural share of deaths"], f"of deaths on rural roads, which have {morth['Rural share of crashes']} of crashes")]
    for i, (v, d) in enumerate(rows):
        y = 2.25 + i * 0.84
        text(s, 7.5, y + 0.12, 2.3, 0.4, v, 24, BOLD)
        text(s, 10.0, y + 0.18, 2.7, 0.55, d, 12, BODY)
        line(s, 7.5, y + 0.78, L + W, y + 0.78)

    # 3 comparison table
    s = page(prs, 3, "Why now", "Crash records speak only after people are hurt", "docs/LIMITATIONS.md; competitor column is an unverified PLACEHOLDER",
             "Only the first and third columns are statements about method. The enforcement-camera column is left as PLACEHOLDER until verified against a source. Do not improvise a comparison.")
    cols = [(L + 2.4, "Crash-record analysis"), (L + 5.65, "Enforcement cameras"), (L + 8.9, "Near-miss screening (ours)")]
    rect(s, L + 8.9, 1.95, W - 8.9, 0.6, fill=ORANGE)
    for x, head in cols:
        text(s, x + 0.12, 2.12, 3.0, 0.3, head.upper(), 10, MONO, CHARCOAL)
    line(s, L, 2.55, L + W, 2.55, CHARCOAL, 1.25)
    table = [
        ("What it needs", ["Crashes that have already happened", "PLACEHOLDER", "Paths of ordinary traffic"]),
        ("What it tells you", ["Where harm occurred", "PLACEHOLDER", "Where conflicts concentrate"]),
        ("How it sees riders", ["Through injury records", "PLACEHOLDER", "Two-wheeler events are the headline"]),
        ("What it cannot say", ["Anything before the first crash", "PLACEHOLDER", "Whether a conflict predicts a crash"]),
    ]
    for i, (row, cells) in enumerate(table):
        y = 2.7 + i * 0.95
        text(s, L, y + 0.1, 2.2, 0.4, row, 14, BOLD)
        for (x, _), cell in zip(cols, cells, strict=True):
            text(s, x + 0.12, y + 0.1, 2.95, 0.7, cell, 13, BODY, GREY if cell == "PLACEHOLDER" else CHARCOAL)
        line(s, L, y + 0.85, L + W, y + 0.85)

    # 4 process flow
    s = page(prs, 4, "Solution", "From drone video to a tested list of places", "docs/ARCHITECTURE.md; docs/METHODS.md",
             "Three steps. The dashed path is a proposed use, not something we have done: record again after a change and compare under identical settings.")
    steps = [("01", "Watch", "Vehicle paths extracted from drone video of a road section. We use open data from Delhi and Noida."),
             ("02", "Measure", "Every close encounter: time to collision, post-encroachment time, braking needed, side clearance."),
             ("03", "Rank, then test", "Rank 5 m cells and sites. Change the assumptions, resample, and keep only what survives.")]
    for i, (n, head, body) in enumerate(steps):
        x = L + i * 4.15
        text(s, x, 1.85, 3.5, 1.6, n, 96, BOLD, ORANGE if i == 2 else CHARCOAL)
        line(s, x, 3.55, x + 3.55, 3.55, CHARCOAL, 1.25)
        text(s, x, 3.75, 3.5, 0.35, head, 17, BOLD)
        text(s, x, 4.25, 3.45, 1.1, body, 14)
        if i < 2:
            line(s, x + 3.65, 2.65, x + 4.0, 2.65, CHARCOAL, 1.25, arrow=True)
    line(s, 10.9, 5.45, 10.9, 6.0, ORANGE, 1.25, dash=True)
    line(s, 10.9, 6.0, 1.4, 6.0, ORANGE, 1.25, dash=True)
    line(s, 1.4, 6.0, 1.4, 5.45, ORANGE, 1.25, dash=True, arrow=True)
    label(s, 4.6, 6.2, 5.5, "Proposed: record again after a change", GREY)

    # 5 live product
    s = page(prs, 5, "Product", "Each rank opens down to the event behind it", "dashboard/ build of the six-site results; DEL3",
             "Screens from the running dashboard, site DEL3. The replayed event: two two-wheelers side by side, TTC 0.50 s, at 7:26 of the recording (results/DEL3/conflicts.json). Vehicle boxes are class defaults.")
    label(s, L, 1.8, 3.8, "FIG. A — Replay of one conflict")
    line(s, L, 2.08, L + 3.8, 2.08, CHARCOAL, 1.25)
    pic = s.shapes.add_picture(str(HERE / "shot_replay.png"), Inches(L), Inches(2.2), width=Inches(3.8))
    iw, ih = pic.image.size
    keep_w, keep_h = 0.405, 0.72  # left column of the screenshot: canvas, controls and engine values
    pic.crop_right, pic.crop_bottom = 1 - keep_w, 1 - keep_h
    full = 4.35
    pic.height, pic.width = Inches(full), Emu(int(Inches(full) * (iw * keep_w) / (ih * keep_h)))
    line(s, 4.7, 1.8, 4.7, 6.55)
    label(s, 5.0, 1.8, 6, "FIG. B — Where conflicts concentrate, DEL3")
    line(s, 5.0, 2.08, L + W, 2.08, CHARCOAL, 1.25)
    hp = s.shapes.add_picture(str(HERE / "shot_hotspots.png"), Inches(5.0), Inches(2.2), width=Inches(L + W - 5.0))
    hw, hh = hp.image.size
    hp.crop_top, hp.crop_bottom = 56 / hh, 1 - 480 / hh
    hp.height = Emu(int(hp.width * (480 - 56) / hw))
    ruled(s, 5.0, 4.3, L + W - 5.0, [("Top three cells are labelled", "Read the top three, not an exact order."),
                                     ("Engine values sit beside browser estimates", "The two are never mixed."),
                                     ("A “?” marks box-dependent numbers", "It links to the limitations.")], 0.76, 12, 14)

    # 6 architecture
    s = page(prs, 6, "Architecture", "One tidy table in, one checked contract out", "docs/ARCHITECTURE.md; docs/SCHEMA.md",
             "The video-to-table path for fixed cameras is described in docs/ARCHITECTURE.md but not built.")
    arch = [("01 / INPUT", "Trajectories", ["Open drone data, six recordings", "One 0.1 s grid, quality flags", "Cameras: described, not built"]),
            ("02 / MEASURE", "Safety measures", ["Smoothed motion", "2-D TTC, PET, DRAC", "Two-wheeler side clearance"]),
            ("03 / TEST", "Rank and stress-test", ["Hotspot cells and sites", "Changed assumptions, re-run", "Block bootstrap, split-half"]),
            ("04 / DELIVER", "JSON and dashboard", ["Schema-validated files", "Static site, no server", "Rule-based suggestions"])]
    for i, (n, head, items) in enumerate(arch):
        x = L + i * 3.13
        if i == 2:
            rect(s, x - 0.14, 1.85, 2.78, 4.0, outline=ORANGE, width=1.5)
        label(s, x, 2.05, 2.5, n, CHARCOAL)
        text(s, x, 2.4, 2.55, 0.35, head, 17, BOLD)
        line(s, x, 2.95, x + 2.5, 2.95, CHARCOAL, 1.25)
        for j, item in enumerate(items):
            text(s, x, 3.15 + j * 0.85, 2.45, 0.6, item, 13)
            line(s, x, 3.85 + j * 0.85, x + 2.5, 3.85 + j * 0.85)
        if i < 3:
            line(s, x + 2.68, 2.55, x + 2.95, 2.55, CHARCOAL, 1.25, arrow=True)

    # 7 index table beside a statement
    s = page(prs, 7, "What we add", "The measures are known; the tested pipeline is ours", "docs/METHODS.md; docs/VALIDATION.md; LICENSE",
             "Do not claim new metrics. TTC, PET and DRAC come from earlier traffic-safety research. What we add is an open, reproducible, two-wheeler-focused pipeline from trajectories to ranked, stability-tested hotspots. We have not surveyed all other tools, so we do not claim to be the first.")
    text(s, L, 2.0, 4.0, 3.0, "Break the ranking before you believe it.", 30, BOLD)
    text(s, L, 5.5, 3.9, 0.8, "TTC, PET and DRAC come from earlier traffic-safety research. We did not invent them.", 12, BODY, GREY)
    line(s, 4.95, 1.85, 4.95, 6.5)
    label(s, 5.3, 1.85, 1.4, "Layer")
    label(s, 6.9, 1.85, 2.4, "Item")
    label(s, 9.5, 1.85, 2.4, "Role")
    line(s, 5.3, 2.15, L + W, 2.15, CHARCOAL, 1.25)
    layers = [("DATA", "Open trajectories", "Anyone can rerun it (CC BY 4.0)"), ("FOCUS", "Two-wheeler events", "The headline population, not a filter"),
              ("TEST", "Sensitivity and resampling", "Every ranking is stressed before shown"), ("HONESTY", "Ties and flags drawn", "Overlaps and equal ranks stay visible"),
              ("OPEN", "MIT code, JSON schemas", "Reproducible from a clean clone")]
    for i, (a, b, c) in enumerate(layers):
        y = 2.3 + i * 0.82
        text(s, 5.3, y + 0.14, 1.4, 0.3, a, 11, MONO, ORANGE if a == "TEST" else CHARCOAL)
        text(s, 6.9, y + 0.12, 2.5, 0.55, b, 14, BOLD)
        text(s, 9.5, y + 0.14, 3.2, 0.55, c, 12)
        line(s, 5.3, y + 0.72, L + W, y + 0.72)

    # 8 evidence: big statistic, native ranking figure, what is not proven
    s = page(prs, 8, "Evidence", "The ranking holds when assumptions change", "results/<site>/sensitivity.json, reliability.json; results/sites.json",
             f"Stable in {held_s} tests (Kendall tau {tau_s}); split-half Spearman {split_s}. Counts range {count_s}. The one failure is DEL2 under 0.10 m position noise (top-10 overlap 0.6). DEL2 magnitude: {over_s} of serious+moderate events are overlapping boxes.")
    text(s, L, 1.75, 5.0, 1.7, held_s.replace(" of ", "/"), 100, BOLD, ORANGE)
    text(s, L, 3.45, 4.6, 0.6, f"tests where the hotspot ranking held. Counts did not: {count_s}.", 14, BOLD)
    ruled(s, L, 4.25, 4.6, [("Not validated against crashes", ""), ("No hand-labelled events yet", ""),
                            (f"DEL2 size inflated ({over_s} overlapping boxes)", ""), ("One recording per site", "")], 0.55, head_size=13)
    line(s, 5.55, 1.85, 5.55, 6.5)
    label(s, 5.9, 1.85, 6.5, "FIG. C — Serious + moderate events per 1,000 two-wheelers, 95% CI, log scale")
    lo, hi = 600.0, 13000.0

    def gx(v):
        return 6.9 + math.log(v / lo) / math.log(hi / lo) * 4.5

    for t in (1000, 2000, 5000, 10000):
        line(s, gx(t), 2.3, gx(t), 5.75)
        label(s, gx(t) - 0.5, 5.8, 1.0, f"{t:,}", GREY, PP_ALIGN.CENTER)
    order = ranking["by_risk_score"]
    for i, n in enumerate(order):
        d, y = sites[n], 2.5 + i * 0.56
        a, b = d["risk_score_ci95"]
        text(s, 5.9, y - 0.09, 0.9, 0.22, n, 11, MONO)
        line(s, gx(a), y, gx(b), y, CHARCOAL, 1.25)
        for v in (a, b):
            line(s, gx(v), y - 0.08, gx(v), y + 0.08, CHARCOAL, 1)
        rect(s, gx(d["risk_score"]) - 0.06, y - 0.06, 0.12, 0.12, fill=CHARCOAL)
        score = num(f"{n} score (95% CI)", f"{d['risk_score']:,.0f} ({a:,.0f}–{b:,.0f})", f"results/sites.json → {n}.risk_score, risk_score_ci95")
        text(s, gx(b) + 0.1, y - 0.09, 1.0, 0.22, score.split(" ")[0], 11, BODY)
    # tie bracket over the last chain of overlapping neighbours
    tied = [n for n in order if any(n in p for p in ranking["adjacent_overlapping_pairs"])]
    y0, y1 = 2.5 + order.index(tied[0]) * 0.56 - 0.15, 2.5 + order.index(tied[-1]) * 0.56 + 0.15
    for x1, y_a, x2, y_b in [(11.75, y0, 11.85, y0), (11.85, y0, 11.85, y1), (11.75, y1, 11.85, y1)]:
        line(s, x1, y_a, x2, y_b, CHARCOAL, 1)
    text(s, 11.95, (y0 + y1) / 2 - 0.12, 0.8, 0.25, "TIED", 11, MONO)
    text(s, 5.9, 6.15, 6.8, 0.4, f"{nsites} recordings, {mins_s} each, {tw_s} two-wheeler tracks. A screening index, not a probability.", 11, BODY, GREY)

    # 9 timeline and measured costs
    s = page(prs, 9, "Feasibility", "A first pilot needs one recording and a laptop", "docs/METRICS.md; docs/DASHBOARD.md; docs/ARCHITECTURE.md",
             f"Measured: conflict detection on DEL5 ({video} of video) took {runtime}, peak {memory}, on an 8-core laptop. This excludes extracting trajectories from video and the robustness suite. Camera deployment findings: PLACEHOLDER until docs/DEPLOYMENT_PATH.md is merged. No cost estimate yet.")
    for i, (v, d) in enumerate([(runtime, f"to detect conflicts in {video} of video"), (memory, "peak memory for that run"), (bundle, "of dashboard code; static files, no server")]):
        x = L + i * 4.15
        text(s, x, 1.9, 3.6, 0.7, v, 40, BOLD, ORANGE if i == 0 else CHARCOAL)
        text(s, x, 2.65, 3.4, 0.55, d, 12, BODY, GREY)
        if i:
            line(s, x - 0.3, 1.95, x - 0.3, 3.15)
    line(s, L, 4.0, L + W, 4.0, CHARCOAL, 1.25)
    stages = [("Built", "Engine, schema contract, dashboard, robustness tests on open drone data."),
              ("Pilot (proposed)", "Record one site, extract paths, run, and inspect the top three cells with the road agency."),
              ("Fixed cameras", "PLACEHOLDER: accuracy and cost from the video-to-trajectory study."),
              ("Check against crashes", "Compare ranks with police crash records. Not yet done.")]
    for i, (head, body) in enumerate(stages):
        x = L + i * 3.13
        rect(s, x, 3.92, 0.16, 0.16, fill=ORANGE if i == 0 else CHARCOAL)
        text(s, x, 4.3, 2.8, 0.35, head, 17, BOLD)
        text(s, x, 4.75, 2.7, 1.1, body, 13, BODY, GREY)
    text(s, L, 6.15, 11.5, 0.4, "Intended users (proposed): road agencies and traffic-police safety cells. Cost estimate: PLACEHOLDER.", 12)

    # 10 closing: case letters and a charcoal band
    s = page(prs, 10, "Team and roadmap", "Three people, one next step each", "docs/TEAM_BRIEF.md",
             "Close on the line in the band.")
    people = [("A", "Kumar", "Engine and integration", "Next: hand-label events to measure precision."), ("B", "Sathwik", "API, video-to-trajectory", "Next: test extraction from drone video."),
              ("C", "Mukundh", "Dashboard, video, deck", "Next: pilot view for a road agency.")]
    for i, (letter, name, role, nxt) in enumerate(people):
        x = L + i * 4.15
        text(s, x, 1.85, 1.5, 1.25, letter, 72, BOLD, CHARCOAL)
        text(s, x, 3.15, 3.5, 0.35, name, 17, BOLD)
        text(s, x, 3.55, 3.5, 0.3, role, 13)
        text(s, x, 3.95, 3.5, 0.5, nxt, 12, BODY, GREY)
        if i:
            line(s, x - 0.3, 1.95, x - 0.3, 4.4)
    rect(s, L, 4.9, W, 1.6, fill=CHARCOAL)
    text(s, L + 0.4, 5.3, W - 0.8, 0.8, [[("Rank the places, test the ranking, then go and ", IVORY), ("look.", ORANGE)]], 30, BOLD, IVORY, anchor=MSO_ANCHOR.MIDDLE)

    # hidden references
    s = page(prs, 11, "References", "Sources and licences", "as listed",
             "Hidden slide.")
    refs = ["MoRTH, Road Accidents in India 2024.",
            "Ali, Rao, Bhaskar, Chatterjee. Microscopic Vehicle Trajectories from Heterogeneous and Area-Based Traffic. Zenodo, CC BY 4.0.",
            "Associated paper: arXiv:2512.11898.",
            "Zenodo records 17745348 (DEL2), 17845856 (DEL3), 17948345 (DEL4), 19699751 (DEL5), 19699810 (NDA_1, NDA_2).",
            "Sample drone videos: Zenodo record 20276268, CC BY 4.0.",
            "Project code: MIT licence. Fonts and libraries: docs/THIRD_PARTY.md.",
            "Method, validation and limitations: docs/METHODS.md, VALIDATION.md, LIMITATIONS.md."]
    for i, r in enumerate(refs):
        y = 1.9 + i * 0.66
        text(s, L, y + 0.12, 0.6, 0.3, f"{i + 1:02d}", 12, MONO, ORANGE if i == 0 else CHARCOAL)
        text(s, L + 0.8, y + 0.12, W - 0.8, 0.4, r, 13)
        line(s, L, y + 0.58, L + W, y + 0.58)
    s._element.set("show", "0")

    prs.save(HERE / "deck.pptx")
    generated = load("manifest.json")["generated_at"][:10]
    md = ["# Numbers on the slides", "", f"Written by `build_deck.py` on {date.today()}. Results generated {generated}.", "",
          "| Number | Value | Source file → path | Date |", "|---|---|---|---|"]
    md += [f"| {n} | {v} | {src.replace('|', '/')} | {'MoRTH 2024' if 'MoRTH' in src else generated} |" for n, v, src in numbers]
    md += ["", "The MoRTH figures were checked against MoRTH, Road Accidents in India 2024; the page for each figure is in the source column.",
           "Method constants on the slides (5 m cells, 0.1 s grid, 0.10 m noise) are from docs/METHODS.md.", ""]
    (HERE / "NUMBERS.md").write_text("\n".join(md), encoding="utf-8")
    print(f"deck.pptx: {len(prs.slides)} slides ({len(numbers)} numbers recorded)")


if __name__ == "__main__":
    build()
