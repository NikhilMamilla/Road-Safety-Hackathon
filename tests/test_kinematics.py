import numpy as np
import pytest

from conftest import cv, tidy
from nearmiss.config import KinematicsCfg
from nearmiss.kinematics import add_kinematics, speed_agreement


def test_constant_velocity_recovered_exactly():
    kin = add_kinematics(tidy(cv(1, "car", 3, -2, 8.0, 6.0, 0, 5)))
    assert np.allclose(kin["vx"], 8.0) and np.allclose(kin["vy"], 6.0)
    assert np.allclose(kin["ax"], 0, atol=1e-8) and np.allclose(kin["ay"], 0, atol=1e-8)
    assert np.allclose(kin["speed_s"], 10.0) and np.allclose(kin["heading_used"], np.arctan2(6, 8))
    assert np.allclose(kin["xs"], kin["x"]) and not kin["stationary"].any() and kin["heading_reliable"].all()


def test_constant_acceleration_recovered_by_quadratic_fit():
    t = np.arange(0, 5.01, 0.1)
    df = cv(1, "car", 0, 0, 1.0, 0.0, 0, 5)
    df["x"] = 1.0 * t + 0.5 * 2.0 * t**2  # a = 2 m/s^2
    kin = add_kinematics(tidy(df))
    assert np.allclose(kin["ax"], 2.0, atol=1e-6) and np.allclose(kin["vx"], 1.0 + 2.0 * t, atol=1e-6)


def test_smoothing_never_crosses_track_boundaries():
    # two tracks end/start next to each other in the table with very different velocities
    a, b = cv(1, "car", 0, 0, 20.0, 0.0, 0, 3), cv(2, "car", 500, 0, -5.0, 0.0, 0, 3)
    kin = add_kinematics(tidy(a, b))
    for tid, v in ((1, 20.0), (2, -5.0)):
        assert np.allclose(kin.loc[kin.track_id == tid, "vx"], v), "boundary rows must not be contaminated"


def test_noise_is_reduced_not_amplified():
    rng = np.random.default_rng(0)
    df = cv(1, "car", 0, 0, 10.0, 0.0, 0, 10)
    df["x"] += rng.normal(0, 0.05, len(df))
    kin = add_kinematics(tidy(df))
    raw_v = np.gradient(df["x"].to_numpy(), 0.1)
    assert np.std(kin["vx"] - 10.0) < 0.5 * np.std(raw_v - 10.0)


def test_stationary_flag_and_held_heading():
    moving = cv(1, "car", 0, 0, 5.0, 0.0, 0, 2.0)
    stopped = cv(1, "car", 10.0, 0, 0.0, 0.0, 2.1, 4.0, heading=0.0)  # same track id, stops at x=10
    kin = add_kinematics(tidy(moving, stopped), KinematicsCfg(window_s=0.3))
    tail = kin[kin.t > 3.0]
    assert tail["stationary"].all() and tail["heading_reliable"].all() and tail["heading_held"].all()
    assert np.allclose(tail["heading_used"], 0.0)


def test_never_moving_track_is_unreliable():
    kin = add_kinematics(tidy(cv(7, "car", 4, 4, 0.0, 0.0, 0, 3, heading=1.0)))
    assert kin["stationary"].all() and not kin["heading_reliable"].any()


@pytest.mark.parametrize("method", ["savgol", "moving_average"])
def test_both_methods_handle_short_tracks(method):
    kin = add_kinematics(tidy(cv(1, "car", 0, 0, 4.0, 0.0, 0, 0.4)), KinematicsCfg(method=method))
    assert len(kin) == 5 and np.isfinite(kin[["vx", "vy", "ax", "ay"]].to_numpy()).all()
    assert np.allclose(kin["vx"], 4.0, atol=1e-6)


def test_moving_average_approximates_velocity():
    kin = add_kinematics(tidy(cv(1, "car", 0, 0, 6.0, 0.0, 0, 5)), KinematicsCfg(method="moving_average"))
    assert np.allclose(kin["vx"].iloc[5:-5], 6.0, atol=1e-6)


def test_speed_agreement_reports_difference():
    df = cv(1, "car", 0, 0, 10.0, 0.0, 0, 5)
    df["speed_ms"] = 10.5  # dataset column off by 0.5
    rep = speed_agreement(add_kinematics(tidy(df)))
    assert rep["median_abs_diff_ms"] == pytest.approx(0.5, abs=1e-6)
