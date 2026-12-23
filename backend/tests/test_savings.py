import pandas as pd

from app.domain.savings import evaluate_shift


def test_documented_load_shift_produces_expected_energy_delta():
    # One Monday, 3 Aug 2026.
    # On-peak 15:00–16:00 Chicago = 20:00–21:00 UTC: four intervals at 100 kW.
    # Off-peak destination 05:00–06:00 Chicago = 10:00–11:00 UTC: four intervals at 40 kW.
    # Shift 40 kW out of on-peak into the morning window.
    # Shifted energy = 40 kW × 1 h = 40 kWh.
    # Energy-cost delta = 40 × (0.194 − 0.078) = 4.64 if the morning window is off-peak.
    # 05:00–06:00 weekday is off-peak. Billing demand stays 100 kW because the
    # remaining on-peak intervals are still 60 kW? Wait: 100-40=60, peak becomes 60.
    # Baseline billing demand 100 kW, after 60 kW, demand savings = 40 × 16.40 = 656.
    rows = []
    for stamp, demand in [
        ("2026-08-03T10:00:00+00:00", 40.0),
        ("2026-08-03T10:15:00+00:00", 40.0),
        ("2026-08-03T10:30:00+00:00", 40.0),
        ("2026-08-03T10:45:00+00:00", 40.0),
        ("2026-08-03T20:00:00+00:00", 100.0),
        ("2026-08-03T20:15:00+00:00", 100.0),
        ("2026-08-03T20:30:00+00:00", 100.0),
        ("2026-08-03T20:45:00+00:00", 100.0),
    ]:
        rows.append((stamp, demand))
    frame = pd.DataFrame(rows, columns=["ts_utc", "demand_kw"])
    frame["ts_utc"] = pd.to_datetime(frame["ts_utc"], utc=True)
    frame["energy_kwh"] = frame["demand_kw"] * 0.25

    result = evaluate_shift(
        frame,
        "America/Chicago",
        shift_kw=40.0,
        from_start_hour=15.0,
        from_end_hour=16.0,
        to_start_hour=5.0,
        to_end_hour=6.0,
    )
    assert abs(result["shifted_kwh"] - 40.0) < 1e-9
    assert abs(result["baseline"]["energy_kwh"] - result["after"]["energy_kwh"]) < 1e-9
    assert abs(result["energy_cost_delta_usd"] - 4.64) < 1e-9
    assert result["baseline"]["billing_demand_kw"] == 100.0
    assert result["after"]["billing_demand_kw"] == 60.0
    assert abs(result["demand_cost_delta_usd"] - 656.0) < 1e-9
    assert "not a guaranteed bill reduction" in result["estimate_label"]
