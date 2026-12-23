from datetime import datetime, timezone

import pandas as pd

from app.domain.anomalies import FALSE_ALARM_BOUND, collapse_interval_flags, flag_interval_anomalies, flag_overnight_baseload
from app.domain.simulator import simulate


def _history_with_spike() -> pd.DataFrame:
    rows = []
    # Build 14 weekdays of a stable 10:00–10:45 Chicago pattern, then inject a spike.
    for day in range(3, 21):
        date = f"2026-08-{day:02d}"
        weekday = pd.Timestamp(date).weekday()
        if weekday >= 5:
            continue
        for stamp in ["15:00", "15:15", "15:30", "15:45"]:  # 10:00 Chicago in CDT
            demand = 80.0
            if date == "2026-08-20" and stamp == "15:15":
                demand = 220.0
            rows.append((f"{date}T{stamp}:00+00:00", demand))
    frame = pd.DataFrame(rows, columns=["ts_utc", "demand_kw"])
    frame["ts_utc"] = pd.to_datetime(frame["ts_utc"], utc=True)
    return frame


def test_detector_flags_injected_spike():
    flags = flag_interval_anomalies(_history_with_spike(), "MTR-AIR", "America/Chicago")
    assert flags
    assert flags[0]["demand_kw"] == 220.0
    assert flags[0]["kind"] == "spike"


def test_seeded_normal_week_stays_within_false_alarm_bound():
    end = datetime(2026, 9, 12, 5, 0, tzinfo=timezone.utc)
    result = simulate("2026-09-01", end, seed=20261223)
    air = result.readings[result.readings["meter_id"] == "MTR-AIR"].copy()
    air["ts_utc"] = pd.to_datetime(air["ts_utc"], utc=True)
    # Exclude the documented 6 Nov spike by using a September window with no injected air event.
    flags = flag_interval_anomalies(air, "MTR-AIR", "America/Chicago")
    rate = len(flags) / max(len(air), 1)
    assert rate <= FALSE_ALARM_BOUND


def test_overnight_hvac_event_is_flagged():
    end = datetime(2026, 10, 16, 5, 0, tzinfo=timezone.utc)
    result = simulate("2026-10-01", end, seed=20261223)
    hvac = result.readings[result.readings["meter_id"] == "MTR-HVAC"].copy()
    hvac["ts_utc"] = pd.to_datetime(hvac["ts_utc"], utc=True)
    flags = flag_overnight_baseload(hvac, "MTR-HVAC", "America/Chicago")
    dates = {item["local_date"] for item in flags}
    assert "2026-10-14" in dates


def test_consecutive_interval_flags_collapse_into_one_event():
    flags = [
        {
            "ts_utc": "2026-11-22T14:00:00+00:00",
            "ts_local": "2026-11-22T08:00:00-06:00",
            "kind": "spike",
            "demand_kw": 330.0,
            "expected_kw": 140.0,
            "residual_kw": 190.0,
            "robust_z": 8.0,
        },
        {
            "ts_utc": "2026-11-22T14:15:00+00:00",
            "ts_local": "2026-11-22T08:15:00-06:00",
            "kind": "spike",
            "demand_kw": 340.0,
            "expected_kw": 140.0,
            "residual_kw": 200.0,
            "robust_z": 9.0,
        },
    ]
    events = collapse_interval_flags(flags)
    assert len(events) == 1
    assert events[0]["interval_count"] == 2
    assert events[0]["demand_kw"] == 340.0
