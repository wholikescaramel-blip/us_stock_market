"""Thin Postgres helpers (Neon)."""
from __future__ import annotations

import json
from contextlib import contextmanager
from typing import Any, Iterator

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from .config import ROOT, settings

LOCK_ID = 4242_2026


def connect() -> psycopg.Connection:
    # Use Neon's direct endpoint, not the '-pooler' one: the run lock is a session-level
    # advisory lock, which a transaction pooler would hand to different sessions.
    url = settings.database_url.replace("-pooler.", ".")
    return psycopg.connect(url, row_factory=dict_row, autocommit=True, connect_timeout=30)


class DB:
    def __init__(self, conn: psycopg.Connection | None = None):
        self.conn = conn or connect()

    def close(self) -> None:
        self.conn.close()

    def all(self, sql: str, *params: Any) -> list[dict]:
        with self.conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchall() if cur.description else []

    def one(self, sql: str, *params: Any) -> dict | None:
        rows = self.all(sql, *params)
        return rows[0] if rows else None

    def val(self, sql: str, *params: Any) -> Any:
        row = self.one(sql, *params)
        return next(iter(row.values())) if row else None

    def run(self, sql: str, *params: Any) -> None:
        with self.conn.cursor() as cur:
            cur.execute(sql, params)

    def insert(self, table: str, row: dict, returning: str = "id") -> Any:
        cols = list(row)
        vals = [Jsonb(v) if isinstance(v, (dict,)) or (isinstance(v, list) and v and isinstance(v[0], dict)) else v
                for v in row.values()]
        sql = (f"insert into {table} ({', '.join(cols)}) values ({', '.join(['%s'] * len(cols))}) "
               f"returning {returning}")
        return self.val(sql, *vals)

    def update(self, table: str, row_id: Any, changes: dict, key: str = "id") -> None:
        if not changes:
            return
        sets = ", ".join(f"{c} = %s" for c in changes)
        vals = [Jsonb(v) if isinstance(v, dict) else v for v in changes.values()]
        self.run(f"update {table} set {sets} where {key} = %s", *vals, row_id)

    # key/value store
    def kv_get(self, key: str, default: Any = None) -> Any:
        v = self.val("select value from kv where key = %s", key)
        return default if v is None else v

    def kv_set(self, key: str, value: Any) -> None:
        self.run(
            "insert into kv (key, value, updated_at) values (%s, %s, now()) "
            "on conflict (key) do update set value = excluded.value, updated_at = now()",
            key, Jsonb(value),
        )

    @contextmanager
    def lock(self) -> Iterator[bool]:
        got = self.val("select pg_try_advisory_lock(%s)", LOCK_ID)
        try:
            yield bool(got)
        finally:
            if got:
                self.run("select pg_advisory_unlock(%s)", LOCK_ID)

    def migrate(self) -> None:
        self.run((ROOT / "db" / "schema.sql").read_text(encoding="utf-8"))


def jdump(v: Any) -> str:
    return json.dumps(v, default=str)
