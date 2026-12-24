"""NL-TOU-D3 tariff engine.

Energy charges apply to kWh. The demand charge applies to billing-demand kW.
Those two quantities are never mixed.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import pandas as pd

from app.domain.units import INTERVAL_HOURS

CUSTOMER_CHARGE_USD = 92.00
DEMAND_RATE_USD_PER_KW = 16.40
ENERGY_RATES = {
    "off_peak": 0.078,
    "shoulder": 0.121,
    "on_peak": 0.194,
}

TARIFF = {
    "schedule": "NL-TOU-D3",
    "currency": "USD",
    "timezone": "America/Chicago",
    "customer_charge_usd": CUSTOMER_CHARGE_USD,
    "demand_rate_usd_per_kw": DEMAND_RATE_USD_PER_KW,
    "energy_rates_usd_per_kwh": ENERGY_RATES,
    "on_peak_weekdays": "Monday–Friday 14:00–19:00 local",
    "shoulder_weekdays": "Monday–Friday 06:00–14:00 and 19:00–21:00 local",
    "off_peak": "Weekends, and weekdays 21:00–06:00 local",
    "billing_demand": "Maximum 15-minute average kW on MTR-MAIN during on-peak windows in the billing month.",
    "holidays": "No holiday calendar. Weekdays are Monday–Friday.",
}


@dataclass
class PeriodCost:
    period: str
    energy_kwh: float
    rate_usd_per_kwh: float
    energy_cost_usd: float


def classify_period(local_ts: pd.Timestamp) -> str:
    if local_ts.weekday() >= 5:
        return "off_peak"
    hour = local_ts.hour + local_ts.minute / 60.0
    if 14.0 <= hour < 19.0:
        return "on_peak"
    if 6.0 <= hour < 14.0 or 19.0 <= hour < 21.0:
        return "shoulder"
    return "off_peak"


def price_intervals(frame: pd.DataFrame, timezone_name: str) -> pd.DataFrame:
    if frame.empty:
        return pd.DataFrame(
            columns=["ts_utc", "ts_local", "demand_kw", "energy_kwh", "period", "rate_usd_per_kwh", "energy_cost_usd"]
        )
    out = frame.copy()
    if "energy_kwh" not in out.columns:
        out["energy_kwh"] = out["demand_kw"] * INTERVAL_HOURS
    out["ts_local"] = out["ts_utc"].dt.tz_convert(timezone_name)
    out["period"] = out["ts_local"].map(classify_period)
    out["rate_usd_per_kwh"] = out["period"].map(ENERGY_RATES)
    out["energy_cost_usd"] = out["energy_kwh"] * out["rate_usd_per_kwh"]
    return out


def billing_demand_kw(priced: pd.DataFrame) -> float | None:
    on_peak = priced[priced["period"] == "on_peak"]
    if on_peak.empty:
        return None
    return float(on_peak["demand_kw"].max())


def month_cost(frame: pd.DataFrame, timezone_name: str, include_customer: bool = True) -> dict:
    priced = price_intervals(frame, timezone_name)
    periods: list[PeriodCost] = []
    for period, rate in ENERGY_RATES.items():
        subset = priced[priced["period"] == period]
        energy = float(subset["energy_kwh"].sum()) if not subset.empty else 0.0
        periods.append(
            PeriodCost(
                period=period,
                energy_kwh=energy,
                rate_usd_per_kwh=rate,
                energy_cost_usd=energy * rate,
            )
        )
    energy_kwh = float(priced["energy_kwh"].sum()) if not priced.empty else 0.0
    energy_cost = float(priced["energy_cost_usd"].sum()) if not priced.empty else 0.0
    demand_kw = billing_demand_kw(priced) if not priced.empty else None
    demand_cost = (demand_kw * DEMAND_RATE_USD_PER_KW) if demand_kw is not None else 0.0
    customer = CUSTOMER_CHARGE_USD if include_customer and not priced.empty else 0.0
    peak_row = None
    if demand_kw is not None:
        peak = priced[priced["period"] == "on_peak"].sort_values(["demand_kw", "ts_utc"], ascending=[False, True]).iloc[0]
        peak_row = {
            "ts_utc": peak["ts_utc"].isoformat(),
            "ts_local": peak["ts_local"].isoformat(),
            "demand_kw": float(peak["demand_kw"]),
        }
    return {
        "schedule": TARIFF["schedule"],
        "currency": "USD",
        "energy_kwh": energy_kwh,
        "energy_cost_usd": energy_cost,
        "billing_demand_kw": demand_kw,
        "demand_cost_usd": demand_cost,
        "customer_charge_usd": customer,
        "total_cost_usd": customer + energy_cost + demand_cost,
        "periods": [asdict(item) for item in periods],
        "billing_demand_interval": peak_row,
        "formulas": {
            "energy_cost": "sum(interval_kWh × period_rate)",
            "demand_cost": "billing_demand_kW × 16.40",
            "total": "customer_charge + energy_cost + demand_cost",
            "interval_kwh": "interval_kW × 0.25",
        },
    }


def daily_costs(frame: pd.DataFrame, timezone_name: str) -> list[dict]:
    priced = price_intervals(frame, timezone_name)
    if priced.empty:
        return []
    rows = []
    for day, group in priced.groupby(priced["ts_local"].dt.date):
        demand_kw = billing_demand_kw(group)
        rows.append(
            {
                "local_date": str(day),
                "energy_kwh": float(group["energy_kwh"].sum()),
                "energy_cost_usd": float(group["energy_cost_usd"].sum()),
                "on_peak_demand_kw": demand_kw,
            }
        )
    return rows
