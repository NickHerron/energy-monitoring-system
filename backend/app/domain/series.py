"""Load interval readings and driver series from SQLite into Pandas frames."""

from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd


def _to_utc(value: str | datetime | None) -> pd.Timestamp | None:
    if value is None:
        return None
    ts = pd.Timestamp(value)
    if ts.tzinfo is None:
        ts = ts.tz_localize(timezone.utc)
    return ts.tz_convert(timezone.utc)


def load_readings(
    conn,
    meter_id: str,
    start: str | datetime | None = None,
    end: str | datetime | None = None,
) -> pd.DataFrame:
    clauses = ["meter_id = ?"]
    params: list = [meter_id]
    start_ts = _to_utc(start)
    end_ts = _to_utc(end)
    if start_ts is not None:
        clauses.append("ts_utc >= ?")
        params.append(start_ts.isoformat())
    if end_ts is not None:
        clauses.append("ts_utc <= ?")
        params.append(end_ts.isoformat())
    frame = pd.read_sql_query(
        f"SELECT meter_id, ts_utc, demand_kw FROM readings WHERE {' AND '.join(clauses)} ORDER BY ts_utc",
        conn,
        params=params,
    )
    if frame.empty:
        return pd.DataFrame(columns=["meter_id", "ts_utc", "demand_kw", "energy_kwh"])
    frame["ts_utc"] = pd.to_datetime(frame["ts_utc"], utc=True)
    frame["energy_kwh"] = frame["demand_kw"] * 0.25
    return frame


def load_drivers(conn, start: str | datetime | None = None, end: str | datetime | None = None) -> pd.DataFrame:
    clauses = ["1 = 1"]
    params: list = []
    start_ts = _to_utc(start)
    end_ts = _to_utc(end)
    if start_ts is not None:
        clauses.append("ts_utc >= ?")
        params.append(start_ts.isoformat())
    if end_ts is not None:
        clauses.append("ts_utc <= ?")
        params.append(end_ts.isoformat())
    frame = pd.read_sql_query(
        f"SELECT ts_utc, outdoor_temp_c, production_units, occupied FROM drivers WHERE {' AND '.join(clauses)} ORDER BY ts_utc",
        conn,
        params=params,
    )
    if frame.empty:
        return frame
    frame["ts_utc"] = pd.to_datetime(frame["ts_utc"], utc=True)
    return frame


def expected_interval_count(start: pd.Timestamp, end: pd.Timestamp, interval_minutes: int = 15) -> int:
    if end < start:
        return 0
    delta = end - start
    return int(delta.total_seconds() // (interval_minutes * 60)) + 1
