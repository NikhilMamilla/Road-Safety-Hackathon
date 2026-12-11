"""Failure-case selection, event plots, label sampling and label scoring on SYNTHETIC data."""

import pandas as pd
import pytest

from conftest import cv, events_table, tidy
from nearmiss.validation import (
    cohen_kappa,
    failure_cases,
    plot_event,
    score_labels,
    stratified_sample,
)


def test_failure_cases_one_kind_per_event():
    ev = events_table(
        [
            {"quality_flags": ["possible_id_switch", "short_track"], "severity": "serious"},
            {"quality_flags": ["short_track"]},
            {"conflict_type": "side_by_side", "t_start": 0.0, "t_end": 4.0, "lateral_clearance_min_m": 0.4},
            {"conflict_type": "side_by_side", "t_start": 0.0, "t_end": 1.0, "lateral_clearance_min_m": 0.4},
            {"quality_flags": ["stationary_involved"]},
            {},
        ]
    )
    fc = failure_cases(ev, per_kind=5)
    assert fc["conflict_id"].is_unique
    kinds = dict(zip(fc["conflict_id"], fc["kind"], strict=True))
    assert kinds == {
        "syn000000": "possible_id_switch",
        "syn000002": "parallel_constant_clearance",
        "syn000004": "stationary_adjacent",
        "syn000001": "very_short_track",
    }


def test_plot_event_writes_png(tmp_path):
    pytest.importorskip("matplotlib")
    tr = tidy(cv(1, "two_wheeler", 0, 0, 8, 0, 0, 6, w=1, l=2.5), cv(2, "car", 10, 0, 5, 0, 0, 6))
    ev = events_table([{"a_id": 1, "b_id": 2, "t_start": 1.0, "t_end": 2.0, "t_at_ttc_min": 1.5, "x": 12.0}])
    p = plot_event(tr, ev.iloc[0].to_dict(), tmp_path / "e.png", caption="SYNTHETIC test")
    assert p.exists() and p.read_bytes()[:4] == b"\x89PNG"


def test_stratified_sample_covers_strata():
    rows = [{"site": s, "severity": v} for s in ("A", "B") for v in ("serious", "moderate", "minor") for _ in range(20)]
    ev = events_table(rows)
    smp = stratified_sample(ev, 48, seed=1)
    assert len(smp) == 48 and smp["conflict_id"].is_unique
    assert smp.groupby(["site", "severity"]).size().min() == 8
    assert smp.equals(stratified_sample(ev, 48, seed=1))


def test_cohen_kappa_known_values():
    assert cohen_kappa(["yes", "no"] * 5, ["yes", "no"] * 5) == pytest.approx(1.0)
    # textbook 2x2: a=[yes x20 agree, yes/no 5, no/yes 10, no x15] -> po=0.7, pe=0.5 -> kappa 0.4
    a = ["yes"] * 25 + ["no"] * 25
    b = ["yes"] * 20 + ["no"] * 5 + ["yes"] * 10 + ["no"] * 15
    assert cohen_kappa(a, b) == pytest.approx(0.4)
    assert cohen_kappa([], []) is None


def test_score_labels_synthetic_sheets():
    ids = [f"e{i}" for i in range(10)]
    a = pd.DataFrame({"event_id": ids, "label": ["yes"] * 6 + ["no"] * 3 + ["unsure"]})
    b = pd.DataFrame({"event_id": ids, "label": ["YES"] * 5 + ["no"] * 4 + [""]})
    s = score_labels(a, b)
    assert s["n_labelled_a"] == 10 and s["n_labelled_b"] == 9 and s["n_both"] == 9
    assert s["precision_a"] == pytest.approx(6 / 9) and s["precision_b"] == pytest.approx(5 / 9)
    assert s["raw_agreement"] == pytest.approx(8 / 9)
    assert s["precision_consensus"] == pytest.approx(5 / 8)
    assert 0 < s["cohen_kappa"] < 1


def test_score_labels_rejects_unknown_labels():
    a = pd.DataFrame({"event_id": ["e1"], "label": ["maybe"]})
    with pytest.raises(ValueError, match="labels must be one of"):
        score_labels(a, a)


def test_score_labels_script_on_synthetic_csvs(tmp_path, capsys):
    import importlib.util
    from pathlib import Path

    spec = importlib.util.spec_from_file_location(
        "score_labels", Path(__file__).resolve().parents[1] / "scripts" / "score_labels.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    ids = [f"e{i}" for i in range(4)]
    pd.DataFrame({"event_id": ids, "label": ["yes", "yes", "no", "no"], "labeller": "A"}).to_csv(tmp_path / "a.csv")
    pd.DataFrame({"event_id": ids, "label": ["yes", "no", "no", "no"], "labeller": "B"}).to_csv(tmp_path / "b.csv")
    out = mod.main([str(tmp_path / "a.csv"), str(tmp_path / "b.csv")])
    assert out["precision_a"] == 0.5 and out["precision_b"] == 0.25 and out["cohen_kappa"] == pytest.approx(0.5)
    assert '"cohen_kappa"' in capsys.readouterr().out
