"""Runtime configuration. Values come from the environment, never from committed secrets."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

DB_PATH = Path(os.getenv("ENERGY_DB_PATH", str(ROOT / "data" / "energy.db")))
if not DB_PATH.is_absolute():
    DB_PATH = ROOT / DB_PATH

TIMEZONE = os.getenv("ENERGY_TIMEZONE", "America/Chicago")
SEED = int(os.getenv("ENERGY_SEED", "20261223"))
HISTORY_START = os.getenv("ENERGY_HISTORY_START", "2026-08-01")
API_HOST = os.getenv("ENERGY_API_HOST", "127.0.0.1")
API_PORT = int(os.getenv("ENERGY_API_PORT", "8000"))
INTERVAL_MINUTES = 15
