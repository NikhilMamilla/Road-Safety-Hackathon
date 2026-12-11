"""The JSON contract: schemas, determinism, the committed sample and a time-boxed CI-mode run."""

import json
import math
import time
from pathlib import Path

import jsonschema
import numpy as np
import pytest

from nearmiss import export as X
from nearmiss import pipeline as P

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "data" / "sample" / "results"
SCHEMAS = sorted(p.name.split(".")[0] for p in X.SCHEMA_DIR.glob("*.schema.json"))


def _load(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def run_dir(tmp_path_factory):
    """Pipeline on the committed sample (real NDA_1 excerpt), with the robustness suite."""
    out = tmp_path_factory.mktemp("run1")
    t0 = time.perf_counter()
    assert P.main(["--sample", "--with-robustness", "--out", str(out)]) == 0
    return out, time.perf_counter() - t0


def test_every_schema_is_valid_and_has_a_producer():
    for name in SCHEMAS:
        jsonschema.Draft202012Validator.check_schema(X.schema(name))
    assert set(SCHEMAS) == {*X.SITE_FILES, "sites", "manifest", "counterfactual"}


def test_ci_mode_runs_within_budget(run_dir):
    _, seconds = run_dir
    assert seconds < 180, f"sample run with robustness took {seconds:.0f} s"


def test_outputs_validate(run_dir):
    out, _ = run_dir
    site = out / P.SAMPLE_SITE
    for name in X.SITE_FILES:
        X.validate(name, _load(site / f"{name}.json"))
    X.validate("sites", _load(out / "sites.json"))
    X.validate("manifest", _load(out / "manifest.json"))
    sens = _load(site / "sensitivity.json")
    assert sens["status"] == "computed" and len(sens["variants"]) == 11


def test_json_is_strict_no_nan_or_infinity(run_dir):
    out, _ = run_dir
    for p in out.rglob("*.json"):
        json.loads(p.read_text(encoding="utf-8"), parse_constant=lambda c, n=p.name: pytest.fail(f"{n}: {c}"))


def test_determinism_two_runs_identical_but_timestamp(run_dir, tmp_path):
    out1, _ = run_dir
    assert P.main(["--sample", "--with-robustness", "--out", str(tmp_path)]) == 0
    names = [f"{P.SAMPLE_SITE}/{n}.json" for n in X.SITE_FILES] + ["sites.json"]
    for n in names:
        assert (out1 / n).read_bytes() == (tmp_path / n).read_bytes(), n
    m1, m2 = _load(out1 / "manifest.json"), _load(tmp_path / "manifest.json")
    m1.pop("generated_at"), m2.pop("generated_at")
    assert m1 == m2


def test_committed_sample_validates_and_is_labelled():
    assert SAMPLE.exists(), "data/sample/results is part of the repo"
    for name in X.SITE_FILES:
        X.validate(name, _load(SAMPLE / P.SAMPLE_SITE / f"{name}.json"))
    man = _load(SAMPLE / "manifest.json")
    X.validate("manifest", man)
    assert "derived from the first 120 s of NDA_1" in man["sample_note"] and man["data_licence"] == "CC BY 4.0"
    total = sum(p.stat().st_size for p in (ROOT / "data" / "sample").rglob("*") if p.is_file())
    assert total < 5e6


def test_conflicts_json_matches_events_and_tracks_cover_them(run_dir):
    out, _ = run_dir
    c = _load(out / P.SAMPLE_SITE / "conflicts.json")
    t = _load(out / P.SAMPLE_SITE / "tracks.json")
    assert c["n_conflicts"] == len(c["conflicts"]) > 0
    ids = {tr["id"] for tr in t["tracks"]}
    assert all(e["a_id"] in ids and e["b_id"] in ids for e in c["conflicts"])
    assert t["dt_s"] == pytest.approx(0.5)
    for tr in t["tracks"][:20]:
        ts = [p[0] for p in tr["pts"]]
        assert all(b - a >= 0.5 - 1e-9 for a, b in zip(ts, ts[1:], strict=False))


def test_clean_handles_numpy_nan_inf():
    out = X.clean(
        {
            "a": np.float32(1.23456789),
            "b": np.inf,
            "c": float("nan"),
            "d": np.int64(3),
            "e": [np.bool_(True)],
            "f": -0.0,
        }
    )
    assert out == {"a": 1.2346, "b": None, "c": None, "d": 3, "e": [True], "f": 0.0}
    assert not math.copysign(1, out["f"]) < 0


def _row(site, score, lo, hi):
    return {"site": site, "risk_score": score, "risk_score_ci95": [lo, hi]}


def test_site_ranking_and_overlap_statement():
    rows = [_row("A", 50, 40, 60), _row("B", 30, 25, 35), _row("C", 28, 20, 36), _row("D", None, None, None)]
    doc = X.sites_doc([{**r, "schema_version": "1.0.0"} for r in rows])
    rk = doc["site_ranking"]
    assert rk["by_risk_score"] == ["A", "B", "C"] and rk["by_lower_ci"] == ["A", "B", "C"]
    assert rk["adjacent_overlapping_pairs"] == [["B", "C"]] and "NOT separable" in rk["statement"]
    by = {r["site"]: r for r in doc["sites"]}
    assert by["A"]["risk_rank"] == 1 and by["D"]["risk_rank"] is None
    sep = X.sites_doc(
        [{**_row("A", 50, 45, 55), "schema_version": "1.0.0"}, {**_row("B", 30, 25, 35), "schema_version": "1.0.0"}]
    )
    assert (
        sep["site_ranking"]["adjacent_overlapping_pairs"] == []
        and "non-overlapping" in sep["site_ranking"]["statement"]
    )


def test_unknown_site_and_missing_csv_fail_clearly(tmp_path):
    with pytest.raises(P.PipelineError, match="download_data.py"):
        P.find_csv("DEL5", tmp_path)
    with pytest.raises(P.PipelineError, match="unknown site"):
        P.find_csv("XYZ", tmp_path)
