import numpy as np
import pytest

from nearmiss_video import align as AL
from nearmiss_video.align_clip import points_by_frame

from .synthetic import TRUE_SIM, traffic, video_points


@pytest.mark.parametrize("reflect", [False, True])
def test_fit_similarity_recovers_known_transform(reflect):
    rng = np.random.default_rng(0)
    true = AL.Similarity(0.104, -0.2, 3.0, -7.5, reflect)
    px = rng.uniform(0, 1900, (200, 2))
    m = true.to_m(px)
    est = AL.fit_similarity(px, m, reflect)
    assert est.scale == pytest.approx(true.scale, rel=1e-9)
    assert est.theta == pytest.approx(true.theta, abs=1e-9)
    np.testing.assert_allclose(est.to_m(px), m, atol=1e-8)


def test_similarity_round_trip():
    px = np.array([[0.0, 0.0], [1920.0, 1080.0], [400.0, 900.0]])
    np.testing.assert_allclose(TRUE_SIM.to_px(TRUE_SIM.to_m(px)), px, atol=1e-9)
    assert TRUE_SIM.px_per_m == pytest.approx(10.0)


def test_gt_index_interpolates_between_grid_steps():
    gt = traffic(60, seed=3)
    gti = AL.GtIndex(gt)
    ids, xy, _, _ = gti.at(20.05)
    a = gt[np.isclose(gt["t"], 20.0)].set_index("track_id")
    b = gt[np.isclose(gt["t"], 20.1)].set_index("track_id")
    common = a.index.intersection(b.index)
    np.testing.assert_array_equal(np.sort(ids), np.sort(common.to_numpy()))
    exp = (a.loc[ids, ["x", "y"]].to_numpy() + b.loc[ids, ["x", "y"]].to_numpy()) / 2
    np.testing.assert_allclose(xy, exp, atol=1e-9)


def test_blob_direction_sign():
    gt = traffic(60, seed=4)
    blobs = video_points(gt, 20.0, duration_s=5.0, noise_px=0.2)
    d = AL.blob_direction(blobs)
    ok = np.isfinite(d)
    assert ok.mean() > 0.5
    # reflect=True with theta ~ 0: +x metres is +x pixels, so all traffic moves to +px x
    assert (d[ok] > 0).mean() > 0.95


def test_geometry_first_then_time_is_fooled_by_along_road_shift():
    """Documents why refine_joint exists: the naive sequence absorbs a time error into tx."""
    gt = traffic(400, seed=6)
    blobs = video_points(gt, 150.27, duration_s=12.0, noise_px=1.0)
    pbf = points_by_frame(blobs)
    gti = AL.GtIndex(gt)
    init = AL.Similarity(0.103, 0.01 + np.radians(1), TRUE_SIM.tx + 1.0, TRUE_SIM.ty - 1.0, True)
    sim, _, _ = AL.refine_similarity(pbf, gti, init, 150.57)
    t_naive, _ = AL.refine_time(pbf, gti, sim, 150.57)
    assert abs(t_naive - 150.27) > 0.1


def test_xt_search_finds_time_offset_and_scale():
    gt = traffic(400, seed=5)
    true_offset = 211.3
    blobs = video_points(gt, true_offset, duration_s=15.0)
    dirs = AL.blob_direction(blobs)
    hits = AL.xt_search(blobs, dirs, gt, np.arange(8.0, 12.01, 0.5))
    best = hits[0]
    assert best.t_offset == pytest.approx(true_offset, abs=0.4)
    assert best.px_per_m == pytest.approx(10.0, abs=0.5)
    assert best.flip_x == 1
    assert best.score > 1.3 * best.second  # a clear peak


def test_xt_search_in_dense_traffic():
    """Dense, slow traffic fills the x-t image almost everywhere; the peak must still be clear."""
    gt = traffic(400, seed=8, n_lanes=6)
    true_offset = 97.6
    blobs = video_points(gt, true_offset, duration_s=15.0)
    dirs = AL.blob_direction(blobs)
    best = AL.xt_search(blobs, dirs, gt, np.arange(8.0, 12.01, 0.5))[0]
    assert best.t_offset == pytest.approx(true_offset, abs=0.4)
    assert best.score > 1.2 * best.second


def test_refinement_recovers_similarity_and_fine_time():
    gt = traffic(400, seed=6)
    true_offset = 150.27
    blobs = video_points(gt, true_offset, duration_s=12.0, noise_px=1.0)
    pbf = points_by_frame(blobs)
    gti = AL.GtIndex(gt)
    # start from a deliberately rough guess: 3 % scale, 1 m, 0.3 s and 1 deg off
    init = AL.Similarity(0.103, 0.01 + np.radians(1), TRUE_SIM.tx + 1.0, TRUE_SIM.ty - 1.0, True)
    sim, _, _ = AL.refine_similarity(pbf, gti, init, true_offset + 0.3)
    sim, t_off, _ = AL.refine_joint(pbf, gti, sim, true_offset + 0.3)
    assert t_off == pytest.approx(true_offset, abs=0.05)
    assert sim.scale == pytest.approx(TRUE_SIM.scale, rel=0.005)
    corners = np.array([[0, 0], [1920, 1080], [0, 1080], [1920, 0]], float)
    assert np.hypot(*(sim.to_m(corners) - TRUE_SIM.to_m(corners)).T).max() < 0.3
