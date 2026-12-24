"""Energy-context anomaly flags.

Each interval is compared with the median demand for the same meter, weekday,
and 15-minute slot on other days. The residual is scaled by a robust MAD.
A flag requires both a high robust z-score and a minimum absolute deviation,
so small meters do not flood the list.

This is not a copy of a sensor-health detector. The expected profile is an
operating schedule: weekday production, weekend idle, and overnight baseload.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

Z_THRESHOLD = 4.0
ABS_FLOOR_KW = {
    "MTR-MAIN": 40.0,
    "MTR-PROD": 30.0,
    "MTR-HVAC": 25.0,
    "MTR-AIR": 20.0,
    "MTR-OVEN": 25.0,
    "MTR-LIGHT": 8.0,
}
OVERNIGHT_RATIO = 1.35
FALSE_ALARM_BOUND = 0.01


def _slot_key(local: pd.Series) -> pd.Series:
    # Weekday versus weekend is the operating split. Individual weekdays share
    # the same production schedule, which gives the median enough samples.
    day_class = local.dt.weekday.map(lambda day: "weekend" if day >= 5 else "weekday")
    return day_class + "-" + local.dt.strftime("%H:%M")


def flag_interval_anomalies(frame: pd.DataFrame, meter_id: str, timezone_name: str) -> list[dict]:
    if frame.empty:
        return []
    local = frame.copy()
    local["ts_local"] = local["ts_utc"].dt.tz_convert(timezone_name)
    local["slot"] = _slot_key(local["ts_local"])
    local["local_date"] = local["ts_local"].dt.date.astype(str)
    floor = ABS_FLOOR_KW.get(meter_id, 20.0)
    flags: list[dict] = []

    for slot, group in local.groupby("slot"):
        if len(group) < 6:
            continue
        values = group["demand_kw"].to_numpy()
        median = float(np.median(values))
        mad = float(np.median(np.abs(values - median)))
        # A near-zero MAD means the slot is stable. Do not fall back to the
        # standard deviation: a single spike would inflate that scale and hide itself.
        scale = 1.4826 * mad if mad > 1e-6 else max(1.0, 0.02 * abs(median))
        for row in group.itertuples(index=False):
            residual = float(row.demand_kw) - median
            z = residual / scale
            if abs(z) >= Z_THRESHOLD and abs(residual) >= floor:
                flags.append(
                    {
                        "meter_id": meter_id,
                        "ts_utc": row.ts_utc.isoformat(),
                        "ts_local": row.ts_local.isoformat(),
                        "demand_kw": float(row.demand_kw),
                        "expected_kw": median,
                        "residual_kw": residual,
                        "robust_z": float(z),
                        "kind": "spike" if residual > 0 else "drop",
                        "slot": slot,
                        "rule": f"|robust z| ≥ {Z_THRESHOLD} and |residual| ≥ {floor:.0f} kW versus the weekday/weekend slot median",
                    }
                )
    flags.sort(key=lambda item: abs(item["residual_kw"]), reverse=True)
    return flags


def flag_overnight_baseload(frame: pd.DataFrame, meter_id: str, timezone_name: str) -> list[dict]:
    if frame.empty:
        return []
    local = frame.copy()
    local["ts_local"] = local["ts_utc"].dt.tz_convert(timezone_name)
    overnight = local[local["ts_local"].dt.hour < 5]
    if overnight.empty:
        return []
    daily = overnight.groupby(overnight["ts_local"].dt.date)["demand_kw"].median().sort_index()
    flags = []
    days = list(daily.index)
    for index, day in enumerate(days):
        # Compare with the previous 21 overnight medians so a winter heating
        # season is not flagged against a summer baseline.
        prior = daily.iloc[max(0, index - 21) : index]
        if len(prior) < 7:
            continue
        baseline = float(prior.median())
        value = float(daily.loc[day])
        if baseline > 0 and value >= baseline * OVERNIGHT_RATIO and value - baseline >= ABS_FLOOR_KW.get(meter_id, 20.0):
            flags.append(
                {
                    "meter_id": meter_id,
                    "local_date": str(day),
                    "overnight_median_kw": value,
                    "baseline_kw": baseline,
                    "kind": "overnight_baseload",
                    "rule": f"overnight median ≥ {OVERNIGHT_RATIO:.2f} × the prior 21-night median and at least the meter floor above that baseline",
                }
            )
    return flags


def collapse_interval_flags(flags: list[dict], gap_minutes: int = 30) -> list[dict]:
    """Merge consecutive interval flags of the same kind into one event."""
    if not flags:
        return []
    ordered = sorted(flags, key=lambda item: item["ts_utc"])
    events: list[dict] = []
    current = None
    for flag in ordered:
        stamp = pd.Timestamp(flag["ts_utc"])
        if (
            current
            and flag["kind"] == current["kind"]
            and stamp - pd.Timestamp(current["end_utc"]) <= pd.Timedelta(minutes=gap_minutes)
        ):
            current["end_utc"] = flag["ts_utc"]
            current["end_local"] = flag["ts_local"]
            current["interval_count"] += 1
            if abs(flag["residual_kw"]) > abs(current["residual_kw"]):
                current["demand_kw"] = flag["demand_kw"]
                current["expected_kw"] = flag["expected_kw"]
                current["residual_kw"] = flag["residual_kw"]
                current["robust_z"] = flag["robust_z"]
            continue
        if current:
            events.append(current)
        current = {
            **flag,
            "start_utc": flag["ts_utc"],
            "end_utc": flag["ts_utc"],
            "start_local": flag["ts_local"],
            "end_local": flag["ts_local"],
            "interval_count": 1,
        }
    if current:
        events.append(current)
    events.sort(key=lambda item: abs(item["residual_kw"]), reverse=True)
    return events


def missing_interval_gaps(frame: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp) -> list[dict]:
    if start is None or end is None:
        return []
    expected = pd.date_range(start, end, freq="15min", inclusive="both", tz="UTC")
    present = set(frame["ts_utc"]) if not frame.empty else set()
    missing = [stamp for stamp in expected if stamp not in present]
    if not missing:
        return []
    gaps = []
    gap_start = missing[0]
    prev = missing[0]
    for stamp in missing[1:]:
        if stamp - prev != pd.Timedelta(minutes=15):
            gaps.append(
                {
                    "kind": "missing_intervals",
                    "start_utc": gap_start.isoformat(),
                    "end_utc": prev.isoformat(),
                    "missing_count": int((prev - gap_start) / pd.Timedelta(minutes=15)) + 1,
                }
            )
            gap_start = stamp
        prev = stamp
    gaps.append(
        {
            "kind": "missing_intervals",
            "start_utc": gap_start.isoformat(),
            "end_utc": prev.isoformat(),
            "missing_count": int((prev - gap_start) / pd.Timedelta(minutes=15)) + 1,
        }
    )
    return gaps
