from __future__ import annotations

from collections.abc import Iterator

from app.db import connect, init_schema


def get_conn() -> Iterator:
    conn = connect()
    init_schema(conn)
    try:
        yield conn
    finally:
        conn.close()
