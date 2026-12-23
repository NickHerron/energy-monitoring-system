import pandas as pd

from app.domain.tariff import classify_period, month_cost


def _frame(rows: list[tuple[str, float]]) -> pd.DataFrame:
    frame = pd.DataFrame(rows, columns=["ts_utc", "demand_kw"])
    frame["ts_utc"] = pd.to_datetime(frame["ts_utc"], utc=True)
    frame["energy_kwh"] = frame["demand_kw"] * 0.25
    return frame


def test_period_classification_uses_local_weekday_clock():
    # 2 Aug 2026 is a Sunday. 14:00 Chicago = 19:00 UTC, still off-peak.
    sunday = pd.Timestamp("2026-08-02T19:00:00Z").tz_convert("America/Chicago")
    assert classify_period(sunday) == "off_peak"
    # 3 Aug 2026 is a Monday. 14:00 Chicago = 19:00 UTC, on-peak.
    monday_peak = pd.Timestamp("2026-08-03T19:00:00Z").tz_convert("America/Chicago")
    assert classify_period(monday_peak) == "on_peak"
    monday_shoulder = pd.Timestamp("2026-08-03T12:00:00Z").tz_convert("America/Chicago")
    assert classify_period(monday_shoulder) == "shoulder"


def test_known_kwh_and_tariff_produce_known_cost():
    # Monday 3 Aug 2026:
    # 10:00–10:15 Chicago = 15:00 UTC, shoulder, 80 kW → 20 kWh × 0.121 = 2.42
    # 15:00–15:15 Chicago = 20:00 UTC, on-peak, 120 kW → 30 kWh × 0.194 = 5.82
    # 22:00–22:15 Chicago = 03:00 UTC next day, off-peak, 40 kW → 10 kWh × 0.078 = 0.78
    # Billing demand = 120 kW × 16.40 = 1968.00
    # Customer = 92.00
    # Total = 92 + 2.42 + 5.82 + 0.78 + 1968.00 = 2069.02
    frame = _frame(
        [
            ("2026-08-03T15:00:00+00:00", 80.0),
            ("2026-08-03T20:00:00+00:00", 120.0),
            ("2026-08-04T03:00:00+00:00", 40.0),
        ]
    )
    result = month_cost(frame, "America/Chicago")
    assert abs(result["energy_kwh"] - 60.0) < 1e-9
    assert abs(result["energy_cost_usd"] - 9.02) < 1e-9
    assert result["billing_demand_kw"] == 120.0
    assert abs(result["demand_cost_usd"] - 1968.0) < 1e-9
    assert abs(result["total_cost_usd"] - 2069.02) < 1e-9


def test_demand_charge_uses_on_peak_kw_not_anytime_peak():
    # Off-peak 200 kW must not set billing demand. On-peak 90 kW does.
    frame = _frame(
        [
            ("2026-08-04T03:00:00+00:00", 200.0),  # Monday 22:00 Chicago, off-peak
            ("2026-08-03T20:00:00+00:00", 90.0),  # Monday 15:00 Chicago, on-peak
        ]
    )
    result = month_cost(frame, "America/Chicago")
    assert result["billing_demand_kw"] == 90.0
