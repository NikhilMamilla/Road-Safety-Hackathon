import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_figures_from_sample_are_complete_and_deterministic(tmp_path):
    pytest.importorskip("matplotlib")
    spec = importlib.util.spec_from_file_location("make_figures", ROOT / "scripts" / "make_figures.py")
    mf = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mf)
    results = ROOT / "data" / "sample" / "results"
    a, b = tmp_path / "a", tmp_path / "b"
    mf.main(["--results", str(results), "--out", str(a)])
    mf.main(["--results", str(results), "--out", str(b)])
    names = sorted(p.name for p in a.glob("*.png"))
    assert {"site_ranking.png", "hotspots_NDA_1_sample.png", "minutes_needed.png", "closepass.png"} <= set(names)
    assert all((a / n).read_bytes() == (b / n).read_bytes() for n in names)
