from datetime import datetime, timezone

from app.domain.facility import DISTRIBUTION_LOSS_FACTOR, FACILITY
from app.domain.simulator import simulate
from app.domain.units import interval_energy_kwh


def test_simulator_is_deterministic_and_respects_units():
    end = datetime(2026, 8, 2, 5, 0, tzinfo=timezone.utc)
    first = simulate("2026-08-01", end, seed=20261223)
    second = simulate("2026-08-01", end, seed=20261223)
    assert first.readings.equals(second.readings)
    assert set(first.readings["meter_id"]) == {m.id for m in FACILITY.meters}
    sample = first.readings.iloc[0]
    assert sample["demand_kw"] > 0
    assert interval_energy_kwh(sample["demand_kw"]) == sample["demand_kw"] * 0.25


def test_main_meter_includes_documented_distribution_loss():
    end = datetime(2026, 8, 1, 18, 0, tzinfo=timezone.utc)
    result = simulate("2026-08-01", end, seed=7)
    pivot = result.readings.pivot(index="ts_utc", columns="meter_id", values="demand_kw")
    submeters = pivot[["MTR-PROD", "MTR-HVAC", "MTR-AIR", "MTR-OVEN", "MTR-LIGHT"]].sum(axis=1)
    ratio = pivot["MTR-MAIN"] / submeters
    assert (ratio.round(3) == DISTRIBUTION_LOSS_FACTOR).all()


def test_missing_interval_event_omits_main_and_production_readings():
    end = datetime(2026, 12, 3, 20, 0, tzinfo=timezone.utc)
    result = simulate("2026-12-03", end, seed=20261223)
    # 11:00–12:00 America/Chicago on 3 Dec 2026 is 17:00–18:00 UTC.
    window = result.readings[
        (result.readings["ts_utc"] >= "2026-12-03T17:00:00+00:00")
        & (result.readings["ts_utc"] < "2026-12-03T18:00:00+00:00")
    ]
    assert set(window["meter_id"]) == {"MTR-HVAC", "MTR-AIR", "MTR-OVEN", "MTR-LIGHT"}
