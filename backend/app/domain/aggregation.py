"""Roll 15-minute demand into hour, day, and month views.

Rules:
- Interval energy is always kW × 0.25 h. Aggregated energy is the sum of
  interval kWh values that are actually present.
- Aggregated demand is reported two ways: average kW over present intervals,
  and peak interval kW. These are not interchangeable with kWh.
- Missing intervals are not filled with zero. Coverage is present / expected.
- Hour, day, and month buckets use the facility local timezone, including
  daylight-saving transitions.
"""

from __future__ import annotations

from typing import Literal

import pandas as pd

from app.domain.units import INTERVAL_HOURS, INTERVAL_MINUTES

Grain = Literal["interval", "hour", "day", "month"]

EXPECTED_INTERVALS = {
    "hour": 4,
    "day": None,  # depends on DST
    "month": None,
}


def _localize(frame: pd.DataFrame, timezone_name: str) -> pd.DataFrame:
    out = frame.copy()
    out["ts_local"] = out["ts_utc"].dt.tz_convert(timezone_name)
    return out


def _expected_for_bucket(grain: Grain, bucket_start: pd.Timestamp, timezone_name: str) -> int:
    if grain == "hour":
        start = bucket_start
        end = bucket_start + pd.Timedelta(hours=1)
    elif grain == "day":
        start = bucket_start
        end = bucket_start + pd.DateOffset(days=1)
    elif grain == "month":
        start = bucket_start
        end = bucket_start + pd.DateOffset(months=1)
    else:
        return 1
    # Count 15-minute stamps in [start, end) in local time, then convert.
    stamps = pd.date_range(start, end, freq=f"{INTERVAL_MINUTES}min", inclusive="left", tz=timezone_name)
    return int(len(stamps))


def aggregate_readings(frame: pd.DataFrame, grain: Grain, timezone_name: str) -> pd.DataFrame:
    if grain not in {"interval", "hour", "day", "month"}:
        raise ValueError(f"Unsupported grain: {grain}")
    if frame.empty:
        return pd.DataFrame(
            columns=[
                "bucket_start_local",
                "bucket_start_utc",
                "energy_kwh",
                "demand_kw_avg",
                "demand_kw_peak",
                "interval_count",
                "expected_intervals",
                "coverage",
                "complete",
            ]
        )

    local = _localize(frame, timezone_name)
    if grain == "interval":
        out = pd.DataFrame(
            {
                "bucket_start_local": local["ts_local"],
                "bucket_start_utc": local["ts_utc"],
                "energy_kwh": local["energy_kwh"],
                "demand_kw_avg": local["demand_kw"],
                "demand_kw_peak": local["demand_kw"],
                "interval_count": 1,
                "expected_intervals": 1,
                "coverage": 1.0,
                "complete": True,
            }
        )
        return out.reset_index(drop=True)

    freq = {"hour": "h", "day": "D", "month": "MS"}[grain]
    grouped = local.groupby(pd.Grouper(key="ts_local", freq=freq))
    rows = []
    for bucket, group in grouped:
        if group.empty:
            continue
        expected = _expected_for_bucket(grain, pd.Timestamp(bucket), timezone_name)
        count = int(len(group))
        energy = float(group["energy_kwh"].sum())
        rows.append(
            {
                "bucket_start_local": pd.Timestamp(bucket),
                "bucket_start_utc": pd.Timestamp(bucket).tz_convert("UTC"),
                "energy_kwh": energy,
                "demand_kw_avg": float(group["demand_kw"].mean()),
                "demand_kw_peak": float(group["demand_kw"].max()),
                "interval_count": count,
                "expected_intervals": expected,
                "coverage": count / expected if expected else 0.0,
                "complete": count == expected,
            }
        )
    return pd.DataFrame(rows)


def totals(frame: pd.DataFrame) -> dict:
    if frame.empty:
        return {
            "energy_kwh": 0.0,
            "demand_kw_avg": None,
            "demand_kw_peak": None,
            "interval_count": 0,
        }
    energy = float(frame["energy_kwh"].sum()) if "energy_kwh" in frame.columns else float((frame["demand_kw"] * INTERVAL_HOURS).sum())
    demand_col = "demand_kw" if "demand_kw" in frame.columns else "demand_kw_avg"
    peak_col = "demand_kw" if "demand_kw" in frame.columns else "demand_kw_peak"
    return {
        "energy_kwh": energy,
        "demand_kw_avg": float(frame[demand_col].mean()),
        "demand_kw_peak": float(frame[peak_col].max()),
        "interval_count": int(len(frame)),
    }


def heatmap_hour_by_day(frame: pd.DataFrame, timezone_name: str) -> list[dict]:
    """Hour-by-day cells using hourly energy (kWh) and hourly peak demand (kW)."""
    hourly = aggregate_readings(frame, "hour", timezone_name)
    cells = []
    for row in hourly.itertuples(index=False):
        local = row.bucket_start_local
        cells.append(
            {
                "local_date": local.date().isoformat(),
                "hour": int(local.hour),
                "energy_kwh": round(float(row.energy_kwh), 3),
                "demand_kw_peak": round(float(row.demand_kw_peak), 3),
                "complete": bool(row.complete),
            }
        )
    return cells


def duration_curve(frame: pd.DataFrame) -> list[dict]:
    """Load-duration curve: interval demand sorted descending.

    x is the percent of observed intervals whose demand is greater than or
    equal to the plotted kW. Missing intervals are excluded, not treated as 0 kW.
    """
    if frame.empty:
        return []
    ordered = frame["demand_kw"].sort_values(ascending=False).to_numpy()
    n = len(ordered)
    points = []
    # Keep the payload bounded for the chart while preserving endpoints.
    step = max(1, n // 240)
    indexes = list(range(0, n, step))
    if indexes[-1] != n - 1:
        indexes.append(n - 1)
    for idx in indexes:
        points.append(
            {
                "exceedance_pct": round(100.0 * (idx + 1) / n, 3),
                "demand_kw": round(float(ordered[idx]), 3),
            }
        )
    return points


def reconcile(interval_frame: pd.DataFrame, timezone_name: str) -> dict:
    """Check that hour, day, and month energy totals match the interval sum."""
    interval_kwh = float(interval_frame["energy_kwh"].sum()) if not interval_frame.empty else 0.0
    hour = aggregate_readings(interval_frame, "hour", timezone_name)
    day = aggregate_readings(interval_frame, "day", timezone_name)
    month = aggregate_readings(interval_frame, "month", timezone_name)
    return {
        "interval_kwh": interval_kwh,
        "hour_kwh": float(hour["energy_kwh"].sum()) if not hour.empty else 0.0,
        "day_kwh": float(day["energy_kwh"].sum()) if not day.empty else 0.0,
        "month_kwh": float(month["energy_kwh"].sum()) if not month.empty else 0.0,
    }
