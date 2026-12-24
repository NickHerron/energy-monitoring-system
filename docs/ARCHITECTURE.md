# Architecture

```text
Seeded simulator -> SQLite interval readings (kW)
                         |
                         +--> aggregation (hour / day / month)
                         +--> tariff / cost engine
                         +--> peak, load factor, baseload
                         +--> anomaly flags
                         +--> comparison and what-if
                         +--> recommendations
FastAPI serves those results.
React energy desk reads the API and draws load, duration, heatmap, cost, and what-if views.
```

## Boundaries

- `backend/app/domain/` holds calculations. Tests call these modules without the UI.
- `backend/app/main.py` validates query parameters and returns JSON.
- `frontend/` is a Vite React client. It does not recompute tariff or peak logic.
- SQLite is the local store. The demo is single-user and has no authentication.

## Time

Readings are stored in UTC. Hour, day, month, tariff periods, and overnight windows use `America/Chicago`.

## Units

Stored interval values are average demand in kW. Energy in kWh is always derived. Cost uses kWh for energy charges and kW for the demand charge.
