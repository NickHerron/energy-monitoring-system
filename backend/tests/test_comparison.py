import pandas as pd

from app.domain.comparison import compare_periods, period_summary


def test_period_comparison_reports_energy_and_intensity_deltas():
    left_frame = pd.DataFrame(
        {
            "ts_utc": pd.to_datetime(["2026-08-03T15:00:00Z", "2026-08-03T15:15:00Z"], utc=True),
            "demand_kw": [80.0, 80.0],
            "energy_kwh": [20.0, 20.0],
        }
    )
    right_frame = pd.DataFrame(
        {
            "ts_utc": pd.to_datetime(["2026-09-03T15:00:00Z", "2026-09-03T15:15:00Z"], utc=True),
            "demand_kw": [100.0, 100.0],
            "energy_kwh": [25.0, 25.0],
        }
    )
    drivers_left = pd.DataFrame({"production_units": [10.0, 10.0]})
    drivers_right = pd.DataFrame({"production_units": [10.0, 10.0]})
    left = period_summary(left_frame, drivers_left, "America/Chicago")
    right = period_summary(right_frame, drivers_right, "America/Chicago")
    compared = compare_periods(left, right, "August sample", "September sample")
    assert compared["delta"]["energy_kwh"] == 10.0
    assert compared["left"]["kwh_per_unit"] == 2.0
    assert compared["right"]["kwh_per_unit"] == 2.5
    assert compared["units"]["intensity"] == "kWh/unit"
