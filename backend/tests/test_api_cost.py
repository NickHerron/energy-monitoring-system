from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.db import connect
from app.main import app
from app.seed import seed_database


def test_cost_endpoint_uses_documented_tariff(tmp_path, monkeypatch):
    db_file = tmp_path / "energy.db"
    monkeypatch.setattr("app.db.DB_PATH", db_file)
    seed_database(db_path=db_file, end_utc=datetime(2026, 9, 2, 5, 0, tzinfo=timezone.utc))
    monkeypatch.setattr("app.api.deps.connect", lambda db_path=None: connect(db_file))
    monkeypatch.setattr("app.main.connect", lambda db_path=None: connect(db_file))
    client = TestClient(app)

    tariff = client.get("/api/tariff").json()
    assert tariff["schedule"] == "NL-TOU-D3"
    assert tariff["energy_rates_usd_per_kwh"]["on_peak"] == 0.194

    cost = client.get("/api/cost", params={"month": "2026-08"})
    assert cost.status_code == 200
    body = cost.json()
    assert body["billing_meter"] == "MTR-MAIN"
    assert body["customer_charge_usd"] == 92.0
    assert body["total_cost_usd"] > body["energy_cost_usd"]
    recomputed = body["customer_charge_usd"] + body["energy_cost_usd"] + body["demand_cost_usd"]
    assert abs(body["total_cost_usd"] - recomputed) < 1e-6

    missing = client.get("/api/cost", params={"month": "2025-01"})
    assert missing.status_code == 404
