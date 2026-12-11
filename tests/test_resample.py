import numpy as np
import pytest

from conftest import make_raw
from nearmiss.resample import resample_tracks
from nearmiss.schema import validate_tracks


def test_constant_velocity_matches_analytic():
    # 10 m/s along x, 2 m/s along y, off-grid raw times (offset 0.037, step 0.0992)
    t = 0.037 + 0.0992 * np.arange(40)
    raw = make_raw([{"id": 7, "t": t, "x": 3 + 10 * t, "y": -4 + 2 * t, "v": np.hypot(10, 2), "h": np.arctan2(2, 10)}])
    out, stats = resample_tracks(raw, 0.1, 1.0)
    assert stats["n_tracks_out"] == 1
    assert np.allclose(out["x"], 3 + 10 * out["t"], atol=1e-9)
    assert np.allclose(out["y"], -4 + 2 * out["t"], atol=1e-9)
    assert np.allclose(out["speed_ms"], np.hypot(10, 2))
    assert np.allclose(out["heading_rad"], np.arctan2(2, 10))
    assert np.allclose(np.diff(out["t"]), 0.1)
    validate_tracks(out)


def test_no_extrapolation():
    t = 0.037 + 0.0992 * np.arange(40)
    raw = make_raw([{"id": 1, "t": t, "x": t, "y": 0}])
    out, _ = resample_tracks(raw, 0.1, 1.0)
    assert out["t"].min() >= t[0] - 1e-9 and out["t"].max() <= t[-1] + 1e-9
    assert out["t"].iloc[0] == pytest.approx(0.1)  # first grid point after 0.037
    assert out["t"].iloc[-1] == pytest.approx(np.floor(t[-1] / 0.1) * 0.1)


def test_grid_is_common_and_multiples_of_dt():
    a = make_raw([{"id": 1, "t": 0.013 + 0.0992 * np.arange(30), "x": 0, "y": 0},
                  {"id": 2, "t": 0.071 + 0.0992 * np.arange(30), "x": 5, "y": 0}])
    out, _ = resample_tracks(a, 0.1, 1.0)
    k = out["t"] / 0.1
    assert np.allclose(k, np.round(k), atol=1e-9)


def test_heading_interpolates_across_pi():
    t = np.arange(0, 2.01, 0.2)
    h = np.where(np.arange(len(t)) % 2 == 0, 3.10, -3.10)  # alternating just either side of +-pi
    raw = make_raw([{"id": 1, "t": t, "x": 0, "y": 0, "h": h}])
    out, _ = resample_tracks(raw, 0.1, 1.0)
    mid = out.loc[np.isclose(out["t"], 0.1), "heading_rad"].iloc[0]
    assert abs(abs(mid) - np.pi) < 1e-6  # halfway between 3.10 and -3.10 is +-pi, not 0
    assert out["heading_rad"].abs().min() > 3.0  # never swings through 0
    assert out["heading_rad"].abs().max() <= np.pi + 1e-12


def test_short_tracks_dropped_and_counted():
    raw = make_raw([{"id": 1, "t": np.arange(0, 0.55, 0.1), "x": 0, "y": 0},   # 0.5 s
                    {"id": 2, "t": np.arange(0, 2.05, 0.1), "x": 0, "y": 0},   # 2.0 s
                    {"id": 3, "t": [0.0], "x": 0, "y": 0}])                    # one sample
    out, stats = resample_tracks(raw, 0.1, 1.0)
    assert out["track_id"].unique().tolist() == [2]
    assert stats["dropped_short"] == 2 and stats["n_tracks_in"] == 3
    out2, stats2 = resample_tracks(raw, 0.1, 0.4)
    assert sorted(out2["track_id"].unique()) == [1, 2] and stats2["dropped_short"] == 1


def test_duplicate_timestamps_do_not_break_interpolation():
    t = np.r_[np.arange(0, 2.0, 0.1), 1.0]  # a repeated 1.0
    raw = make_raw([{"id": 1, "t": t, "x": t, "y": 0}])
    out, stats = resample_tracks(raw, 0.1, 1.0)
    assert stats["duplicate_rows_removed"] == 1
    assert np.allclose(out["x"], out["t"])


def test_per_track_attributes_kept():
    raw = make_raw([{"id": 5, "t": np.arange(0, 2, 0.1), "x": 0, "y": 0, "vtype": "bus", "w": 4.0, "l": 12.5}])
    out, _ = resample_tracks(raw)
    assert set(out["vtype"]) == {"bus"} and set(out["w"]) == {4.0} and set(out["l"]) == {12.5}
    assert out["track_id"].dtype == np.int64
