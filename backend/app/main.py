"""FastAPI entrypoint for the East Campus energy monitor."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from app.api.deps import get_conn
from app.config import INTERVAL_MINUTES
from app.db import connect, init_schema
from app.domain.facility import FACILITY
from app.domain.units import interval_energy_kwh
from app.seed import seed_database

app = FastAPI(
    title="Northline East Campus Energy Monitor",
    description="Simulated facility electricity monitoring. Demand is kW; energy is kWh.",
    version="0.1.0",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def startup() -> None:
    conn = connect()
    init_schema(conn)
    row = conn.execute("SELECT COUNT(*) AS n FROM readings").fetchone()
    conn.close()
    if row["n"] == 0:
        seed_database()


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "simulated": True}


@app.get("/api/facility")
def facility(conn=Depends(get_conn)) -> dict:
    row = conn.execute("SELECT * FROM facility WHERE id = 1").fetchone()
    if row is None:
        raise HTTPException(status_code=503, detail="Facility database is not seeded.")
    meters = [dict(m) for m in conn.execute("SELECT * FROM meters ORDER BY kind DESC, id").fetchall()]
    payload = dict(row)
    payload["meters"] = meters
    payload["simulated"] = True
    payload["units"] = {"demand": "kW", "energy": "kWh", "interval_minutes": INTERVAL_MINUTES}
    return payload


@app.get("/api/meters")
def meters(conn=Depends(get_conn)) -> dict:
    rows = [dict(m) for m in conn.execute("SELECT * FROM meters ORDER BY id").fetchall()]
    return {"meters": rows, "simulated": True}


def _parse_bound(value: str | None, fallback: str | None) -> str | None:
    if value is None:
        return fallback
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid timestamp: {value}") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).isoformat()


@app.get("/api/readings")
def readings(
    meter_id: str = Query("MTR-MAIN"),
    start: str | None = None,
    end: str | None = None,
    limit: int = Query(2000, ge=1, le=20000),
    conn=Depends(get_conn),
) -> dict:
    meter = conn.execute("SELECT id FROM meters WHERE id = ?", (meter_id,)).fetchone()
    if meter is None:
        raise HTTPException(status_code=404, detail=f"Unknown meter {meter_id}")
    facility_row = conn.execute("SELECT history_start_utc, history_end_utc FROM facility WHERE id = 1").fetchone()
    if facility_row is None:
        raise HTTPException(status_code=503, detail="Facility database is not seeded.")
    start_utc = _parse_bound(start, facility_row["history_start_utc"])
    end_utc = _parse_bound(end, facility_row["history_end_utc"])
    if start_utc and end_utc and start_utc > end_utc:
        raise HTTPException(status_code=400, detail="start must be before end")
    rows = conn.execute(
        """
        SELECT meter_id, ts_utc, demand_kw
        FROM readings
        WHERE meter_id = ? AND ts_utc >= ? AND ts_utc <= ?
        ORDER BY ts_utc
        LIMIT ?
        """,
        (meter_id, start_utc, end_utc, limit),
    ).fetchall()
    payload = []
    for row in rows:
        demand = float(row["demand_kw"])
        payload.append(
            {
                "meter_id": row["meter_id"],
                "ts_utc": row["ts_utc"],
                "demand_kw": demand,
                "energy_kwh": round(interval_energy_kwh(demand), 4),
            }
        )
    return {
        "meter_id": meter_id,
        "interval_minutes": INTERVAL_MINUTES,
        "demand_unit": "kW",
        "energy_unit": "kWh",
        "simulated": True,
        "readings": payload,
    }


@app.post("/api/seed")
def reseed() -> dict:
    return seed_database()
