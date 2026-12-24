from app.domain.recommendations import build_recommendations


def test_recommendations_cite_the_computed_driver():
    snapshot = {
        "cost": {
            "total_cost_usd": 10000.0,
            "demand_cost_usd": 4000.0,
            "billing_demand_kw": 244.0,
            "billing_demand_interval": {"ts_local": "2026-12-09T15:00:00-06:00"},
        },
        "demand": {
            "load_factor": {
                "load_factor": 0.48,
                "average_demand_kw": 180.0,
                "peak_demand_kw": 375.0,
                "formula": "load_factor = (energy_kWh / observed_hours) / peak_kW",
            }
        },
        "air": {
            "baseload": {
                "baseload_kw": 29.4,
                "formula": "baseload_kW = 10th percentile of overnight interval demand",
            }
        },
        "anomalies": {"overnight_flags": [], "interval_flags": []},
        "idle_targets_kw": {"MTR-AIR": 22.0},
        "what_if": {
            "shift_kw": 40.0,
            "shifted_kwh": 800.0,
            "estimated_savings_usd": 120.5,
            "energy_cost_delta_usd": 90.5,
            "demand_cost_delta_usd": 30.0,
            "estimate_label": "Estimated savings. This is not a guaranteed bill reduction.",
            "formulas": {"savings": "baseline_cost − recomputed_cost after the shift"},
        },
    }
    items = build_recommendations(snapshot)
    ids = {item["id"] for item in items}
    assert "demand-charge-share" in ids
    assert "low-load-factor" in ids
    assert "compressed-air-baseload" in ids
    assert "shift-estimate" in ids
    demand_item = next(item for item in items if item["id"] == "demand-charge-share")
    assert "244.0 kW" in demand_item["driver"]
    assert "16.40" in demand_item["formula"]
    shift_item = next(item for item in items if item["id"] == "shift-estimate")
    assert "not a guaranteed bill reduction" in shift_item["action"]
