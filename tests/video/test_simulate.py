"""Error injection for the full-length simulation: noise level, lost tracks and fragmentation."""

import numpy as np
import pandas as pd
import pytest

from nearmiss_video.simulate import ErrorModel, perturb


def _raw(n_tracks=400, seconds=20.0, dt=0.1):
    t = np.arange(0, seconds, dt)
    rows = [
        pd.DataFrame({"track_id": k, "vtype": "two_wheeler", "t": t, "x": 8.0 * t, "y": float(k)})
        for k in range(n_tracks)
    ]
    return pd.concat(rows, ignore_index=True)


def test_noise_level_and_correlation():
    raw = _raw(200)
    out = perturb(raw, ErrorModel(sigma_m=0.3, lost_share=0.0, split_per_s=0.0, tau_s=0.5), np.random.default_rng(0))
    e = out["x"].to_numpy() - raw["x"].to_numpy()
    assert np.std(e) == pytest.approx(0.3, rel=0.05)
    lag1 = np.corrcoef(e[:-1], e[1:])[0, 1]  # within tracks mostly: phi = exp(-0.1 / 0.5) = 0.82
    assert 0.75 < lag1 < 0.88
    assert out["track_id"].nunique() == 200


def test_lost_tracks_and_fragmentation_rates():
    raw = _raw(400)
    em = ErrorModel(sigma_m=0.0, lost_share=0.25, split_per_s=0.05, tau_s=0.5)
    out = perturb(raw, em, np.random.default_rng(1))
    kept = (out["track_id"] // 100).nunique()
    assert kept / 400 == pytest.approx(0.75, abs=0.06)
    extra = out["track_id"].nunique() / kept - 1  # 0.05 per s over ~19.9 s: about one extra id each
    assert extra == pytest.approx(0.05 * 19.9, rel=0.15)
    assert np.allclose(out["x"], 8.0 * out["t"])  # no noise asked for: positions untouched
