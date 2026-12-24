# Tariff NL-TOU-D3

This is a documented demonstration schedule for the simulated East Campus. It is not a real utility tariff and it is not a bill.

Currency: USD  
Billing meter: `MTR-MAIN`  
Interval: 15 minutes  
Timezone for period classification: `America/Chicago`  
Holidays: none. Weekdays are Monday–Friday.

## Charges

| Component | Rate | Basis |
| --- | --- | --- |
| Customer charge | $92.00 / billing month | Applied once per local calendar month that has any main-meter reading. |
| Off-peak energy | $0.078 / kWh | Weekends, and weekdays 21:00–06:00. |
| Shoulder energy | $0.121 / kWh | Weekdays 06:00–14:00 and 19:00–21:00. |
| On-peak energy | $0.194 / kWh | Weekdays 14:00–19:00. |
| Demand charge | $16.40 / kW-month | Billing demand = maximum 15-minute average kW on `MTR-MAIN` during on-peak windows in the month. |

## Cost identity

```
energy_cost = Σ (interval_kWh × rate_for_interval)
demand_cost = billing_demand_kW × 16.40
month_cost  = 92.00 + energy_cost + demand_cost
```

Interval energy is `interval_kW × 0.25`. Demand is never multiplied by an energy rate, and energy is never multiplied by the demand rate.

If a month has no on-peak interval, billing demand is undefined and the demand charge is omitted. The interface says so.

Partial months are billed from the intervals that exist. Missing intervals are not estimated.
