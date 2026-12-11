import numpy as np
import pytest

from nearmiss.io import TYPE_MAP, UnknownVehicleTypeError, derive_heading, load_site, load_tracks, site_metadata
from nearmiss.schema import VType, validate_tracks


def test_header_parsing_with_extra_columns(fixtures):
    raw = load_site(fixtures / "SYNTHETIC_semicolon_extra_cols.csv")
    assert {"track_id", "vtype", "w", "l", "t", "x", "y", "speed_ms", "heading_rad"} <= set(raw.columns)
    assert not {"Entry Gate", "Exit Gate"} & set(raw.columns)
    assert raw.attrs["load"]["delimiter"] == ";" and raw.attrs["load"]["heading_source"] == "angle column"


def test_bad_rows_dropped_and_counted(fixtures):
    raw = load_site(fixtures / "SYNTHETIC_semicolon_extra_cols.csv")
    assert raw.attrs["load"]["rows_dropped_bad"] == 2  # x="abc" and blank time
    assert raw.attrs["load"]["rows_read"] == 25 + 15 + 5 + 2
    assert len(raw) == 45
    assert raw["x"].notna().all() and raw["t"].notna().all()


def test_units_and_values(fixtures):
    raw = load_site(fixtures / "SYNTHETIC_semicolon_extra_cols.csv")
    car = raw[raw.track_id == 2]
    assert car["speed_ms"].iloc[0] == pytest.approx(5.0)  # 18 km/h
    assert abs(abs(car["heading_rad"].iloc[0]) - np.pi) < 1e-3
    assert raw[raw.track_id == 3][["w", "l"]].isna().all().all()  # NA size kept as NaN here


def test_comma_file_without_angle_or_size(fixtures):
    raw = load_site(fixtures / "SYNTHETIC_comma_no_angle.csv")
    assert raw.attrs["load"]["delimiter"] == "," and raw.attrs["load"]["heading_source"] == "derived from motion"
    assert set(raw["vtype"]) == {"two_wheeler", "three_wheeler"}  # leading space in Type tolerated
    m = raw[raw.track_id == 1]
    assert np.allclose(m["heading_rad"], np.pi / 2, atol=1e-9)  # +y, held through the stationary tail
    t = raw[raw.track_id == 2]
    assert np.allclose(np.abs(t["heading_rad"]), np.pi, atol=1e-9)  # -x


def test_type_mapping_complete():
    assert {k: v.value for k, v in TYPE_MAP.items()} == {
        "motorcycle": "two_wheeler", "tuk-tuk": "three_wheeler", "car": "car",
        "medium vehicle": "medium", "heavy vehicle": "heavy", "bus": "bus",
        "bicycle": "bicycle", "pedestrian": "pedestrian",
    }
    assert set(TYPE_MAP.values()) == set(VType)


def test_every_type_loads(tmp_path):
    names = ["Motorcycle", "Car", "Tuk-Tuk", "Medium Vehicle", "Heavy Vehicle", "Bus", "Bicycle", "Pedestrian"]
    lines = ["Track ID,Type,x [m],y [m],Speed [km/h],Time [s]"]
    lines += [f"{i},{n},{i}.0,0.0,10,0.0" for i, n in enumerate(names)]
    p = tmp_path / "t.csv"
    p.write_text("\n".join(lines) + "\n")
    raw = load_site(p)
    assert sorted(raw["vtype"]) == sorted(v.value for v in VType)


def test_unknown_type_raises_clear_error(tmp_path):
    p = tmp_path / "t.csv"
    p.write_text("Track ID,Type,x [m],y [m],Speed [km/h],Time [s]\n1,Segway,0,0,5,0\n2,Car,0,0,5,0\n")
    with pytest.raises(UnknownVehicleTypeError, match="Segway"):
        load_site(p)


def test_missing_required_column_raises(tmp_path):
    p = tmp_path / "t.csv"
    p.write_text("Track ID,Type,x [m],y [m]\n1,Car,0,0\n")
    with pytest.raises(ValueError, match="missing required columns"):
        load_site(p)


def test_decimal_comma_semicolon_file(tmp_path):
    p = tmp_path / "t.csv"
    p.write_text("Track ID;Type;x [m];y [m];Speed [km/h];Time [s]\n1;Car;1,5;2,5;36,0;0,5\n")
    raw = load_site(p)
    assert raw.loc[0, ["x", "y", "t"]].tolist() == [1.5, 2.5, 0.5] and raw.loc[0, "speed_ms"] == pytest.approx(10)


def test_derive_heading_holds_through_stop_and_flags_never_moving():
    ids = np.r_[np.zeros(12), np.ones(6)].astype(int)
    x = np.r_[np.arange(8) * 1.0, np.full(4, 7.0), np.full(6, 3.0)]
    y = np.zeros(18)
    h, n_bad = derive_heading(ids, x, y, 2, 0.3)
    assert np.allclose(h[:12], 0.0) and np.allclose(h[12:], 0.0)
    assert n_bad == 6  # track 1 never moves


def test_load_tracks_end_to_end(fixtures, cfg):
    tracks = load_tracks(fixtures / "SYNTHETIC_semicolon_extra_cols.csv", cfg)
    validate_tracks(tracks)
    meta = tracks.attrs["site"]
    assert meta == {**meta, "n_tracks": 2, "counts_per_vtype": {"car": 1, "two_wheeler": 1}}
    assert meta["resample"]["dropped_short"] == 1  # the 0.4 s pedestrian
    assert meta["quality"]["dropped_short"]["n"] == 1
    assert set(meta) >= {"site", "duration_s", "n_tracks", "counts_per_vtype", "x_range", "y_range"}
    assert site_metadata(tracks)["n_tracks"] == 2
    m = tracks[tracks.vtype == "two_wheeler"]
    assert (m["w"] == 1.0).all() and (m["l"] == 2.5).all()  # from the data columns
    assert np.allclose(m["x"], 10 * m["t"], atol=1e-9)


def test_load_tracks_applies_fallback_footprint(fixtures, cfg):
    tracks = load_tracks(fixtures / "SYNTHETIC_comma_no_angle.csv", cfg)
    tw = tracks[tracks.vtype == "two_wheeler"]
    assert (tw["w"] == cfg.footprint_fallback["two_wheeler"].w).all()
    assert list(tracks.columns) == ["track_id", "vtype", "w", "l", "t", "x", "y", "speed_ms", "heading_rad"]
