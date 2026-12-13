import csv
import importlib.util
import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("label_tool", ROOT / "scripts" / "label_tool.py")
LT = importlib.util.module_from_spec(spec)
spec.loader.exec_module(LT)

SHEET = [
    {"event_id": "e1", "site": "S", "severity": "serious", "conflict_type": "following", "plot_path": "plots/e1.png"},
    {"event_id": "e2", "site": "S", "severity": "minor", "conflict_type": "side_by_side", "plot_path": "plots/e2.png"},
]


def test_save_label_validates_and_keeps_sheet_order(tmp_path):
    p = tmp_path / "labels_B.csv"
    LT.save_label(p, SHEET, "B", "e2", "no", "N1", "  parallel,\n riding  ")
    LT.save_label(p, SHEET, "B", "e1", "yes", "C1", "")
    LT.save_label(p, SHEET, "B", "e2", "unsure", "U1", "changed my mind")  # resumable: overwrite one row
    rows = list(csv.DictReader(p.open(encoding="utf-8")))
    assert [r["event_id"] for r in rows] == ["e1", "e2"]
    assert rows[1]["label"] == "unsure" and rows[1]["note"] == "changed my mind"
    for bad in [("zz", "yes", "C1"), ("e1", "maybe", "C1"), ("e1", "yes", "N1"), ("e1", "no", "C2"),
                ("e1", "yes", "X9")]:
        with pytest.raises(ValueError):
            LT.save_label(p, SHEET, "B", *bad)
    with pytest.raises(ValueError):
        LT.out_path(tmp_path, "../evil")


def test_server_serves_page_saves_and_refuses_unknown_plots(tmp_path):
    (tmp_path / "plots").mkdir()
    (tmp_path / "plots" / "e1.png").write_bytes(b"\x89PNG fake")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), LT.make_handler(SHEET, tmp_path, "B"))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        page = urllib.request.urlopen(base + "/").read().decode()
        assert "Label sheet" in page and '"e2"' in page
        assert urllib.request.urlopen(base + "/plot/e1").read() == b"\x89PNG fake"
        for path in ("/plot/e2", "/plot/..%2F..%2Fsecret", "/x"):
            with pytest.raises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(base + path)
            assert e.value.code == 404
        req = lambda body: urllib.request.Request(base + "/label", json.dumps(body).encode(), method="POST")  # noqa: E731
        ok = json.loads(urllib.request.urlopen(req({"event_id": "e1", "label": "yes", "reason_code": "C1"})).read())
        assert ok["labeller"] == "B" and (tmp_path / "labels_B.csv").exists()
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(req({"event_id": "e1", "label": "yes", "reason_code": "N2"}))
        assert e.value.code == 400
    finally:
        srv.shutdown()
