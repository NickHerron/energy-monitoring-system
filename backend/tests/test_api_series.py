from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.db import connect
from app.main import app
from app.seed import seed_database


def _client(tmp_path, monkeypatch):
    db_file = tmp_path / "energy.db"
    monkeypatch.setattr("app.db.DB_PATH", db_file)
    seed_database(db_path=db_file, end_utc=datetime(2026, 8, 4, 5, 0, tzinfo=timezone.utc))
    monkeypatch.setattr("app.api.deps.connect", lambda db_path=None: connect(db_file))
    monkeypatch.setattr("app.main.connect", lambda db_path=None: connect(db_file))
    return TestClient(app)


def test_hour_day_month_totals_reconcile(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    hour = client.get("/api/series", params={"grain": "hour", "meter_id": "MTR-MAIN"}).json()
    day = client.get("/api/series", params={"grain": "day", "meter_id": "MTR-MAIN"}).json()
    month = client.get("/api/series", params={"grain": "month", "meter_id": "MTR-MAIN"}).json()
    recon = hour["reconciliation"]
    assert abs(recon["interval_kwh"] - recon["hour_kwh"]) < 1e-6
    assert abs(recon["hour_kwh"] - recon["day_kwh"]) < 1e-6
    assert abs(recon["day_kwh"] - recon["month_kwh"]) < 1e-6
    assert hour["points"]
    assert day["points"]
    assert month["points"]
    assert hour["energy_unit"] == "kWh"
    assert hour["demand_unit"] == "kW"


def test_invalid_grain_and_empty_range(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    bad = client.get("/api/series", params={"grain": "week"})
    assert bad.status_code == 400
    empty = client.get(
        "/api/series",
        params={"grain": "hour", "start": "2026-01-01T00:00:00Z", "end": "2026-01-02T00:00:00Z"},
    )
    assert empty.status_code == 200
    assert empty.json()["points"] == []
