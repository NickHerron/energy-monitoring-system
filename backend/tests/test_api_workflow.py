from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.db import connect
from app.main import app
from app.seed import seed_database


def _client(tmp_path, monkeypatch):
    db_file = tmp_path / "energy.db"
    monkeypatch.setattr("app.db.DB_PATH", db_file)
    seed_database(db_path=db_file, end_utc=datetime(2026, 10, 3, 5, 0, tzinfo=timezone.utc))
    monkeypatch.setattr("app.api.deps.connect", lambda db_path=None: connect(db_file))
    monkeypatch.setattr("app.main.connect", lambda db_path=None: connect(db_file))
    return TestClient(app)


def test_compare_what_if_and_recommendations(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)

    compare = client.get("/api/compare", params={"left_month": "2026-08", "right_month": "2026-09"})
    assert compare.status_code == 200
    body = compare.json()
    assert body["periods"]["left"]["energy_kwh"] > 0
    assert body["areas"]
    assert body["areas"][0]["energy_kwh"] >= body["areas"][-1]["energy_kwh"]

    what_if = client.post(
        "/api/what-if",
        json={"month": "2026-09", "shift_kw": 40, "from_start_hour": 14, "from_end_hour": 16, "to_start_hour": 5, "to_end_hour": 7},
    )
    assert what_if.status_code == 200
    result = what_if.json()
    assert result["shifted_kwh"] > 0
    assert "not a guaranteed bill reduction" in result["estimate_label"]
    assert abs(result["baseline"]["energy_kwh"] - result["after"]["energy_kwh"]) < 1e-6

    bad = client.post("/api/what-if", json={"month": "2026-09", "shift_kw": 40, "from_start_hour": 14, "from_end_hour": 16, "to_start_hour": 5, "to_end_hour": 8})
    assert bad.status_code == 400

    recs = client.get("/api/recommendations", params={"month": "2026-09"})
    assert recs.status_code == 200
    items = recs.json()["recommendations"]
    assert items
    assert all(item["driver"] and item["formula"] for item in items)


def test_invalid_range_and_unknown_month(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    bad_range = client.get("/api/readings", params={"start": "not-a-date"})
    assert bad_range.status_code == 400
    missing_month = client.get("/api/recommendations", params={"month": "2024-01"})
    assert missing_month.status_code == 404
