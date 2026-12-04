import os
import uuid
from datetime import date

import pytest
from fastapi.testclient import TestClient

psycopg = pytest.importorskip("psycopg")
from psycopg import sql

from app import create_app
from postgres_db import initialize_postgres
from scripts.provision_custom_domains import ProvisionError, activate_published_domain


def test_domain_worker_activates_only_matching_published_site(postgres_url):
    with psycopg.connect(postgres_url) as con:
        initialize_postgres(con)
        site_id = con.execute(
            "INSERT INTO sites(name,slug,plan,published,custom_domain,content) VALUES(%s,%s,%s,%s,%s,%s) RETURNING id",
            ("Kopi", "kopi", "premium", 1, "kopi.example.com", "{}"),
        ).fetchone()[0]
    request = {"site_id": site_id, "slug": "kopi", "domain": "kopi.example.com"}
    checked = []

    def visible_homepage(url):
        checked.append(url)
        with psycopg.connect(postgres_url) as check:
            return 200 if check.execute("SELECT domain_active FROM sites WHERE id=%s", (site_id,)).fetchone()[0] else 404

    activate_published_domain(request, {"database_url": postgres_url}, fetch=visible_homepage)
    assert checked == ["https://kopi.example.com/"]
    with psycopg.connect(postgres_url) as con:
        assert con.execute("SELECT domain_active FROM sites WHERE id=%s", (site_id,)).fetchone()[0] == 1
        con.execute("UPDATE sites SET domain_active=0 WHERE id=%s", (site_id,))
    with pytest.raises(ProvisionError, match="homepage"):
        activate_published_domain(request, {"database_url": postgres_url}, fetch=lambda _: 503)
    with psycopg.connect(postgres_url) as con:
        assert con.execute("SELECT domain_active FROM sites WHERE id=%s", (site_id,)).fetchone()[0] == 0
        con.execute("UPDATE sites SET custom_domain=%s WHERE id=%s", ("new.example.com", site_id))
    with pytest.raises(ProvisionError, match="changed"):
        activate_published_domain(request, {"database_url": postgres_url}, fetch=lambda _: 200)


@pytest.fixture
def postgres_url():
    admin_url = os.getenv("TEST_POSTGRES_ADMIN_URL")
    if not admin_url:
        pytest.skip("Set TEST_POSTGRES_ADMIN_URL to run PostgreSQL integration tests")
    name = "tablefront_test_" + uuid.uuid4().hex
    with psycopg.connect(admin_url, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        try:
            yield admin_url.rsplit("/", 1)[0] + "/" + name
        finally:
            admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))


def test_postgresql_handles_login_client_publish_and_enquiry(postgres_url, tmp_path, monkeypatch):
    monkeypatch.setenv("ADMIN_EMAIL", "admin@example.com")
    monkeypatch.setenv("ADMIN_PASSWORD", "AdminPass123!")
    monkeypatch.delenv("TABLEFRONT_DEMO_ACCOUNTS", raising=False)
    app = create_app(db_path=tmp_path / "unused.db", upload_dir=tmp_path / "uploads", database_url=postgres_url)
    with TestClient(app) as client:
        assert client.post("/api/login", json={"email": "admin@example.com", "password": "AdminPass123!"}).status_code == 200
        created = client.post("/api/admin/clients", json={"name": "Kopi", "slug": "kopi", "email": "owner@test.com", "password": "OwnerPass123!", "plan": "premium"})
        assert created.status_code == 201, created.text
        client.post("/api/logout")
        assert client.post("/api/login", json={"email": "owner@test.com", "password": "OwnerPass123!"}).status_code == 200
        assert client.put("/api/client/site", json={"booking_enabled": True, "booking_notice_days": 2}).status_code == 200
        assert client.post("/api/client/publish").status_code == 200
        client.post("/api/logout")
        enquiry = {"name": "Amira", "email": "amira@test.com", "phone": "+60123456789", "date": date.today().isoformat(), "time": "19:00", "guests": 2}
        response = client.post("/api/public/kopi/bookings", json=enquiry)
        assert response.status_code == 201, response.text
        assert response.json()["status"] == "pending"
    assert not (tmp_path / "unused.db").exists()
    with psycopg.connect(postgres_url) as con:
        assert con.execute("SELECT count(*) FROM sites").fetchone()[0] == 1
        assert con.execute("SELECT count(*) FROM bookings").fetchone()[0] == 1


def test_migration_preserves_existing_site_login_booking_and_id_sequence(postgres_url, tmp_path, monkeypatch):
    from scripts.migrate_sqlite_to_postgres import migrate_sqlite_to_postgres

    monkeypatch.setenv("ADMIN_EMAIL", "admin@example.com")
    monkeypatch.setenv("ADMIN_PASSWORD", "AdminPass123!")
    monkeypatch.delenv("TABLEFRONT_DEMO_ACCOUNTS", raising=False)
    sqlite_path = tmp_path / "site.db"
    uploads = tmp_path / "uploads"
    with TestClient(create_app(db_path=sqlite_path, upload_dir=uploads)) as client:
        assert client.post("/api/login", json={"email": "admin@example.com", "password": "AdminPass123!"}).status_code == 200
        created = client.post("/api/admin/clients", json={"name": "Kopi", "slug": "kopi", "email": "owner@test.com", "password": "OwnerPass123!", "plan": "premium"})
        assert created.status_code == 201
        old_site_id = created.json()["id"]
        client.post("/api/logout")
        assert client.post("/api/login", json={"email": "owner@test.com", "password": "OwnerPass123!"}).status_code == 200
        assert client.put("/api/client/site", json={"booking_enabled": True}).status_code == 200
        assert client.post("/api/client/publish").status_code == 200
        client.post("/api/logout")
        enquiry = {"name": "Amira", "email": "amira@test.com", "phone": "+60123456789", "date": date.today().isoformat(), "time": "19:00", "guests": 2}
        assert client.post("/api/public/kopi/bookings", json=enquiry).status_code == 201

    counts = migrate_sqlite_to_postgres(sqlite_path, postgres_url)
    assert counts["sites"] == 1
    assert counts["bookings"] == 1
    with TestClient(create_app(db_path=sqlite_path, upload_dir=uploads, database_url=postgres_url)) as client:
        assert client.get("/s/kopi").status_code == 200
        assert client.post("/api/login", json={"email": "owner@test.com", "password": "OwnerPass123!"}).status_code == 200
        bookings = client.get("/api/client/bookings").json()
        assert len(bookings) == 1
        assert bookings[0]["name"] == "Amira"
        client.post("/api/logout")
        assert client.post("/api/login", json={"email": "admin@example.com", "password": "AdminPass123!"}).status_code == 200
        new_client = client.post("/api/admin/clients", json={"name": "New", "slug": "new", "email": "new@test.com", "password": "OwnerPass123!", "plan": "premium"})
        assert new_client.status_code == 201, new_client.text
        assert new_client.json()["id"] > old_site_id
    with pytest.raises(ValueError, match="not empty"):
        migrate_sqlite_to_postgres(sqlite_path, postgres_url)
