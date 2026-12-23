from datetime import datetime, timezone

import pandas as pd

from app.domain.aggregation import aggregate_readings, duration_curve, reconcile
from app.domain.simulator import simulate


def _series(rows: list[tuple[str, float]]) -> pd.DataFrame:
    frame = pd.DataFrame(rows, columns=["ts_utc", "demand_kw"])
    frame["ts_utc"] = pd.to_datetime(frame["ts_utc"], utc=True)
    frame["energy_kwh"] = frame["demand_kw"] * 0.25
    frame["meter_id"] = "MTR-MAIN"
    return frame


def test_known_hourly_series_rolls_up_to_day_and_month():
    # Four 100 kW intervals make 100 kWh in the 06:00 Chicago hour on 2 Aug 2026 (CDT, UTC-5).
    rows = []
    for hour_utc, demand in [("11:00", 100.0), ("11:15", 100.0), ("11:30", 100.0), ("11:45", 100.0)]:
        rows.append((f"2026-08-02T{hour_utc}:00+00:00", demand))
    # Next local hour: 80 kW for a full hour = 80 kWh.
    for hour_utc in ["12:00", "12:15", "12:30", "12:45"]:
        rows.append((f"2026-08-02T{hour_utc}:00+00:00", 80.0))
    frame = _series(rows)

    hourly = aggregate_readings(frame, "hour", "America/Chicago")
    assert list(hourly["energy_kwh"]) == [100.0, 80.0]
    assert list(hourly["demand_kw_peak"]) == [100.0, 80.0]
    assert hourly["complete"].all()

    daily = aggregate_readings(frame, "day", "America/Chicago")
    monthly = aggregate_readings(frame, "month", "America/Chicago")
    assert float(daily["energy_kwh"].sum()) == 180.0
    assert float(monthly["energy_kwh"].sum()) == 180.0
    recon = reconcile(frame, "America/Chicago")
    assert recon["interval_kwh"] == recon["hour_kwh"] == recon["day_kwh"] == recon["month_kwh"] == 180.0


def test_missing_intervals_are_not_zero_filled():
    frame = _series(
        [
            ("2026-08-02T11:00:00+00:00", 100.0),
            ("2026-08-02T11:15:00+00:00", 100.0),
            # 11:30 missing
            ("2026-08-02T11:45:00+00:00", 100.0),
        ]
    )
    hourly = aggregate_readings(frame, "hour", "America/Chicago")
    assert len(hourly) == 1
    assert float(hourly.iloc[0]["energy_kwh"]) == 75.0
    assert int(hourly.iloc[0]["interval_count"]) == 3
    assert int(hourly.iloc[0]["expected_intervals"]) == 4
    assert bool(hourly.iloc[0]["complete"]) is False


def test_dst_spring_forward_day_has_23_hours():
    # 8 March 2026 is the US spring-forward date. Local day has 23 hours.
    end = datetime(2026, 3, 9, 6, 0, tzinfo=timezone.utc)
    result = simulate("2026-03-08", end, seed=1)
    main = result.readings[result.readings["meter_id"] == "MTR-MAIN"].copy()
    main["ts_utc"] = pd.to_datetime(main["ts_utc"], utc=True)
    main["energy_kwh"] = main["demand_kw"] * 0.25
    daily = aggregate_readings(main, "day", "America/Chicago")
    day = daily[daily["bucket_start_local"].dt.date.astype(str) == "2026-03-08"].iloc[0]
    assert int(day["expected_intervals"]) == 23 * 4
    hourly = aggregate_readings(main, "hour", "America/Chicago")
    hours = hourly[hourly["bucket_start_local"].dt.date.astype(str) == "2026-03-08"]
    assert len(hours) == 23


def test_duration_curve_is_sorted_descending():
    frame = _series(
        [
            ("2026-08-02T11:00:00+00:00", 40.0),
            ("2026-08-02T11:15:00+00:00", 90.0),
            ("2026-08-02T11:30:00+00:00", 10.0),
        ]
    )
    curve = duration_curve(frame)
    demands = [point["demand_kw"] for point in curve]
    assert demands == sorted(demands, reverse=True)
    assert demands[0] == 90.0
    assert demands[-1] == 10.0
