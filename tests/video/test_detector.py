"""Centre-point detector pieces: targets, loss, decoding and the network's output shapes."""

import numpy as np
import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("torchvision")

from nearmiss_video.detector import (  # noqa: E402
    STRIDE,
    Detector,
    build_model,
    decode,
    focal_loss,
    make_targets,
    to_tensor,
)
from nearmiss_video.labels import CLASSES  # noqa: E402


def _targets():
    xy = np.array([[40.3, 60.7], [100.0, 20.0], [41.0, 120.0]])
    cls = np.array([CLASSES.index("two_wheeler"), CLASSES.index("car"), CLASSES.index("bus")])
    return xy, cls, make_targets(xy, cls, (160, 256), px_per_m=10.0)


def test_targets_peak_at_centres_with_offsets():
    xy, cls, (hm, cells, offs) = _targets()
    assert hm.shape == (len(CLASSES), 80, 128)
    for (r, c), k, (x, y), (ox, oy) in zip(cells, cls, xy, offs, strict=True):
        assert hm[k, r, c] == 1.0
        assert (c + ox) * STRIDE == pytest.approx(x) and (r + oy) * STRIDE == pytest.approx(y)
    # a bus target is wider than a two-wheeler's
    assert (hm[cls[2]] > 0.5).sum() > (hm[cls[0]] > 0.5).sum()


def test_targets_skip_points_outside():
    hm, cells, offs = make_targets(np.array([[-5.0, 3.0], [300.0, 10.0]]), np.array([1, 1]), (160, 256), 10.0)
    assert hm.max() == 0 and len(cells) == 0 and offs.shape == (0, 2)


def test_decode_recovers_points_and_classes():
    xy, cls, (hm, cells, offs) = _targets()
    logits = torch.from_numpy(np.log(np.clip(hm, 1e-6, 1 - 1e-6) / (1 - np.clip(hm, 1e-6, 1 - 1e-6))))[None]
    off = torch.zeros(1, 2, *hm.shape[1:])
    for (r, c), (ox, oy) in zip(cells, offs, strict=True):
        off[0, 0, r, c], off[0, 1, r, c] = float(ox), float(oy)
    d = decode(logits, off, threshold=0.5)
    assert len(d) == 3
    order = np.argsort(d[:, 1])
    got = d[order]
    exp = np.argsort(xy[:, 1])
    assert np.allclose(got[:, :2], xy[exp], atol=1e-4)
    assert np.array_equal(got[:, 2].astype(int), cls[exp])


def test_focal_loss_prefers_the_truth_and_respects_ignore_mask():
    _, _, (hm, _, _) = _targets()
    gt = torch.from_numpy(hm)[None]
    w = torch.ones(1, 1, *hm.shape[1:])
    good = torch.logit(gt.clamp(1e-4, 1 - 1e-4))
    bad = torch.full_like(gt, -2.19)
    assert focal_loss(good, gt, w) < focal_loss(bad, gt, w)
    # a false peak inside an ignored region costs nothing
    fp = good.clone()
    fp[0, 1, 5, 5] = 6.0
    w2 = w.clone()
    w2[0, 0, 3:8, 3:8] = 0
    assert focal_loss(fp, gt, w2) == pytest.approx(focal_loss(good, gt, w2).item(), rel=1e-5)
    assert focal_loss(fp, gt, w) > focal_loss(good, gt, w)


def test_model_shapes_and_padding():
    m = build_model(pretrained=False).eval()
    x = to_tensor(np.zeros((90, 150, 3), np.uint8))
    assert x.shape == (1, 3, 96, 160)  # padded to a multiple of 32
    with torch.inference_mode():
        hm, off = m(x)
    assert hm.shape == (1, len(CLASSES), 48, 80) and off.shape == (1, 2, 48, 80)


def test_device_preparation_matches_to_tensor():
    rng = np.random.default_rng(0)
    frame = rng.integers(0, 256, (70, 90, 3), dtype=np.uint8)
    det = Detector(None, device="cpu")
    a = det.prepare([frame])
    b = to_tensor(frame)
    assert a.shape == b.shape == (1, 3, 96, 96)
    assert torch.allclose(a, b, atol=1e-5)
