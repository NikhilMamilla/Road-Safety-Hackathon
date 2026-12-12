"""Evaluation helpers: class-gated matching and the cross-validated threshold choice."""

import numpy as np
import pytest

from nearmiss_video.evaluate import match, pick_threshold


def _sweep(best: float):
    """A sweep whose two-wheeler F1 peaks at `best`."""
    return [{"threshold": t, "two_wheeler_f1": 1 - abs(t - best)} for t in (0.2, 0.3, 0.4, 0.5)]


def test_threshold_is_never_chosen_on_the_clip_itself():
    sweeps = {"A": _sweep(0.2), "B": _sweep(0.4), "C": _sweep(0.4)}
    thr, used = pick_threshold(sweeps, exclude="A")
    assert used == ["B", "C"] and thr == 0.4
    thr, used = pick_threshold(sweeps, exclude="B")  # A and C disagree: mean F1 decides
    assert used == ["A", "C"] and thr in (0.2, 0.3, 0.4)
    thr, used = pick_threshold(sweeps, exclude=None)  # the shipped model: all clips
    assert used == ["A", "B", "C"] and thr == 0.4


def test_threshold_selection_needs_another_clip():
    with pytest.raises(ValueError):
        pick_threshold({"A": _sweep(0.3)}, exclude="A")


def test_match_uses_the_reference_class_gate():
    gt = np.array([[0.0, 0.0], [10.0, 0.0]])
    vt = np.array(["two_wheeler", "bus"], object)
    pr = np.array([[1.2, 0.0], [12.0, 0.0]])  # 1.2 m from the bike (gate 1.0), 2 m from the bus (gate 2.5)
    m = match(gt, vt, pr)
    assert [(i, j) for i, j, _ in m] == [(1, 1)]
