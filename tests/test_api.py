import pytest
from fastapi.testclient import TestClient

from app.main import app
from scripts.make_sample_data import main as make_samples


@pytest.fixture(scope="module")
def setup(tmp_path_factory):
    out = tmp_path_factory.mktemp("samples")
    make_samples(out)
    with TestClient(app) as client:
        ids = []
        for key in ("aarav_motors", "nilgiri_auto"):
            cid = client.post("/companies", json={"name": key}).json()["id"]
            for pdf in sorted((out / key).glob("*.pdf")):
                r = client.post(f"/companies/{cid}/documents", files={"file": (pdf.name, pdf.read_bytes())})
                assert r.status_code == 201, r.text
            ids.append(cid)
        yield client, ids, out


def test_extracted_values(setup):
    client, (a, _), _ = setup
    data = client.get(f"/companies/{a}/analysis").json()
    latest = data["metrics"][-1]
    assert (latest["year"], latest["revenue"], latest["net_profit"], latest["total_debt"]) == (2025, 720, 48, 220)
    assert {"Debt rising quickly", "Net margin declining"} <= {f["title"] for f in data["flags"]}
    assert all(e["page"] for f in data["flags"] for e in f["evidence"])


def test_ask_returns_cited_pages(setup):
    client, (a, _), _ = setup
    body = client.post(f"/companies/{a}/ask", json={"question": "future expansion plant"}).json()
    assert body["mode"] == "passages"
    assert any(s["page"] == 2 for s in body["sources"])


def test_report_and_compare(setup):
    client, (a, b), _ = setup
    assert "Debt rising quickly" in client.get(f"/companies/{a}/report").text
    result = client.get("/compare", params={"a": a, "b": b}).json()
    assert result["year"] == 2025 and result["b"]["revenue"] == 525


def test_bad_inputs(setup):
    client, (a, _), out = setup
    pdf = out / "aarav_motors" / "aarav_motors_FY2025.pdf"
    url = f"/companies/{a}/documents"
    assert client.post(url, files={"file": ("x.pdf", pdf.read_bytes())}).status_code == 422   # duplicate
    assert client.post(url, files={"file": ("x.pdf", b"hello")}).status_code == 415
    assert client.post(url, files={"file": ("x.pdf", b"%PDF broken")}).status_code == 422
    assert client.get("/companies/999/analysis").status_code == 404
    assert client.post("/companies", json={"name": "aarav_motors"}).status_code == 409


def test_manual_correction(setup):
    client, (_, b), _ = setup
    client.put(f"/companies/{b}/metrics", json={"name": "revenue", "year": 2025, "value": 530})
    assert client.get(f"/companies/{b}/analysis").json()["metrics"][-1]["revenue"] == 530


def test_repeated_passages_are_returned_once_from_newest_report(setup):
    client, (a, _), _ = setup
    sources = client.post(f"/companies/{a}/ask", json={"question": "key risks steel prices"}).json()["sources"]
    texts = [s["text"] for s in sources]
    assert len(texts) == len(set(texts))
    assert sources[0]["document"].endswith("FY2025.pdf")
