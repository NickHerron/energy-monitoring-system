from app.domain.units import average_demand_kw, interval_energy_kwh


def test_interval_energy_keeps_kw_and_kwh_distinct():
    # 120 kW held for 15 minutes is 30 kWh, not 120 kWh.
    assert interval_energy_kwh(120.0) == 30.0
    assert interval_energy_kwh(80.0, interval_minutes=60) == 80.0


def test_average_demand_from_energy():
    assert average_demand_kw(240.0, 2.0) == 120.0
