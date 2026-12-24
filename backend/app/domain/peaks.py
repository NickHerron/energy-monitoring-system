"""Peak demand, load factor, and baseload estimates.

Peak demand is a kW quantity: the maximum 15-minute average demand.
Load factor uses average kW divided by peak kW. Average kW is window kWh
divided by observed hours, so the units cancel to a dimensionless ratio.
"""

from __future__ import annotations

import pandas as pd

from app.domain.tariff import classify_period
from app.domain.units import INTERVAL_HOURS


def peak_demand(frame: pd.DataFrame, timezone_name: str) -> dict | None:
    if frame.empty:
        return None
    ordered = frame.sort_values(["demand_kw", "ts_utc"], ascending=[False, True])
    row = ordered.iloc[0]
    local = row["ts_utc"].tz_convert(timezone_name)
    return {
        "ts_utc": row["ts_utc"].isoformat(),
        "ts_local": local.isoformat(),
        "demand_kw": float(row["demand_kw"]),
        "period": classify_period(local),
    }


def coincident_contribution(conn, peak_ts_utc: str, timezone_name: str) -> list[dict]:
    rows = conn.execute(
        """
        SELECT meter_id, demand_kw
        FROM readings
        WHERE ts_utc = ? AND meter_id != 'MTR-MAIN'
        ORDER BY demand_kw DESC
        """,
        (peak_ts_utc,),
    ).fetchall()
    total = sum(float(row["demand_kw"]) for row in rows) or 1.0
    return [
        {
            "meter_id": row["meter_id"],
            "demand_kw": float(row["demand_kw"]),
            "share": float(row["demand_kw"]) / total,
        }
        for row in rows
    ]


def load_factor(frame: pd.DataFrame) -> dict:
    if frame.empty:
        return {
            "energy_kwh": 0.0,
            "hours": 0.0,
            "average_demand_kw": None,
            "peak_demand_kw": None,
            "load_factor": None,
        }
    energy = float(frame["energy_kwh"].sum()) if "energy_kwh" in frame.columns else float((frame["demand_kw"] * INTERVAL_HOURS).sum())
    hours = len(frame) * INTERVAL_HOURS
    average_kw = energy / hours
    peak_kw = float(frame["demand_kw"].max())
    factor = average_kw / peak_kw if peak_kw else None
    return {
        "energy_kwh": energy,
        "hours": hours,
        "average_demand_kw": average_kw,
        "peak_demand_kw": peak_kw,
        "load_factor": factor,
        "formula": "load_factor = (energy_kWh / observed_hours) / peak_kW",
    }


def baseload_kw(frame: pd.DataFrame, timezone_name: str) -> dict:
    """Overnight baseload: 10th percentile of demand from 00:00 to 05:00 local."""
    if frame.empty:
        return {"baseload_kw": None, "sample_intervals": 0, "window": "00:00–05:00 local", "percentile": 10}
    local = frame.copy()
    local["ts_local"] = local["ts_utc"].dt.tz_convert(timezone_name)
    overnight = local[local["ts_local"].dt.hour < 5]
    sample = overnight if not overnight.empty else local
    value = float(sample["demand_kw"].quantile(0.10))
    return {
        "baseload_kw": value,
        "sample_intervals": int(len(sample)),
        "window": "00:00–05:00 local",
        "percentile": 10,
        "formula": "baseload_kW = 10th percentile of overnight interval demand",
    }


def daily_peaks(frame: pd.DataFrame, timezone_name: str) -> list[dict]:
    if frame.empty:
        return []
    local = frame.copy()
    local["ts_local"] = local["ts_utc"].dt.tz_convert(timezone_name)
    rows = []
    for day, group in local.groupby(local["ts_local"].dt.date):
        peak = group.sort_values(["demand_kw", "ts_utc"], ascending=[False, True]).iloc[0]
        rows.append(
            {
                "local_date": str(day),
                "demand_kw": float(peak["demand_kw"]),
                "ts_local": peak["ts_local"].isoformat(),
            }
        )
    return rows
