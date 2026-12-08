"""One-time migration of SiteGenie data from SQLite to an empty PostgreSQL database."""

import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

from postgres_db import initialize_postgres


TABLE_COLUMNS = {
    "sites": ("id", "name", "slug", "published", "custom_domain", "content", "domain_active", "published_content", "template", "plan", "hosting_provider"),
    "users": ("id", "email", "password_hash", "role", "site_id"),
    "sessions": ("token_hash", "user_id", "expires_at"),
    "bookings": ("id", "site_id", "name", "email", "phone", "date", "time", "guests", "note", "status", "created_at"),
    "deploy_targets": ("site_id", "host", "ssh_user", "host_key", "configured_domain", "status", "last_release", "last_error", "last_deployed_at"),
    "cloudflare_projects": ("site_id", "account_id", "project_name", "subdomain"),
}


def utc_timestamp(value):
    if value is None:
        return None
    timestamp = datetime.fromisoformat(value)
    return timestamp if timestamp.tzinfo else timestamp.replace(tzinfo=timezone.utc)


def migrate_sqlite_to_postgres(sqlite_path, database_url):
    sqlite_path = Path(sqlite_path).resolve()
    if not sqlite_path.is_file():
        raise FileNotFoundError(sqlite_path)
    if not database_url:
        raise ValueError("DATABASE_URL is required")

    with sqlite3.connect(f"file:{sqlite_path.as_posix()}?mode=ro", uri=True) as source:
        source.row_factory = sqlite3.Row
        existing_tables = {row[0] for row in source.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        rows = {table: [dict(row) for row in source.execute(f"SELECT * FROM {table}")] if table in existing_tables else []
                for table in TABLE_COLUMNS}

    with psycopg.connect(database_url, row_factory=dict_row) as target:
        initialize_postgres(target)
        if any(target.execute(sql.SQL("SELECT 1 FROM {} LIMIT 1").format(sql.Identifier(table))).fetchone()
               for table in TABLE_COLUMNS):
            raise ValueError("PostgreSQL destination is not empty")

        for table, columns in TABLE_COLUMNS.items():
            query = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
                sql.Identifier(table),
                sql.SQL(", ").join(map(sql.Identifier, columns)),
                sql.SQL(", ").join(sql.Placeholder() for _ in columns),
            )
            for row in rows[table]:
                if table == "sites":
                    row.setdefault("domain_active", 0)
                    row.setdefault("template", "fnb")
                    row.setdefault("plan", "premium")
                    row.setdefault("hosting_provider", "sitegenie")
                    row.setdefault("published_content", row["content"] if row["published"] else None)
                if table == "sessions":
                    row["expires_at"] = utc_timestamp(row["expires_at"])
                if table == "bookings":
                    row["created_at"] = utc_timestamp(row["created_at"])
                if table == "deploy_targets":
                    row.setdefault("configured_domain", "")
                    row["last_deployed_at"] = utc_timestamp(row.get("last_deployed_at"))
                target.execute(query, tuple(row[column] for column in columns))

            if "id" in columns and rows[table]:
                target.execute("SELECT setval(pg_get_serial_sequence(%s, 'id'), %s, true)",
                               (table, max(row["id"] for row in rows[table])))

        counts = {table: target.execute(sql.SQL("SELECT count(*) AS count FROM {}").format(sql.Identifier(table))).fetchone()["count"]
                  for table in TABLE_COLUMNS}
        if any(counts[table] != len(rows[table]) for table in TABLE_COLUMNS):
            raise RuntimeError("Migration row counts do not match")
    return counts


if __name__ == "__main__":
    connection_url = os.getenv("DATABASE_URL")
    counts = migrate_sqlite_to_postgres(Path(__file__).resolve().parents[1] / "data" / "site.db", connection_url)
    print("Migrated:", ", ".join(f"{table}={count}" for table, count in counts.items()))
