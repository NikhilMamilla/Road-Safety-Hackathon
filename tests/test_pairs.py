import numpy as np

from conftest import cv, tidy
from nearmiss.config import PairsCfg
from nearmiss.kinematics import add_kinematics
from nearmiss.pairs import generate_pairs


def kin_of(*tracks):
    return add_kinematics(tidy(*tracks))


def ids(kin, ps):
    return sorted({(int(kin.track_id[a]), int(kin.track_id[b])) for a, b in zip(ps.ia, ps.ib, strict=True)})


def test_radius_and_same_timestep_only():
    kin = kin_of(
        cv(1, "two_wheeler", 0, 0, 5, 0, 0, 2), cv(2, "car", 20, 0, 5, 0, 0, 2), cv(3, "car", 40, 0, 5, 0, 0, 2)
    )
    ps = generate_pairs(kin, PairsCfg(pair_radius_m=25.0))
    assert ids(kin, ps) == [(1, 2)]  # 1-3 is 40 m apart; 2-3 has no two-wheeler
    assert len(ps.ia) == 21  # one pair per timestep, 0.0..2.0 s
    assert ps.stats["excluded_no_two_wheeler"] == 21 + 0 or ps.stats["excluded_no_two_wheeler"] >= 21


def test_no_pair_between_different_timesteps():
    # same place, disjoint times: never together
    kin = kin_of(cv(1, "two_wheeler", 0, 0, 5, 0, 0, 2), cv(2, "car", 0, 0, 5, 0, 5, 7))
    assert len(generate_pairs(kin, PairsCfg()).ia) == 0


def test_all_pairs_switch_and_roles():
    a, b = cv(5, "car", 0, 0, 5, 0, 0, 1), cv(3, "car", 10, 0, 5, 0, 0, 1)
    kin = kin_of(a, b)
    assert len(generate_pairs(kin, PairsCfg(all_pairs=False)).ia) == 0
    ps = generate_pairs(kin, PairsCfg(all_pairs=True))
    assert ids(kin, ps) == [(3, 5)]  # no two-wheeler: lower id is "a"
    kin2 = kin_of(cv(9, "two_wheeler", 0, 0, 5, 0, 0, 1), cv(3, "car", 10, 0, 5, 0, 0, 1))
    assert ids(kin2, generate_pairs(kin2, PairsCfg())) == [(9, 3)]  # the two-wheeler is "a" whatever the ids


def test_unreliable_heading_pairs_excluded_and_counted():
    kin = kin_of(cv(1, "two_wheeler", 0, 0, 5, 0, 0, 1), cv(2, "car", 10, 0, 0, 0, 0, 1))  # car never moves
    ps = generate_pairs(kin, PairsCfg())
    assert len(ps.ia) == 0 and ps.stats["excluded_unreliable_heading"] == 11
    assert len(generate_pairs(kin, PairsCfg(exclude_unreliable_heading=False)).ia) == 11


def test_id_switch_tracks_excluded_and_counted_with_switch():
    kin = kin_of(cv(1, "two_wheeler", 0, 0, 5, 0, 0, 1), cv(2, "car", 10, 0, 5, 0, 0, 1))
    ps = generate_pairs(kin, PairsCfg(), suspect_ids=[2])
    assert len(ps.ia) == 0 and ps.stats["excluded_id_switch"] == 11
    assert len(generate_pairs(kin, PairsCfg(exclude_id_switch_tracks=False), suspect_ids=[2]).ia) == 11


def test_chunking_does_not_change_the_result():
    tracks = [cv(i, "two_wheeler" if i % 2 else "car", 3 * i, 0, 4, 0, 0, 30) for i in range(1, 6)]
    kin = kin_of(*tracks)
    one = generate_pairs(kin, PairsCfg(chunk_s=1000))
    many = generate_pairs(kin, PairsCfg(chunk_s=7.3))
    assert np.array_equal(one.ia, many.ia) and np.array_equal(one.ib, many.ib)
