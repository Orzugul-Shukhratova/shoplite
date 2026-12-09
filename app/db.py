"""PostgreSQL access layer.

The app talks to Neon Postgres (Lakebase Postgres) through psycopg 3 with a
connection pool. The pooled DATABASE_URL (hostname contains "-pooler") routes
through Neon's PgBouncer in transaction mode, which is the recommended
connection type for web application traffic. Schema migrations instead use
DATABASE_URL_UNPOOLED (direct connection) - see db/migrations notes.

Named prepared statements are disabled (prepare_threshold=None) because
transaction-mode pooling reuses server sessions across clients.
"""
import logging
import os
import threading

from flask import current_app
from psycopg import Connection
from psycopg_pool import ConnectionPool

_pool: ConnectionPool | None = None
_url: str | None = None
_pool_pid: int | None = None
_orphans: list = []  # pools inherited across a fork; kept referenced so they are never finalised
_lock = threading.Lock()


def _open_pool() -> None:
    global _pool, _pool_pid
    _pool = ConnectionPool(
        conninfo=_url,
        min_size=1,
        max_size=5,
        open=True,
        # connect_timeout turns a silent hang into a logged error within 10 s.
        kwargs={"prepare_threshold": None, "connect_timeout": 10},
    )
    _pool_pid = os.getpid()


def init_pool(database_url: str) -> ConnectionPool:
    """Create the global connection pool. Called once from create_app()."""
    global _url
    logging.basicConfig(level=logging.WARNING)  # show psycopg.pool connection errors in the logs
    _url = database_url
    _open_pool()
    return _pool


def close_pool():
    """Release all pooled connections (used by tests and shutdown)."""
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


def get_conn() -> Connection:
    """Borrow a connection from the pool (use as a context manager)."""
    if _pool is None:
        raise RuntimeError("Database pool not initialised")
    # Gunicorn can build the app in its parent process and then fork the
    # worker. The pool's background threads do not survive a fork, so the
    # inherited pool would never open a connection: build a fresh one here.
    if _pool_pid != os.getpid():
        with _lock:
            if _pool_pid != os.getpid():
                _orphans.append(_pool)
                _open_pool()
    return _pool.connection()


def check() -> bool:
    """Run a trivial query to prove end-to-end database connectivity."""
    with get_conn() as conn:
        row = conn.execute("SELECT 1").fetchone()
        return row is not None and row[0] == 1


# --- query helpers ---------------------------------------------------------
# Every helper takes %s placeholders and a params tuple: user input never
# travels inside the SQL string, so SQL injection has nothing to exploit.


def fetch_one(sql: str, params=()) -> dict | None:
    """Run a query returning at most one row, as a dict."""
    with get_conn() as conn:
        cur = conn.execute(sql, params)
        row = cur.fetchone()
        if row is None:
            return None
        return dict(zip([d.name for d in cur.description], row))


def fetch_all(sql: str, params=()) -> list[dict]:
    """Run a query returning all rows as dicts."""
    with get_conn() as conn:
        cur = conn.execute(sql, params)
        cols = [d.name for d in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]


def execute(sql: str, params=()) -> int:
    """Run a mutation (INSERT/UPDATE/DELETE); returns the affected row count."""
    with get_conn() as conn:
        cur = conn.execute(sql, params)
        conn.commit()
        return cur.rowcount


def insert_returning(sql: str, params=()) -> dict:
    """Run an INSERT ... RETURNING ... and return the new row as a dict."""
    with get_conn() as conn:
        cur = conn.execute(sql, params)
        row = cur.fetchone()
        conn.commit()
        return dict(zip([d.name for d in cur.description], row))
