"""Speed-cap counterfactual on a SYNTHETIC rear-end approach."""

import numpy as np
import pytest

from conftest import cv, tidy
from nearmiss import export as X
from nearmiss.counterfactual import LABEL, cap_speeds, counterfactual


def approach():
    """SYNTHETIC: a two-wheeler at 15 m/s closes on a car at 5 m/s from 30 m behind."""
    return tidy(
        cv(1, "car", 30.0, 0.0, 5.0, 0.0, 0.0, 10.0), cv(2, "two_wheeler", 0.0, 0.0, 15.0, 0.0, 0.0, 10.0, w=1, l=2.5)
    )


def test_cap_slows_only_inside_the_zone():
    tr = approach()
    out = cap_speeds(tr, (0.0, 200.0, -5.0, 5.0), cap_ms=6.0, dt=0.1)
    tw = out[out["track_id"] == 2]
    assert tw["speed_ms"].iloc[5:-5].max() == pytest.approx(6.0, abs=0.05)
    assert tw["t"].max() == pytest.approx(150.0 / 6.0, abs=0.1)  # same 150 m path, now at 6 m/s
    car = out[out["track_id"] == 1]
    assert np.allclose(car["x"].to_numpy(), tr[tr["track_id"] == 1]["x"].to_numpy())  # 5 m/s: under the cap
    outside = cap_speeds(tr, (500.0, 600.0, -5.0, 5.0), 6.0, 0.1)
    assert outside.equals(tr)


def test_counterfactual_removes_the_conflict_and_is_labelled(cfg):
    res = counterfactual(approach(), cfg, (0.0, 200.0, -5.0, 5.0), cap_kmh=6.0 * 3.6, site="SYN")
    sm = res["serious_moderate_tw"]
    assert sm["observed_all"] >= 1 and sm["counterfactual_all"] < sm["observed_all"]
    assert res["label"] == LABEL == "model-based first-order estimate, not an observed effect"
    assert res["n_tracks_slowed"] == 1
    X.validate("counterfactual", X.clean(res))


def test_top_hotspot_counterfactual_structure_subset_check_and_schema(cfg):
    from nearmiss.conflicts import detect_conflicts
    from nearmiss.counterfactual import CAP_FRACTIONS, FOOTPRINT_SCALES, top_hotspot_counterfactual
    from nearmiss.hotspots import hotspot_cells

    tr = approach()
    ev = detect_conflicts(tr, cfg.with_overrides({"pairs": {"all_pairs": True}}))
    cells, grid = hotspot_cells(ev, tr, cfg.hotspots, cfg.metrics.lateral.close_pass_lateral_m, cfg.resample.dt)
    res = top_hotspot_counterfactual(tr, ev, cells, grid.cell, cfg, "SYN")
    X.validate("counterfactual", X.clean(res))
    assert res["schema_version"] == X.SCHEMA_VERSION == "1.1.0"
    assert res["statement"].startswith(LABEL)
    assert res["subset_check"]["match"] and res["subset_check"]["full_run_in_cell"] >= 1
    assert len(res["scenarios"]) == len(CAP_FRACTIONS) * len(FOOTPRINT_SCALES)
    p85 = res["speed_p85_kmh"]
    for s in res["scenarios"]:
        assert s["cap_kmh"] == pytest.approx(s["cap_fraction"] * p85)
        lo, hi = s["change_in_cell_ci95"]
        assert lo <= hi
    strong = next(s for s in res["scenarios"] if s["cap_fraction"] == 0.4 and s["footprint_scale"] == 1.0)
    assert strong["counterfactual_in_cell"] <= strong["observed_in_cell"]
    # the 1.0.0 single-scenario fields hold the primary scenario (cap 60 %, scale 1.0)
    prim = next(s for s in res["scenarios"] if s["cap_fraction"] == 0.6 and s["footprint_scale"] == 1.0)
    assert res["cap_kmh"] == prim["cap_kmh"] and res["serious_moderate_tw"]["change_in_zone"] == prim["change_in_zone"]


def test_old_1_0_0_documents_still_validate():
    doc = {"schema_version": "1.0.0", "site": "A", "label": LABEL, "zone": {"x_min": 0, "x_max": 1, "y_min": 0,
           "y_max": 1}, "cap_kmh": 30, "n_tracks_slowed": 0, "assumptions": "x", "serious_moderate_tw": {
           k: 0 for k in ("observed_all", "counterfactual_all", "change_all", "observed_in_zone",
                          "counterfactual_in_zone", "change_in_zone")}}
    X.validate("counterfactual", doc)


def test_checkpoint_reuses_finished_scenarios_and_matches_a_fresh_run(cfg, tmp_path, monkeypatch):
    import nearmiss.counterfactual as cf_mod
    from nearmiss.conflicts import detect_conflicts
    from nearmiss.hotspots import hotspot_cells

    tr = approach()
    ev = detect_conflicts(tr, cfg.with_overrides({"pairs": {"all_pairs": True}}))
    cells, grid = hotspot_cells(ev, tr, cfg.hotspots, cfg.metrics.lateral.close_pass_lateral_m, cfg.resample.dt)
    first = cf_mod.top_hotspot_counterfactual(tr, ev, cells, grid.cell, cfg, "SYN", tmp_path)
    assert len(list(tmp_path.glob("cf_*.json"))) == len(first["scenarios"])

    def boom(*a, **k):
        raise AssertionError("detection re-run although every scenario is checkpointed")

    monkeypatch.setattr(cf_mod, "detect_conflicts", boom)
    again = cf_mod.top_hotspot_counterfactual(tr, ev, cells, grid.cell, cfg, "SYN", tmp_path)
    assert again == first
    # a checkpoint made under a different key (here: a different site) is not reused
    monkeypatch.undo()
    other = cf_mod.top_hotspot_counterfactual(tr, ev, cells, grid.cell, cfg, "OTHER", tmp_path)
    assert other["site"] == "OTHER"
