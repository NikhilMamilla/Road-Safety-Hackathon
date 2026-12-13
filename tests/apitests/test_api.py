"""API tests on the committed sample results (data/sample/results); no raw data needed."""

import time
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from api import schemas as S  # noqa: E402
from api.app import create_app  # noqa: E402
from api.settings import Settings  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = ROOT / "data" / "sample" / "results"
SAMPLE_CSV = ROOT / "data" / "sample" / "NDA_1_first120s.csv"
SITE = "NDA_1_sample"


def make(tmp_path, **kw) -> TestClient:
    s = Settings(results_dir=SAMPLE, jobs_dir=tmp_path / "jobs", **kw)
    return TestClient(create_app(s))


@pytest.fixture
def client(tmp_path):
    return make(tmp_path)


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok" and r.json()["n_sites"] == 1
    assert r.headers["x-request-id"]


@pytest.mark.parametrize(
    "path,schema",
    [
        ("/manifest", "manifest"),
        ("/sites", "sites"),
        (f"/sites/{SITE}", "site"),
        (f"/sites/{SITE}/hotspots", "hotspots"),
        (f"/sites/{SITE}/tracks", "tracks"),
        (f"/sites/{SITE}/closepass", "closepass"),
        (f"/sites/{SITE}/quality", "quality"),
        (f"/sites/{SITE}/interventions", "interventions"),
    ],
)
def test_contract_endpoints_validate(client, path, schema):
    r = client.get(path)
    assert r.status_code == 200, r.text
    S.validate(S.contract(schema), r.json())


def test_robustness_envelope_validates(client):
    r = client.get(f"/sites/{SITE}/robustness")
    assert r.status_code == 200
    S.validate(S.robustness(), r.json())
    S.validate(S.contract("sensitivity"), r.json()["sensitivity"])
    S.validate(S.contract("reliability"), r.json()["reliability"])


def test_etag_and_304(client):
    r = client.get("/sites")
    etag = r.headers["etag"]
    assert "max-age" in r.headers["cache-control"]
    r2 = client.get("/sites", headers={"If-None-Match": etag})
    assert r2.status_code == 304 and r2.content == b""
    r3 = client.get(f"/sites/{SITE}/conflicts?limit=5", headers={"If-None-Match": etag})
    assert r3.status_code == 200  # different body, different tag


@pytest.mark.parametrize("bad", ["DEL9", "..", "..%2F..%2Fmanifest", "NDA_1_sample%00", "a" * 65, "%2E%2E"])
def test_unknown_or_traversal_site_is_404(client, bad):
    r = client.get(f"/sites/{bad}")
    assert r.status_code == 404
    r = client.get(f"/sites/{bad}/conflicts")
    assert r.status_code in (404, 422)


def test_conflicts_page_validates_and_paginates(client):
    full = client.get(f"/sites/{SITE}/conflicts?limit=1000").json()
    S.validate(S.conflicts_page(), full)
    n = full["n_total"]
    assert n == len(full["conflicts"]) > 10
    a = client.get(f"/sites/{SITE}/conflicts?limit=7&offset=0").json()["conflicts"]
    b = client.get(f"/sites/{SITE}/conflicts?limit=7&offset=7").json()["conflicts"]
    assert [c["conflict_id"] for c in a + b] == [c["conflict_id"] for c in full["conflicts"][:14]]
    ts = [c["t_start"] for c in full["conflicts"]]
    assert ts == sorted(ts)


def test_conflicts_filters(client):
    q = f"/sites/{SITE}/conflicts?severity=serious&severity=moderate&two_wheeler_only=true&t0=10&t1=90&limit=1000"
    page = client.get(q).json()
    assert page["n_total"] > 0
    for c in page["conflicts"]:
        assert c["severity"] in ("serious", "moderate")
        assert c["involves_two_wheeler"]
        assert 10 <= c["t_start"] < 90
    ct = client.get(f"/sites/{SITE}/conflicts?conflict_type=following&limit=1000").json()
    assert all(c["conflict_type"] == "following" for c in ct["conflicts"])


def test_conflicts_sort_is_stable_and_nulls_last(client):
    url = f"/sites/{SITE}/conflicts?sort=ttc_min_s&limit=1000"
    a, b = client.get(url).json()["conflicts"], client.get(url).json()["conflicts"]
    assert [c["conflict_id"] for c in a] == [c["conflict_id"] for c in b]
    vals = [c["ttc_min_s"] for c in a]
    nn = [v for v in vals if v is not None]
    assert nn == sorted(nn)
    assert all(v is None for v in vals[len(nn) :])
    d = client.get(url + "&order=desc").json()["conflicts"]
    nd = [c["ttc_min_s"] for c in d if c["ttc_min_s"] is not None]
    assert nd == sorted(nd, reverse=True)
    sev = client.get(f"/sites/{SITE}/conflicts?sort=severity&limit=1000").json()["conflicts"]
    order = {"serious": 0, "moderate": 1, "minor": 2}
    assert [order[c["severity"]] for c in sev] == sorted(order[c["severity"]] for c in sev)


@pytest.mark.parametrize(
    "q",
    ["severity=deadly", "limit=0", "limit=100000", "offset=-1", "t0=50&t1=10", "sort=x", "conflict_type=u_turn"],
)
def test_conflicts_bad_params_422(client, q):
    assert client.get(f"/sites/{SITE}/conflicts?{q}").status_code == 422


def test_tracks_filters(client):
    full = client.get(f"/sites/{SITE}/tracks").json()
    some = [t["id"] for t in full["tracks"][:3]]
    r = client.get(f"/sites/{SITE}/tracks?ids={','.join(map(str, some))}&t0=20&t1=40")
    assert r.status_code == 200
    doc = r.json()
    S.validate(S.contract("tracks"), doc)
    assert {t["id"] for t in doc["tracks"]} <= set(some)
    assert all(20 <= p[0] <= 40 for t in doc["tracks"] for p in t["pts"])
    assert client.get(f"/sites/{SITE}/tracks?ids=1,x").status_code == 422
    assert client.get(f"/sites/{SITE}/tracks?t0=5&t1=1").status_code == 422
    many = ",".join(str(i) for i in range(501))
    assert client.get(f"/sites/{SITE}/tracks?ids={many}").status_code == 422


def test_methods(client):
    m = client.get("/methods").json()
    assert "ttc" in m["definitions"] and "1.5" in m["definitions"]["severity"]
    assert len(m["limitations"]) >= 10
    assert m["limitations"][0]["title"].startswith("Not validated against crashes")


def test_openapi_has_contract_schemas(client):
    spec = client.get("/openapi.json").json()
    s = spec["paths"]["/sites/{site}/hotspots"]["get"]["responses"]["200"]["content"]["application/json"]["schema"]
    assert s["title"] == "hotspots"


def test_cors_from_settings(tmp_path):
    c = make(tmp_path, cors_origins=["https://dash.example"])
    r = c.get("/health", headers={"Origin": "https://dash.example"})
    assert r.headers.get("access-control-allow-origin") == "https://dash.example"
    r = c.get("/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in r.headers


def test_rate_limit(tmp_path):
    c = make(tmp_path, rate_limit_per_min=3)
    codes = [c.get("/health").status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]


def test_body_size_limit(tmp_path):
    c = make(tmp_path, max_upload_mb=1)
    r = c.post("/analyze", files={"file": ("a.csv", b"x" * (2 * 2**20), "text/csv")})
    assert r.status_code == 413


def test_upload_validation(client):
    assert client.post("/analyze", files={"file": ("a.xlsx", b"Track ID;Type\n1;Car\n")}).status_code == 422
    r = client.post("/analyze", files={"file": ("a.csv", b"id,kind,x,y\n1,car,0,0\n")})
    assert r.status_code == 422 and "missing required columns" in r.json()["detail"]
    hdr = b"Track ID;Type;x [m];y [m];Speed [km/h];Time [s]\n"
    assert client.post("/analyze", files={"file": ("a.csv", hdr)}).status_code == 422  # no rows
    assert client.post("/analyze", files={"file": ("a.csv", b"\xff\xfe\x00bad")}).status_code == 422
    r = client.post("/analyze", files={"file": ("a.csv", hdr + b"1;Car;0;0;0;0\n")}, data={"site": "../x"})
    assert r.status_code == 422


def test_unknown_job_404(client):
    assert client.get("/jobs/" + "0" * 32).status_code == 404
    assert client.get("/jobs/not-a-job").status_code == 404


def test_analyze_job_end_to_end(client):
    r = client.post("/analyze", files={"file": ("nda.csv", SAMPLE_CSV.read_bytes(), "text/csv")}, data={"site": "up1"})
    assert r.status_code == 202, r.text
    jid = r.json()["job_id"]
    assert r.headers["location"] == f"/jobs/{jid}"
    deadline = time.time() + 240
    while True:
        j = client.get(f"/jobs/{jid}").json()
        if j["status"] in ("done", "failed") or time.time() > deadline:
            break
        time.sleep(1)
    S.validate(S.JOB, j)
    assert j["status"] == "done", j["error"]
    res = j["result"]
    for name in ("site", "conflicts", "hotspots", "tracks", "closepass", "reliability", "quality", "interventions"):
        S.validate(S.contract(name), res[name])
    assert res["site"]["site"] == "up1"
    assert res["_meta"]["truncation"]["rows_kept"] > 0


def test_analyze_rejects_unknown_vehicle_type_as_failed_job(client):
    csv = b"Track ID;Type;x [m];y [m];Speed [km/h];Time [s]\n" + b"".join(
        f"1; Spaceship;{i};0;10;{i / 10:.1f}\n".encode() for i in range(30)
    )
    jid = client.post("/analyze", files={"file": ("x.csv", csv)}).json()["job_id"]
    deadline = time.time() + 120
    while (j := client.get(f"/jobs/{jid}").json())["status"] not in ("done", "failed") and time.time() < deadline:
        time.sleep(0.5)
    assert j["status"] == "failed"
    assert "UnknownVehicleType" in j["error"]
