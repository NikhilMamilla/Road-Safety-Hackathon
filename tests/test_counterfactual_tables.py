import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("cf_tables", ROOT / "scripts" / "counterfactual_tables.py")
T = importlib.util.module_from_spec(spec)
spec.loader.exec_module(T)


def test_signed_and_bold_only_when_interval_excludes_zero():
    assert (T.signed(3), T.signed(-2), T.signed(0)) == ("+3", "\u22122", "0")
    assert T.cell_text(61, 42, -19, [-30, -9]) == "**61 \u2192 42 (\u221219; \u221230 to \u22129)**"
    assert T.cell_text(44, 41, -3, [-10, 4]) == "44 \u2192 41 (\u22123; \u221210 to +4)"


def test_section_for_the_committed_sample_has_every_cap_and_scale():
    doc = json.loads((ROOT / "data/sample/results/NDA_1_sample/counterfactual.json").read_text(encoding="utf-8"))
    out = T.site_section("NDA_1_sample", doc)
    assert out.count("% of p85 (") == 6  # 3 caps x (cell table + zone table)
    assert "footprint \u00d70.8" in out and "footprint \u00d71.2" in out
    assert "match" in out and "MISMATCH" not in out
