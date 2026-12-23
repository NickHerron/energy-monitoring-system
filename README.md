# Automated Energy Monitoring System

East Campus Energy Desk is a local application for monitoring and analyzing simulated electricity use at Northline Components — East Campus, a fictional manufacturing facility.

A reviewer can see consumption, cost, peaks, anomalies, comparisons, and savings estimates from documented engineering calculations. The data are simulated. The tariff is a demonstration schedule, not a utility bill.

## Why this is useful

Facility energy decisions depend on quantities that are easy to mix up: demand in kW, energy in kWh, time-of-use rates, and a monthly demand charge. This desk keeps those quantities distinct, shows the formulas, and ties every recommendation to a computed driver.

## What it does

- Simulates 15-minute electricity demand for a main meter and five submeters.
- Rolls readings into hourly, daily, and monthly views.
- Draws a load curve, a load-duration curve, and an hour-by-day heatmap.
- Prices the main meter with schedule `NL-TOU-D3`: customer charge, off-peak / shoulder / on-peak energy charges, and an on-peak demand charge.
- Detects peak demand, load factor, and overnight baseload.
- Flags consumption anomalies against the weekday or weekend slot median, plus overnight baseload departures and missing intervals.
- Compares months and areas, including kWh per simulated production unit.
- Runs a what-if that shifts a stated kW block out of the peak window and recomputes cost. The result is labeled an estimate, not a guaranteed bill reduction.
- Writes recommendations that cite the calculated driver and formula.

## Stack

- Backend: Python, FastAPI, Pandas, NumPy
- Database: SQLite
- Frontend: TypeScript, React, Vite, Apache ECharts
- No paid services

## Install

Requirements: Python 3.12, Node.js 22, npm.

```bash
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt
cd frontend && npm install
```

Copy `.env.example` to `.env` only if you want to override the default database path, timezone, or seed. No secrets are required.

## Run

Seed the simulated history, then start the API and the desk:

```bash
cd backend && ../.venv/bin/python -m app.seed
cd backend && ../.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In a second terminal:

```bash
cd frontend && npm run dev
```

Open [http://127.0.0.1:5173](http://127.0.0.1:5173). The API is at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).

`scripts/start.sh` seeds the database and starts both processes.

The API seeds an empty database on startup. Regenerating history uses seed `20261223` by default.

## Tests

```bash
cd backend && ../.venv/bin/pytest -q
```

The suite covers unit conversions, aggregation fixtures, tariff math, peak detection, anomaly flags, the load-shift what-if, recommendation citations, timezone transitions, missing intervals, and API validation.

## Architecture

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

```text
Simulator -> SQLite interval kW -> aggregation / tariff / peaks / anomalies / what-if
Browser energy desk <- FastAPI JSON
```

Domain calculations live in `backend/app/domain/` and are tested without the interface.

## Data and formulas

- [docs/SIMULATOR.md](docs/SIMULATOR.md) — meters, seed, injected events
- [docs/TARIFF.md](docs/TARIFF.md) — NL-TOU-D3 charges and windows
- [docs/FORMULAS.md](docs/FORMULAS.md) — kW, kWh, load factor, cost, anomalies

Timestamps are stored in UTC and displayed in `America/Chicago`.

## Screenshots

Captured from the running application:

![Load curve, duration curve, and hour-by-day heatmap](screenshots/load-desk.png)

![Tariff and monthly cost identity](screenshots/cost-desk.png)

![Peak demand, load factor, and anomaly flags](screenshots/demand-desk.png)

![Period comparison and load-shift what-if](screenshots/compare-desk.png)

![Recommendations citing computed drivers](screenshots/recommendations-desk.png)

## Limitations

- All electricity use, production units, and outdoor temperatures are simulated.
- `NL-TOU-D3` is a demonstration tariff. It is not a real utility schedule and it is not a bill.
- Savings from the what-if are estimates. They are not a guaranteed bill reduction.
- There is no holiday calendar. Weekdays are Monday–Friday.
- Missing intervals are omitted. They are not imputed.
- The demo is single-user and has no authentication.
- Weather and production intensity use drivers from the same simulator. They are not live plant measurements.
- Anomaly flags are schedule-relative statistical flags, not a certified detection system.

## License

MIT. See [LICENSE](LICENSE).
