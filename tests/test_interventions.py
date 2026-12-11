"""Each rule's trigger on SYNTHETIC events: fires above its threshold, stays silent below."""

import numpy as np
import pytest

from conftest import cv, events_table, grid_tracks, tidy
from nearmiss.hotspots import Grid
from nearmiss.interventions import evaluate, load_rules, site_stats, speed_diff_ms

RULES = load_rules()
GRID = Grid(0.0, 0.0, 5.0, 40, 4)


def fired(rows):
    ev = events_table(rows)
    if "speed_diff_ms" not in ev:
        ev["speed_diff_ms"] = 0.0
    stats, loc = site_stats(ev, GRID, 0.5)
    return {r["id"]: r for r in evaluate(RULES, stats, loc)}, stats


def test_rules_file_is_well_formed():
    assert {r["id"] for r in RULES} == {
        "R1_concentrated_serious",
        "R2_heavy_vehicle_close_passes",
        "R3_crossing_merging_cluster",
        "R4_speed_differential",
        "R5_vulnerable_road_users",
    }
    for r in RULES:
        assert r["reference"] == "to be verified before citation"
        assert r["status"] == "recommendation, not model-proven"


def test_r1_concentrated_serious():
    spread = [{"x": 5.0 * i + 1, "y": 1.0, "severity": "serious"} for i in range(20)]
    out, s = fired(spread)  # 1 of 20 per cell = 5 %
    assert "R1_concentrated_serious" not in out and s["top_cell_serious_share"] == pytest.approx(0.05)
    out, s = fired(spread + [{"x": 101.0, "y": 1.0, "severity": "serious"}] * 3)  # 3 of 23 in one cell
    r = out["R1_concentrated_serious"]
    assert r["location"]["x_min"] == 100.0 and r["evidence"][0]["value"] == pytest.approx(3 / 23)
    out, _ = fired([{"severity": "serious"}] * 5)  # 100 % but only 5 serious events: below the minimum count
    assert "R1_concentrated_serious" not in out


def test_r2_heavy_close_passes():
    car = [{"lateral_clearance_min_m": 0.3, "b_type": "car"}] * 16
    out, _ = fired(car + [{"lateral_clearance_min_m": 0.3, "b_type": "bus"}] * 4)  # 20 %
    assert "R2_heavy_vehicle_close_passes" not in out
    out, s = fired(car + [{"lateral_clearance_min_m": 0.3, "b_type": "heavy"}] * 6)  # 6 / 22
    assert "R2_heavy_vehicle_close_passes" in out and s["close_pass_heavy_share"] == pytest.approx(6 / 22)
    out, _ = fired([{"lateral_clearance_min_m": 0.3, "b_type": "bus"}] * 10)  # too few passes
    assert "R2_heavy_vehicle_close_passes" not in out


def test_r3_crossing_cluster():
    out, _ = fired([{"conflict_type": "crossing", "x": 51.0, "y": 6.0}] * 9)
    assert "R3_crossing_merging_cluster" not in out
    out, _ = fired(
        [{"conflict_type": "crossing", "x": 51.0, "y": 6.0}] * 6
        + [{"conflict_type": "merging_diverging", "x": 52.0, "y": 7.0}] * 4
    )
    assert out["R3_crossing_merging_cluster"]["location"] == {"ix": 10, "iy": 1, "x_min": 50.0, "y_min": 5.0}


def test_r4_speed_differential():
    ev = events_table([{"severity": "moderate"}] * 20)
    for diff, expect in ((5.0, False), (6.0, True)):  # 5 m/s = 18 km/h, 6 m/s = 21.6 km/h
        ev["speed_diff_ms"] = diff
        stats, loc = site_stats(ev, GRID, 0.5)
        assert ("R4_speed_differential" in {r["id"] for r in evaluate(RULES, stats, loc)}) is expect


def test_r5_vulnerable_road_users():
    ped = {"a_type": "pedestrian", "b_type": "two_wheeler", "involves_pedestrian_or_bicycle": True}
    out, _ = fired([{**ped, "severity": "moderate"}] * 4 + [{**ped, "severity": "minor"}] * 5)
    assert "R5_vulnerable_road_users" not in out
    out, _ = fired([{**ped, "severity": "serious"}] * 5)
    assert out["R5_vulnerable_road_users"]["evidence"][0]["value"] == 5


def test_no_events_triggers_nothing():
    out, _ = fired([])
    assert out == {}


def test_unknown_metric_is_an_error():
    with pytest.raises(KeyError, match="unknown metric"):
        evaluate([{**RULES[0], "trigger": [{"metric": "nope", "op": ">=", "value": 1}]}], {})


def test_speed_diff_lookup():
    tr = tidy(cv(1, "two_wheeler", 0, 0, 10, 0, 0, 5), cv(2, "car", 0, 5, 4, 0, 0, 5))
    ev = events_table([{"a_id": 1, "b_id": 2, "t_at_ttc_min": 2.3}, {"a_id": 1, "b_id": 9, "t_at_ttc_min": 1.0}])
    d = speed_diff_ms(ev, tr, 0.1)
    assert d[0] == pytest.approx(6.0) and np.isnan(d[1])
    assert len(grid_tracks()) > 0
