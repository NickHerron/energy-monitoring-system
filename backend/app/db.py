"""SQLite access. Queries are parameterized. Schema bootstrap is idempotent."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from app.config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS facility (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    code TEXT NOT NULL,
    name TEXT NOT NULL,
    campus TEXT NOT NULL,
    timezone TEXT NOT NULL,
    interval_minutes INTEGER NOT NULL,
    utility_schedule TEXT NOT NULL,
    seed INTEGER NOT NULL,
    simulated INTEGER NOT NULL DEFAULT 1,
    history_start_utc TEXT NOT NULL,
    history_end_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS meters (
    id TEXT PRIMARY KEY,
    facility_id INTEGER NOT NULL REFERENCES facility(id),
    name TEXT NOT NULL,
    area TEXT NOT NULL,
    kind TEXT NOT NULL,
    parent_id TEXT,
    description TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS readings (
    meter_id TEXT NOT NULL REFERENCES meters(id),
    ts_utc TEXT NOT NULL,
    demand_kw REAL NOT NULL CHECK (demand_kw >= 0),
    PRIMARY KEY (meter_id, ts_utc)
);

CREATE TABLE IF NOT EXISTS drivers (
    ts_utc TEXT PRIMARY KEY,
    outdoor_temp_c REAL NOT NULL,
    production_units REAL NOT NULL,
    occupied INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_readings_ts ON readings(ts_utc);
CREATE INDEX IF NOT EXISTS idx_readings_meter_ts ON readings(meter_id, ts_utc);
"""


def connect(db_path: Path | None = None) -> sqlite3.Connection:
    path = Path(db_path) if db_path is not None else DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.commit()
