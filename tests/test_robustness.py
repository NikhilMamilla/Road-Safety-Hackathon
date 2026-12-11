"""Sensitivity suite and reliability on SYNTHETIC data."""

import numpy as np
import pandas as pd
import pytest

from conftest import cv, events_table, grid_tracks, tidy
from nearmiss import sensitivity as S
from nearmiss.hotspots import Grid
from nearmiss.reliability import reliability


def scene() -> pd.DataFrame:
    """SYNTHETIC: three rear-end approaches (two-wheeler behind a car) at different places and times."""
    parts = []
    for i, (x0, t0) in enumerate([(0.0, 0.0), (40.0, 20.0), (80.0, 40.0)]):
        parts.append(cv(10 * i + 1, "car", x0, 0.0, 5.0, 0.0, t0, t0 + 6))
        parts.append(cv(10 * i + 2, "two_wheeler", x0 - 10.0, 0.0, 8.0, 0.0, t0, t0 + 6, w=1.0, l=2.5))
    return tidy(*parts)


def test_variants_cover_the_spec(cfg):
    names = [v.name for v in S.variants(cfg)]
    assert names[0] == "baseline"
    assert {"footprint_scale_0.8", "footprint_scale_0.9", "footprint_scale_1.1", "footprint_scale_1.2"} <= set(names)
    assert {"smoothing_x0.5", "smoothing_x1.5", "noise_0.05m", "noise_0.1m"} <= set(names)
    assert {"ttc_thresholds_x0.8", "ttc_thresholds_x1.2"} <= set(names)


def test_reclassify_scales_ttc_thresholds_only(cfg):
    ev = events_table([{"ttc_min_s": 1.6}, {"ttc_min_s": 3.3}, {"ttc_min_s": np.inf, "pet_s": 0.5}])
    assert list(S.reclassify(ev, cfg, 1.0)["severity"]) == ["moderate", "minor", "serious"]
    assert list(S.reclassify(ev, cfg, 1.2)["severity"]) == ["serious", "moderate", "serious"]
    assert list(S.reclassify(ev, cfg, 0.8)["severity"]) == ["moderate", "minor", "serious"]


def test_noise_is_seeded_and_slice_clips(cfg):
    tr = grid_tracks(2, 1)
    a, b = S.add_noise(tr, 0.1, 7), S.add_noise(tr, 0.1, 7)
    assert a.equals(b) and not a["x"].equals(tr["x"])
    assert (a["x"] - tr["x"]).std() == pytest.approx(0.1, rel=0.2)
    sl = S.time_slice(tr, 4.0)
    assert sl["t"].max() == pytest.approx(4.0) and sl["track_id"].nunique() == 3


def test_compare_identical_and_reversed():
    base = pd.Series([5.0, 4.0, 3.0, 2.0, 1.0], index=[1, 2, 3, 4, 5])
    same = S.compare(base, base, base.index, k=3)
    assert same["kendall_tau"] == pytest.approx(1.0) and same["top_k_overlap"] == 1.0
    assert same["top3_in_variant_top3"] == 3
    rev = S.compare(base, base[::-1].set_axis(base.index), base.index, k=2)
    assert rev["kendall_tau"] == pytest.approx(-1.0) and rev["top_k_overlap"] == 0.0


def test_sensitivity_end_to_end_and_resume(cfg, tmp_path, monkeypatch):
    tr = scene()
    only = ["footprint_scale_1.2", "ttc_thresholds_x1.2", "noise_0.05m"]
    small = cfg.with_overrides({"sensitivity": {"min_cell_events": 1, "top_k": 3}})
    out = S.sensitivity(tr, small, cache_dir=tmp_path, only=only)
    rows = {r["variant"]: r for r in out["variants"]}
    assert set(rows) == {"baseline", *only}
    assert rows["baseline"]["n_events"] == 3
    assert rows["footprint_scale_1.2"]["n_events"] >= 3
    assert rows["footprint_scale_1.2"]["n_serious"] >= rows["baseline"]["n_serious"]
    assert out["verdict"].startswith("hotspot ranking")
    assert len(out["plot_data"]["cells"]) == len(out["plot_data"]["scores_by_variant"]["baseline"])

    def boom(*a, **k):
        raise AssertionError("should have been read from the cache")

    monkeypatch.setattr(S, "detect_conflicts", boom)
    again = S.sensitivity(tr, small, cache_dir=tmp_path, only=only)
    assert [r["n_events"] for r in again["variants"]] == [r["n_events"] for r in out["variants"]]


def test_unstable_ranking_is_reported(cfg, monkeypatch):
    """A variant that moves every event to another cell must be reported as NOT stable."""
    tr = grid_tracks(4, 0, length_m=200)
    base = events_table([{"x": 10.0 + 20 * i, "y": 1.0, "severity": "serious"} for i in range(5) for _ in range(i + 1)])
    moved = base.assign(x=100.0 - base["x"])  # mirror: the busiest cell becomes the quietest
    monkeypatch.setattr(S, "run_variant", lambda *a, **k: moved)
    c = cfg.with_overrides({"sensitivity": {"min_cell_events": 1, "top_k": 3}})
    out = S.sensitivity(tr, c, baseline_events=base, only=["footprint_scale_1.2"])
    assert out["unstable_variants"] == ["footprint_scale_1.2"]
    assert "NOT stable" in out["verdict"]


def _uniform_events(n_minutes: int, per_min: int, hot_share: float, seed: int = 0) -> pd.DataFrame:
    """SYNTHETIC: per minute, `per_min` events; a share of them in one hot cell, the rest spread out."""
    rng = np.random.default_rng(seed)
    rows = []
    for m in range(n_minutes):
        for _ in range(per_min):
            hot = rng.random() < hot_share
            x = 42.0 if hot else float(rng.integers(0, 20)) * 10 + 2.0
            rows.append({"t_start": m * 60 + float(rng.uniform(0, 59)), "x": x, "y": 1.0, "severity": "serious"})
    return events_table(rows)


def test_reliability_rates_and_determinism(cfg):
    tr = grid_tracks(4, 2, length_m=200, v=200 / 600)  # tracks span 600 s = 10 blocks
    ev = _uniform_events(10, 6, 0.5)
    c = cfg.with_overrides({"reliability": {"n_boot": 200, "n_split": 50, "n_minutes_draws": 20, "min_cell_events": 2}})
    r1, r2 = reliability(ev, tr, c), reliability(ev, tr, c)
    assert r1 == r2
    assert r1["n_blocks"] == 10 and r1["recording_minutes"] == pytest.approx(10.0)
    eph = r1["rates"]["events_per_hour"]
    assert eph["value"] == pytest.approx(60 * 6)
    assert eph["ci95"][0] <= eph["value"] <= eph["ci95"][1]
    assert r1["rates"]["serious_moderate_per_1000_two_wheelers"]["value"] == pytest.approx(1000 * 60 / 4)
    top = r1["hotspot_rank_ci"][0]
    assert (top["x_min"], top["rank"]) == (40.0, 1) and top["p_in_top_k"] == 1.0
    assert len(r1["minutes_needed"]["curve"]) == 5
    assert "NOT reached" in r1["minutes_needed"]["statement"] or r1["minutes_needed"]["minutes_to_target"]


def test_split_half_detects_a_strong_structure(cfg):
    tr = grid_tracks(2, 0, length_m=200, v=200 / 1200)  # 20 blocks
    rng = np.random.default_rng(1)
    rows = []
    for m in range(20):  # cell i gets ~ i events per minute: a stable, strongly ordered ranking
        for i in range(1, 8):
            rows += [{"t_start": m * 60 + 1.0, "x": i * 20 + 2.0, "y": 1.0, "severity": "minor"}] * int(rng.poisson(i))
    c = cfg.with_overrides({"reliability": {"n_boot": 50, "n_split": 50, "n_minutes_draws": 10, "top_k": 3}})
    r = reliability(events_table(rows), tr, c, Grid.from_tracks(tr, 5.0))
    assert r["split_half"]["spearman_mean"] > 0.8
    assert r["split_half"]["spearman_brown_full_length"] > r["split_half"]["spearman_mean"]


def test_tw_width_scales_only_two_wheelers_known_clearance(cfg):
    moto = cv(1, "two_wheeler", 0, 1.5, 10, 0, 0, 3, w=0.6, l=2.0)
    car = cv(2, "car", 3, 0, 10, 0, 0, 3, w=1.8, l=4.5)
    tr = tidy(moto, car)
    scaled = S.scale_tw_width(tr, 0.5)
    assert set(scaled.loc[scaled.vtype == "two_wheeler", "w"]) == {0.3}
    assert set(scaled.loc[scaled.vtype == "car", "w"]) == {1.8}
    v = S.tw_width_variants([0.5, 1.0])
    assert [x.name for x in v] == ["baseline", "tw_width_0.5"]
    base = S.run_variant(tr, cfg, v[0], None, 0)
    half = S.run_variant(tr, cfg, v[1], None, 0)
    # edge clearance 1.5 - 0.9 - 0.3 = 0.3 m at the default width; 1.5 - 0.9 - 0.15 = 0.45 m at half width
    assert base.lateral_clearance_min_m.iloc[0] == pytest.approx(0.3, abs=1e-6)
    assert half.lateral_clearance_min_m.iloc[0] == pytest.approx(0.45, abs=1e-6)


def test_sensitivity_accepts_a_custom_variant_list(cfg, tmp_path):
    small = cfg.with_overrides({"sensitivity": {"min_cell_events": 1, "top_k": 3}})
    out = S.sensitivity(scene(), small, cache_dir=tmp_path, variant_list=S.tw_width_variants([0.6, 1.4]))
    assert [r["variant"] for r in out["variants"]] == ["baseline", "tw_width_0.6", "tw_width_1.4"]
    assert all(r["kind"] in ("baseline", "tw_width") for r in out["variants"])
