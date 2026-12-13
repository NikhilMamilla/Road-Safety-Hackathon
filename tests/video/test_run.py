"""The video CLI end to end: synthetic video with known trajectories, resume, repeats, calibration."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

cv2 = pytest.importorskip("cv2")

from nearmiss_video import run as R  # noqa: E402

from .test_synthetic_frames import SIM, H, W, _render  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]


class _Device:
    type = "cpu"


class FakeDetector:
    """Stands in for the trained network: bright or saturated blobs on the road band are vehicles."""

    def __init__(self, weights, device="cpu", half=True, threshold=0.3):
        self.device, self.half = _Device(), False

    def __call__(self, frames):
        out = []
        for f in frames:
            diff = np.abs(f.astype(np.int16) - 70).max(axis=2)
            m = np.zeros(diff.shape, np.uint8)
            m[140:260][diff[140:260] > 60] = 255
            n, _, stats, cent = cv2.connectedComponentsWithStats(m)
            keep = [i for i in range(1, n) if stats[i, cv2.CC_STAT_AREA] >= 80]
            out.append(np.array([[*cent[i], 1.0, 0.9] for i in keep]).reshape(-1, 4))  # class 1 = car
        return out


def _write_video(path: Path, seconds: float = 4.0, repeat_at=(10, 50)) -> int:
    vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 30.0, (W, H))
    if not vw.isOpened():
        pytest.skip("no mp4 encoder in this OpenCV build")
    prev = None
    n = 0
    for i, t in enumerate(np.arange(0, seconds, 1 / 30)):
        img, _ = _render(t, (3 * np.sin(t), 2 * np.cos(t) - 2))
        # a screen recorder repeats the previous picture under a new timestamp
        vw.write(prev if (i in repeat_at and prev is not None) else img)
        prev = img
        n += 1
    vw.release()
    return n


@pytest.fixture
def synthetic_run(tmp_path, monkeypatch):
    import nearmiss_video.detector as D

    monkeypatch.setattr(D, "Detector", FakeDetector)
    video = tmp_path / "syn.mp4"
    _write_video(video)
    (tmp_path / "calib.json").write_text(json.dumps({"px_per_m": 10.0}))
    (tmp_path / "w.pt").write_bytes(b"")
    argv = [
        "--video", str(video), "--out", str(tmp_path / "out"), "--device", "cpu",
        "--calibration", str(tmp_path / "calib.json"), "--weights", str(tmp_path / "w.pt"),
        "--chunk-s", "1.5", "--site", "synthetic",
    ]  # fmt: skip
    return tmp_path, argv


def test_cli_recovers_known_trajectories_and_resumes(synthetic_run):
    tmp, argv = synthetic_run
    rep = R.run(R.build_parser().parse_args(argv))
    assert rep["chunks"] == 3 and rep["chunks_reused"] == 0
    assert rep["repeated_frames_skipped"] >= 2  # the two injected repeats
    assert rep["registration_failures"] == 0
    tracks = pd.read_csv(tmp / "out" / "tracks.csv", sep=";")
    assert tracks["Track ID"].nunique() == 3
    speeds = sorted((tracks.groupby("Track ID")["Speed [km/h]"].median() / 3.6).round(0))
    assert speeds == [5.0, 7.0, 10.0]
    # positions in metres match the rendering's own pixel->metre map (frame-0 drift is under 0.4 m)
    raw = pd.read_csv(tmp / "out" / "tracks_raw.csv")
    ys = sorted(raw.groupby("track_id")["y"].median().round(0))
    assert ys == [13.0, 15.0, 20.0]
    assert SIM.px_per_m == pytest.approx(rep["calibration"]["px_per_m_at_centre"])
    # a second run reuses every chunk and gives the same table
    first = (tmp / "out" / "tracks.csv").read_bytes()
    rep2 = R.run(R.build_parser().parse_args(argv))
    assert rep2["chunks_reused"] == 3 and rep2["processed_fps_this_run"] is None
    assert (tmp / "out" / "tracks.csv").read_bytes() == first


def test_fast_mode_thins_frames(synthetic_run):
    tmp, argv = synthetic_run
    rep = R.run(R.build_parser().parse_args([*argv, "--fast", "--out", str(tmp / "fast")]))
    assert rep["frames_processed"] <= 4.0 * 11 + 3  # about 10 per second (+1 per chunk start)
    tracks = pd.read_csv(tmp / "fast" / "tracks.csv", sep=";")
    assert tracks["Track ID"].nunique() == 3


def test_repeat_detection():
    a = np.random.default_rng(0).integers(0, 255, (90, 160), dtype=np.uint8)
    b = a.copy()
    b[10:12, 10:12] = 0  # a cursor-sized change
    assert R.is_repeat(a, b)
    c = a.copy()
    c[20:40, 20:60] = 255 - c[20:40, 20:60]  # a vehicle-sized change
    assert not R.is_repeat(a, c)
    assert not R.is_repeat(None, a)


def test_calibration_formats(tmp_path):
    p = tmp_path / "c.json"
    p.write_text(json.dumps({"px_per_m": 20.0}))
    c = R.Calibration.from_file(p, height=1000)
    assert np.allclose(c.to_m([[0, 1000], [200, 800]]), [[0, 0], [10, 10]])  # y up from the bottom edge
    truth = R.Calibration.from_file(p, height=1000)
    px = np.array([[100.0, 100], [900, 200], [500, 700]])
    p.write_text(
        json.dumps({"points": [{"px": list(u), "m": list(m)} for u, m in zip(px, truth.to_m(px), strict=True)]})
    )
    sim = R.Calibration.from_file(p, height=1000)
    assert sim.kind == "similarity" and np.allclose(sim.to_m(px), truth.to_m(px), atol=1e-6)
    # four points of an oblique view: a homography reproduces them
    Hm = np.array([[0.05, 0.01, 2.0], [0.0, -0.06, 50.0], [0.0, 1e-4, 1.0]])
    px4 = np.array([[0.0, 0], [1900, 0], [1900, 1000], [0, 1000], [950, 500]])
    m4 = (np.column_stack([px4, np.ones(5)]) @ Hm.T)[:, :2] / (np.column_stack([px4, np.ones(5)]) @ Hm.T)[:, 2:]
    p.write_text(json.dumps({"points": [{"px": list(u), "m": list(m)} for u, m in zip(px4, m4, strict=True)]}))
    h = R.Calibration.from_file(p, height=1000)
    assert h.kind == "homography" and np.allclose(h.to_m(px4), m4, atol=1e-6)
    p.write_text(json.dumps({"points": [{"px": [0, 0], "m": [0, 0]}]}))
    with pytest.raises(ValueError):
        R.Calibration.from_file(p, height=1000)


def test_bad_box_rejected():
    with pytest.raises(SystemExit):
        R.build_parser().parse_args(["--video", "v", "--out", "o", "--clip", "Del4", "--mask", "10,10,5,20"])


@pytest.mark.skipif(
    not (ROOT / "data/raw/videos/Del4.mp4").exists() or not R.DEFAULT_WEIGHTS.exists(),
    reason="needs the sample video (python -m nearmiss_video.download) and trained weights",
)
def test_smoke_real_clip_10s(tmp_path):
    torch = pytest.importorskip("torch")
    cuda = torch.cuda.is_available()
    argv = ["--video", str(ROOT / "data/raw/videos/Del4.mp4"), "--out", str(tmp_path), "--clip", "Del4"]
    argv += ["--device", "cuda", "--t1", "10"] if cuda else ["--device", "cpu", "--t1", "3", "--fast"]
    rep = R.run(R.build_parser().parse_args(argv))
    assert rep["frames_processed"] > 0 and rep["tracks_in_table"] > 0
    assert (tmp_path / "tracks.csv").exists()
