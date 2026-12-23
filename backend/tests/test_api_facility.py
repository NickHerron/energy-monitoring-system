from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import DB_PATH
from app.db import connect
from app.main import app
from app.seed import seed_database


def test_facility_and_readings_endpoints(tmp_path, monkeypatch):
    db_file = tmp_path / "energy.db"
    monkeypatch.setattr("app.config.DB_PATH", db_file)
    monkeypatch.setattr("app.db.DB_PATH", db_file)
    seed_database(db_path=db_file, end_utc=datetime(2026, 8, 3, 5, 0, tzinfo=timezone.utc))

    # Rebind connect() default path used by the API.
    monkeypatch.setattr("app.api.deps.connect", lambda db_path=None: connect(db_file))
    monkeypatch.setattr("app.main.connect", lambda db_path=None: connect(db_file))

    client = TestClient(app)
    facility = client.get("/api/facility")
    assert facility.status_code == 200
    body = facility.json()
    assert body["simulated"] is True
    assert body["units"]["demand"] == "kW"
    assert body["units"]["energy"] == "kWh"

    readings = client.get("/api/readings", params={"meter_id": "MTR-MAIN", "limit": 10})
    assert readings.status_code == 200
    rows = readings.json()["readings"]
    assert rows
    assert "demand_kw" in rows[0]
    assert "energy_kwh" in rows[0]
    assert abs(rows[0]["energy_kwh"] - rows[0]["demand_kw"] * 0.25) < 5e-5

    missing = client.get("/api/readings", params={"meter_id": "NOPE"})
    assert missing.status_code == 404
