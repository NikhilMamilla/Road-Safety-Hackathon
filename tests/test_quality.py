import numpy as np
import pandas as pd

from conftest import make_raw
from nearmiss.config import QualityCfg
from nearmiss.quality import quality_report
from nearmiss.resample import resample_tracks

CFG = QualityCfg()


def report(tracks, **kw):
    raw = make_raw(tracks)
    out, _ = resample_tracks(raw)
    return quality_report(raw, out, CFG, **kw)


def road(id_, t0, t1, x0, x1, y=5.0, **kw):
    """A straight constant-speed track; samples every 0.1 s."""
    t = np.arange(t0, t1, 0.1)
    return {"id": id_, "t": t, "x": np.interp(t, [t0, t1], [x0, x1]), "y": y, **kw}


def test_clean_site_has_no_findings():
    # two long tracks that run the full road and the full recording
    rep = report([road(1, 0, 60, 0, 300), road(2, 0, 60, 300, 0, y=8)])
    assert rep["dropped_short"]["n"] == 0
    assert rep["teleports"]["n_events"] == 0
    assert rep["id_switches"]["n_suspected_pairs"] == 0
    assert rep["duplicates"] == {"n_duplicate_rows": 0, "n_overlapping_track_pairs": 0}
    assert rep["sampling"]["n_gaps"] == 0 and rep["sampling"]["n_irregular_dt"] == 0
    assert abs(rep["sampling"]["nominal_dt_s"] - 0.1) < 1e-9


def test_short_tracks_counted_with_share():
    rep = report([road(1, 0, 60, 0, 300), road(2, 10, 10.5, 50, 52), road(3, 20, 20.3, 80, 81)])
    assert rep["dropped_short"] == {"min_track_s": 1.0, "n": 2, "share": round(2 / 3, 5)}


def test_teleport_detected():
    t = np.arange(0, 10, 0.1)
    x = t * 10.0
    x[50:] += 100  # 100 m in 0.1 s = 1000 m/s jump
    rep = report([{"id": 1, "t": t, "x": x, "y": 5.0}, road(2, 0, 60, 0, 300, y=8)])
    assert rep["teleports"]["n_events"] == 1 and rep["teleports"]["n_tracks"] == 1
    assert rep["teleports"]["max_implied_speed_ms"] > 900


# Two full-length, full-width background tracks define the observed extent (x 0..300, y 0..20)
# and the recording length (0..60 s), so y=10 / x=150 is genuinely mid-road.
FRAME = [road(90, 0, 60, 0, 300, y=0.0), road(91, 0, 60, 300, 0, y=20.0)]


def test_id_switch_detected():
    # track 1 ends abruptly mid-road at x=150, track 2 starts 0.3 s later 1 m further on
    rep = report([road(1, 0, 20, 100, 150, y=10), road(2, 20.3, 40, 151, 200, y=10), *FRAME])
    assert rep["id_switches"]["n_suspected_pairs"] == 1
    assert rep["id_switches"]["n_tracks_involved"] == 2


def test_distant_abrupt_end_and_start_are_not_paired():
    rep = report([road(1, 0, 20, 100, 150, y=10), road(2, 20.3, 40, 250, 280, y=10), *FRAME])
    assert rep["id_switches"]["n_abrupt_ends"] == 2 and rep["id_switches"]["n_suspected_pairs"] == 0


def test_normal_entry_exit_not_flagged():
    # enters at the x=0 edge, leaves at the x=300 edge: neither end is abrupt
    rep = report([road(1, 5, 35, 0, 300, y=10), *FRAME])
    assert rep["id_switches"]["n_abrupt_starts"] == 0 and rep["id_switches"]["n_abrupt_ends"] == 0


def test_duplicate_and_overlapping_tracks():
    a = road(1, 0, 30, 0, 100)
    ghost = road(2, 0, 30, 0.05, 100.05)  # same path, other id, 5 cm apart
    other = road(3, 0, 30, 0, 100, y=9)
    raw = make_raw([a, ghost, other])
    raw = pd.concat([raw, raw.iloc[[0]]], ignore_index=True).sort_values(["track_id", "t"]).reset_index(drop=True)
    out, _ = resample_tracks(raw)
    rep = quality_report(raw, out, CFG)
    assert rep["duplicates"]["n_duplicate_rows"] == 1
    assert rep["duplicates"]["n_overlapping_track_pairs"] == 1


def test_sampling_irregularities_and_gaps():
    t = np.r_[np.arange(0, 5, 0.1), np.arange(6.0, 12, 0.1)]  # a 1.1 s hole
    t = np.r_[t[:20], t[21:]]  # plus one missing sample -> a 0.2 s step
    rep = report([{"id": 1, "t": t, "x": t, "y": 0.0}, road(2, 0, 60, 0, 300, y=8)])
    assert rep["sampling"]["n_gaps"] == 1 and rep["sampling"]["n_tracks_with_gaps"] == 1
    assert rep["sampling"]["max_dt_s"] > 1.0
    assert rep["sampling"]["n_irregular_dt"] >= 1


def test_nonpositive_dt_counted():
    t = np.array([0.0, 0.1, 0.2, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.1, 1.2])
    rep = report([{"id": 1, "t": t, "x": t, "y": 0.0}])
    assert rep["sampling"]["n_nonpositive_dt"] == 1
    assert rep["duplicates"]["n_duplicate_rows"] == 1
