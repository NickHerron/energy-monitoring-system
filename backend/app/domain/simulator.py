"""Seeded interval simulator for East Campus electricity use.

The generator is deterministic for a given seed. It writes 15-minute average
demand in kW. Energy is never stored as a substitute for demand: kWh is always
derived as kW × 0.25 h.

Documented injected events (local America/Chicago time):
- 2026-10-14 02:00–05:00: HVAC left in occupied mode overnight.
- 2026-11-06 10:15–10:45: compressed-air spike.
- 2026-11-22 (Sunday): production hall runs a weekend overtime block.
- 2026-12-03 11:00–12:00: missing intervals on the main meter and production hall.
- 2026-12-09 14:30–16:00: ovens and production coincide during the on-peak window.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from app.domain.facility import DISTRIBUTION_LOSS_FACTOR, FACILITY
from app.domain.units import INTERVAL_MINUTES

INJECTED_EVENTS = (
    {
        "id": "hvac-overnight-2026-10-14",
        "meter_id": "MTR-HVAC",
        "start_local": "2026-10-14T02:00:00",
        "end_local": "2026-10-14T05:00:00",
        "kind": "overnight_baseload",
        "note": "HVAC left in occupied mode overnight.",
    },
    {
        "id": "air-spike-2026-11-06",
        "meter_id": "MTR-AIR",
        "start_local": "2026-11-06T10:15:00",
        "end_local": "2026-11-06T10:45:00",
        "kind": "spike",
        "note": "Compressed-air demand spike.",
    },
    {
        "id": "weekend-production-2026-11-22",
        "meter_id": "MTR-PROD",
        "start_local": "2026-11-22T08:00:00",
        "end_local": "2026-11-22T14:00:00",
        "kind": "weekend_load",
        "note": "Sunday production overtime.",
    },
    {
        "id": "missing-intervals-2026-12-03",
        "meter_id": "MTR-MAIN",
        "start_local": "2026-12-03T11:00:00",
        "end_local": "2026-12-03T12:00:00",
        "kind": "missing",
        "note": "Missing main-meter and production-hall intervals.",
    },
    {
        "id": "coincident-peak-2026-12-09",
        "meter_id": "MTR-OVEN",
        "start_local": "2026-12-09T14:30:00",
        "end_local": "2026-12-09T16:00:00",
        "kind": "coincident_peak",
        "note": "Oven hold extended into the on-peak window with production still high.",
    },
)


@dataclass
class SimulationResult:
    readings: pd.DataFrame
    drivers: pd.DataFrame
    history_start_utc: datetime
    history_end_utc: datetime
    seed: int


def _seasonal_temp_c(local_ts: pd.Timestamp, rng: np.random.Generator) -> float:
    day_of_year = local_ts.dayofyear
    seasonal = 12.0 - 14.0 * np.cos(2 * np.pi * (day_of_year - 15) / 365.25)
    diurnal = 4.5 * np.sin(2 * np.pi * ((local_ts.hour + local_ts.minute / 60.0) - 9) / 24.0)
    return float(seasonal + diurnal + rng.normal(0, 0.6))


def _occupied(local_ts: pd.Timestamp) -> bool:
    if local_ts.weekday() >= 5:
        return False
    hour = local_ts.hour + local_ts.minute / 60.0
    return 6.0 <= hour < 18.0


def _production_units(local_ts: pd.Timestamp, occupied: bool, rng: np.random.Generator) -> float:
    if not occupied:
        return 0.0
    hour = local_ts.hour + local_ts.minute / 60.0
    shape = 18.0 + 10.0 * np.sin(np.pi * (hour - 6.0) / 12.0)
    return float(max(0.0, shape + rng.normal(0, 0.8)))


def _prod_kw(local_ts: pd.Timestamp, occupied: bool, rng: np.random.Generator) -> float:
    hour = local_ts.hour + local_ts.minute / 60.0
    if local_ts.weekday() >= 5:
        base = 34.0
    elif 5.5 <= hour < 6.5:
        base = 70.0 + (hour - 5.5) * 180.0
    elif occupied:
        base = 290.0 + 95.0 * np.sin(np.pi * (hour - 6.5) / 10.0)
    elif 18.0 <= hour < 20.0:
        base = 90.0
    else:
        base = 38.0
    return float(max(12.0, base + rng.normal(0, 5.5)))


def _hvac_kw(local_ts: pd.Timestamp, occupied: bool, temp_c: float, rng: np.random.Generator) -> float:
    heating = max(0.0, 16.0 - temp_c) * 4.2
    cooling = max(0.0, temp_c - 21.0) * 5.0
    occupied_load = 78.0 if occupied else 42.0
    weekend = 8.0 if local_ts.weekday() >= 5 else 0.0
    return float(max(18.0, occupied_load + heating + cooling - weekend + rng.normal(0, 2.4)))


def _air_kw(prod_kw: float, occupied: bool, rng: np.random.Generator) -> float:
    leak = 28.0
    process = 0.22 * prod_kw if occupied else 4.0
    return float(max(18.0, leak + process + rng.normal(0, 1.6)))


def _oven_kw(local_ts: pd.Timestamp, rng: np.random.Generator) -> float:
    if local_ts.weekday() >= 5:
        return float(max(4.0, 6.0 + rng.normal(0, 0.4)))
    hour = local_ts.hour + local_ts.minute / 60.0
    if 5.5 <= hour < 7.5:
        base = 165.0  # preheat
    elif 7.5 <= hour < 15.5:
        base = 92.0 + 18.0 * np.sin(np.pi * (hour - 7.5) / 8.0)
    elif 15.5 <= hour < 17.0:
        base = 48.0
    else:
        base = 7.0
    return float(max(4.0, base + rng.normal(0, 2.0)))


def _light_kw(local_ts: pd.Timestamp, occupied: bool, rng: np.random.Generator) -> float:
    if occupied:
        base = 46.0
    elif local_ts.weekday() < 5 and 5.0 <= (local_ts.hour + local_ts.minute / 60.0) < 20.0:
        base = 22.0
    else:
        base = 11.0
    return float(max(6.0, base + rng.normal(0, 0.8)))


def _in_local_window(local_ts: pd.Timestamp, start: str, end: str, tz: ZoneInfo) -> bool:
    start_ts = pd.Timestamp(start).tz_localize(tz)
    end_ts = pd.Timestamp(end).tz_localize(tz)
    return start_ts <= local_ts < end_ts


def simulate(
    start_local: str,
    end_utc: datetime,
    seed: int,
    timezone_name: str = FACILITY.timezone,
) -> SimulationResult:
    tz = ZoneInfo(timezone_name)
    start = pd.Timestamp(start_local).tz_localize(tz)
    end_local = pd.Timestamp(end_utc).tz_convert(tz)
    index = pd.date_range(start, end_local, freq=f"{INTERVAL_MINUTES}min", inclusive="left")
    rng = np.random.default_rng(seed)

    rows: list[dict] = []
    driver_rows: list[dict] = []
    missing_main: set[pd.Timestamp] = set()

    for local_ts in index:
        occupied = _occupied(local_ts)
        temp_c = _seasonal_temp_c(local_ts, rng)
        units = _production_units(local_ts, occupied, rng)
        prod = _prod_kw(local_ts, occupied, rng)
        hvac = _hvac_kw(local_ts, occupied, temp_c, rng)
        air = _air_kw(prod, occupied, rng)
        oven = _oven_kw(local_ts, rng)
        light = _light_kw(local_ts, occupied, rng)

        if _in_local_window(local_ts, "2026-10-14T02:00:00", "2026-10-14T05:00:00", tz):
            hvac += 86.0
        if _in_local_window(local_ts, "2026-11-06T10:15:00", "2026-11-06T10:45:00", tz):
            air = 214.0
        if _in_local_window(local_ts, "2026-11-22T08:00:00", "2026-11-22T14:00:00", tz):
            prod = 168.0 + float(rng.normal(0, 3.0))
            air = _air_kw(prod, True, rng)
        if _in_local_window(local_ts, "2026-12-09T14:30:00", "2026-12-09T16:00:00", tz):
            oven += 55.0
            prod += 40.0

        submeters = {
            "MTR-PROD": prod,
            "MTR-HVAC": hvac,
            "MTR-AIR": air,
            "MTR-OVEN": oven,
            "MTR-LIGHT": light,
        }
        main = sum(submeters.values()) * DISTRIBUTION_LOSS_FACTOR
        utc_ts = local_ts.tz_convert(timezone.utc)
        missing = _in_local_window(local_ts, "2026-12-03T11:00:00", "2026-12-03T12:00:00", tz)
        if missing:
            missing_main.add(utc_ts)

        driver_rows.append(
            {
                "ts_utc": utc_ts.isoformat(),
                "outdoor_temp_c": round(temp_c, 2),
                "production_units": round(units, 3),
                "occupied": int(occupied),
            }
        )

        if not missing:
            rows.append({"meter_id": "MTR-MAIN", "ts_utc": utc_ts.isoformat(), "demand_kw": round(main, 3)})
            rows.append({"meter_id": "MTR-PROD", "ts_utc": utc_ts.isoformat(), "demand_kw": round(prod, 3)})
        for meter_id, demand in submeters.items():
            if meter_id == "MTR-PROD":
                continue
            rows.append({"meter_id": meter_id, "ts_utc": utc_ts.isoformat(), "demand_kw": round(float(demand), 3)})

    readings = pd.DataFrame(rows)
    drivers = pd.DataFrame(driver_rows)
    history_start = start.tz_convert(timezone.utc).to_pydatetime()
    history_end = index[-1].tz_convert(timezone.utc).to_pydatetime() if len(index) else end_utc
    return SimulationResult(
        readings=readings,
        drivers=drivers,
        history_start_utc=history_start,
        history_end_utc=history_end,
        seed=seed,
    )


def last_complete_interval_utc(now: datetime | None = None) -> datetime:
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    minute = (current.minute // INTERVAL_MINUTES) * INTERVAL_MINUTES
    floored = current.replace(minute=minute, second=0, microsecond=0)
    return floored
