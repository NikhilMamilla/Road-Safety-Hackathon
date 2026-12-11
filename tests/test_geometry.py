import math

import numpy as np
import pytest

from nearmiss.config import Footprint
from nearmiss.geometry import point_in_polygon, rect_corners, rect_distance, resolve_footprint


def dist(a, b):
    return float(rect_distance(rect_corners(*a), rect_corners(*b)))


# a = (x, y, heading, w, l): 4 m long along x, 2 m wide -> spans x in [-2, 2], y in [-1, 1]
A = (0, 0, 0, 2, 4)


def test_corners_axis_aligned():
    c = rect_corners(*A)
    assert c.shape == (4, 2)
    assert {tuple(p) for p in np.round(c, 9)} == {(-2, -1), (2, -1), (2, 1), (-2, 1)}


def test_corners_rotated_90_swaps_extent():
    c = rect_corners(0, 0, math.pi / 2, 2, 4)
    assert np.allclose([c[:, 0].min(), c[:, 0].max(), c[:, 1].min(), c[:, 1].max()], [-1, 1, -2, 2])


def test_touching_is_zero():
    assert dist(A, (4, 0, 0, 2, 4)) == pytest.approx(0, abs=1e-9)


def test_overlapping_is_zero():
    assert dist(A, (1, 0.5, 0, 2, 4)) == 0


def test_one_metre_apart():
    assert dist(A, (5, 0, 0, 2, 4)) == pytest.approx(1.0)


def test_one_metre_apart_rotated_45():
    # 2x2 square rotated 45 deg: its left corner is half-diagonal sqrt(2) from its centre
    d = 2 + math.sqrt(2) + 1  # A's right edge at x=2, +1 m gap
    assert dist(A, (d, 0, math.pi / 4, 2, 2)) == pytest.approx(1.0)


def test_corner_to_corner():
    assert dist((0, 0, 0, 2, 2), (3, 3, 0, 2, 2)) == pytest.approx(math.sqrt(2))


def test_crossing_rectangles_overlap_without_shared_vertices():
    assert dist((0, 0, 0, 1, 10), (0, 0, math.pi / 2, 1, 10)) == 0


def test_symmetric_and_vectorised():
    xs = np.array([5.0, 6.0, 4.0, 0.5])
    ca = rect_corners(0, 0, 0, 2, 4)
    cb = rect_corners(xs, 0, 0, 2, 4)
    d = rect_distance(ca, cb)
    assert d.shape == (4,)
    assert np.allclose(d, [1, 2, 0, 0])
    assert np.allclose(rect_distance(cb, ca), d)


def test_point_in_polygon():
    sq = np.array([[0, 0], [4, 0], [4, 4], [0, 4]])
    pts = np.array([[2, 2], [5, 2], [-1, 1], [3.9, 0.1]])
    assert point_in_polygon(pts, sq).tolist() == [True, False, False, True]
    tri = np.array([[0, 0], [4, 0], [0, 4]])
    assert point_in_polygon(np.array([[1, 1], [3, 3]]), tri).tolist() == [True, False]


def test_resolve_footprint_fallback():
    fb = {"car": Footprint(w=2, l=5), "two_wheeler": Footprint(w=1, l=2.5)}
    w, length = resolve_footprint([np.nan, 1.5, 0.0], [np.nan, 3.0, 4.0], ["car", "car", "two_wheeler"], fb)
    assert w.tolist() == [2, 1.5, 1]
    assert length.tolist() == [5, 3.0, 4.0]
    with pytest.raises(KeyError):
        resolve_footprint([np.nan], [np.nan], ["bus"], fb)
