"""FastAPI entrypoint for the East Campus energy monitor."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query
from pydantic import BaseModel, Field
from fastapi.middleware.cors import CORSMiddleware

from app.api.deps import get_conn
from app.config import INTERVAL_MINUTES
from app.db import connect, init_schema
from app.domain.aggregation import aggregate_readings, duration_curve, heatmap_hour_by_day, reconcile, totals
from app.domain.anomalies import (
    FALSE_ALARM_BOUND,
    collapse_interval_flags,
    flag_interval_anomalies,
    flag_overnight_baseload,
    missing_interval_gaps,
)
from app.domain.comparison import compare_areas, compare_periods, period_summary
from app.domain.facility import IDLE_TARGETS_KW
from app.domain.peaks import baseload_kw, coincident_contribution, daily_peaks, load_factor, peak_demand
from app.domain.recommendations import build_recommendations
from app.domain.savings import WhatIfError, evaluate_shift
from app.domain.series import load_drivers, load_readings
from app.domain.tariff import TARIFF, daily_costs, month_cost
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


def _require_meter(conn, meter_id: str) -> None:
    meter = conn.execute("SELECT id FROM meters WHERE id = ?", (meter_id,)).fetchone()
    if meter is None:
        raise HTTPException(status_code=404, detail=f"Unknown meter {meter_id}")


def _facility_tz(conn) -> str:
    row = conn.execute("SELECT timezone FROM facility WHERE id = 1").fetchone()
    if row is None:
        raise HTTPException(status_code=503, detail="Facility database is not seeded.")
    return row["timezone"]


def _frame_records(frame) -> list[dict]:
    records = []
    for row in frame.itertuples(index=False):
        records.append(
            {
                "bucket_start_local": row.bucket_start_local.isoformat(),
                "bucket_start_utc": row.bucket_start_utc.isoformat(),
                "energy_kwh": round(float(row.energy_kwh), 4),
                "demand_kw_avg": round(float(row.demand_kw_avg), 4),
                "demand_kw_peak": round(float(row.demand_kw_peak), 4),
                "interval_count": int(row.interval_count),
                "expected_intervals": int(row.expected_intervals),
                "coverage": round(float(row.coverage), 4),
                "complete": bool(row.complete),
            }
        )
    return records


@app.get("/api/series")
def series(
    meter_id: str = Query("MTR-MAIN"),
    grain: str = Query("hour"),
    start: str | None = None,
    end: str | None = None,
    conn=Depends(get_conn),
) -> dict:
    if grain not in {"interval", "hour", "day", "month"}:
        raise HTTPException(status_code=400, detail="grain must be interval, hour, day, or month")
    _require_meter(conn, meter_id)
    tz = _facility_tz(conn)
    facility_row = conn.execute("SELECT history_start_utc, history_end_utc FROM facility WHERE id = 1").fetchone()
    start_utc = _parse_bound(start, facility_row["history_start_utc"])
    end_utc = _parse_bound(end, facility_row["history_end_utc"])
    if start_utc and end_utc and start_utc > end_utc:
        raise HTTPException(status_code=400, detail="start must be before end")
    frame = load_readings(conn, meter_id, start_utc, end_utc)
    aggregated = aggregate_readings(frame, grain, tz)  # type: ignore[arg-type]
    return {
        "meter_id": meter_id,
        "grain": grain,
        "timezone": tz,
        "demand_unit": "kW",
        "energy_unit": "kWh",
        "simulated": True,
        "totals": totals(frame),
        "reconciliation": reconcile(frame, tz),
        "points": _frame_records(aggregated),
    }


@app.get("/api/heatmap")
def heatmap(
    meter_id: str = Query("MTR-MAIN"),
    start: str | None = None,
    end: str | None = None,
    conn=Depends(get_conn),
) -> dict:
    _require_meter(conn, meter_id)
    tz = _facility_tz(conn)
    facility_row = conn.execute("SELECT history_start_utc, history_end_utc FROM facility WHERE id = 1").fetchone()
    start_utc = _parse_bound(start, facility_row["history_start_utc"])
    end_utc = _parse_bound(end, facility_row["history_end_utc"])
    frame = load_readings(conn, meter_id, start_utc, end_utc)
    return {
        "meter_id": meter_id,
        "timezone": tz,
        "value_unit": "kWh",
        "simulated": True,
        "cells": heatmap_hour_by_day(frame, tz),
    }


@app.get("/api/duration-curve")
def duration(
    meter_id: str = Query("MTR-MAIN"),
    start: str | None = None,
    end: str | None = None,
    conn=Depends(get_conn),
) -> dict:
    _require_meter(conn, meter_id)
    facility_row = conn.execute("SELECT history_start_utc, history_end_utc FROM facility WHERE id = 1").fetchone()
    start_utc = _parse_bound(start, facility_row["history_start_utc"])
    end_utc = _parse_bound(end, facility_row["history_end_utc"])
    frame = load_readings(conn, meter_id, start_utc, end_utc)
    return {
        "meter_id": meter_id,
        "demand_unit": "kW",
        "simulated": True,
        "points": duration_curve(frame),
        "note": "Sorted interval demand. Missing intervals are excluded, not treated as 0 kW.",
    }


@app.get("/api/tariff")
def tariff() -> dict:
    return {**TARIFF, "simulated": True, "document": "docs/TARIFF.md"}


@app.get("/api/cost")
def cost(
    month: str | None = Query(None, description="Local billing month as YYYY-MM"),
    conn=Depends(get_conn),
) -> dict:
    tz = _facility_tz(conn)
    facility_row = conn.execute("SELECT history_start_utc, history_end_utc FROM facility WHERE id = 1").fetchone()
    frame = load_readings(conn, "MTR-MAIN", facility_row["history_start_utc"], facility_row["history_end_utc"])
    if frame.empty:
        raise HTTPException(status_code=503, detail="No main-meter readings are available.")
    local = frame["ts_utc"].dt.tz_convert(tz)
    months = sorted({stamp.strftime("%Y-%m") for stamp in local})
    selected = month or months[-1]
    if selected not in months:
        raise HTTPException(status_code=404, detail=f"No readings for billing month {selected}")
    month_frame = frame[local.dt.strftime("%Y-%m") == selected]
    result = month_cost(month_frame, tz)
    result["month"] = selected
    result["available_months"] = months
    result["daily"] = daily_costs(month_frame, tz)
    result["simulated"] = True
    result["billing_meter"] = "MTR-MAIN"
    import pandas as pd

    last_local = month_frame["ts_utc"].dt.tz_convert(tz).max()
    month_end = (pd.Timestamp(f"{selected}-01").tz_localize(tz) + pd.DateOffset(months=1) - pd.Timedelta(days=1)).date()
    result["partial_month"] = last_local.date().isoformat() < str(month_end)
    result["coverage_through_local"] = last_local.isoformat()
    result["note"] = "Estimated cost from the documented NL-TOU-D3 schedule. This is not a utility bill."
    if result["partial_month"]:
        result["note"] += f" {selected} is a partial month through {last_local.date().isoformat()}."
    return result


@app.get("/api/demand")
def demand(
    meter_id: str = Query("MTR-MAIN"),
    start: str | None = None,
    end: str | None = None,
    conn=Depends(get_conn),
) -> dict:
    _require_meter(conn, meter_id)
    tz = _facility_tz(conn)
    facility_row = conn.execute("SELECT history_start_utc, history_end_utc FROM facility WHERE id = 1").fetchone()
    start_utc = _parse_bound(start, facility_row["history_start_utc"])
    end_utc = _parse_bound(end, facility_row["history_end_utc"])
    frame = load_readings(conn, meter_id, start_utc, end_utc)
    peak = peak_demand(frame, tz)
    contribution = coincident_contribution(conn, peak["ts_utc"], tz) if peak and meter_id == "MTR-MAIN" else []
    return {
        "meter_id": meter_id,
        "timezone": tz,
        "simulated": True,
        "peak": peak,
        "coincident_submeters": contribution,
        "load_factor": load_factor(frame),
        "baseload": baseload_kw(frame, tz),
        "daily_peaks": daily_peaks(frame, tz)[-31:],
        "window": {"start_utc": start_utc, "end_utc": end_utc, "label": "Selected window, defaulting to the full stored history"},
        "units": {"demand": "kW", "energy": "kWh", "load_factor": "dimensionless"},
    }


@app.get("/api/anomalies")
def anomalies(
    meter_id: str = Query("MTR-MAIN"),
    start: str | None = None,
    end: str | None = None,
    conn=Depends(get_conn),
) -> dict:
    _require_meter(conn, meter_id)
    tz = _facility_tz(conn)
    facility_row = conn.execute("SELECT history_start_utc, history_end_utc FROM facility WHERE id = 1").fetchone()
    start_utc = _parse_bound(start, facility_row["history_start_utc"])
    end_utc = _parse_bound(end, facility_row["history_end_utc"])
    frame = load_readings(conn, meter_id, start_utc, end_utc)
    interval_flags = collapse_interval_flags(flag_interval_anomalies(frame, meter_id, tz))
    overnight = flag_overnight_baseload(frame, meter_id, tz)
    gaps = []
    if start_utc and end_utc:
        gaps = missing_interval_gaps(frame, pd_timestamp(start_utc), pd_timestamp(end_utc))
        for gap in gaps:
            gap["start_local"] = pd_timestamp(gap["start_utc"]).tz_convert(tz).isoformat()
            gap["end_local"] = pd_timestamp(gap["end_utc"]).tz_convert(tz).isoformat()
    return {
        "meter_id": meter_id,
        "simulated": True,
        "interval_flags": interval_flags[:40],
        "overnight_flags": overnight,
        "missing_gaps": gaps,
        "false_alarm_bound": FALSE_ALARM_BOUND,
        "note": "Flags compare each interval with the weekday or weekend slot median. Consecutive flags are collapsed into events. Missing intervals are reported separately and are not treated as 0 kW.",
    }


def pd_timestamp(value: str):
    import pandas as pd

    return pd.Timestamp(value)


def _month_bounds(month: str, tz: str) -> tuple[str, str]:
    import pandas as pd

    start_local = pd.Timestamp(f"{month}-01").tz_localize(tz)
    end_local = start_local + pd.DateOffset(months=1)
    return start_local.tz_convert("UTC").isoformat(), (end_local - pd.Timedelta(minutes=15)).tz_convert("UTC").isoformat()


@app.get("/api/compare")
def compare(
    left_month: str = Query(..., description="YYYY-MM"),
    right_month: str = Query(..., description="YYYY-MM"),
    conn=Depends(get_conn),
) -> dict:
    tz = _facility_tz(conn)
    try:
        left_start, left_end = _month_bounds(left_month, tz)
        right_start, right_end = _month_bounds(right_month, tz)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Months must use YYYY-MM") from exc
    left_frame = load_readings(conn, "MTR-MAIN", left_start, left_end)
    right_frame = load_readings(conn, "MTR-MAIN", right_start, right_end)
    if left_frame.empty or right_frame.empty:
        raise HTTPException(status_code=404, detail="One of the comparison months has no readings")
    left = period_summary(left_frame, load_drivers(conn, left_start, left_end), tz)
    right = period_summary(right_frame, load_drivers(conn, right_start, right_end), tz)
    return {
        "simulated": True,
        "periods": compare_periods(left, right, left_month, right_month),
        "areas": compare_areas(conn, right_start, right_end),
        "area_month": right_month,
        "note": f"Intensity uses simulated production units from the same generator. Area shares use submeter kWh for {right_month}.",
    }


class WhatIfRequest(BaseModel):
    month: str
    shift_kw: float = Field(gt=0, le=500)
    from_start_hour: float = Field(default=14.0, ge=0, le=23)
    from_end_hour: float = Field(default=16.0, ge=1, le=24)
    to_start_hour: float = Field(default=5.0, ge=0, le=23)
    to_end_hour: float = Field(default=7.0, ge=1, le=24)
    weekdays_only: bool = True
    measure: str = "Shift process-oven preheat out of the on-peak window"


@app.post("/api/what-if")
def what_if(body: WhatIfRequest, conn=Depends(get_conn)) -> dict:
    tz = _facility_tz(conn)
    try:
        start, end = _month_bounds(body.month, tz)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="month must use YYYY-MM") from exc
    frame = load_readings(conn, "MTR-MAIN", start, end)
    if frame.empty:
        raise HTTPException(status_code=404, detail=f"No readings for {body.month}")
    try:
        result = evaluate_shift(
            frame,
            tz,
            shift_kw=body.shift_kw,
            from_start_hour=body.from_start_hour,
            from_end_hour=body.from_end_hour,
            to_start_hour=body.to_start_hour,
            to_end_hour=body.to_end_hour,
            weekdays_only=body.weekdays_only,
            measure=body.measure,
        )
    except WhatIfError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    result["month"] = body.month
    result["simulated"] = True
    return result


@app.get("/api/recommendations")
def recommendations(month: str | None = None, conn=Depends(get_conn)) -> dict:
    tz = _facility_tz(conn)
    facility_row = conn.execute("SELECT history_start_utc, history_end_utc FROM facility WHERE id = 1").fetchone()
    frame = load_readings(conn, "MTR-MAIN", facility_row["history_start_utc"], facility_row["history_end_utc"])
    local = frame["ts_utc"].dt.tz_convert(tz)
    months = sorted({stamp.strftime("%Y-%m") for stamp in local})
    selected = month or months[-1]
    if selected not in months:
        raise HTTPException(status_code=404, detail=f"No readings for billing month {selected}")
    start, end = _month_bounds(selected, tz)
    month_frame = load_readings(conn, "MTR-MAIN", start, end)
    cost = month_cost(month_frame, tz)
    demand = {
        "load_factor": load_factor(month_frame),
        "peak": peak_demand(month_frame, tz),
        "baseload": baseload_kw(month_frame, tz),
    }
    air_frame = load_readings(conn, "MTR-AIR", start, end)
    hvac_frame = load_readings(conn, "MTR-HVAC", start, end)
    air_flags = flag_interval_anomalies(air_frame, "MTR-AIR", tz)
    hvac_overnight = flag_overnight_baseload(hvac_frame, "MTR-HVAC", tz)
    what_if = evaluate_shift(month_frame, tz, shift_kw=40.0)
    items = build_recommendations(
        {
            "cost": cost,
            "demand": demand,
            "air": {"baseload": baseload_kw(air_frame, tz)},
            "anomalies": {"overnight_flags": hvac_overnight, "interval_flags": air_flags},
            "idle_targets_kw": IDLE_TARGETS_KW,
            "what_if": what_if,
        }
    )
    return {
        "month": selected,
        "simulated": True,
        "recommendations": items,
        "note": "Each recommendation cites the computed driver. Savings figures are estimates, not guaranteed bill reductions.",
    }


@app.get("/api/formulas")
def formulas() -> dict:
    return {
        "simulated": True,
        "items": [
            {"name": "Interval energy", "formula": "kWh = kW × 0.25 h"},
            {"name": "Load factor", "formula": "load_factor = (energy_kWh / observed_hours) / peak_kW"},
            {"name": "Baseload", "formula": "10th percentile of 00:00–05:00 local interval demand"},
            {"name": "Energy cost", "formula": "sum(interval_kWh × period_rate)"},
            {"name": "Demand cost", "formula": "billing_demand_kW × 16.40"},
            {"name": "What-if savings", "formula": "baseline_cost − recomputed_cost after the shift"},
        ],
    }


@app.post("/api/seed")
def reseed() -> dict:
    return seed_database()
