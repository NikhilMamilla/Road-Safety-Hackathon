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
