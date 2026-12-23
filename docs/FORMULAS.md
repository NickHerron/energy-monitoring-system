# Formulas

Demand and energy stay distinct.

| Quantity | Unit | Definition |
| --- | --- | --- |
| Interval demand | kW | Average power over one 15-minute interval. |
| Interval energy | kWh | `demand_kw × 0.25 h` |
| Hour / day / month energy | kWh | Sum of present interval kWh values. Missing intervals are omitted. |
| Average demand | kW | Mean of present interval kW values in the bucket. |
| Peak demand | kW | Maximum present interval kW in the bucket. |
| Coverage | fraction | `present intervals / expected intervals` in the local bucket. |

Hour, day, and month buckets use `America/Chicago`. A spring-forward day has 92 expected intervals. A fall-back day has 100.

## Tariff

See `docs/TARIFF.md`.

- Energy cost = Σ (interval kWh × period rate in $/kWh)
- Demand cost = billing demand kW × $16.40/kW
- Month cost = $92.00 + energy cost + demand cost

## Peak, load factor, baseload, anomalies

- Peak demand kW = maximum 15-minute interval demand in the window
- Load factor = (window kWh / observed hours) / peak kW
- Baseload kW = 10th percentile of interval demand from 00:00 to 05:00 local
- Interval anomaly: robust z versus the weekday or weekend slot median, with a meter-specific kW floor
- Overnight anomaly: overnight median at least 1.35× the typical overnight median and above the meter floor
- Documented false-alarm bound on a seeded normal week: 1% of intervals


