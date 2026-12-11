import numpy as np
import pandas as pd
import pytest

from conftest import make_raw
from nearmiss.resample import resample_tracks
from nearmiss.schema import SchemaError, validate_tracks


@pytest.fixture
def good():
    out, _ = resample_tracks(make_raw([{"id": 1, "t": np.arange(0, 2, 0.1), "x": 0, "y": 0}]))
    return out


def test_valid_table_passes(good):
    assert validate_tracks(good) is good


@pytest.mark.parametrize(
    "mutate, message",
    [
        (lambda d: d.drop(columns="heading_rad"), "missing columns"),
        (lambda d: d.assign(track_id=d.track_id.astype(float)), "track_id: dtype"),
        (lambda d: d.assign(x=d.x.astype(str)), "x: dtype"),
        (lambda d: d.assign(vtype="scooter"), "unknown values"),
        (lambda d: d.assign(w=0.0), "w: 20 values <= 0"),
        (lambda d: d.assign(speed_ms=-1.0), "negative"),
        (lambda d: d.assign(heading_rad=4.0), "outside [-pi, pi]"),
        (lambda d: d.assign(x=np.where(d.index == 3, np.nan, d.x)), "non-finite"),
        (lambda d: d.assign(t=d.t + 0.03), "not multiples"),
        (lambda d: d.iloc[::-1], "sorted by"),
        (lambda d: pd.concat([d, d.iloc[:1]]), "unique"),
        (lambda d: d.iloc[0:0], "no rows"),
    ],
)
def test_invalid_tables_rejected(good, mutate, message):
    with pytest.raises(SchemaError, match=message.replace("[", r"\[").replace("]", r"\]")):
        validate_tracks(mutate(good.copy()))


def test_reports_all_problems_at_once(good):
    with pytest.raises(SchemaError) as e:
        validate_tracks(good.assign(w=-1.0, speed_ms=-2.0))
    assert "w:" in str(e.value) and "speed_ms:" in str(e.value)
