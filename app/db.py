"""Tiny database adapter.

Two backends behind one interface so the app runs with zero setup locally
and on serverless hosting in production:

* ``SqliteDB``  - stdlib ``sqlite3`` against a local file (default for dev/tests).
* ``TursoDB``   - Turso / libSQL over its HTTP "pipeline" API (used on Vercel,
                  where the filesystem is ephemeral). No native driver needed.

Both expose ``execute(sql, params) -> Result``. SQL is plain SQLite dialect.
"""

from __future__ import annotations

import os
import sqlite3
import threading
from dataclasses import dataclass, field
from typing import Any, Sequence

import httpx


@dataclass
class Result:
    rows: list[dict[str, Any]] = field(default_factory=list)
    rowcount: int = 0


class SqliteDB:
    def __init__(self, path: str):
        self.path = path
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")

    def execute(self, sql: str, params: Sequence[Any] = ()) -> Result:
        with self._lock:
            cur = self._conn.execute(sql, tuple(params))
            rows = [dict(r) for r in cur.fetchall()]
            self._conn.commit()
            return Result(rows=rows, rowcount=cur.rowcount)


def _encode_arg(value: Any) -> dict[str, Any]:
    if value is None:
        return {"type": "null"}
    if isinstance(value, bool):
        return {"type": "integer", "value": str(int(value))}
    if isinstance(value, int):
        return {"type": "integer", "value": str(value)}
    if isinstance(value, float):
        return {"type": "float", "value": value}
    return {"type": "text", "value": str(value)}


def _decode_value(cell: dict[str, Any]) -> Any:
    kind = cell.get("type")
    if kind == "null":
        return None
    if kind == "integer":
        return int(cell["value"])
    if kind == "float":
        return float(cell["value"])
    return cell.get("value")


class TursoDB:
    """Minimal client for the libSQL remote protocol (Hrana over HTTP, v2)."""

    def __init__(self, url: str, token: str | None, client: httpx.Client | None = None):
        if url.startswith("libsql://"):
            url = "https://" + url[len("libsql://"):]
        self.url = url.rstrip("/") + "/v2/pipeline"
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        self._client = client or httpx.Client(timeout=15.0)
        self._headers = headers

    def execute(self, sql: str, params: Sequence[Any] = ()) -> Result:
        body = {
            "requests": [
                {"type": "execute", "stmt": {"sql": sql, "args": [_encode_arg(p) for p in params]}},
                {"type": "close"},
            ]
        }
        resp = self._client.post(self.url, json=body, headers=self._headers)
        resp.raise_for_status()
        first = resp.json()["results"][0]
        if first.get("type") == "error":
            raise RuntimeError(f"Turso error: {first['error'].get('message')}")
        result = first["response"]["result"]
        cols = [c["name"] for c in result["cols"]]
        rows = [{c: _decode_value(v) for c, v in zip(cols, row)} for row in result["rows"]]
        return Result(rows=rows, rowcount=result.get("affected_row_count", 0))


def connect_from_env():
    url = os.environ.get("TURSO_DATABASE_URL")
    if url:
        return TursoDB(url, os.environ.get("TURSO_AUTH_TOKEN"))
    default = "/tmp/ajaia-docs.db" if os.environ.get("VERCEL") else "data/ajaia-docs.db"
    path = os.environ.get("DATABASE_PATH", default)
    if os.path.dirname(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
    return SqliteDB(path)
