"""Efficiency comparisons across periods, areas, and assets.

Intensity uses simulated production units from the same generator. It is
reported as kWh per unit, not as a claim about a real plant.
"""

from __future__ import annotations

import pandas as pd

from app.domain.peaks import load_factor
from app.domain.tariff import month_cost
from app.domain.units import INTERVAL_HOURS


def period_summary(frame: pd.DataFrame, drivers: pd.DataFrame, timezone_name: str) -> dict:
    factor = load_factor(frame)
    units = float(drivers["production_units"].sum()) if not drivers.empty else 0.0
    energy = factor["energy_kwh"]
    intensity = energy / units if units else None
    cost = month_cost(frame, timezone_name, include_customer=False) if not frame.empty else None
    return {
        "energy_kwh": energy,
        "peak_demand_kw": factor["peak_demand_kw"],
        "average_demand_kw": factor["average_demand_kw"],
        "load_factor": factor["load_factor"],
        "production_units": units,
        "kwh_per_unit": intensity,
        "energy_and_demand_cost_usd": None if cost is None else cost["energy_cost_usd"] + cost["demand_cost_usd"],
    }


def compare_periods(left: dict, right: dict, left_label: str, right_label: str) -> dict:
    def delta(key: str) -> float | None:
        if left.get(key) is None or right.get(key) is None:
            return None
        return float(right[key]) - float(left[key])

    return {
        "left_label": left_label,
        "right_label": right_label,
        "left": left,
        "right": right,
        "delta": {
            "energy_kwh": delta("energy_kwh"),
            "peak_demand_kw": delta("peak_demand_kw"),
            "load_factor": delta("load_factor"),
            "kwh_per_unit": delta("kwh_per_unit"),
            "energy_and_demand_cost_usd": delta("energy_and_demand_cost_usd"),
        },
        "units": {
            "energy": "kWh",
            "demand": "kW",
            "intensity": "kWh/unit",
            "cost": "USD",
        },
    }


def compare_areas(conn, start: str, end: str) -> list[dict]:
    meters = conn.execute("SELECT id, name, area FROM meters WHERE kind = 'submeter' ORDER BY id").fetchall()
    rows = []
    total_kwh = 0.0
    for meter in meters:
        frame = pd.read_sql_query(
            """
            SELECT demand_kw FROM readings
            WHERE meter_id = ? AND ts_utc >= ? AND ts_utc <= ?
            """,
            conn,
            params=(meter["id"], start, end),
        )
        energy = float((frame["demand_kw"] * INTERVAL_HOURS).sum()) if not frame.empty else 0.0
        peak = float(frame["demand_kw"].max()) if not frame.empty else None
        total_kwh += energy
        rows.append(
            {
                "meter_id": meter["id"],
                "name": meter["name"],
                "area": meter["area"],
                "energy_kwh": energy,
                "peak_demand_kw": peak,
            }
        )
    for row in rows:
        row["share_of_submeter_kwh"] = row["energy_kwh"] / total_kwh if total_kwh else None
    rows.sort(key=lambda item: item["energy_kwh"], reverse=True)
    return rows
