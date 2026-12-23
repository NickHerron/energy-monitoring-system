# Interval simulator

East Campus electricity use is simulated. No live meter, utility, or building-automation system is connected.

## Clock and units

- Interval length: 15 minutes.
- Stored value: average demand during the interval, in **kW**.
- Derived energy: `kWh = kW × 0.25 h`.
- Timestamps are stored in UTC and displayed in `America/Chicago`.

## Seed

Default seed: `20261223`. The same seed and end time reproduce the same readings.

## Meters

| Meter | Role |
| --- | --- |
| `MTR-MAIN` | Billing meter. Sum of submeters × 1.015 distribution-loss factor. |
| `MTR-PROD` | Production hall |
| `MTR-HVAC` | HVAC plant |
| `MTR-AIR` | Compressed air, including a leak baseload |
| `MTR-OVEN` | Process ovens |
| `MTR-LIGHT` | Lighting and offices |

## Drivers

Each interval also stores simulated outdoor temperature, production units, and an occupied flag. Those drivers exist so intensity and weather comparisons are computed from the same generator, not invented in the interface.

## Injected events

See the module docstring in `backend/app/domain/simulator.py`. Missing intervals are omitted from `readings`; they are not filled with zeros.
