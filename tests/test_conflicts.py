from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from conftest import cv, tidy
from nearmiss import conflicts as C
from nearmiss.config import load_config
from nearmiss.kinematics import add_kinematics
from nearmiss.metrics import State, ttc_2d
from nearmiss.pairs import generate_pairs

CFG = load_config()


def run(*tracks, cfg=CFG, **kw):
    return C.detect_conflicts(tidy(*tracks), cfg, site="T", **kw)


def piecewise(id_, vtype, x0, segments, w=2.0, l=5.0):  # noqa: E741
    """Straight track along +x whose speed is piecewise constant: segments = [(duration_s, speed_ms), ...]."""
    frames, x, t = [], x0, 0.0
    for dur, v in segments:
        frames.append(cv(id_, vtype, x, 0, v, 0, t, t + dur, w=w, l=l).iloc[(1 if frames else 0) :])
        x, t = x + v * dur, t + dur
    return pd.concat(frames, ignore_index=True)


def rear_end(t1=1.0):
    # follower two-wheeler (l 2.5) 10 m/s; lead car (l 5) 5 m/s; footprint gap 10 m at t=0 => centres 13.75 m apart
    return cv(1, "two_wheeler", 0, 0, 10, 0, 0, t1, w=1.0, l=2.5), cv(2, "car", 13.75, 0, 5, 0, 0, t1, w=2.0, l=5.0)


def test_rear_end_event_known_answer():
    ev = run(*rear_end(1.0))
    assert len(ev) == 1
    e = ev.iloc[0]
    # constant velocities: TTC = 2 - t, so over t in [0, 1] the minimum is 1.0 s, reached at t = 1
    assert e.ttc_min_s == pytest.approx(1.0, abs=1e-4) and e.t_at_ttc_min == pytest.approx(1.0)
    assert e.conflict_type == "following" and e.severity == "serious" and e.involves_two_wheeler
    assert (e.a_id, e.b_id) == (1, 2) and e.a_type == "two_wheeler"
    assert e.approach_angle_deg == pytest.approx(0.0, abs=1e-3) and e.rel_speed_at_ttc_min_ms == pytest.approx(
        5.0, abs=1e-3
    )
    assert e.drac_max_ms2 == pytest.approx(25 / (2 * 5.0), abs=1e-3)  # at t=1 the gap is 5 m: 5^2 / (2 * 5)
    assert e.t_start == 0.0 and e.t_end == pytest.approx(1.0)


def test_pair_timestep_table_matches_known_answers():
    kin = add_kinematics(tidy(*rear_end(1.0)))
    ps = generate_pairs(kin, CFG.pairs)
    pt = C.pair_metrics(kin, ps.ia, ps.ib, CFG)
    first = pt.iloc[0]
    assert first.gap == pytest.approx(10.0, abs=1e-5) and first.ttc == pytest.approx(2.0, abs=1e-5)
    assert first.drac == pytest.approx(1.25, abs=1e-5) and first.closing == pytest.approx(5.0, abs=1e-5)


def test_head_on_is_opposing():
    # footprint gap 20 m, 10 m/s closing: TTC 2.0 s
    a = cv(1, "two_wheeler", 0, 0, 5, 0, 0, 1.0, w=1.0, l=2.5)
    b = cv(2, "car", 20 + 3.75, 0, -5, 0, 0, 1.0, w=2.0, l=5.0)
    ev = run(a, b)
    assert (
        len(ev) == 1 and ev.conflict_type[0] == "opposing" and ev.ttc_min_s[0] == pytest.approx(1.0, abs=1e-3)
    )  # 2 - t at t=1
    assert ev.approach_angle_deg[0] == pytest.approx(180.0, abs=0.1)


def test_crossing_event_and_pet():
    # two-wheeler along +x through the origin at t=5; car along +y through the origin at t=6.5
    a = cv(1, "two_wheeler", -50, 0, 10, 0, 0, 10, w=1.9, l=4.0)
    b = cv(2, "car", 0, -65, 0, 10, 0, 10, w=1.9, l=4.0)
    ev = run(a, b)
    assert len(ev) >= 1
    e = ev.iloc[ev.pet_s.argmin()]
    assert e.pet_s == pytest.approx(1.0, abs=0.1) and e.conflict_type == "crossing"
    assert e.approach_angle_deg == pytest.approx(90.0, abs=0.1)


@pytest.mark.parametrize(
    "a, b",
    [
        (cv(1, "two_wheeler", 0, 0, 5, 0), cv(2, "car", 20, 0, 10, 0)),  # diverging
        (cv(1, "two_wheeler", 0, 0, 10, 0), cv(2, "car", 0, 4, 10, 0)),  # parallel, 4 m apart, same speed
        (cv(1, "two_wheeler", 0, 0, 5, 0), cv(2, "car", 10, 8, 5, 0)),  # parallel, offset ahead
    ],
)
def test_no_events_for_diverging_or_parallel(a, b):
    assert len(run(a, b)) == 0


def test_close_pass_event_from_parallel_pair():
    # lateral edge clearance 1.5 - 0.9 - 0.3 = 0.3 m (< 0.5 m): TTC infinite but a close-pass event
    moto = cv(1, "two_wheeler", 0, 1.5, 10, 0, 0, 3, w=0.6, l=2.0)
    car = cv(2, "car", 3, 0, 10, 0, 0, 3, w=1.8, l=4.5)
    ev = run(moto, car)
    assert len(ev) == 1
    e = ev.iloc[0]
    assert np.isinf(e.ttc_min_s) and e.lateral_clearance_min_m == pytest.approx(0.3, abs=1e-6) and e.severity == "minor"
    assert e.conflict_type == "side_by_side"


def test_stationary_pair_gives_no_events():
    assert len(run(cv(1, "two_wheeler", 0, 0, 0, 0, heading=0.0), cv(2, "car", 3, 0, 0, 0, heading=0.0))) == 0


def test_unreliable_stationary_track_yields_no_events_and_is_counted():
    parked = cv(2, "car", 30, 0, 0, 0, 0, 5, heading=0.0)  # never moves: heading unreliable
    ev = run(cv(1, "two_wheeler", 0, 0, 10, 0, 0, 3), parked)
    assert len(ev) == 0 and ev.attrs["summary"]["pairs"]["excluded_unreliable_heading"] > 0


def test_stationary_after_moving_keeps_pair_and_flags_stationary():
    stopped = pd.concat([cv(2, "car", 20, 0, 5, 0, 0, 1.0), cv(2, "car", 25, 0, 0, 0, 1.1, 6.0, heading=0.0)])
    ev = run(cv(1, "two_wheeler", 0, 0, 8, 0, 0, 3.0), stopped)
    assert len(ev) >= 1 and any("stationary_involved" in f for f in ev.quality_flags)


def test_weaving_two_wheeler_uses_2d_ttc():
    car = cv(1, "car", 0, 0, 10, 0, 0, 0.2, w=1.8, l=4.5)
    moto = cv(2, "two_wheeler", 3, -6, 10, 8, 0, 0.2, w=0.8, l=2.0)  # same forward speed, cuts in sideways
    ev = run(car, moto)
    a, b = State.of(x=0, vx=10, w=1.8, l=4.5), State.of(x=3, y=-6, vx=10, vy=8, h=np.arctan2(8, 10), w=0.8, l=2.0)
    ttc0 = float(ttc_2d(a, b, 6.0))
    assert 0.3 < ttc0 < 1.0  # finite although the longitudinal closing speed is zero
    assert len(ev) == 1 and ev.ttc_min_s[0] == pytest.approx(ttc0 - 0.2, abs=1e-3)  # TTC = ttc0 - t
    assert ev.approach_angle_deg[0] == pytest.approx(np.degrees(np.arctan2(8, 10)), abs=0.1)


def test_merge_steps_groups_consecutive_flags_and_splits_on_gap():
    pair = np.zeros(6, dtype=np.int64)
    k = np.array([10, 11, 12, 14, 20, 21])  # 0.1 s steps: 12->14 is 0.2 s (merge), 14->20 is 0.6 s (split)
    p, k0, k1 = C.merge_steps(pair, k, 0.5, 0.1)
    assert (p.tolist(), k0.tolist(), k1.tolist()) == ([0, 0], [10, 20], [14, 21])
    _, k0, _ = C.merge_steps(pair, k, 0.6, 0.1)  # exactly 0.6 s gap still merges
    assert k0.tolist() == [10]
    p, _, _ = C.merge_steps(np.array([0, 0, 1]), np.array([5, 6, 7]), 0.5, 0.1)  # different pairs never merge
    assert p.tolist() == [0, 1]


def test_end_to_end_one_event_then_two_events():
    follower = cv(1, "two_wheeler", 0, 0, 10, 0, 0, 4.5, w=1.0, l=2.5)
    # leader at 5 m/s (closing), then 15 m/s for 1.5 s (pulling away), then 5 m/s again (closing again)
    one = piecewise(2, "car", 13.75 + 2.0, [(4.5, 5.0)])
    ev = run(follower, one)
    assert len(ev) == 1  # a long continuous approach is ONE event, not one per frame
    two = piecewise(2, "car", 13.75 + 2.0, [(1.5, 5.0), (1.5, 15.0), (1.5, 5.0)])
    ev2 = run(follower, two)
    assert len(ev2) == 2 and ev2.conflict_id.nunique() == 2
    assert ev2.t_start[1] - ev2.t_end[0] > CFG.conflicts.merge_gap_s  # separated by more than the merge gap


def test_determinism_and_ids():
    tracks = list(rear_end()) + [
        cv(3, "two_wheeler", 5, 2.0, 9, 0, 0, 2.0, w=0.6, l=2.0),
        cv(4, "car", 30, -3, -6, 1, 0, 3.0),
    ]
    a, b = run(*tracks), run(*tracks)
    pd.testing.assert_frame_equal(a, b)
    assert a.conflict_id.is_unique and a.conflict_id.str.len().eq(12).all()
    assert C.event_id("S", 4, 9, 12.3) == C.event_id("S", 9, 4, 12.3) != C.event_id("S", 4, 9, 12.4)


def test_footprint_scale_never_increases_min_ttc():
    tracks = rear_end(1.0)
    base = run(*tracks)["ttc_min_s"].min()
    scaled = run(*tracks, cfg=CFG.with_overrides({"metrics": {"footprint_scale": 1.2}}))["ttc_min_s"].min()
    assert scaled <= base
    assert base - scaled == pytest.approx(
        0.2 * (2.5 + 5.0) / 2 / 5.0, abs=1e-3
    )  # gap shrinks by 0.2*(l_a+l_b)/2 = 0.75 m


def test_events_table_structure_and_severity():
    ev = run(*rear_end())
    assert list(ev.columns) == C.EVENT_COLUMNS
    assert set(ev.severity) <= {"serious", "moderate", "minor"} and set(ev.severity_data_driven) <= {
        "serious",
        "moderate",
        "minor",
    }
    assert isinstance(ev.quality_flags[0], list)


def test_conflict_type_bands():
    cfg = CFG
    ang = np.array([0.0, 0.0, 45.0, 90.0, 170.0])
    ha = np.zeros(5)
    hb = np.radians(ang)
    dx = np.array([10.0, 3.0, 5.0, 5.0, 5.0])  # 10 m ahead: beyond (4 + 4) / 2; 3 m: footprints overlap lengthwise
    dy = np.array([0.5, 1.5, 5.0, 5.0, 0.0])
    t = C.conflict_type(ang, ha, hb, dx, dy, np.full(5, 4.0), np.full(5, 4.0), cfg)
    assert t.tolist() == ["following", "side_by_side", "merging_diverging", "crossing", "opposing"]


DEL5 = Path(__file__).resolve().parents[1] / "data" / "raw" / "DEL5" / "DEL_5.csv"


@pytest.mark.skipif(not DEL5.exists(), reason="run scripts/download_data.py DEL5 first (data/raw is not in git)")
def test_smoke_on_real_slice():
    from nearmiss.io import load_tracks

    tracks = load_tracks(DEL5)
    sl = tracks[tracks["t"] < 300].copy()
    sl.attrs = tracks.attrs
    ev = C.detect_conflicts(sl, CFG)
    assert len(ev) > 0 and list(ev.columns) == C.EVENT_COLUMNS
    required = [c for c in C.EVENT_COLUMNS if c not in ("ttc_min_s", "pet_s", "lateral_clearance_min_m")]
    assert not ev[required].isna().any().any()
    for c in ("ttc_min_s", "pet_s", "lateral_clearance_min_m"):
        assert not ev[c].isna().any()  # inf means "none"; NaN would be a bug
    assert set(ev.severity) <= {"serious", "moderate", "minor"} and ev.conflict_id.is_unique
    assert (ev.t_end >= ev.t_start).all() and ev.involves_two_wheeler.all()
    assert set(ev.conflict_type) <= {"following", "side_by_side", "merging_diverging", "crossing", "opposing"}
    pd.testing.assert_frame_equal(ev, C.detect_conflicts(sl, CFG))


def test_chunked_detection_equals_one_pass(cfg):
    """SYNTHETIC: rear-end approaches every 7 s, so many straddle the 20 s window borders."""
    parts = []
    for i in range(12):
        t0 = 7.0 * i
        y = 4.0 * (i % 3)
        parts.append(cv(100 + i, "car", 0.0, y, 5.0, 0.0, t0, t0 + 8))
        parts.append(cv(200 + i, "two_wheeler", -9.0, y, 8.0, 0.0, t0, t0 + 8, w=1.0, l=2.5))
    tr = tidy(*parts)
    one = C.detect_conflicts(tr, cfg.with_overrides({"conflicts": {"detect_chunk_s": 0}}), site="S")
    chunked = C.detect_conflicts(
        tr, cfg.with_overrides({"conflicts": {"detect_chunk_s": 20.0, "detect_overlap_s": 10.0}}), site="S"
    )
    assert len(one) == 12 and chunked.attrs["summary"]["chunks"]["n"] == 5
    pd.testing.assert_frame_equal(
        one.drop(columns="quality_flags"), chunked.drop(columns="quality_flags"), check_dtype=False
    )
    assert list(one["quality_flags"]) == list(chunked["quality_flags"])


def test_chunked_detection_keeps_heading_from_before_the_window(cfg):
    """SYNTHETIC: a car drives 3 s then stands for 60 s; at t = 25 s a two-wheeler passes 0.4 m beside it.
    The car's held heading comes from motion long before the 20 s window border: windows must not lose it."""
    t = np.round(np.arange(0, 631) * 0.1, 9)
    x = np.where(t < 3, 4.0 * t, 12.0)
    car = pd.DataFrame(
        {
            "track_id": 1,
            "vtype": "car",
            "w": 2.0,
            "l": 5.0,
            "t": t,
            "x": x,
            "y": 0.0,
            "speed_ms": np.where(t < 3, 4.0, 0.0),
            "heading_rad": 0.0,
        }
    )
    tw = cv(2, "two_wheeler", -40.0, 1.9, 6.0, 0.0, 18.0, 30.0, w=1.0, l=2.5)
    tr = tidy(car, tw)
    one = C.detect_conflicts(tr, cfg.with_overrides({"conflicts": {"detect_chunk_s": 0}}), site="S")
    chunked = C.detect_conflicts(
        tr, cfg.with_overrides({"conflicts": {"detect_chunk_s": 20.0, "detect_overlap_s": 3.0}}), site="S"
    )
    assert len(one) >= 1
    pd.testing.assert_frame_equal(
        one.drop(columns="quality_flags"), chunked.drop(columns="quality_flags"), check_dtype=False
    )
