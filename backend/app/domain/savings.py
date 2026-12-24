"""What-if load shift and estimated savings.

The calculator moves a stated kW block from one local window to another,
keeps energy conserved when the windows have the same length, and recomputes
the NL-TOU-D3 cost. The result is an estimate, not a guaranteed bill reduction.
"""

from __future__ import annotations

import pandas as pd

from app.domain.tariff import month_cost
from app.domain.units import INTERVAL_HOURS


class WhatIfError(ValueError):
    pass


def _hour(local_ts: pd.Timestamp) -> float:
    return local_ts.hour + local_ts.minute / 60.0


def apply_shift(
    frame: pd.DataFrame,
    timezone_name: str,
    shift_kw: float,
    from_start_hour: float,
    from_end_hour: float,
    to_start_hour: float,
    to_end_hour: float,
    weekdays_only: bool = True,
) -> pd.DataFrame:
    if shift_kw <= 0:
        raise WhatIfError("shift_kw must be positive")
    if from_end_hour <= from_start_hour or to_end_hour <= to_start_hour:
        raise WhatIfError("shift windows must have a positive length")
    from_hours = from_end_hour - from_start_hour
    to_hours = to_end_hour - to_start_hour
    if abs(from_hours - to_hours) > 1e-9:
        raise WhatIfError("from and to windows must have the same length so energy is conserved")

    out = frame.copy()
    out["ts_local"] = out["ts_utc"].dt.tz_convert(timezone_name)
    out["local_date"] = out["ts_local"].dt.date
    shifted_kwh = 0.0

    for day, group in out.groupby("local_date"):
        weekday = pd.Timestamp(day).weekday()
        if weekdays_only and weekday >= 5:
            continue
        from_mask = group["ts_local"].map(lambda ts: from_start_hour <= _hour(ts) < from_end_hour)
        to_mask = group["ts_local"].map(lambda ts: to_start_hour <= _hour(ts) < to_end_hour)
        from_idx = group.index[from_mask]
        to_idx = group.index[to_mask]
        if len(from_idx) == 0 or len(to_idx) == 0:
            continue
        removable = out.loc[from_idx, "demand_kw"].clip(upper=shift_kw)
        # Do not drive demand negative.
        actual_shift = removable.clip(lower=0)
        out.loc[from_idx, "demand_kw"] = out.loc[from_idx, "demand_kw"] - actual_shift
        add_kw = float(actual_shift.sum()) / len(to_idx)
        out.loc[to_idx, "demand_kw"] = out.loc[to_idx, "demand_kw"] + add_kw
        shifted_kwh += float(actual_shift.sum()) * INTERVAL_HOURS

    out["energy_kwh"] = out["demand_kw"] * INTERVAL_HOURS
    out.attrs["shifted_kwh"] = shifted_kwh
    return out


def evaluate_shift(
    frame: pd.DataFrame,
    timezone_name: str,
    shift_kw: float,
    from_start_hour: float = 14.0,
    from_end_hour: float = 16.0,
    to_start_hour: float = 5.0,
    to_end_hour: float = 7.0,
    weekdays_only: bool = True,
    measure: str = "Shift process-oven preheat out of the on-peak window",
) -> dict:
    baseline = month_cost(frame, timezone_name)
    shifted = apply_shift(
        frame,
        timezone_name,
        shift_kw,
        from_start_hour,
        from_end_hour,
        to_start_hour,
        to_end_hour,
        weekdays_only,
    )
    after = month_cost(shifted.drop(columns=["ts_local", "local_date"], errors="ignore"), timezone_name)
    delta = baseline["total_cost_usd"] - after["total_cost_usd"]
    return {
        "measure": measure,
        "estimate_label": "Estimated savings. This is not a guaranteed bill reduction.",
        "shift_kw": shift_kw,
        "from_window_local": f"{from_start_hour:04.2f}–{from_end_hour:04.2f}",
        "to_window_local": f"{to_start_hour:04.2f}–{to_end_hour:04.2f}",
        "weekdays_only": weekdays_only,
        "shifted_kwh": float(shifted.attrs.get("shifted_kwh", 0.0)),
        "baseline": {
            "energy_kwh": baseline["energy_kwh"],
            "energy_cost_usd": baseline["energy_cost_usd"],
            "billing_demand_kw": baseline["billing_demand_kw"],
            "demand_cost_usd": baseline["demand_cost_usd"],
            "total_cost_usd": baseline["total_cost_usd"],
        },
        "after": {
            "energy_kwh": after["energy_kwh"],
            "energy_cost_usd": after["energy_cost_usd"],
            "billing_demand_kw": after["billing_demand_kw"],
            "demand_cost_usd": after["demand_cost_usd"],
            "total_cost_usd": after["total_cost_usd"],
        },
        "estimated_savings_usd": delta,
        "energy_cost_delta_usd": baseline["energy_cost_usd"] - after["energy_cost_usd"],
        "demand_cost_delta_usd": baseline["demand_cost_usd"] - after["demand_cost_usd"],
        "formulas": {
            "shifted_kwh": "sum(shifted_kW × 0.25 h)",
            "savings": "baseline_cost − recomputed_cost after the shift",
            "note": "Energy is conserved when the two windows have equal length. Demand charge changes only if billing-demand kW changes.",
        },
    }
