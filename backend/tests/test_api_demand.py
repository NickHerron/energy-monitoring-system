from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.db import connect
from app.main import app
from app.seed import seed_database


def test_demand_and_anomaly_endpoints(tmp_path, monkeypatch):
    db_file = tmp_path / "energy.db"
    monkeypatch.setattr("app.db.DB_PATH", db_file)
    seed_database(db_path=db_file, end_utc=datetime(2026, 11, 8, 6, 0, tzinfo=timezone.utc))
    monkeypatch.setattr("app.api.deps.connect", lambda db_path=None: connect(db_file))
    monkeypatch.setattr("app.main.connect", lambda db_path=None: connect(db_file))
    client = TestClient(app)

    demand = client.get("/api/demand", params={"meter_id": "MTR-MAIN"})
    assert demand.status_code == 200
    body = demand.json()
    assert body["peak"]["demand_kw"] > 0
    assert 0 < body["load_factor"]["load_factor"] <= 1
    assert body["baseload"]["baseload_kw"] > 0
    assert body["units"]["demand"] == "kW"

    anomalies = client.get("/api/anomalies", params={"meter_id": "MTR-AIR"})
    assert anomalies.status_code == 200
    flags = anomalies.json()["interval_flags"]
    assert any(flag["ts_local"].startswith("2026-11-06T10:") for flag in flags)
