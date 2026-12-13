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


def test_vote_search_recovers_time_scale_and_translation():
    gt = traffic(400, seed=11)
    true_offset = 120.4
    blobs = video_points(gt, true_offset, duration_s=15.0, noise_px=1.0)
    pbf = points_by_frame(blobs)
    gti = AL.GtIndex(gt)
    # coarse answer 2.3 s and 8 % off, rotation ignored (truth 0.57 deg)
    hits = AL.vote_search(pbf[::3], gti, true_offset + 2.3, 10.8, theta=0.0, reflects=(False, True))
    best = hits[0]
    assert best.t_offset == pytest.approx(true_offset, abs=0.1)
    assert best.sim.px_per_m == pytest.approx(10.0, abs=0.1)
    assert best.sim.reflect is True
    centre = np.array([[960.0, 540.0]])
    assert np.hypot(*(best.sim.to_m(centre) - TRUE_SIM.to_m(centre)).T)[0] < 1.0


def test_truncated_cost_prefers_truth_over_time_shifted_fit():
    gt = traffic(400, seed=12)
    true_offset = 77.0
    pbf = points_by_frame(video_points(gt, true_offset, duration_s=12.0))
    gti = AL.GtIndex(gt)
    at_truth = AL.truncated_cost(pbf, gti, TRUE_SIM, true_offset, 1.0, 1.0)
    # a placement 1 s late, re-fitted so that it explains as much as it can
    shifted = AL.Similarity(TRUE_SIM.scale, TRUE_SIM.theta, TRUE_SIM.tx + 10.0, TRUE_SIM.ty, True)
    sim, _, _ = AL.refine_similarity(pbf, gti, shifted, true_offset + 1.0)
    assert at_truth < 0.5 * AL.truncated_cost(pbf, gti, sim, true_offset + 1.0, 1.0, 1.0)


def test_shared_scale_breaks_a_one_file_tie():
    from nearmiss_video.align_clip import VoteStage, shared_scale

    def stage(peaks):
        hits = [AL.VoteHit(s, 100.0 + i, AL.Similarity(1 / p, 0.0, 0.0, 0.0, True)) for i, (p, s) in enumerate(peaks)]
        return VoteStage(None, sorted(hits, key=lambda h: -h.share), [], None, 0.0)

    a = stage([(9.8, 0.30), (11.0, 0.31), (10.4, 0.2)])  # alone, file A would choose 11.0
    b = stage([(9.8, 0.20), (11.0, 0.12), (10.4, 0.1)])
    scale, info = shared_scale({"A": a, "B": b})
    assert scale == pytest.approx(9.8)
    assert a.best_at_scale(scale).sim.px_per_m == pytest.approx(9.8)


def test_reference_coverage_separates_right_from_wrong():
    gt = traffic(400, seed=13)
    true_offset = 64.0
    pbf = points_by_frame(video_points(gt, true_offset, duration_s=10.0))
    gti = AL.GtIndex(gt)
    assert AL.reference_coverage(pbf, gti, TRUE_SIM, true_offset) > 0.95
    assert AL.reference_coverage(pbf, gti, TRUE_SIM, true_offset + 1.0) < 0.3


def test_lens_term_round_trip_and_centre():
    sim = AL.Similarity(0.1, 0.3, 5.0, -2.0, True, k1=0.12)
    px = np.array([[0.0, 0.0], [1919.0, 1079.0], [960.0, 540.0], [100.0, 900.0]])
    assert np.allclose(sim.to_px(sim.to_m(px)), px, atol=1e-6)
    assert np.allclose(sim.undistort(px[2:3]), px[2:3])  # the lens centre does not move
    d = AL.Alignment(sim, 10.0, 1.0, 0.0, 0.0, 0, 0).as_dict()
    assert AL.Alignment.from_dict(d).sim.k1 == pytest.approx(0.12)
    old = {**d, "similarity": {k: v for k, v in d["similarity"].items() if k not in ("k1", "cx", "cy", "r_norm")}}
    assert AL.Alignment.from_dict(old).sim.k1 == 0.0  # alignment files from before the lens term


def test_image_terms_round_trip():
    sim = AL.Similarity(0.1, 0.3, 5.0, -2.0, True, k1=0.05, p1=0.1, p2=-0.04, aspect=-0.06)
    px = np.array([[0.0, 0.0], [1919.0, 1079.0], [960.0, 540.0], [100.0, 900.0]])
    assert np.allclose(sim.to_px(sim.to_m(px)), px, atol=1e-6)
    d = AL.Alignment(sim, 10.0, 1.0, 0.0, 0.0, 0, 0).as_dict()
    back = AL.Alignment.from_dict(d).sim
    assert (back.k1, back.p1, back.p2, back.aspect) == pytest.approx((0.05, 0.1, -0.04, -0.06))


def test_fit_image_terms_recovers_tilt_and_lens_shared_by_two_files():
    gt_a, gt_b = traffic(400, seed=15, n_lanes=3), traffic(400, seed=16, n_lanes=3)
    cam = dict(k1=0.04, p1=0.10, p2=0.03, aspect=-0.06)
    # two files in separate metric frames, seen in different bands of one image
    sim_a = AL.Similarity(0.1, 0.01, -12.0, 70.0, True, **cam)
    sim_b = AL.Similarity(0.1, np.pi + 0.01, 180.0, -40.0, True, **cam)
    fits = {}
    for name, gt, sim, off in (("a", gt_a, sim_a, 50.0), ("b", gt_b, sim_b, 80.0)):
        pbf = points_by_frame(video_points(gt, off, duration_s=10.0, sim=sim, noise_px=0.5))
        gti = AL.GtIndex(gt)
        plain = AL.Similarity(sim.scale, sim.theta, sim.tx, sim.ty, True)
        plain, _, _ = AL.refine_similarity(pbf, gti, plain, off, gates_m=(6.0, 4.0, 3.0, 2.0))
        fits[name] = (pbf, gti, AL.Alignment(plain, off, 1.0, 0.0, 0.0, 0, 0))
    sims, info = AL.fit_image_terms(fits)
    got = tuple(info[k] for k in ("k1", "p1", "p2", "aspect"))
    assert got == pytest.approx((0.04, 0.10, 0.03, -0.06), abs=0.015)
    corners = np.array([[0, 0], [1919, 1079], [0, 1079], [1919, 0]], float)
    for name, sim in (("a", sim_a), ("b", sim_b)):
        assert np.hypot(*(sims[name].to_m(corners) - sim.to_m(corners)).T).max() < 0.3
