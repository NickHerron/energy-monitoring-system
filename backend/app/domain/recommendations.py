"""Recommendations that cite the computed driver.

Each rule fires only when a calculated threshold is crossed. The text names
the metric, the value, and the formula or comparison that produced it.
"""

from __future__ import annotations


def _stamp(value: str | None) -> str:
    if not value:
        return ""
    return value.replace("T", " ")[:16]


def build_recommendations(snapshot: dict) -> list[dict]:
    items: list[dict] = []
    cost = snapshot["cost"]
    demand = snapshot["demand"]
    air = snapshot["air"]
    anomalies = snapshot["anomalies"]
    what_if = snapshot.get("what_if")

    total = cost["total_cost_usd"] or 1.0
    demand_share = cost["demand_cost_usd"] / total
    if demand_share >= 0.25 and cost["billing_demand_kw"] is not None:
        peak = cost.get("billing_demand_interval") or {}
        items.append(
            {
                "id": "demand-charge-share",
                "title": "On-peak billing demand is a large share of the estimated month cost",
                "driver": (
                    f"Demand charge {cost['demand_cost_usd']:.2f} USD is {demand_share:.0%} of "
                    f"{cost['total_cost_usd']:.2f} USD. Billing demand is {cost['billing_demand_kw']:.1f} kW"
                    + (f" at {_stamp(peak.get('ts_local'))}" if peak.get("ts_local") else "")
                    + "."
                ),
                "formula": "demand_cost = billing_demand_kW × 16.40; share = demand_cost / month_cost",
                "action": "Use the load-shift what-if to move coincident kW out of weekdays 14:00–19:00 and recompute cost.",
            }
        )

    load_factor = demand["load_factor"]["load_factor"]
    if load_factor is not None and load_factor < 0.55:
        items.append(
            {
                "id": "low-load-factor",
                "title": "Load factor is low relative to the observed peak",
                "driver": (
                    f"Load factor is {load_factor:.3f} because average demand is "
                    f"{demand['load_factor']['average_demand_kw']:.1f} kW and peak demand is "
                    f"{demand['load_factor']['peak_demand_kw']:.1f} kW."
                ),
                "formula": demand["load_factor"]["formula"],
                "action": "Inspect the coincident submeters at the peak interval before adding capacity or accepting the demand charge.",
            }
        )

    air_base = air["baseload"]["baseload_kw"]
    air_target = snapshot["idle_targets_kw"]["MTR-AIR"]
    if air_base is not None and air_base > air_target:
        items.append(
            {
                "id": "compressed-air-baseload",
                "title": "Compressed-air overnight baseload is above the idle target",
                "driver": (
                    f"MTR-AIR overnight baseload is {air_base:.1f} kW versus the documented idle target of "
                    f"{air_target:.1f} kW. The simulator includes a leak load on this meter."
                ),
                "formula": air["baseload"]["formula"],
                "action": "Treat the gap as a leak or idle-running candidate. The kW gap is demand, not energy, until it is multiplied by hours.",
            }
        )

    overnight = [flag for flag in anomalies.get("overnight_flags", []) if flag.get("meter_id") == "MTR-HVAC"]
    if overnight:
        latest = overnight[-1]
        items.append(
            {
                "id": "hvac-overnight",
                "title": "HVAC overnight demand departed from its usual baseload",
                "driver": (
                    f"On {latest['local_date']}, HVAC overnight median demand was {latest['overnight_median_kw']:.1f} kW "
                    f"against a typical {latest['baseline_kw']:.1f} kW."
                ),
                "formula": latest["rule"],
                "action": "Check whether the HVAC plant stayed in occupied mode after the building emptied.",
            }
        )

    air_spikes = [flag for flag in anomalies.get("interval_flags", []) if flag.get("kind") == "spike"]
    if air_spikes:
        top = air_spikes[0]
        items.append(
            {
                "id": "air-spike",
                "title": "Compressed-air interval demand spiked above its slot median",
                "driver": (
                    f"At {_stamp(top['ts_local'])}, MTR-AIR read {top['demand_kw']:.1f} kW versus an expected "
                    f"{top['expected_kw']:.1f} kW (residual {top['residual_kw']:.1f} kW)."
                ),
                "formula": top["rule"],
                "action": "Review compressor staging around that interval. The flag is a demand residual in kW.",
            }
        )

    if what_if and what_if["estimated_savings_usd"] > 0:
        items.append(
            {
                "id": "shift-estimate",
                "title": "A peak-window load shift reduces the recomputed tariff cost",
                "driver": (
                    f"Shifting {what_if['shift_kw']:.0f} kW moves {what_if['shifted_kwh']:.1f} kWh and changes estimated "
                    f"cost by {what_if['estimated_savings_usd']:.2f} USD "
                    f"(energy {what_if['energy_cost_delta_usd']:.2f}, demand {what_if['demand_cost_delta_usd']:.2f})."
                ),
                "formula": what_if["formulas"]["savings"],
                "action": what_if["estimate_label"],
            }
        )

    if not items:
        items.append(
            {
                "id": "no-threshold",
                "title": "No recommendation threshold is currently crossed",
                "driver": "Demand-charge share, load factor, air baseload, and anomaly flags are inside the documented bounds.",
                "formula": "Rules fire only when a computed threshold is crossed.",
                "action": "Keep monitoring the load curve, duration curve, and heatmap.",
            }
        )
    return items
