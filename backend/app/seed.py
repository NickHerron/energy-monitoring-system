"""Regenerate the simulated facility database from the documented seed."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone

from app.config import HISTORY_START, SEED, TIMEZONE
from app.db import connect, init_schema
from app.domain.facility import FACILITY
from app.domain.simulator import last_complete_interval_utc, simulate


def seed_database(db_path=None, seed: int = SEED, end_utc: datetime | None = None) -> dict:
    conn = connect(db_path)
    init_schema(conn)
    end = end_utc or last_complete_interval_utc()
    result = simulate(HISTORY_START, end, seed=seed, timezone_name=TIMEZONE)

    conn.execute("DELETE FROM readings")
    conn.execute("DELETE FROM drivers")
    conn.execute("DELETE FROM meters")
    conn.execute("DELETE FROM facility")
    conn.execute("DELETE FROM meta")

    conn.execute(
        """
        INSERT INTO facility (
            id, code, name, campus, timezone, interval_minutes, utility_schedule,
            seed, simulated, history_start_utc, history_end_utc
        ) VALUES (1, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
        """,
        (
            FACILITY.code,
            FACILITY.name,
            FACILITY.campus,
            TIMEZONE,
            FACILITY.interval_minutes,
            FACILITY.utility_schedule,
            seed,
            result.history_start_utc.isoformat(),
            result.history_end_utc.isoformat(),
        ),
    )
    conn.executemany(
        """
        INSERT INTO meters (id, facility_id, name, area, kind, parent_id, description)
        VALUES (?, 1, ?, ?, ?, ?, ?)
        """,
        [
            (m.id, m.name, m.area, m.kind, m.parent_id, m.description)
            for m in FACILITY.meters
        ],
    )
    conn.executemany(
        "INSERT INTO readings (meter_id, ts_utc, demand_kw) VALUES (?, ?, ?)",
        list(result.readings.itertuples(index=False, name=None)),
    )
    conn.executemany(
        "INSERT INTO drivers (ts_utc, outdoor_temp_c, production_units, occupied) VALUES (?, ?, ?, ?)",
        list(result.drivers.itertuples(index=False, name=None)),
    )
    conn.execute("INSERT INTO meta (key, value) VALUES (?, ?)", ("seeded_at_utc", datetime.now(timezone.utc).isoformat()))
    conn.execute("INSERT INTO meta (key, value) VALUES (?, ?)", ("reading_count", str(len(result.readings))))
    conn.commit()
    summary = {
        "seed": seed,
        "meters": len(FACILITY.meters),
        "readings": int(len(result.readings)),
        "intervals": int(len(result.drivers)),
        "history_start_utc": result.history_start_utc.isoformat(),
        "history_end_utc": result.history_end_utc.isoformat(),
        "simulated": True,
    }
    conn.close()
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed the simulated East Campus energy database.")
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args()
    summary = seed_database(seed=args.seed)
    print(
        f"Seeded {summary['readings']} readings across {summary['meters']} meters "
        f"({summary['history_start_utc']} to {summary['history_end_utc']}), seed={summary['seed']}."
    )


if __name__ == "__main__":
    main()
