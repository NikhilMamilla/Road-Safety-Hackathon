"""Known-answer and property tests for the safety metrics."""

import numpy as np
import pytest

from nearmiss import metrics as M
from nearmiss.geometry import rect_distance
from nearmiss.metrics import State

H = 6.0  # TTC horizon


def test_rear_end_known_answer():
    # follower: two-wheeler l=2.5 at 10 m/s; lead car l=5 at 5 m/s; footprint gap 10 m => centres 13.75 m apart
    a = State.of(x=0, vx=10, w=1, l=2.5)
    b = State.of(x=13.75, vx=5, w=2, l=5)
    gap, closing = M.closing_speed_and_gap(a, b)
    assert M.footprint_gap(a, b) == pytest.approx(10.0)
    assert gap == pytest.approx(10.0) and closing == pytest.approx(5.0)
    assert M.ttc_2d(a, b, H) == pytest.approx(2.0)
    raw, floored = M.drac(closing, gap, 0.1)
    assert raw == pytest.approx(1.25) and floored == pytest.approx(1.25)  # 5^2 / (2*10)


def test_head_on_known_answer():
    # footprint gap 20 m, 5 + 5 m/s => 10 m/s closing => 2 s
    a = State.of(x=0, vx=5, h=0, w=2, l=5)
    b = State.of(x=25, vx=-5, h=np.pi, w=2, l=5)
    assert M.footprint_gap(a, b) == pytest.approx(20.0)
    assert M.ttc_2d(a, b, H) == pytest.approx(2.0)
    assert M.closing_speed_and_gap(a, b)[1] == pytest.approx(10.0)


def test_ttc_horizon_and_symmetry():
    a, b = State.of(x=0, vx=10, w=1, l=2.5), State.of(x=100, vx=5, w=2, l=5)
    assert np.isinf(M.ttc_2d(a, b, H))  # would meet after ~18 s
    assert M.ttc_2d(a, b, 30.0) == pytest.approx(M.ttc_2d(b, a, 30.0))


@pytest.mark.parametrize(
    "a, b",
    [
        (State.of(x=0, vx=5), State.of(x=20, vx=10)),  # diverging (lead pulls away)
        (State.of(x=0, y=0, vx=10, w=1.8), State.of(x=10, y=4, vx=10, w=1.8)),  # parallel, same speed
        (State.of(x=0, y=0), State.of(x=15, y=0)),  # both stationary
        (State.of(x=0, vx=-3, h=np.pi), State.of(x=20, vx=3)),  # back to back, moving apart
    ],
)
def test_no_ttc_when_not_approaching(a, b):
    assert np.isinf(M.ttc_2d(a, b, H))
    gap, closing = M.closing_speed_and_gap(a, b)
    assert closing <= 1e-9 and M.drac(closing, gap, 0.1)[1] == 0


def test_parallel_pair_lateral_clearance_known_offset():
    moto = State.of(x=3, y=2.0, vx=10, w=0.6, l=2.0)  # passing b on its left
    car = State.of(x=0, y=0, vx=10, w=1.8, l=4.5)
    clearance, ok = M.lateral_clearance(moto, car, 30.0, 2.0)
    assert ok and clearance == pytest.approx(2.0 - 0.9 - 0.3)  # 0.8 m edge to edge
    assert np.isinf(M.ttc_2d(moto, car, H))
    # mirror image gives the same clearance
    clearance2, _ = M.lateral_clearance(State.of(x=3, y=-2.0, vx=10, w=0.6, l=2.0), car, 30.0, 2.0)
    assert clearance2 == pytest.approx(0.8)


def test_lateral_clearance_applicability():
    car = State.of(x=0, y=0, vx=10, w=1.8, l=4.5)
    far_ahead = State.of(x=30, y=2.0, vx=10, w=0.6, l=2.0)  # beyond the longitudinal window
    opposing = State.of(x=0, y=2.0, vx=-10, h=np.pi, w=0.6, l=2.0)  # not the same direction
    assert not M.lateral_clearance(far_ahead, car, 30.0, 2.0)[1]
    assert not M.lateral_clearance(opposing, car, 30.0, 2.0)[1]
    assert np.isinf(M.lateral_clearance(opposing, car, 30.0, 2.0)[0])
    # rotated 20 deg: lateral half-extent grows with sin(dh)
    tilt = State.of(x=0, y=3.0, vx=10 * np.cos(0.35), vy=10 * np.sin(0.35), h=0.35, w=0.6, l=2.0)
    expect = 3.0 - 0.9 - (2.0 * np.sin(0.35) + 0.6 * np.cos(0.35)) / 2
    assert M.lateral_clearance(tilt, car, 30.0, 2.0)[0] == pytest.approx(expect)


def test_footprint_makes_ttc_smaller_than_point_mass():
    # car (w 1.8, l 4.5) drives +y at 10 m/s towards the side of a bus (w 2.5, l 12) that sits still, 20 m ahead
    bus = State.of(x=0, y=0, h=0, w=2.5, l=12)
    car = State.of(x=0, y=-20, vy=10, h=np.pi / 2, w=1.8, l=4.5)
    ttc_fp = M.ttc_2d(bus, car, H)
    ttc_pt = M.ttc_2d(
        bus._replace(w=np.array(1e-9), l=np.array(1e-9)), car._replace(w=np.array(1e-9), l=np.array(1e-9)), H
    )
    assert ttc_pt == pytest.approx(2.0)  # centre to centre
    assert ttc_fp == pytest.approx((20 - 1.25 - 2.25) / 10)  # front of car meets the bus side: 1.65 s
    assert ttc_fp < ttc_pt and ttc_pt - ttc_fp == pytest.approx((1.25 + 2.25) / 10)


def test_weaving_two_wheeler_is_2d_not_collinear():
    car = State.of(x=0, y=0, vx=10, h=0, w=1.8, l=4.5)

    def two_wheeler(x, y, vx, vy):
        return State.of(x=x, y=y, vx=vx, vy=vy, h=np.arctan2(vy, vx), w=0.8, l=2.0)

    # (1) swerves left across the car's path but gets across in time: a collinear shortcut
    # (longitudinal gap / longitudinal closing speed) says 1.09 s; the 2-D answer is "never touches"
    passes = two_wheeler(12, -6, 2, 8)
    assert (12 - (4.5 + 2.0) / 2) / (10 - 2) == pytest.approx(1.09, abs=0.01)
    assert np.isinf(M.ttc_2d(car, passes, H)) and np.isinf(_oracle(car, passes, H))
    # (2) same forward speed, cuts in sideways: zero longitudinal closing speed, so the shortcut has nothing
    # to work with, yet the lateral motion closes the gap. 2-D result checked against the oracle.
    cuts_in = two_wheeler(3, -6, 10, 8)
    ttc = float(M.ttc_2d(car, cuts_in, H))
    assert np.isfinite(ttc) and ttc == pytest.approx(_oracle(car, cuts_in, H), abs=0.011)
    assert 0.3 < ttc < 1.0  # about (6 m lateral offset - half widths) / 8 m/s


def _oracle(a, b, horizon):
    """Independent TTC: step forward 0.05 s with exact rectangle distance, bisect the first touch to 0.005 s."""

    def gap(t):
        pa = State.of(x=a.x + a.vx * t, y=a.y + a.vy * t, h=a.h, w=a.w, l=a.l)
        pb = State.of(x=b.x + b.vx * t, y=b.y + b.vy * t, h=b.h, w=b.w, l=b.l)
        return float(rect_distance(pa.corners(), pb.corners()))

    ts = np.arange(0, horizon + 1e-9, 0.05)
    for t0, t1 in zip(ts[:-1], ts[1:], strict=True):
        if gap(t1) <= 0:
            if gap(t0) <= 0:
                return t0
            lo, hi = t0, t1
            while hi - lo > 0.005:
                mid = (lo + hi) / 2
                lo, hi = (lo, mid) if gap(mid) <= 0 else (mid, hi)
            return hi
    return np.inf


def _random_pair(rng):
    def one():
        return State.of(
            x=rng.uniform(-15, 15),
            y=rng.uniform(-15, 15),
            vx=rng.uniform(-12, 12),
            vy=rng.uniform(-12, 12),
            h=rng.uniform(-np.pi, np.pi),
            w=rng.uniform(0.5, 3),
            l=rng.uniform(0.5, 12),
        )

    return one(), one()


def test_ttc_matches_step_and_bisect_oracle_on_random_pairs():
    rng = np.random.default_rng(42)
    checked = 0
    for _ in range(110):
        a, b = _random_pair(rng)
        if footprint_overlap(a, b):
            continue
        ttc, ref = float(M.ttc_2d(a, b, H)), _oracle(a, b, H)
        checked += 1
        if np.isfinite(ref):
            assert ttc == pytest.approx(ref, abs=0.011)
        # stepping can miss a glancing touch shorter than 0.05 s; the exact method must never miss a real one
    assert checked > 70


def footprint_overlap(a, b):
    return float(M.footprint_gap(a, b)) == 0.0


def test_ttc_scaling_footprints_never_increases_ttc():
    rng = np.random.default_rng(7)
    n = 0
    for _ in range(400):
        a, b = _random_pair(rng)
        if footprint_overlap(a.scaled(1.2), b.scaled(1.2)):
            continue  # the overlap rule (see ttc_2d) is deliberately not monotone
        n += 1
        assert float(M.ttc_2d(a.scaled(1.2), b.scaled(1.2), H)) <= float(M.ttc_2d(a, b, H)) + 1e-9
    assert n > 200


def test_overlapping_footprints_ttc_zero_only_if_deepening():
    a = State.of(x=0, vx=0, w=2, l=4)
    deeper = State.of(x=3.5, vx=-2, h=np.pi, w=2, l=4)  # overlaps by 0.5 m along x and moves further in
    apart = State.of(x=3.5, vx=+2, w=2, l=4)  # overlaps but sliding out
    still = State.of(x=3.5, vx=0, w=2, l=4)  # overlaps, no relative motion
    assert M.ttc_2d(a, deeper, H) == 0.0
    assert np.isinf(M.ttc_2d(a, apart, H)) and np.isinf(M.ttc_2d(a, still, H))


def test_drac_floor_and_zero_cases():
    raw, floored = M.drac(np.array([5.0, 5.0, -1.0, 0.0]), np.array([10.0, 0.0, 10.0, 10.0]), 0.1)
    assert raw.tolist() == [1.25, 0.0, 0.0, 0.0]
    assert floored[1] == pytest.approx(25 / 0.2) and floored[2] == 0 and floored[3] == 0


def test_closing_speed_uses_nearest_point_direction():
    # b is ahead and 3 m to the side but closing along x only: nearest points are corner-to-corner/edge
    a = State.of(x=0, y=0, vx=10, w=2, l=4)
    b = State.of(x=3, y=3.5, vx=0, w=2, l=4)  # overlaps a in x, lateral gap 1.5 m: footprints never touch
    gap, closing = M.closing_speed_and_gap(a, b)
    assert gap == pytest.approx(1.5)  # nearest edges are parallel to x: n points along +y
    assert closing == pytest.approx(0.0, abs=1e-9)  # moving along x does not reduce a purely lateral gap
    assert np.isinf(M.ttc_2d(a, b, H))


def test_approach_angle_and_relative_speed():
    a, b = State.of(vx=10, h=0), State.of(vx=-10, h=np.pi)
    assert M.approach_angle_deg(a, b) == pytest.approx(180.0)
    assert M.relative_speed(a, b) == pytest.approx(20.0)
    assert M.approach_angle_deg(State.of(h=3.1), State.of(h=-3.1)) == pytest.approx(np.degrees(2 * np.pi - 6.2))


def _track(x, y, h, t, w, length):
    return M.rasterise_track(x, y, h, w, length, t, 0.5)


def test_crossing_pet_known_answer():
    # A: +x at 10 m/s through the origin at t=5. B: +y at 10 m/s through the origin at t=6.5. Both 4 m long, 1.9 m wide.
    # Cells with centres in {-0.5, 0, 0.5} are shared. Last cell A leaves: cx=+0.5 once centre passes 2.5 (t=5.25).
    # First cell B enters: cy=-0.5 once its centre passes -2.5 (t=6.25). PET = 6.25 - 5.25 = 1.0 s.
    t = np.round(np.arange(0, 10.01, 0.1), 9)
    ra = _track(10 * (t - 5), 0 * t, 0 * t, t, 1.9, 4.0)
    rb = _track(0 * t, 10 * (t - 6.5), np.full_like(t, np.pi / 2), t, 1.9, 4.0)
    pet, lo, hi = M.pet_from_rasters(ra, rb, 0.1, 5.0)
    assert pet == pytest.approx(1.0, abs=0.1)
    assert lo < hi
    # the mirror order gives the same PET; the uncorrected value is one step larger
    assert M.pet_from_rasters(rb, ra, 0.1, 5.0)[0] == pytest.approx(pet)
    assert M.pet_from_rasters(ra, rb, 0.1, 5.0, sample_correction=False)[0] == pytest.approx(pet + 0.1)


def test_pet_infinite_when_paths_do_not_meet_or_simultaneous_or_too_late():
    t = np.round(np.arange(0, 10.01, 0.1), 9)
    ra = _track(10 * (t - 5), 0 * t, 0 * t, t, 1.9, 4.0)
    apart = _track(10 * (t - 5), 0 * t + 8, 0 * t, t, 1.9, 4.0)  # parallel road 8 m away
    assert np.isinf(M.pet_from_rasters(ra, apart, 0.1, 5.0)[0])
    same = _track(0 * t, 10 * (t - 5), np.full_like(t, np.pi / 2), t, 1.9, 4.0)  # arrives together: collision course
    assert np.isinf(M.pet_from_rasters(ra, same, 0.1, 5.0)[0])  # simultaneous occupancy is not an encroachment gap
    late = _track(0 * t, 10 * (t - 9.5), np.full_like(t, np.pi / 2), t, 1.9, 4.0)
    assert np.isinf(M.pet_from_rasters(ra, late, 0.1, 2.0)[0])  # 4 s apart, limit 2 s


def test_rasterise_covers_footprint_area():
    t = np.array([0.0, 0.1])
    r = M.rasterise_track(np.zeros(2), np.zeros(2), np.zeros(2), 2.0, 4.0, t, 0.5)
    # centres with |x| <= 2 and |y| <= 1 at 0.5 m spacing: 9 * 5 cells
    assert len(r.keys) == 45 and (r.first == 0).all() and (r.last == 0.1).all()
