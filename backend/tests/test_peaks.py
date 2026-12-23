import pandas as pd

from app.domain.peaks import baseload_kw, load_factor, peak_demand


def _frame(rows: list[tuple[str, float]]) -> pd.DataFrame:
    frame = pd.DataFrame(rows, columns=["ts_utc", "demand_kw"])
    frame["ts_utc"] = pd.to_datetime(frame["ts_utc"], utc=True)
    frame["energy_kwh"] = frame["demand_kw"] * 0.25
    return frame


def test_peak_fixture_detects_known_maximum_interval():
    frame = _frame(
        [
            ("2026-08-03T18:00:00+00:00", 110.0),
            ("2026-08-03T18:15:00+00:00", 186.5),
            ("2026-08-03T18:30:00+00:00", 140.0),
        ]
    )
    peak = peak_demand(frame, "America/Chicago")
    assert peak is not None
    assert peak["demand_kw"] == 186.5
    assert peak["ts_utc"].startswith("2026-08-03T18:15:00")


def test_load_factor_uses_average_kw_over_peak_kw():
    # Four intervals: 50, 50, 50, 100 kW. Energy = 62.5 kWh over 1 hour.
    # Average demand = 62.5 kW. Peak = 100 kW. Load factor = 0.625.
    frame = _frame(
        [
            ("2026-08-03T18:00:00+00:00", 50.0),
            ("2026-08-03T18:15:00+00:00", 50.0),
            ("2026-08-03T18:30:00+00:00", 50.0),
            ("2026-08-03T18:45:00+00:00", 100.0),
        ]
    )
    result = load_factor(frame)
    assert abs(result["energy_kwh"] - 62.5) < 1e-9
    assert abs(result["average_demand_kw"] - 62.5) < 1e-9
    assert result["peak_demand_kw"] == 100.0
    assert abs(result["load_factor"] - 0.625) < 1e-9


def test_baseload_uses_overnight_percentile():
    rows = []
    # 00:00–04:45 Chicago on 3 Aug 2026 is 05:00–09:45 UTC.
    for minute in range(0, 5 * 60, 15):
        hour = 5 + minute // 60
        mins = minute % 60
        rows.append((f"2026-08-03T{hour:02d}:{mins:02d}:00+00:00", 40.0 + (minute / 15)))
    # Daytime high load should not set the overnight baseload.
    rows.append(("2026-08-03T18:00:00+00:00", 300.0))
    result = baseload_kw(_frame(rows), "America/Chicago")
    assert result["baseload_kw"] is not None
    assert result["baseload_kw"] < 50.0
