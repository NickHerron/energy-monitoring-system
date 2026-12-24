from datetime import datetime, timezone

import pandas as pd

from app.domain.aggregation import aggregate_readings
from app.domain.simulator import simulate


def test_fall_back_day_has_25_hours():
    # 1 November 2026 is the US fall-back date. Local day has 25 hours.
    end = datetime(2026, 11, 2, 7, 0, tzinfo=timezone.utc)
    result = simulate("2026-11-01", end, seed=3)
    main = result.readings[result.readings["meter_id"] == "MTR-MAIN"].copy()
    main["ts_utc"] = pd.to_datetime(main["ts_utc"], utc=True)
    main["energy_kwh"] = main["demand_kw"] * 0.25
    daily = aggregate_readings(main, "day", "America/Chicago")
    day = daily[daily["bucket_start_local"].dt.date.astype(str) == "2026-11-01"].iloc[0]
    assert int(day["expected_intervals"]) == 25 * 4
    hourly = aggregate_readings(main, "hour", "America/Chicago")
    hours = hourly[hourly["bucket_start_local"].dt.date.astype(str) == "2026-11-01"]
    assert len(hours) == 25
