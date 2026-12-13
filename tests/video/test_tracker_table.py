import numpy as np
import pytest

from nearmiss.schema import validate_tracks
from nearmiss_video.totable import footprints_match_engine, load_video_tracks, raw_table, to_dataset_csv
from nearmiss_video.tracker import Tracker, TrackerConfig


def _run(scenes, cfg=None):
    tr = Tracker(cfg)
    for t, xy, cls, sc in scenes:
        tr.step(t, np.asarray(xy, float).reshape(-1, 2), cls, np.asarray(sc, float))
    return tr.result()


def _frame_times(duration, seed=0):
    rng = np.random.default_rng(seed)
    return np.cumsum(rng.choice([1 / 60, 1 / 30, 1 / 20], size=int(duration * 40), p=[0.1, 0.8, 0.1]))


def test_two_parallel_vehicles_keep_ids_through_occlusion():
    rng = np.random.default_rng(1)
    scenes = []
    for t in _frame_times(8):
        if t > 8:
            break
        a = (10 * t, 2.0)  # car at 10 m/s in lane 1
        b = (3 + 8 * t, 4.5)  # two-wheeler at 8 m/s in lane 2, 2.5 m away laterally
        xy, cls, sc = [], [], []
        xy.append(np.add(a, rng.normal(0, 0.1, 2)))
        cls.append("car")
        sc.append(0.9)
        if not 3.0 < t < 3.5:  # b hidden for 0.5 s (tree), then reappears
            xy.append(np.add(b, rng.normal(0, 0.1, 2)))
            cls.append("two_wheeler")
            sc.append(0.8 if t < 5 else 0.3)  # weaker detections later: second ByteTrack stage
        scenes.append((t, xy, cls, sc))
    tracks = _run(scenes)
    assert len(tracks) == 2
    car = next(t for t in tracks if t.vtype == "car")
    tw = next(t for t in tracks if t.vtype == "two_wheeler")
    assert car.history[0][0] < 0.2 and car.history[-1][0] > 7.8
    assert tw.history[0][0] < 0.2 and tw.history[-1][0] > 7.8  # same id across the gap and low scores
    assert np.std([y for _, _, y, _ in tw.history]) < 0.2


def test_stationary_vehicle_and_isolated_false_positives():
    rng = np.random.default_rng(2)
    scenes = []
    for t in _frame_times(5):
        xy, cls, sc = [(50 + rng.normal(0, 0.05), 3 + rng.normal(0, 0.05))], ["bus"], [0.9]
        if rng.random() < 0.05:  # sporadic false positive somewhere random
            xy.append(rng.uniform(0, 100, 2))
            cls.append("two_wheeler")
            sc.append(0.6)
        scenes.append((t, xy, cls, sc))
    tracks = _run(scenes)
    assert len(tracks) == 1
    assert tracks[0].vtype == "bus"


def test_low_score_texture_cannot_confirm_a_track():
    """One high-score blip on a textured verge, then dense low-score peaks around it: no track."""
    cfg = TrackerConfig()
    rng = np.random.default_rng(3)
    scenes = []
    for k, t in enumerate(_frame_times(6)):
        xy = list(np.array([20.0, 8.0]) + rng.normal(0, 0.6, (6, 2)))  # texture: 6 weak peaks near one spot
        sc = list(rng.uniform(cfg.low, cfg.high - 0.01, 6))
        if k == 10:
            sc[0] = cfg.high + 0.05  # the single blip above the high threshold
        scenes.append((t, xy, ["car"] * 6, sc))
    assert _run(scenes) == []


def test_class_by_score_weighted_vote():
    scenes = [(0.033 * i, [(i * 0.3, 0)], ["car" if i % 3 else "three_wheeler"], [0.9]) for i in range(60)]
    assert _run(scenes)[0].vtype == "car"


def test_tracks_to_engine_table(tmp_path):
    """Tracker output -> dataset CSV -> nearmiss.io.load_tracks: valid, class footprints, right speed."""
    rng = np.random.default_rng(3)
    scenes = []
    for t in _frame_times(6):
        xy = [(5 + 12 * t + rng.normal(0, 0.1), 2 + rng.normal(0, 0.1)), (100 - 6 * t, 9 + rng.normal(0, 0.1))]
        scenes.append((t, xy, ["car", "two_wheeler"], [0.9, 0.9]))
    tracks = _run(scenes)
    raw = raw_table(tracks)
    csv = to_dataset_csv(raw, tmp_path / "video_tracks.csv", t_shift=100.0)
    tidy = load_video_tracks(csv, "synthetic")
    validate_tracks(tidy)
    assert footprints_match_engine(tidy)
    assert tidy["t"].min() >= 100.0
    car = tidy[tidy["vtype"] == "car"]
    tw = tidy[tidy["vtype"] == "two_wheeler"]
    mid = lambda d: d.iloc[len(d) // 4 : 3 * len(d) // 4]  # noqa: E731 - away from track ends
    assert mid(car)["speed_ms"].median() == pytest.approx(12.0, abs=0.5)
    assert mid(tw)["speed_ms"].median() == pytest.approx(6.0, abs=0.5)
    # heading from motion by the engine: car moves +x (0 rad), two-wheeler -x (pi)
    assert np.abs(mid(car)["heading_rad"]).median() < 0.1
    assert np.abs(np.abs(mid(tw)["heading_rad"]) - np.pi).median() < 0.1
    assert tidy.attrs["site"]["footprint"]["source"].startswith("class default")
