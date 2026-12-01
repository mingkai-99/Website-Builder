import os
import subprocess
import sys

import pytest

from postgres_db import resolve_database_url


def test_local_postgres_url_is_used_and_environment_can_override_it(tmp_path, monkeypatch):
    config = tmp_path / "postgres-url.txt"
    config.write_text("postgresql://local/db\n", encoding="utf-8")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert resolve_database_url(config) == "postgresql://local/db"
    monkeypatch.setenv("DATABASE_URL", "postgresql://env/db")
    assert resolve_database_url(config) == "postgresql://env/db"


def test_empty_local_postgres_url_fails_clearly(tmp_path, monkeypatch):
    config = tmp_path / "postgres-url.txt"
    config.write_text("\n", encoding="utf-8")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    try:
        resolve_database_url(config)
    except ValueError as error:
        assert "postgres-url.txt" in str(error)
    else:
        raise AssertionError("Empty PostgreSQL setting was accepted")


def test_missing_postgres_configuration_fails_instead_of_using_sqlite(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(ValueError, match="PostgreSQL connection"):
        resolve_database_url(tmp_path / "missing-postgres-url.txt")


def test_explicit_sqlite_app_does_not_connect_to_configured_postgres(tmp_path):
    env = os.environ.copy()
    env["DATABASE_URL"] = "postgresql://unused@127.0.0.1:1/unavailable?connect_timeout=2"
    env["SQLITE_TEST_PATH"] = str(tmp_path / "isolated.db")
    result = subprocess.run(
        [sys.executable, "-c", "import os; from app import create_app; create_app(db_path=os.environ['SQLITE_TEST_PATH'])"],
        env=env, capture_output=True, text=True, timeout=20,
    )
    assert result.returncode == 0, result.stderr
