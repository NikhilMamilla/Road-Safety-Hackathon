"""Exposure, hotspots and close-pass profile on SYNTHETIC tables."""

import numpy as np
import pandas as pd
import pytest

from conftest import events_table, grid_tracks
from nearmiss.closepass import closepass_profile, passed_type
from nearmiss.exposure import exposure
from nearmiss.hotspots import Axis, Grid, hotspot_cells, longitudinal_profile, rank_desc


def test_exposure_rates(cfg):
    tracks = grid_tracks(n_tw=4, n_car=2, length_m=100, v=10)  # 6 tracks x 10 s, duration 10 s
    ev = events_table(
        [
            {"severity": "serious"},
            {"severity": "moderate", "lateral_clearance_min_m": 0.3},
            {"severity": "minor", "lateral_clearance_min_m": 0.8},
            {"severity": "serious", "a_type": "car", "b_type": "bus"},  # not a two-wheeler event
        ]
    )
    e = exposure(tracks, ev, close_pass_m=0.5, dt=0.1)
    assert e["n_tracks"] == 6 and e["n_two_wheelers"] == 4
    assert e["counts_by_vtype"] == {"car": 2, "two_wheeler": 4}
    assert e["duration_s"] == pytest.approx(10.0)
    assert e["vehicle_hours"] == pytest.approx(6 * 101 * 0.1 / 3600)
    assert e["n_events"] == 3 and e["n_events_all"] == 4
    assert e["events_per_hour"] == pytest.approx(3 / (10 / 3600))
    assert e["serious_moderate_per_1000_two_wheelers"] == pytest.approx(1000 * 2 / 4)
    assert e["close_passes_per_1000_two_wheelers"] == pytest.approx(1000 * 1 / 4)


def test_exposure_no_two_wheelers_gives_none(cfg):
    tracks = grid_tracks(n_tw=0, n_car=2)
    e = exposure(tracks, events_table([]), 0.5)
    assert e["serious_moderate_per_1000_two_wheelers"] is None


def test_known_hotspot_is_rank_one(cfg):
    tracks = grid_tracks(n_tw=4, n_car=2, length_m=100)
    rows = [{"x": 42.0, "y": 2.0, "severity": "serious"}] * 6  # the planted hotspot: cell [40,45) x [0,5)
    rows += [{"x": 17.0 + 10 * i, "y": 1.0, "severity": "minor"} for i in range(5)]
    rows += [{"x": 72.0, "y": 1.0, "severity": "moderate", "a_type": "car", "b_type": "car"}] * 9  # not headline
    cells, grid = hotspot_cells(events_table(rows), tracks, cfg.hotspots, 0.5, 0.1)
    top = cells.iloc[0]
    assert (top["x_min"], top["y_min"], top["rank"]) == (40.0, 0.0, 1)
    assert top["n_events"] == 6 and top["n_serious"] == 6 and top["score"] == pytest.approx(6 * 3.0)
    car_cell = cells[(cells["x_min"] == 70.0)].iloc[0]
    assert car_cell["n_events"] == 0 and car_cell["all_n_events"] == 9 and pd.isna(car_cell["rank"])
    # coverage: the 5 vehicles on y = 0..4 pass through x in [40, 45); each spends 0.5 s there
    assert top["passes"] == 5 and top["track_seconds"] == pytest.approx(5 * 0.5)  # y=5 track is in the next row
    assert pd.isna(top["score_per_100_passes"])  # 5 passes < min_passes (20)


def test_per_pass_score_and_rank(cfg):
    tracks = grid_tracks(n_tw=25, n_car=0, length_m=50)  # y = 0..24: cells [0,5) hold 5 tracks each
    hs = cfg.hotspots.model_copy(update={"min_passes": 3})
    rows = [{"x": 2.0, "y": 1.0, "severity": "serious"}, {"x": 2.0, "y": 21.0, "severity": "minor"}]
    cells, _ = hotspot_cells(events_table(rows), tracks, hs, 0.5, 0.1)
    a = cells[cells["y_min"] == 0.0].iloc[0]
    assert a["passes"] == 5 and a["score_per_100_passes"] == pytest.approx(100 * 3 / 5)
    assert a["rank_per_100_passes"] == 1


def test_rank_ties_are_deterministic():
    s = pd.Series([2.0, 5.0, 5.0, 1.0], index=[10, 11, 12, 13])
    r = rank_desc(s, pd.Series([0, 1, 3, 0], index=s.index))
    assert list(r) == [3, 2, 1, 4]


def test_grid_index_and_axis():
    tracks = grid_tracks(n_tw=2, n_car=0, length_m=100)
    g = Grid.from_tracks(tracks, 5.0)
    assert (g.x0, g.y0, g.nx, g.ny) == (0.0, 0.0, 21, 1)
    assert list(g.index([0.0, 4.99, 5.0, 1e6], [0, 0, 0, 0])) == [0, 0, 1, 20]
    ax = Axis.from_tracks(tracks)
    assert abs(ax.direction[0]) == pytest.approx(1.0, abs=1e-6) and ax.direction[0] > 0
    assert ax.s_max - ax.s_min == pytest.approx(100.0)


def test_longitudinal_profile_counts_every_segment(cfg):
    tracks = grid_tracks(n_tw=3, n_car=0, length_m=100)
    rows = [{"x": 55.0, "y": 1.0, "severity": "serious"}] * 3 + [{"x": 5.0, "y": 1.0, "severity": "minor"}]
    prof, ax = longitudinal_profile(events_table(rows), tracks, cfg.hotspots, 0.5)
    assert len(prof) == 11 and prof["n_events"].sum() == 4
    seg = prof.loc[prof["score"].idxmax()]
    assert seg["n_serious"] == 3 and seg["s_end_m"] - seg["s_start_m"] == 10.0
    assert (prof["passes"] == 3).all()


def test_closepass_profile(cfg):
    rows = [
        {
            "lateral_clearance_min_m": 0.2,
            "b_type": "bus",
            "rel_speed_at_ttc_min_ms": 1.0,
            "conflict_type": "side_by_side",
        },
        {"lateral_clearance_min_m": 0.7, "b_type": "bus", "rel_speed_at_ttc_min_ms": 6.0},
        {"lateral_clearance_min_m": 0.4, "a_type": "car", "b_type": "two_wheeler", "rel_speed_at_ttc_min_ms": 12.0},
        {"lateral_clearance_min_m": 5.0, "b_type": "two_wheeler"},  # above the last bin edge
        {"lateral_clearance_min_m": 0.1, "a_type": "car", "b_type": "bus"},  # no two-wheeler: excluded
        {"lateral_clearance_min_m": np.inf},  # not a pass: excluded
    ]
    p = closepass_profile(events_table(rows), cfg.closepass)
    assert p["n_passes"] == 4
    assert p["below_threshold"] == {"0.5": 2, "1": 3}
    assert p["histogram"]["n_above_last_edge"] == 1 and sum(p["histogram"]["counts"]) == 3
    assert p["by_passed_type"]["bus"]["below_threshold"] == {"0.5": 1, "1": 2}
    assert p["by_passed_type"]["car"]["below_threshold"] == {"0.5": 1, "1": 1}
    assert p["by_speed_band"]["0-2"]["below_threshold"]["0.5"] == 1
    assert p["by_speed_band"][">=10"]["below_threshold"]["0.5"] == 1
    assert p["by_conflict_type"]["side_by_side"]["0.5"] == 1


def test_passed_type_two_two_wheelers():
    ev = events_table([{"a_type": "two_wheeler", "b_type": "two_wheeler"}, {"a_type": "bus", "b_type": "two_wheeler"}])
    assert list(passed_type(ev)) == ["two_wheeler", "bus"]
