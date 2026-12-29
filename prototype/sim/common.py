"""Shared setup for the simulator's processes: SQLite behaving like Postgres, and a Redis stand-in."""

import os
import sqlite3
import time
from datetime import UTC
from pathlib import Path

from sqlalchemy import DateTime, event
from sqlalchemy.engine import Engine
from sqlalchemy.types import TypeDecorator

from app import models  # noqa: F401  (registers the tables)
from app.core import cache
from app.core.db import Base

DATA = Path(__file__).parent / "data"
RUN = Path(os.environ.get("SIM_RUN_DIR", DATA / "run"))


class UTCDateTime(TypeDecorator):
    """SQLite drops time zones. Store UTC and hand back aware values, as Postgres does."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return value.astimezone(UTC).replace(tzinfo=None) if value and value.tzinfo else value

    def process_result_value(self, value, dialect):
        return value.replace(tzinfo=UTC) if value and not value.tzinfo else value


for table in Base.metadata.tables.values():
    for column in table.columns:
        if isinstance(column.type, DateTime):
            column.type = UTCDateTime()


@event.listens_for(Engine, "connect")
def _sqlite_pragmas(conn, _record):
    if isinstance(conn, sqlite3.Connection):
        for pragma in ("journal_mode=WAL", "busy_timeout=30000", "foreign_keys=ON"):
            conn.execute(f"PRAGMA {pragma}")


class SqliteCache:
    """The few Redis calls the app makes, shared by all processes through one SQLite file."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._run("create table if not exists kv (k text primary key, v text, exp real)")

    def _run(self, sql, args=()):
        conn = sqlite3.connect(self.path, timeout=10)
        try:
            with conn:
                return conn.execute(sql, args).fetchall()
        finally:
            conn.close()

    def _row(self, key):
        rows = self._run("select v, exp from kv where k=?", (key,))
        if not rows or (rows[0][1] and rows[0][1] < time.time()):
            return None
        return rows[0]

    def get(self, key):
        row = self._row(key)
        return row[0] if row else None

    def set(self, key, value, ex=None):
        value = value.decode() if isinstance(value, bytes) else str(value)
        self._run("replace into kv values (?,?,?)", (key, value, time.time() + ex if ex else None))

    def delete(self, *keys):
        for key in keys:
            self._run("delete from kv where k=?", (key,))

    def incr(self, key):
        row = self._row(key)
        n = int(row[0]) + 1 if row else 1
        self._run("replace into kv values (?,?,?)", (key, str(n), row[1] if row else None))
        return n

    def expire(self, key, seconds):
        self._run("update kv set exp=? where k=?", (time.time() + seconds, key))

    def ttl(self, key):
        row = self._row(key)
        return int(row[1] - time.time()) if row and row[1] else -1

    def ping(self):
        return True


def setup() -> None:
    import redis

    RUN.mkdir(parents=True, exist_ok=True)
    shared = SqliteCache(RUN / "cache.db")
    cache.set_backend(shared)
    redis.Redis.from_url = classmethod(lambda cls, *a, **k: shared)  # the health page pings directly
