"""Keep demand (kW) and energy (kWh) distinct.

A 15-minute reading is an average demand in kilowatts. Energy for that
interval is demand multiplied by the interval length in hours.
"""

from __future__ import annotations

INTERVAL_MINUTES = 15
INTERVAL_HOURS = INTERVAL_MINUTES / 60.0


def interval_energy_kwh(demand_kw: float, interval_minutes: int = INTERVAL_MINUTES) -> float:
    """Convert average interval demand in kW to energy in kWh."""
    if interval_minutes <= 0:
        raise ValueError("interval_minutes must be positive")
    return float(demand_kw) * (interval_minutes / 60.0)


def average_demand_kw(energy_kwh: float, hours: float) -> float:
    """Average demand over a window: kWh divided by hours."""
    if hours <= 0:
        raise ValueError("hours must be positive")
    return float(energy_kwh) / float(hours)


def require_non_negative(value: float, name: str) -> float:
    if value < 0:
        raise ValueError(f"{name} must be non-negative")
    return float(value)
