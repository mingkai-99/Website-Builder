# PostgreSQL Migration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Run Tablefront on PostgreSQL while preserving the current SQLite records and uploaded files.

**Architecture:** Add a PostgreSQL connection path selected by `DATABASE_URL` or a Git-ignored local connection file, preserving the explicit SQLite path used by isolated tests and the migration source. Keep the production ASGI entry point separate from the app factory so importing tests does not connect to PostgreSQL. Convert SQLite-specific schema, date expressions, and generated-ID handling. Migrate rows once into an empty PostgreSQL database, verify counts, then configure the local launcher to use it.

**Tech Stack:** FastAPI, Psycopg 3, PostgreSQL 18, SQLite source database, PowerShell launcher.

**Spec:** The user requested PostgreSQL after confirming the current system uses SQLite. Preserve current site, user, session, and booking data; keep uploads in place.

## Global Constraints

- Do not put database passwords or data files in Git.
- Keep the original SQLite file intact as a rollback source.
- Do not switch the running app until migration and verification pass.

## Review Focus

- Existing site IDs and generated-ID sequences must remain aligned after migration.
- Existing password hashes must continue to authenticate.
- Published sites and bookings must remain visible after switching.
- Database errors must roll back transactions and close connections.
- Startup must fail clearly for an invalid PostgreSQL URL rather than silently using SQLite.

---

### Task 1: PostgreSQL connection and schema

**Files:** `database.py`, `app.py`, `requirements.txt`, `tests/test_database.py`

- [x] Write a failing test for PostgreSQL SQL compatibility and connection selection.
- [x] Run it and confirm failure due to missing PostgreSQL support.
- [x] Implement the connection, schema, SQL differences, and generated-ID handling.
- [x] Run focused and full tests.

### Task 2: Data migration

**Files:** `scripts/migrate_sqlite_to_postgres.py`, `tests/test_database.py`

- [x] Write a failing migration test for preserved rows and ID sequences.
- [x] Run it and confirm failure due to missing migration.
- [x] Implement a migration that requires an empty destination and verifies counts.
- [x] Run migration tests and verify the real local database after credentials are available.

### Task 3: Local switch and documentation

**Files:** `asgi.py`, `start-dev.ps1`, `README.md`, `tests/test_database_config.py`

- [x] Write a failing launch/configuration test.
- [x] Run it and confirm failure.
- [x] Configure the launcher to read a Git-ignored local connection setting and document setup and backup.
- [x] Verify the app against PostgreSQL, then run all tests and inspect Git status.
