"""Apply the ShopLite database schema (and optionally seed data) to Neon.

Neon best practice: schema changes and seeds run over the DIRECT connection
string (DATABASE_URL_UNPOOLED). The pooled URL goes through PgBouncer in
transaction mode, which does not preserve session state and can silently
break multi-statement scripts.

Usage (run from the project root):
    python db/migrate.py            apply schema.sql
    python db/migrate.py --seed     apply schema.sql then seed.sql
    python db/migrate.py --reset    drop all tables, then re-apply schema.sql
"""
import argparse
import os
import sys
from pathlib import Path

import psycopg
from dotenv import load_dotenv

DB_DIR = Path(__file__).resolve().parent
SCHEMA_FILE = DB_DIR / "schema.sql"
SEED_FILE = DB_DIR / "seed.sql"
# Load the project-root .env before reading DATABASE_URL_UNPOOLED. The call
# itself is what matters: an early draft imported load_dotenv but never
# called it, so the script exited with "DATABASE_URL_UNPOOLED is not set".
# The explicit path is only for clarity; plain load_dotenv() also finds it.
load_dotenv(DB_DIR.parent / ".env")

# Reverse dependency order so FK references never block the drop.
DROP_ORDER = ["revoked_tokens", "order_items", "orders", "cart_items", "products", "categories", "users"]


def get_direct_url() -> str:
    """Return the direct (unpooled) connection string, refusing pooled ones."""
    url = os.environ.get("DATABASE_URL_UNPOOLED", "")
    if not url:
        sys.exit("DATABASE_URL_UNPOOLED is not set. Copy .env.example to .env first.")
    if "-pooler" in url:
        sys.exit("Refusing to run schema changes over a pooled connection.")
    return url


def apply_sql_file(path: Path) -> None:
    """Execute every statement in a .sql file inside one transaction."""
    with psycopg.connect(get_direct_url()) as conn:
        conn.execute(path.read_text(encoding="utf-8"))
        conn.commit()
    print(f"applied {path.name}")


def reset_schema() -> None:
    with psycopg.connect(get_direct_url()) as conn:
        for table in DROP_ORDER:
            conn.execute(f"DROP TABLE IF EXISTS {table} CASCADE")
        conn.commit()
    print("dropped all tables")


def main() -> None:
    parser = argparse.ArgumentParser(description="Apply ShopLite schema/seed to Neon")
    parser.add_argument("--seed", action="store_true", help="also apply seed.sql")
    parser.add_argument("--reset", action="store_true", help="drop tables first")
    args = parser.parse_args()

    try:
        if args.reset:
            reset_schema()
        apply_sql_file(SCHEMA_FILE)
        if args.seed:
            apply_sql_file(SEED_FILE)
    except psycopg.Error as exc:
        sys.exit(f"database error: {exc}")


if __name__ == "__main__":
    main()
