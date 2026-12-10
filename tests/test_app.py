import json
import json
import os
import sqlite3
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError
from datetime import date, timedelta
from pathlib import Path
from threading import Event

import pytest
from fastapi.testclient import TestClient

from app import create_app
from scripts.provision_custom_domains import ProvisionError, process_request_file


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ADMIN_EMAIL", "admin@example.com")
    monkeypatch.setenv("ADMIN_PASSWORD", "AdminPass123!")
    app = create_app(tmp_path / "site.db", tmp_path / "uploads")
    with TestClient(app) as test_client:
        yield test_client


def login(client, email, password):
    return client.post("/api/login", json={"email": email, "password": password})


def make_client(client, name="Kopi & Co", slug="kopi", email="owner@kopi.test", password="OwnerPass123!", plan="premium", ready=True):
    assert login(client, "admin@example.com", "AdminPass123!").status_code == 200
    response = client.post("/api/admin/clients", json={"name": name, "slug": slug, "email": email, "password": password, "plan": plan})
    assert response.status_code == 201, response.text
    client.post("/api/logout")
    if ready:
        assert login(client, email, password).status_code == 200
        progress = {step: True for step in client.get("/api/client/site").json()["template_progress"]}
        assert client.put("/api/client/site", json={"template_progress": progress, "info_saved": True}).status_code == 200
        client.post("/api/logout")
    return response.json()


def test_portal_uses_pagearc_icon_and_name(client):
    login_page = client.get("/login").text
    assert "Sign in · webaas" in login_page
    assert 'src="/static/webaas-mark.svg" alt="webaas logo"' in login_page
    assert client.get("/static/webaas-mark.svg").status_code == 200
    login(client, "admin@example.com", "AdminPass123!")
    admin_page = client.get("/admin").text
    assert "Admin · webaas" in admin_page
    assert 'src="/static/webaas-mark.svg"' in admin_page


def test_admin_assigns_one_external_host_per_client(client):
    login(client, "admin@example.com", "AdminPass123!")
    payload = {"name": "Cloud Trial", "slug": "cloud-trial", "email": "cloud@test.com", "password": "OwnerPass123!", "plan": "premium"}
    missing = client.post("/api/admin/clients", json=payload)
    assert missing.status_code == 201  # existing API clients retain the SiteGenie default
    cloud = client.post("/api/admin/clients", json={**payload, "name": "Cloud", "slug": "cloud", "email": "c@test.com", "hosting_provider": "cloudflare"})
    hostinger = client.post("/api/admin/clients", json={**payload, "name": "Hostinger", "slug": "hostinger", "email": "h@test.com", "hosting_provider": "hostinger"})
    assert cloud.status_code == hostinger.status_code == 201
    assert cloud.json()["hosting_provider"] == "cloudflare"
    assert hostinger.json()["hosting_provider"] == "hostinger"
    rows = {row["slug"]: row for row in client.get("/api/admin/clients").json()}
    assert rows["cloud"]["hosting_provider"] == "cloudflare"
    assert rows["hostinger"]["hosting_provider"] == "hostinger"
    assert client.post("/api/admin/clients", json={**payload, "slug": "bad-host", "email": "bad@test.com", "hosting_provider": "unknown"}).status_code == 400
    page = client.get("/admin").text
    assert 'name="hosting_provider"' in page
    assert 'value="cloudflare"' in page and 'value="hostinger"' in page


def test_external_host_publish_reports_missing_configuration(client):
    login(client, "admin@example.com", "AdminPass123!")
    created = client.post("/api/admin/clients", json={"name": "Cloud", "slug": "cloud", "email": "cloud@test.com", "password": "OwnerPass123!", "plan": "premium", "hosting_provider": "cloudflare"})
    assert created.status_code == 201
    client.post("/api/logout")
    login(client, "cloud@test.com", "OwnerPass123!")
    progress = {step: True for step in client.get("/api/client/site").json()["template_progress"]}
    assert client.put("/api/client/site", json={"template_progress": progress, "info_saved": True}).status_code == 200
    assert client.post("/api/client/publish").status_code == 200
    import time
    for _ in range(100):
        status = client.get("/api/client/publish-status").json()
        if status["state"] == "failed":
            break
        time.sleep(0.02)
    assert status["host"] == "Cloudflare"
    assert status["state"] == "failed"
    assert "not configured" in status["error"]
    client.post("/api/logout")
    login(client, "admin@example.com", "AdminPass123!")
    row = next(item for item in client.get("/api/admin/clients").json() if item["id"] == created.json()["id"])
    assert row["publish_state"] == "failed"


@pytest.mark.parametrize("plan", ["basic", "premium"])
def test_cloudflare_publish_and_custom_domain_activation(client, tmp_path, plan):
    from hosting import CloudflarePagesHosting, DeployResult
    provider = CloudflarePagesHosting("account", "token", {"cloud": "cloud-test"})
    releases = []
    provider.deploy = lambda slug, path: releases.append((slug, Path(path))) or DeployResult(True)
    provider.attach_domain = lambda slug, domain: DeployResult(True)
    provider.domain_status = lambda slug, domain: "active"
    client.app.state.external_hosting["cloudflare"] = provider
    login(client, "admin@example.com", "AdminPass123!")
    created = client.post("/api/admin/clients", json={"name": "Cloud", "slug": "cloud", "email": "cloud@test.com", "password": "OwnerPass123!", "plan": plan, "hosting_provider": "cloudflare"}).json()
    client.post("/api/logout")
    login(client, "cloud@test.com", "OwnerPass123!")
    progress = {step: True for step in client.get("/api/client/site").json()["template_progress"]}
    assert client.put("/api/client/site", json={"template_progress": progress, "info_saved": True, "custom_domain": "www.example.com"}).status_code == 200
    assert 'data-cname-target="cloud-test.pages.dev"' in client.get("/builder").text
    assert client.post("/api/client/publish").status_code == 200
    status = wait_for_publish(client)
    assert status["state"] == "live" and status["hosting_url"] == "https://cloud-test.pages.dev"
    assert releases and releases[0][0] == "cloud"
    assert 'window.SITE_API_BASE=""' in (releases[0][1] / "index.html").read_text(encoding="utf-8")
    client.post("/api/logout")
    login(client, "admin@example.com", "AdminPass123!")
    assert client.post(f"/api/admin/clients/{created['id']}/domain/activate").json()["state"] in ("queued", "active")
    assert client.get(f"/api/admin/clients/{created['id']}/domain/status").json()["state"] == "active"
    row = next(row for row in client.get("/api/admin/clients").json() if row["id"] == created["id"])
    assert row["domain_active"] == 1


def test_cloudflare_enquiry_needs_whatsapp_before_publish(client):
    login(client, "admin@example.com", "AdminPass123!")
    client.post("/api/admin/clients", json={"name": "Cloud", "slug": "cloud", "email": "cloud@test.com", "password": "OwnerPass123!", "plan": "premium", "hosting_provider": "cloudflare"})
    client.post("/api/logout")
    login(client, "cloud@test.com", "OwnerPass123!")
    progress = {step: True for step in client.get("/api/client/site").json()["template_progress"]}
    assert client.put("/api/client/site", json={"template_progress": progress, "info_saved": True, "booking_enabled": True}).status_code == 200
    response = client.post("/api/client/publish")
    assert response.status_code == 400
    assert "WhatsApp" in response.json()["detail"]


def test_builder_guides_menu_and_publishing(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    builder = client.get("/builder")
    assert builder.status_code == 200
    page = builder.text
    assert '<title>Site builder · webaas</title>' in page
    assert '<img class="brand-mark small" src="/static/webaas-mark.svg" alt="">webaas' in page
    assert 'id="menu-layout-settings" class="panel subpanel inline-option-settings" hidden' in page
    assert 'id="publish-review"' in page
    assert 'id="live-site-link"' in page
    assert 'id="reset-draft"' in page
    assert 'data-template-panel="hero"' in page
    assert 'data-template-panel="about-style"' in page
    assert 'data-template-panel="promotion-style"' in page
    assert 'data-template-panel="style"' in page
    assert 'data-stage="domain"' not in page
    assert 'data-stage="publish" type="button"><span>3</span> URL &amp; website status</button>' in page
    assert page.index('id="panel-settings"') < page.index('id="panel-publish"')


def test_builder_shows_configured_dns_destination(client, monkeypatch):
    monkeypatch.setenv("SITEGENIE_PUBLIC_IPV4", "203.0.113.24")
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    page = client.get("/builder").text
    assert 'id="panel-settings"' in page
    assert 'data-dns-ipv4="203.0.113.24"' in page
    assert 'id="dns-record"' in page
    assert 'id="copy-dns-record"' in page
    assert 'id="dns-host-hint"' in page
    assert 'TTL' in page[page.index('id="dns-record"'):page.index('id="dns-unavailable"')]


def test_builder_with_no_dns_destination_does_not_guess(client, monkeypatch):
    monkeypatch.delenv("SITEGENIE_PUBLIC_IPV4", raising=False)
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    page = client.get("/builder").text
    assert 'data-dns-ipv4=""' in page
    assert 'id="dns-unavailable"' in page
    assert 'Ask your webaas admin for the address your domain provider should use.' in page


def test_builder_rejects_invalid_dns_destination(client, monkeypatch):
    monkeypatch.setenv("SITEGENIE_PUBLIC_IPV4", "not-an-address")
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    page = client.get("/builder").text
    assert 'data-dns-ipv4=""' in page
    assert 'not-an-address' not in page


def test_admin_creates_client_and_client_can_login(client):
    assert login(client, "admin@example.com", "wrong").status_code == 401
    created = make_client(client)
    assert created["slug"] == "kopi"
    assert login(client, "owner@kopi.test", "OwnerPass123!").status_code == 200
    assert client.get("/api/client/site").json()["name"] == "Kopi & Co"


def test_admin_edits_client_account_and_optional_password(client):
    created = make_client(client)
    assert login(client, "admin@example.com", "AdminPass123!").status_code == 200
    response = client.patch(f"/api/admin/clients/{created['id']}", json={
        "name": "Kopi House", "email": "newowner@kopi.test", "password": "NewOwnerPass123!",
    })
    assert response.status_code == 200, response.text
    assert response.json()["name"] == "Kopi House"
    assert response.json()["email"] == "newowner@kopi.test"
    row = client.get("/api/admin/clients").json()[0]
    assert (row["name"], row["owner_email"], row["slug"], row["plan"]) == ("Kopi House", "newowner@kopi.test", "kopi", "premium")
    client.post("/api/logout")
    assert login(client, "owner@kopi.test", "OwnerPass123!").status_code == 401
    assert login(client, "newowner@kopi.test", "OwnerPass123!").status_code == 401
    assert login(client, "newowner@kopi.test", "NewOwnerPass123!").status_code == 200


def test_admin_can_upgrade_plan_to_premium(client):
    created = make_client(client, plan="basic")
    assert login(client, "admin@example.com", "AdminPass123!").status_code == 200
    response = client.patch(f"/api/admin/clients/{created['id']}", json={
        "name": "Kopi & Co", "email": "owner@kopi.test", "password": "", "plan": "premium",
    })
    assert response.status_code == 200, response.text
    assert response.json()["plan"] == "premium"
    row = client.get("/api/admin/clients").json()[0]
    assert row["plan"] == "premium"
    client.post("/api/logout")
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.put("/api/client/site", json={"theme": "custom"}).status_code == 200


def test_admin_downgrade_to_basic_clears_premium_settings(client):
    created = make_client(client, plan="premium")
    login(client, "owner@kopi.test", "OwnerPass123!")
    premium_content = {
        "about_count": "multiple", "about_sections": [{"title": "Team", "description": "People", "layout": "split", "media": "photo", "image_url": "", "video_url": ""}],
        "theme": "custom", "promotion_enabled": True,
        "promotions": [{"title": "Promo", "description": "d", "image_url": "", "button_label": "", "button_url": "",
                         "starts_on": "", "ends_on": ""}],
        "booking_enabled": True, "booking_whatsapp": "60123456789", "booking_notice_days": 2,
        "career_enabled": True, "careers": [{"title": "Cook", "description": "d", "contact": "hr@biz.test"}],
        "custom_domain": "kopi.example.com", "hero_layout": "full", "hero_media": "photo",
    }
    assert client.put("/api/client/site", json=premium_content).status_code == 200
    client.post("/api/logout")
    assert login(client, "admin@example.com", "AdminPass123!").status_code == 200

    response = client.patch(f"/api/admin/clients/{created['id']}", json={
        "name": "Kopi & Co", "email": "owner@kopi.test", "password": "", "plan": "basic",
    })
    assert response.status_code == 200, response.text
    assert response.json()["plan"] == "basic"
    row = client.get("/api/admin/clients").json()[0]
    assert row["plan"] == "basic"

    client.post("/api/logout")
    login(client, "owner@kopi.test", "OwnerPass123!")
    downgraded = client.get("/api/client/site").json()
    assert downgraded["theme"] == "warm"
    assert downgraded["promotion_enabled"] is False and downgraded["promotions"] == []
    assert downgraded["booking_enabled"] is False and downgraded["booking_whatsapp"] == ""
    assert downgraded["career_enabled"] is False and downgraded["careers"] == []
    assert downgraded["custom_domain"] == "kopi.example.com"
    assert downgraded["about_count"] == "one"
    assert downgraded["about_sections"] == []
    # the downgraded site still saves and previews without Premium fields re-submitted
    assert client.put("/api/client/site", json={"hero_layout": "split"}).status_code == 200
    assert client.put("/api/client/site", json={"theme": "custom"}).status_code == 403


def test_admin_edit_client_rejects_unknown_plan(client):
    created = make_client(client)
    assert login(client, "admin@example.com", "AdminPass123!").status_code == 200
    assert client.patch(f"/api/admin/clients/{created['id']}", json={
        "name": "Kopi & Co", "email": "owner@kopi.test", "password": "", "plan": "enterprise",
    }).status_code == 400


def test_admin_blank_password_keeps_existing_login_and_duplicate_email_rolls_back(client):
    first = make_client(client)
    make_client(client, name="Other", slug="other", email="other@test.com")
    assert login(client, "admin@example.com", "AdminPass123!").status_code == 200
    duplicate = client.patch(f"/api/admin/clients/{first['id']}", json={
        "name": "Changed name", "email": "other@test.com", "password": "",
    })
    assert duplicate.status_code == 409
    unchanged = next(item for item in client.get("/api/admin/clients").json() if item["id"] == first["id"])
    assert (unchanged["name"], unchanged["owner_email"]) == ("Kopi & Co", "owner@kopi.test")
    assert client.patch(f"/api/admin/clients/{first['id']}", json={
        "name": "Kopi Updated", "email": "updated@kopi.test", "password": "",
    }).status_code == 200
    row = next(item for item in client.get("/api/admin/clients").json() if item["id"] == first["id"])
    assert row["name"] == "Kopi Updated"
    assert row["owner_email"] == "updated@kopi.test"
    client.post("/api/logout")
    assert login(client, "updated@kopi.test", "OwnerPass123!").status_code == 200


def test_only_admin_can_edit_a_client(client):
    created = make_client(client)
    payload = {"name": "Changed", "email": "changed@kopi.test", "password": ""}
    assert client.patch(f"/api/admin/clients/{created['id']}", json=payload).status_code == 403
    assert login(client, "owner@kopi.test", "OwnerPass123!").status_code == 200
    assert client.patch(f"/api/admin/clients/{created['id']}", json=payload).status_code == 403
    client.post("/api/logout")
    assert login(client, "admin@example.com", "AdminPass123!").status_code == 200
    assert client.patch("/api/admin/clients/999999", json=payload).status_code == 404
    assert client.patch(f"/api/admin/clients/{created['id']}", json={"name": "  ", "email": "changed@kopi.test"}).status_code == 400
    assert client.patch(f"/api/admin/clients/{created['id']}", json={"name": "Changed", "email": "invalid", "password": ""}).status_code == 400
    assert client.patch(f"/api/admin/clients/{created['id']}", json={"name": "Changed", "email": "changed@kopi.test", "password": "short"}).status_code == 400


def test_admin_assigns_basic_or_premium_plan(client):
    created = make_client(client, plan="basic")
    assert created["plan"] == "basic"
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.get("/api/client/site").json()["plan"] == "basic"
    client.post("/api/logout")
    login(client, "admin@example.com", "AdminPass123!")
    assert '<select name="plan" required>' in client.get("/admin").text
    assert client.get("/api/admin/clients").json()[0]["plan"] == "basic"
    invalid = client.post("/api/admin/clients", json={"name": "Other", "slug": "other", "email": "other@test.com", "password": "OwnerPass123!", "plan": "enterprise"})
    assert invalid.status_code == 400


def test_basic_plan_can_save_core_sections_but_rejects_premium_features(client):
    make_client(client, plan="basic")
    login(client, "owner@kopi.test", "OwnerPass123!")
    allowed = {"theme": "modern", "hero_layout": "split", "about_enabled": True, "menu_style": "category", "location_style": "list", "footer_style": "visit"}
    assert client.put("/api/client/site", json=allowed).status_code == 200
    assert client.post("/api/client/preview", json=allowed).status_code == 200
    for blocked in ({"theme": "custom"}, {"promotion_enabled": True}, {"booking_enabled": True}, {"career_enabled": True}):
        assert client.put("/api/client/site", json=blocked).status_code == 403
        assert client.post("/api/client/preview", json=blocked).status_code == 403
    saved = client.get("/api/client/site").json()
    assert saved["theme"] == "modern"
    assert saved["booking_enabled"] is False
    assert client.post("/api/client/publish").status_code == 200
    assert client.get("/api/client/bookings").status_code == 403


def test_basic_menu_allows_dishes_or_uploaded_pages(client):
    make_client(client, plan="basic")
    login(client, "owner@kopi.test", "OwnerPass123!")
    initial = client.get("/api/client/site").json()
    assert initial["menu_source"] == "items"
    assert initial["menu_source_selected"] is False
    page = client.get("/builder").text
    assert 'name="menu-source" value="upload"' in page
    assert 'id="menu-layout-choices" class="style-grid"' in page
    assert 'id="menu-upload-editor" class="panel" hidden' in page
    dish = {"name": "Noodles", "description": "Spicy", "price": "RM 12", "category": "Mains"}
    assert client.put("/api/client/site", json={"menu_source": "items", "menu_style": "category", "menu": [dish]}).status_code == 200
    assert client.post("/api/client/preview", json={"menu_source": "items", "menu_style": "category", "menu": [dish]}).status_code == 200
    uploaded = {"menu_source": "upload", "menu_source_selected": True, "menu_style": "flip", "menu_orientation": "portrait", "menu_pages": ["/uploads/1/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.png"]}
    assert client.put("/api/client/site", json=uploaded).status_code == 200
    assert client.post("/api/client/preview", json=uploaded).status_code == 200
    assert client.post("/api/client/menu-pdf", files={"file": ("menu.pdf", b"not a PDF", "application/pdf")}).status_code == 400
    assert client.post("/api/client/publish").status_code == 200
    assert 'class="uploaded-menu-book' in client.get("/s/kopi").text


def test_basic_account_keeps_existing_upload_settings(client, tmp_path):
    make_client(client, plan="basic")
    with sqlite3.connect(tmp_path / "site.db") as con:
        row = con.execute("SELECT content FROM sites WHERE slug='kopi'").fetchone()
        content = json.loads(row[0])
        content.update(menu_source="upload", menu_source_selected=True, menu_style="flip", menu_orientation="portrait", menu_pages=["/uploads/1/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.png"])
        con.execute("UPDATE sites SET content=? WHERE slug='kopi'", (json.dumps(content),))
    login(client, "owner@kopi.test", "OwnerPass123!")
    draft = client.get("/api/client/site").json()
    assert (draft["menu_source"], draft["menu_style"], draft["menu_pages"], draft["menu_orientation"]) == ("upload", "flip", ["/uploads/1/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.png"], "portrait")
    assert client.put("/api/client/site", json={"description": "Fresh dishes"}).status_code == 200
    saved = client.get("/api/client/site").json()
    assert saved["menu_source"] == "upload"
    assert saved["menu_pages"] == ["/uploads/1/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.png"]


def test_existing_site_without_plan_migrates_to_premium(tmp_path, monkeypatch):
    monkeypatch.setenv("ADMIN_EMAIL", "admin@example.com")
    monkeypatch.setenv("ADMIN_PASSWORD", "AdminPass123!")
    db = tmp_path / "site.db"
    with sqlite3.connect(db) as con:
        con.execute("CREATE TABLE sites (id INTEGER PRIMARY KEY, name TEXT NOT NULL, slug TEXT NOT NULL UNIQUE, published INTEGER NOT NULL DEFAULT 0, custom_domain TEXT UNIQUE, content TEXT NOT NULL, domain_active INTEGER NOT NULL DEFAULT 0, template TEXT NOT NULL DEFAULT 'fnb', published_content TEXT)")
        con.execute("INSERT INTO sites(name, slug, content) VALUES(?,?,?)", ("Old Cafe", "old-cafe", json.dumps({"theme": "custom"})))
    app = create_app(db, tmp_path / "uploads")
    with TestClient(app):
        pass
    with sqlite3.connect(db) as con:
        assert con.execute("SELECT plan FROM sites WHERE slug='old-cafe'").fetchone()[0] == "premium"


def test_basic_builder_has_no_premium_controls(client):
    make_client(client, plan="basic")
    login(client, "owner@kopi.test", "OwnerPass123!")
    page = client.get("/builder").text
    assert 'data-panel="header">1. Header layout<' in page
    assert 'data-panel="hero">2. Main<' in page
    assert 'data-panel="theme">7. Theme<' in page
    assert 'data-panel="promotion-style"' not in page
    assert 'data-panel="booking-style"' not in page
    assert 'data-panel="career-style"' not in page
    assert 'data-theme="custom" type="button" hidden' in page
    assert 'data-stage="domain"' not in page
    assert 'data-stage="publish" type="button"><span>3</span> URL &amp; website status</button>' in page
    assert 'data-stage="bookings"' not in page


def test_duplicate_slug_and_domain_are_rejected(client):
    make_client(client)
    assert login(client, "admin@example.com", "AdminPass123!").status_code == 200
    response = client.post("/api/admin/clients", json={"name": "Other", "slug": "kopi", "email": "other@test.com", "password": "OwnerPass123!"})
    assert response.status_code == 400


def test_client_saves_site_and_publishes(client):
    make_client(client)
    assert client.get("/s/kopi").status_code == 404
    login(client, "owner@kopi.test", "OwnerPass123!")
    response = client.put("/api/client/site", json={
        "description": "Fresh local food", "phone": "+60123456789", "menu_style": "category",
        "show_photos": True, "grid_columns": 3, "booking_enabled": True,
        "locations": [{"name": "Main Branch", "address": "12 Jalan Example", "hours": "Daily 9-9"}],
        "menu": [{"name": "Nasi Lemak", "description": "Coconut rice", "price": "RM 16", "category": "Mains"}],
    })
    assert response.status_code == 200, response.text
    assert client.post("/api/client/publish").status_code == 200
    page = client.get("/s/kopi")
    assert page.status_code == 200
    assert "Nasi Lemak" in page.text
    assert "12 Jalan Example" in page.text


def test_reset_site_restores_all_draft_defaults_without_changing_live_site(client, tmp_path):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    changed = {
        "business_name": "Changed Cafe", "description": "Our story", "theme": "modern",
        "booking_enabled": True, "custom_domain": "kopi.example.com",
        "menu": [{"name": "Noodles", "description": "Spicy", "price": "RM 12", "category": "Mains"}],
    }
    assert client.put("/api/client/site", json=changed).status_code == 200
    assert client.post("/api/client/publish").status_code == 200
    live_before = client.get("/s/kopi").text
    with sqlite3.connect(tmp_path / "site.db") as con:
        before = con.execute("SELECT published_content, custom_domain, published FROM sites WHERE slug='kopi'").fetchone()

    response = client.post("/api/client/site/reset")

    assert response.status_code == 200
    draft = client.get("/api/client/site").json()
    assert draft["business_name"] == ""
    assert draft["description"] == ""
    assert draft["theme"] == "warm"
    assert draft["booking_enabled"] is False
    assert draft["custom_domain"] == ""
    assert draft["menu"] == []
    assert draft["published"] is True
    assert client.get("/s/kopi").text == live_before
    with sqlite3.connect(tmp_path / "site.db") as con:
        after = con.execute("SELECT published_content, custom_domain, published FROM sites WHERE slug='kopi'").fetchone()
    assert after == before


def test_site_defaults_returns_blank_template_without_saving(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.put("/api/client/site", json={"business_name": "Changed Cafe"}).status_code == 200

    blank = client.get("/api/client/site/defaults")

    assert blank.status_code == 200
    assert blank.json()["business_name"] == ""
    assert client.get("/api/client/site").json()["business_name"] == "Changed Cafe"


def test_site_defaults_requires_client_login(client):
    make_client(client)
    assert client.get("/api/client/site/defaults").status_code == 403


def test_reset_site_requires_client_login(client):
    make_client(client)
    assert client.post("/api/client/site/reset").status_code == 403
    assert login(client, "admin@example.com", "AdminPass123!").status_code == 200
    assert client.post("/api/client/site/reset").status_code == 403


def test_uploaded_menu_pages_preview_and_publish(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    image = b"\x89PNG\r\n\x1a\n" + b"menu page"
    uploaded = client.post("/api/client/upload", files={"file": ("menu.png", image, "image/png")})
    assert uploaded.status_code == 200
    pages = [uploaded.json()["url"]]
    draft = {"menu_source": "upload", "menu_style": "flip", "menu_pages": pages}
    preview = client.post("/api/client/preview", json=draft)
    assert preview.status_code == 200
    assert "uploaded-menu-book" in preview.text
    assert "turn-page" in preview.text
    assert pages[0] in preview.text
    assert client.put("/api/client/site", json=draft).status_code == 200
    assert client.post("/api/client/publish").status_code == 200
    assert "uploaded-menu-book" in client.get("/s/kopi").text


def test_uploaded_flipbook_can_mark_its_first_page_as_cover(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.get("/api/client/site").json()["menu_has_cover"] is False
    pages = [f"/uploads/1/{index:032x}.png" for index in range(1, 6)]
    settings = {"menu_source": "upload", "menu_style": "flip", "menu_orientation": "portrait", "menu_pages": pages, "menu_has_cover": True}
    preview = client.post("/api/client/preview", json=settings)
    assert preview.status_code == 200
    assert 'data-has-cover="true"' in preview.text
    assert 'class="book-spread cover"' in preview.text
    assert client.put("/api/client/site", json=settings).status_code == 200
    assert client.get("/api/client/site").json()["menu_has_cover"] is True
    assert 'id="menu-has-cover"' in client.get("/builder").text
    assert client.post("/api/client/preview", json={"menu_has_cover": "yes"}).status_code == 400
    assert client.put("/api/client/site", json={"menu_has_cover": "yes"}).status_code == 400


@pytest.mark.parametrize("style", ["flip", "single", "list"])
def test_uploaded_menu_fullscreen_reader_preview_and_publish(client, style):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    upload = client.post("/api/client/upload", files={"file": ("menu.png", b"\x89PNG\r\n\x1a\nmenu page", "image/png")})
    assert upload.status_code == 200
    pages = [upload.json()["url"]]
    draft = {"menu_source": "upload", "menu_style": style, "menu_source_selected": True, "menu_pages": pages}
    preview = client.post("/api/client/preview", json=draft)
    assert preview.status_code == 200
    assert 'data-menu-reader-open' in preview.text
    assert '<dialog id="menu-reader"' in preview.text
    assert '/static/menu-reader.js' in preview.text
    assert '/static/menu-reader.css' in preview.text
    assert all(f'data-reader-page="{page}"' in preview.text for page in pages)
    assert client.put("/api/client/site", json=draft).status_code == 200
    assert client.post("/api/client/publish").status_code == 200
    assert '<dialog id="menu-reader"' in client.get("/s/kopi").text


def test_uploaded_menu_single_page_viewer_preview_and_publish(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    pages = []
    for name in ("portrait.png", "landscape.png"):
        upload = client.post("/api/client/upload", files={"file": (name, b"\x89PNG\r\n\x1a\nmenu page", "image/png")})
        assert upload.status_code == 200
        pages.append(upload.json()["url"])
    draft = {"menu_source": "upload", "menu_style": "single", "menu_source_selected": True, "menu_pages": pages}
    preview = client.post("/api/client/preview", json=draft)
    assert preview.status_code == 200
    assert 'class="uploaded-menu-single"' in preview.text
    assert 'aria-label="Menu page viewer"' in preview.text
    assert 'aria-label="Next page"' in preview.text
    assert all(page in preview.text for page in pages)
    assert client.put("/api/client/site", json=draft).status_code == 200
    assert client.post("/api/client/publish").status_code == 200
    assert 'class="uploaded-menu-single"' in client.get("/s/kopi").text
    builder = client.get("/builder").text
    assert 'data-style="single"' in builder
    assert '/static/template-icons/single.svg' in builder
    assert client.put("/api/client/site", json={"menu_source": "items", "menu_style": "single"}).status_code == 400
    assert client.post("/api/client/preview", json={"menu_source": "items", "menu_style": "single"}).status_code == 400


def test_menu_flip_effect_validation_and_builder_order(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.put("/api/client/site", json={"menu_flip_effect": "page"}).status_code == 200
    assert client.get("/api/client/site").json()["menu_flip_effect"] == "page"
    for effect in ("corner", "spin"):
        for route in ("/api/client/site", "/api/client/preview"):
            response = client.put(route, json={"menu_flip_effect": effect}) if route.endswith("site") else client.post(route, json={"menu_flip_effect": effect})
            assert response.status_code == 400
    builder = client.get("/builder").text
    assert builder.index('name="menu-source"') < builder.index('data-style="list"')
    assert 'id="menu-layout-choices" class="style-grid" hidden' in builder
    source_chooser = builder[builder.index('class="feature-enable menu-source-choice"'):builder.index('id="menu-layout-choices"')]
    assert source_chooser.count('name="menu-source"') == 2
    assert 'id="menu-flip-effect"' not in builder
    assert 'Turn from corner' not in builder
    assert builder.index('id="panel-menu"') < builder.index('id="menu-upload-editor"')
    assert builder[builder.index('id="panel-menu"'):builder.index('id="panel-locations"')].count('name="menu-source"') == 0
    preview = client.post("/api/client/preview", json={"menu_source": "upload", "menu_style": "flip"})
    assert preview.status_code == 200
    assert "uploaded-menu-book" in preview.text
    assert "/static/menu-page-sample-1.svg" in preview.text


def test_menu_source_choice_can_be_saved_for_later_template_edits(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.get("/api/client/site").json()["menu_source_selected"] is False
    assert client.put("/api/client/site", json={"menu_source": "upload", "menu_source_selected": True}).status_code == 200
    saved = client.get("/api/client/site").json()
    assert saved["menu_source"] == "upload"
    assert saved["menu_source_selected"] is True
    assert client.put("/api/client/site", json={"menu_source_selected": "yes"}).status_code == 400


def test_uploaded_menu_orientation_is_saved_and_limits_flipbook(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    builder = client.get("/builder").text
    assert builder.index('name="menu-source"') < builder.index('name="menu-orientation"') < builder.index('id="menu-layout-choices"')
    assert 'id="menu-orientation-choice"' in builder
    assert client.put("/api/client/site", json={"menu_source": "upload", "menu_orientation": "landscape", "menu_style": "single"}).status_code == 200
    assert client.get("/api/client/site").json()["menu_orientation"] == "landscape"
    assert client.post("/api/client/preview", json={"menu_source": "upload", "menu_orientation": "portrait", "menu_style": "flip"}).status_code == 200
    assert client.put("/api/client/site", json={"menu_source": "upload", "menu_orientation": "landscape", "menu_style": "flip"}).status_code == 400
    assert client.post("/api/client/preview", json={"menu_source": "upload", "menu_orientation": "landscape", "menu_style": "flip"}).status_code == 400
    assert client.put("/api/client/site", json={"menu_orientation": "square"}).status_code == 400


def test_categories_use_tabs_without_a_page_view_setting(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    builder = client.get("/builder").text
    assert 'id="category-view"' not in builder
    assert 'Separate page links' not in builder
    assert client.put("/api/client/site", json={"menu_style": "category", "category_view": "pages"}).status_code == 200
    assert client.get("/api/client/site").json()["category_view"] == "tabs"
    preview = client.post("/api/client/preview", json={"menu_style": "category", "category_view": "pages"})
    assert preview.status_code == 200
    assert 'class="category-tabs"' in preview.text
    assert 'window.CATEGORY_VIEW' not in preview.text


def test_uploaded_menu_rejects_external_and_cross_site_pages(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    for pages in [["https://example.com/menu.png"], ["/uploads/2/" + "a" * 32 + ".png"], ["/uploads/1/" + "a" * 32 + ".pdf"]]:
        draft = {"menu_source": "upload", "menu_pages": pages}
        assert client.put("/api/client/site", json=draft).status_code == 400
        assert client.post("/api/client/preview", json=draft).status_code == 400


def test_menu_pdf_upload_converts_pages_to_images(client):
    import pymupdf
    import struct
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    doc = pymupdf.open()
    for title, width, height in (("Front", 400, 600), ("Back", 600, 400)):
        page = doc.new_page(width=width, height=height)
        page.insert_text((50, 60), title)
    response = client.post("/api/client/menu-pdf", files={"file": ("menu.pdf", doc.tobytes(), "application/pdf")})
    assert response.status_code == 200, response.text
    pages = response.json()["pages"]
    assert len(pages) == 2
    assert all(client.get(url).content.startswith(b"\x89PNG\r\n\x1a\n") for url in pages)
    sizes = [struct.unpack(">II", client.get(url).content[16:24]) for url in pages]
    assert sizes[0][0] < sizes[0][1]
    assert sizes[1][0] > sizes[1][1]
    assert client.post("/api/client/menu-pdf", files={"file": ("bad.pdf", b"not a PDF", "application/pdf")}).status_code == 400


def test_custom_theme_colors_preview_and_publish(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    colors = {"theme": "custom", "brand_color": "#326a50", "background_color": "#fff4df"}
    response = client.put("/api/client/site", json=colors)
    assert response.status_code == 200, response.text
    saved = client.get("/api/client/site").json()
    assert all(saved[key] == value for key, value in colors.items())
    preview = client.post("/api/client/preview", json=colors)
    assert preview.status_code == 200, preview.text
    assert "theme-custom" in preview.text
    assert "--site-bg:#fff4df" in preview.text
    assert client.post("/api/client/publish").status_code == 200
    published = client.get("/s/kopi")
    assert "--site-bg:#fff4df" in published.text
    assert "--site-accent:#326a50" in published.text


def test_white_brand_keeps_text_hero_white_with_dark_text(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    colors = {"theme": "custom", "brand_color": "#ffffff", "hero_layout": "type", "hero_background_mode": "solid"}
    preview = client.post("/api/client/preview", json=colors)
    assert preview.status_code == 200
    assert "hero-light" in preview.text
    assert "--site-hero-background:#ffffff" in preview.text
    assert "--site-hero-ink:#000000" in preview.text
    assert client.put("/api/client/site", json=colors).status_code == 200
    assert client.post("/api/client/publish").status_code == 200
    assert "--site-hero-background:#ffffff" in client.get("/s/kopi").text


def test_independent_hero_sidebar_and_footer_colors(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    choices = {"theme": "custom", "brand_color": "#a94430", "hero_color": "#ffffff",
               "hero_background_mode": "solid", "header_style": "sidebar",
               "nav_color": "#eeeedd", "sidebar_color": "#142b38", "sidebar_opacity": 45,
               "footer_color": "#213d30"}
    preview = client.post("/api/client/preview", json=choices)
    assert preview.status_code == 200, preview.text
    for token in ("hero-solid", "--site-hero-background:#ffffff", "--site-hero-ink:#000000",
                  "--custom-nav-rgb:238,238,221", "--custom-sidebar-rgb:20,43,56",
                  "--custom-sidebar-opacity:0.45", "--custom-footer-rgb:33,61,48", "--custom-footer-ink:#ffffff"):
        assert token in preview.text
    assert client.put("/api/client/site", json=choices).status_code == 200
    saved = client.get("/api/client/site").json()
    assert all(saved[key] == value for key, value in choices.items())
    assert client.post("/api/client/publish").status_code == 200
    assert "--custom-sidebar-rgb:20,43,56" in client.get("/s/kopi").text
    assert client.put("/api/client/site", json={"hero_background_mode": "unknown"}).status_code == 400
    assert client.put("/api/client/site", json={"footer_color": "red"}).status_code == 400
    assert client.put("/api/client/site", json={"sidebar_opacity": 101}).status_code == 400


def test_footer_opacity_preview_save_and_publish(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    choices = {"theme": "custom", "footer_color": "#304860", "footer_opacity": 45}
    preview = client.post("/api/client/preview", json=choices)
    assert preview.status_code == 200, preview.text
    assert "footer-custom-color" in preview.text
    assert "--custom-footer-rgb:48,72,96" in preview.text
    assert "--custom-footer-opacity:0.45" in preview.text
    assert client.put("/api/client/site", json=choices).status_code == 200
    assert client.get("/api/client/site").json()["footer_opacity"] == 45
    assert client.post("/api/client/publish").status_code == 200
    assert "--custom-footer-opacity:0.45" in client.get("/s/kopi").text
    default_color = client.post("/api/client/preview", json={"theme": "custom", "footer_color": "", "footer_opacity": 25})
    assert default_color.status_code == 200
    assert "footer-custom-color" in default_color.text
    assert "--custom-footer-opacity:0.25" in default_color.text
    assert client.put("/api/client/site", json={"footer_opacity": 101}).status_code == 400


def test_white_navigation_uses_readable_hover_color(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    choices = {"theme": "custom", "brand_color": "#ffffff", "nav_color": "#ffffff",
               "nav_opacity": 100, "sidebar_color": "#ffffff", "header_style": "sidebar"}
    preview = client.post("/api/client/preview", json=choices)
    assert preview.status_code == 200
    assert "--custom-nav-hover:#757575" in preview.text
    assert "--custom-sidebar-hover:#757575" in preview.text
    assert client.put("/api/client/site", json=choices).status_code == 200
    assert client.post("/api/client/publish").status_code == 200
    assert "--custom-sidebar-hover:#757575" in client.get("/s/kopi").text


def test_accent_can_match_hero_without_losing_its_own_color(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    colors = {"theme": "custom", "brand_color": "#a94430", "hero_color": "#244e39",
              "accent_matches_hero": True}
    preview = client.post("/api/client/preview", json=colors)
    assert preview.status_code == 200
    assert "--site-accent:#244e39" in preview.text
    assert "--site-hero-background:#244e39" in preview.text
    assert client.put("/api/client/site", json=colors).status_code == 200
    saved = client.get("/api/client/site").json()
    assert saved["brand_color"] == "#a94430"
    assert saved["accent_matches_hero"] is True
    assert client.post("/api/client/publish").status_code == 200
    assert "--site-accent:#244e39" in client.get("/s/kopi").text
    assert client.put("/api/client/site", json={"accent_matches_hero": False}).status_code == 200
    assert "--site-accent:#a94430" in client.get("/preview").text
    white = client.post("/api/client/preview", json={"theme": "custom", "hero_color": "#ffffff", "accent_matches_hero": True})
    assert white.status_code == 200
    assert "--site-accent:#ffffff" in white.text
    assert "--site-accent-ink:#000000" in white.text
    assert client.put("/api/client/site", json={"accent_matches_hero": "yes"}).status_code == 400


def test_custom_heading_font_and_photo_hero_color_controls(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    choices = {"theme": "custom", "custom_font": "modern", "hero_layout": "full",
               "hero_color": "#244e39", "brand_color": "#a94430", "accent_matches_hero": True}
    preview = client.post("/api/client/preview", json=choices)
    assert preview.status_code == 200, preview.text
    assert "font-modern" in preview.text
    assert "hero-full" in preview.text
    assert "--site-accent:#a94430" in preview.text
    assert client.put("/api/client/site", json=choices).status_code == 200
    assert client.post("/api/client/publish").status_code == 200
    assert "font-modern" in client.get("/s/kopi").text
    assert client.put("/api/client/site", json={"custom_font": "script"}).status_code == 400


def test_custom_surfaces_preview_save_and_publish(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    choices = {"theme": "custom", "card_color": "#dceedd", "card_opacity": 70,
               "nav_color": "#213a30", "nav_opacity": 85}
    preview = client.post("/api/client/preview", json=choices)
    assert preview.status_code == 200, preview.text
    for token in ("--custom-card-rgb:220,238,221", "--custom-card-opacity:0.7",
                  "--custom-nav-rgb:33,58,48", "--custom-nav-opacity:0.85",
                  "--custom-nav-ink:#ffffff"):
        assert token in preview.text
    assert client.put("/api/client/site", json=choices).status_code == 200
    assert all(client.get("/api/client/site").json()[key] == value for key, value in choices.items())
    assert client.post("/api/client/publish").status_code == 200
    assert "--custom-card-opacity:0.7" in client.get("/s/kopi").text


def test_menu_and_location_cards_have_independent_theme_surfaces(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    choices = {"theme": "custom", "card_color": "#aaa0a0", "card_opacity": 80,
               "menu_card_color": "#fff9e9", "menu_card_opacity": 95,
               "location_card_color": "#172d26", "location_card_opacity": 90}
    preview = client.post("/api/client/preview", json=choices)
    assert preview.status_code == 200, preview.text
    for token in ("--custom-section-rgb:170,160,160", "--custom-section-opacity:0.8", "--custom-menu-rgb:255,249,233",
                  "--custom-menu-opacity:0.95", "--custom-menu-ink:#25231f",
                  "--custom-location-rgb:23,45,38", "--custom-location-opacity:0.9",
                  "--custom-location-ink:#ffffff"):
        assert token in preview.text
    assert client.put("/api/client/site", json=choices).status_code == 200
    saved = client.get("/api/client/site").json()
    assert all(saved[key] == value for key, value in choices.items())
    assert client.post("/api/client/publish").status_code == 200
    assert "--custom-location-rgb:23,45,38" in client.get("/s/kopi").text


def test_promotion_and_career_cards_have_independent_theme_surfaces(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    choices = {"theme": "custom", "promotion_enabled": True, "career_enabled": True,
               "promotion_card_color": "#173b31", "promotion_card_opacity": 85,
               "career_card_color": "#fff4dd", "career_card_opacity": 60}
    preview = client.post("/api/client/preview", json=choices)
    assert preview.status_code == 200, preview.text
    for token in ("--custom-promotion-rgb:23,59,49", "--custom-promotion-opacity:0.85",
                  "--custom-promotion-ink:#ffffff", "--custom-career-rgb:255,244,221",
                  "--custom-career-opacity:0.6", "--custom-career-ink:#25231f"):
        assert token in preview.text
    assert client.put("/api/client/site", json=choices).status_code == 200
    saved = client.get("/api/client/site").json()
    assert all(saved[key] == value for key, value in choices.items())
    assert client.post("/api/client/publish").status_code == 200
    assert "--custom-career-rgb:255,244,221" in client.get("/s/kopi").text


@pytest.mark.parametrize("choice", [
    {"menu_card_color": "red"}, {"location_card_color": "#12345z"},
    {"menu_card_opacity": -1}, {"menu_card_opacity": 101},
    {"location_card_opacity": "70"}, {"location_card_opacity": 101},
    {"promotion_card_color": "blue"}, {"career_card_color": "#12345z"},
    {"promotion_card_opacity": -1}, {"career_card_opacity": 101},
])
def test_independent_card_surfaces_reject_invalid_values(client, choice):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.put("/api/client/site", json=choice).status_code == 400
    assert client.post("/api/client/preview", json=choice).status_code == 400


@pytest.mark.parametrize("choice", [
    {"card_color": "red"}, {"nav_color": "#00000g"}, {"card_opacity": -1},
    {"card_opacity": 101}, {"nav_opacity": "80"}, {"nav_opacity": 101},
])
def test_custom_surfaces_reject_invalid_values(client, choice):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.put("/api/client/site", json=choice).status_code == 400
    assert client.post("/api/client/preview", json=choice).status_code == 400


def test_custom_page_picture_and_overlay_leave_hero_separate(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    setting = {"theme": "custom", "hero_layout": "full", "hero_url": "/uploads/1/hero.webp",
               "page_background_mode": "picture", "background_image_url": "/uploads/1/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.webp",
               "background_overlay": 60}
    assert client.put("/api/client/site", json=setting).status_code == 200
    preview = client.post("/api/client/preview", json=setting)
    assert preview.status_code == 200
    assert 'theme-custom page-picture' in preview.text
    assert '--page-photo:url(\'/uploads/1/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.webp\')' in preview.text
    assert '--page-overlay:0.6' in preview.text
    assert '--hero-photo:url(\'/uploads/1/hero.webp\')' in preview.text
    assert client.post("/api/client/publish").status_code == 200
    published = client.get("/s/kopi").text
    assert 'theme-custom page-picture' in published
    assert '--page-photo:url(\'/uploads/1/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.webp\')' in published
    assert '--hero-photo:url(\'/uploads/1/hero.webp\')' in published


def test_picture_uses_neutral_tint_and_preserves_solid_background_color(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    picture = {"theme": "custom", "background_color": "#172d26", "page_background_mode": "picture",
               "background_image_url": "/uploads/1/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.webp", "background_overlay": 65}
    preview = client.post("/api/client/preview", json=picture)
    assert preview.status_code == 200
    assert "--site-bg:#ffffff" in preview.text
    assert "--page-tint-rgb:255,255,255" in preview.text
    assert "--page-overlay:0.65" in preview.text
    assert client.put("/api/client/site", json=picture).status_code == 200
    assert client.get("/api/client/site").json()["background_color"] == "#172d26"
    solid = client.post("/api/client/preview", json={"page_background_mode": "color"})
    assert solid.status_code == 200
    assert "--site-bg:#172d26" in solid.text


def test_separate_pages_mark_home_for_full_height_hero_and_picture_footer(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    setting = {"theme": "custom", "navigation_mode": "pages", "page_background_mode": "picture",
               "background_image_url": "/uploads/1/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.webp",
               "card_color": "#ffffff", "card_opacity": 55}
    assert client.put("/api/client/site", json=setting).status_code == 200
    preview = client.get("/preview")
    assert "nav-pages home-view page-picture" in preview.text
    assert "--custom-section-opacity:0.55" in preview.text
    assert client.post("/api/client/publish").status_code == 200
    home = client.get("/s/kopi")
    menu = client.get("/s/kopi?page=menu")
    assert "nav-pages home-view page-picture" in home.text
    assert "nav-pages page-picture" in menu.text
    assert "nav-pages home-view" not in menu.text


def test_custom_page_picture_defaults_to_soft_tint(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.get("/api/client/site").json()["background_overlay"] == 80


@pytest.mark.parametrize("setting", [
    {"page_background_mode": "video"}, {"background_overlay": -1}, {"background_overlay": 91},
    {"background_overlay": "60"}, {"background_image_url": "https://example.com/a.png"},
])
def test_custom_page_picture_settings_reject_invalid_values(client, setting):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.put("/api/client/site", json=setting).status_code == 400


@pytest.mark.parametrize("field,value", [("brand_color", "red"), ("background_color", "#12345g"), ("brand_color", "#fff;display:none")])
def test_custom_theme_rejects_invalid_colors(client, field, value):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    response = client.put("/api/client/site", json={"theme": "custom", field: value})
    assert response.status_code == 400


@pytest.mark.parametrize("effect", ["none", "lift", "zoom", "highlight"])
def test_menu_hover_effect_saves_previews_and_publishes(client, effect):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.put("/api/client/site", json={"menu_style": "list", "menu_hover_effect": effect,
        "menu": [{"name": "Nasi Lemak", "description": "Coconut rice", "price": "RM 16", "category": "Mains"}]}).status_code == 200
    assert client.get("/api/client/site").json()["menu_hover_effect"] == effect
    preview = client.post("/api/client/preview", json={"menu_hover_effect": effect})
    assert preview.status_code == 200
    assert f'style-list hover-{effect}' in preview.text
    assert client.post("/api/client/publish").status_code == 200
    assert f'style-list hover-{effect}' in client.get("/s/kopi").text


def test_menu_hover_effect_rejects_unknown_choice(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.put("/api/client/site", json={"menu_hover_effect": "spin"}).status_code == 400
    assert client.post("/api/client/preview", json={"menu_hover_effect": "spin"}).status_code == 400


def test_booking_disabled_then_enabled(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    client.post("/api/client/publish")
    client.post("/api/logout")
    booking = {"name": "Amira", "email": "amira@test.com", "phone": "+60123456789", "date": "2026-12-20", "time": "19:00", "guests": 2}
    assert client.post("/api/public/kopi/bookings", json=booking).status_code == 403
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.put("/api/client/site", json={"booking_enabled": True}).status_code == 200
    client.post("/api/logout")
    assert client.post("/api/public/kopi/bookings", json=booking).status_code == 403
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.post("/api/client/publish").status_code == 200
    client.post("/api/logout")
    assert client.post("/api/public/kopi/bookings", json=booking).status_code == 201
    login(client, "owner@kopi.test", "OwnerPass123!")
    bookings = client.get("/api/client/bookings").json()
    assert len(bookings) == 1
    assert bookings[0]["status"] == "pending"
    assert client.patch(f"/api/client/bookings/{bookings[0]['id']}", json={"status": "confirmed"}).status_code == 200


def test_whatsapp_booking_number_is_validated_and_published(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.put("/api/client/site", json={"booking_whatsapp": "not a number"}).status_code == 400
    saved = client.put("/api/client/site", json={"booking_enabled": True, "booking_whatsapp": "60111222333"})
    assert saved.status_code == 200, saved.text
    assert saved.json()["booking_whatsapp"] == "60111222333"
    assert client.post("/api/client/publish").status_code == 200
    page = client.get("/s/kopi").text
    assert 'window.BOOKING_WHATSAPP="60111222333"' in page
    assert "Request booking via WhatsApp" in page


def test_whatsapp_booking_attempt_is_just_a_record_and_rejects_other_origins(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.put("/api/client/site", json={"booking_enabled": True, "booking_whatsapp": "60111222333", "custom_domain": "kopi.example.com"}).status_code == 200
    assert client.post("/api/client/publish").status_code == 200
    attempt = {"name": "Amira", "email": "amira@test.com", "phone": "+60123456789", "date": (date.today() + timedelta(days=10)).isoformat(), "time": "19:00", "guests": 2}
    denied = client.post("/api/public/kopi/booking-attempts", json=attempt, headers={"Origin": "https://evil.example"})
    assert denied.status_code == 403
    allowed = client.post("/api/public/kopi/booking-attempts", json=attempt, headers={"Origin": "https://kopi.example.com"})
    assert allowed.status_code == 201, allowed.text
    assert allowed.headers["access-control-allow-origin"] == "https://kopi.example.com"
    assert allowed.json()["status"] == "started"
    preflight = client.options("/api/public/kopi/booking-attempts", headers={"Origin": "https://kopi.example.com", "Access-Control-Request-Method": "POST"})
    assert preflight.status_code == 204
    assert preflight.headers["access-control-allow-origin"] == "https://kopi.example.com"
    records = client.get("/api/client/bookings").json()
    assert len(records) == 1 and records[0]["status"] == "started"


def test_builder_exposes_cname_target_from_environment(client, monkeypatch):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    monkeypatch.setenv("SITEGENIE_CNAME_TARGET", "Sites.Example.NET.")
    assert 'data-cname-target="sites.example.net"' in client.get("/builder").text
    monkeypatch.setenv("SITEGENIE_CNAME_TARGET", "not a host")
    assert 'data-cname-target=""' in client.get("/builder").text


def test_removed_droplet_endpoints_are_gone(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.get("/api/client/deploy").status_code == 404
    assert client.get("/api/client/deploy/setup.sh").status_code == 404
    assert "deploy" not in client.post("/api/client/publish").json()


def test_booking_notice_is_configurable_and_only_live_after_publish(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.get("/api/client/site").json()["booking_notice_days"] == 0
    assert 'id="booking-notice-days"' in client.get("/builder").text
    assert client.put("/api/client/site", json={"booking_enabled": True, "booking_notice_days": 2}).status_code == 200
    assert client.get("/api/client/site").json()["booking_notice_days"] == 2
    preview = client.post("/api/client/preview", json={"booking_enabled": True, "booking_notice_days": 2})
    assert 'data-notice-days="2"' in preview.text
    assert client.post("/api/client/publish").status_code == 200
    assert 'data-notice-days="2"' in client.get("/s/kopi").text
    assert client.put("/api/client/site", json={"booking_notice_days": 4}).status_code == 200
    assert 'data-notice-days="2"' in client.get("/s/kopi").text
    assert client.post("/api/client/publish").status_code == 200
    assert 'data-notice-days="4"' in client.get("/s/kopi").text


def test_reservation_notice_setting_is_in_website_info(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    page = client.get("/builder").text
    template_tab = page.split('<nav class="steps"', 1)[1].split('</nav>', 1)[0]
    info_tabs = page.split('<nav class="info-steps"', 1)[1].split('</nav>', 1)[0]
    template_panel = page.split('<section id="panel-booking-style"', 1)[1].split('</section>', 1)[0]
    info_panel = page.split('<section id="panel-reservation"', 1)[1].split('</section>', 1)[0]
    assert 'data-panel="booking-style">7. Reservation layout</button>' in template_tab
    assert '<h2>Reservation</h2>' in template_panel
    assert 'booking-notice-days' not in template_panel
    assert 'data-panel="reservation"' in info_tabs
    assert 'id="booking-notice-days"' in info_panel


@pytest.mark.parametrize("value", [-1, 366, 1.5, "2", True, None])
def test_booking_notice_rejects_invalid_values(client, value):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    response = client.put("/api/client/site", json={"booking_notice_days": value})
    assert response.status_code == 400


def test_basic_plan_cannot_set_booking_notice(client):
    make_client(client, plan="basic")
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.put("/api/client/site", json={"booking_notice_days": 2}).status_code == 403


def test_short_notice_enquiry_can_still_be_submitted(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.put("/api/client/site", json={"booking_enabled": True, "booking_notice_days": 2}).status_code == 200
    assert client.post("/api/client/publish").status_code == 200
    client.post("/api/logout")
    enquiry = {"name": "Amira", "email": "amira@test.com", "phone": "+60123456789", "date": date.today().isoformat(), "time": "19:00", "guests": 2}
    response = client.post("/api/public/kopi/bookings", json=enquiry)
    assert response.status_code == 201
    assert response.json()["status"] == "pending"


@pytest.mark.parametrize("plan", ["basic", "premium"])
def test_admin_domain_activation_waits_for_host_setup(client, monkeypatch, tmp_path, plan):
    activation_dir = tmp_path / "activation"
    monkeypatch.setenv("SITEGENIE_DOMAIN_ACTIVATION_DIR", str(activation_dir))
    monkeypatch.setenv("SITEGENIE_PUBLIC_IPV4", "203.0.113.24")
    make_client(client, plan=plan)
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.put("/api/client/site", json={"custom_domain": "kopi.example.com"}).status_code == 200
    assert client.post("/api/client/publish").status_code == 200
    client.post("/api/logout")
    login(client, "admin@example.com", "AdminPass123!")

    queued = client.post("/api/admin/clients/1/domain/activate")
    assert queued.status_code == 202
    assert queued.json()["state"] == "queued"
    request = json.loads((activation_dir / "requests" / f"{queued.json()['request_id']}.json").read_text())
    assert request["domain"] == "kopi.example.com"
    assert request["slug"] == "kopi"
    assert client.post("/api/admin/clients/1/domain/activate").json()["request_id"] == request["request_id"]
    assert client.get("/", headers={"host": "kopi.example.com"}).status_code == 404

    def activate(data, _settings):
        with sqlite3.connect(tmp_path / "site.db") as con:
            con.execute("UPDATE sites SET domain_active=1 WHERE id=? AND custom_domain=? AND published=1", (data["site_id"], data["domain"]))

    process_request_file(activation_dir / "requests" / f"{request['request_id']}.json", activation_dir, {},
                         provision=lambda *_args, **_kwargs: {"state": "ready"}, activate=activate)
    assert client.get("/", headers={"host": "kopi.example.com"}).status_code == 200
    result = client.get("/api/admin/clients/1/domain/status")
    assert result.status_code == 200
    assert result.json()["state"] == "active"
    assert client.get("/", headers={"host": "kopi.example.com"}).status_code == 200


def test_admin_domain_activation_needs_published_site_and_worker(client, monkeypatch, tmp_path):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.put("/api/client/site", json={"custom_domain": "kopi.example.com"}).status_code == 200
    client.post("/api/logout")
    login(client, "admin@example.com", "AdminPass123!")
    monkeypatch.setenv("SITEGENIE_DOMAIN_ACTIVATION_DIR", str(tmp_path / "activation"))
    assert client.post("/api/admin/clients/1/domain/activate").status_code == 409
    monkeypatch.delenv("SITEGENIE_DOMAIN_ACTIVATION_DIR")
    assert client.post("/api/admin/clients/1/domain/activate").status_code == 503


def test_changed_domain_cannot_finish_old_activation(client, monkeypatch, tmp_path):
    activation_dir = tmp_path / "activation"
    monkeypatch.setenv("SITEGENIE_DOMAIN_ACTIVATION_DIR", str(activation_dir))
    monkeypatch.setenv("SITEGENIE_PUBLIC_IPV4", "203.0.113.24")
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.put("/api/client/site", json={"custom_domain": "old.example.com"}).status_code == 200
    assert client.post("/api/client/publish").status_code == 200
    client.post("/api/logout")
    login(client, "admin@example.com", "AdminPass123!")
    first = client.post("/api/admin/clients/1/domain/activate")
    assert first.status_code == 202
    request = json.loads((activation_dir / "requests" / f"{first.json()['request_id']}.json").read_text())
    client.post("/api/logout")
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.put("/api/client/site", json={"custom_domain": "new.example.com"}).status_code == 200
    assert client.post("/api/client/publish").status_code == 200
    client.post("/api/logout")
    login(client, "admin@example.com", "AdminPass123!")
    def reject_stale(_data, _settings):
        raise ProvisionError("Published domain changed")

    process_request_file(activation_dir / "requests" / f"{request['request_id']}.json", activation_dir, {},
                         provision=lambda *_args, **_kwargs: {"state": "ready"}, activate=reject_stale)
    assert client.get("/api/admin/clients/1/domain/status").json()["state"] == "stale"
    assert client.get("/", headers={"host": "new.example.com"}).status_code == 404


def test_failed_domain_setup_stays_pending_and_can_retry(client, monkeypatch, tmp_path):
    activation_dir = tmp_path / "activation"
    monkeypatch.setenv("SITEGENIE_DOMAIN_ACTIVATION_DIR", str(activation_dir))
    monkeypatch.setenv("SITEGENIE_PUBLIC_IPV4", "203.0.113.24")
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.put("/api/client/site", json={"custom_domain": "kopi.example.com"}).status_code == 200
    assert client.post("/api/client/publish").status_code == 200
    client.post("/api/logout")
    login(client, "admin@example.com", "AdminPass123!")
    first = client.post("/api/admin/clients/1/domain/activate").json()
    request = json.loads((activation_dir / "requests" / f"{first['request_id']}.json").read_text())
    (activation_dir / "status" / "1.json").write_text(json.dumps({**request, "state": "failed", "message": "DNS A record does not match"}))
    status = client.get("/api/admin/clients/1/domain/status").json()
    assert status == {"state": "failed", "message": "DNS A record does not match"}
    assert client.get("/", headers={"host": "kopi.example.com"}).status_code == 404
    second = client.post("/api/admin/clients/1/domain/activate")
    assert second.status_code == 202
    assert second.json()["request_id"] != first["request_id"]


def test_simultaneous_admin_clicks_share_one_domain_request(client, monkeypatch, tmp_path):
    activation_dir = tmp_path / "activation"
    monkeypatch.setenv("SITEGENIE_DOMAIN_ACTIVATION_DIR", str(activation_dir))
    monkeypatch.setenv("SITEGENIE_PUBLIC_IPV4", "203.0.113.24")
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.put("/api/client/site", json={"custom_domain": "kopi.example.com"}).status_code == 200
    assert client.post("/api/client/publish").status_code == 200
    client.post("/api/logout")
    login(client, "admin@example.com", "AdminPass123!")
    with ThreadPoolExecutor(max_workers=6) as pool:
        responses = list(pool.map(lambda _: client.post("/api/admin/clients/1/domain/activate"), range(6)))
    assert all(response.status_code == 202 for response in responses)
    assert len({response.json()["request_id"] for response in responses}) == 1
    assert len(list((activation_dir / "requests").glob("*.json"))) == 1


def test_failed_queue_write_can_be_retried(client, monkeypatch, tmp_path):
    activation_dir = tmp_path / "activation"
    monkeypatch.setenv("SITEGENIE_DOMAIN_ACTIVATION_DIR", str(activation_dir))
    monkeypatch.setenv("SITEGENIE_PUBLIC_IPV4", "203.0.113.24")
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.put("/api/client/site", json={"custom_domain": "kopi.example.com"}).status_code == 200
    assert client.post("/api/client/publish").status_code == 200
    client.post("/api/logout")
    login(client, "admin@example.com", "AdminPass123!")

    original_mkdir = Path.mkdir

    def fail_requests_directory(path, *args, **kwargs):
        if path == activation_dir / "requests":
            raise OSError("Disk error")
        return original_mkdir(path, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "mkdir", fail_requests_directory)
        assert client.post("/api/admin/clients/1/domain/activate").status_code == 503
    assert client.get("/api/admin/clients/1/domain/status").json()["state"] == "not_started"
    assert client.post("/api/admin/clients/1/domain/activate").json()["state"] == "queued"


def complete_domain_activation(client, monkeypatch, tmp_path):
    activation_dir = tmp_path / "activation"
    monkeypatch.setenv("SITEGENIE_DOMAIN_ACTIVATION_DIR", str(activation_dir))
    monkeypatch.setenv("SITEGENIE_PUBLIC_IPV4", "203.0.113.24")
    queued = client.post("/api/admin/clients/1/domain/activate")
    assert queued.status_code == 202
    request_path = activation_dir / "requests" / f"{queued.json()['request_id']}.json"

    def activate(data, _settings):
        with sqlite3.connect(tmp_path / "site.db") as con:
            con.execute("UPDATE sites SET domain_active=1 WHERE id=? AND custom_domain=? AND published=1", (data["site_id"], data["domain"]))

    process_request_file(request_path, activation_dir, {}, provision=lambda *_args, **_kwargs: {"state": "ready"}, activate=activate)
    assert client.get("/api/admin/clients/1/domain/status").json()["state"] == "active"


def test_domain_routes_only_published_site(client, monkeypatch, tmp_path):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.put("/api/client/site", json={"custom_domain": "kopi.example.com"}).status_code == 200
    assert client.get("/", headers={"host": "kopi.example.com"}).status_code == 404
    client.post("/api/client/publish")
    assert client.get("/", headers={"host": "kopi.example.com"}).status_code == 404
    client.post("/api/logout")
    login(client, "admin@example.com", "AdminPass123!")
    complete_domain_activation(client, monkeypatch, tmp_path)
    assert client.get("/", headers={"host": "kopi.example.com"}).status_code == 200


def test_client_updates_same_approved_domain_without_new_admin_action(client, monkeypatch, tmp_path):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.put("/api/client/site", json={"custom_domain": "kopi.example.com", "description": "First menu"}).status_code == 200
    assert client.post("/api/client/publish").status_code == 200
    assert client.get("/s/kopi").status_code == 200
    assert client.get("/", headers={"host": "kopi.example.com"}).status_code == 404
    client.post("/api/logout")
    login(client, "admin@example.com", "AdminPass123!")
    complete_domain_activation(client, monkeypatch, tmp_path)
    client.post("/api/logout")
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.put("/api/client/site", json={"description": "Updated menu"}).status_code == 200
    assert client.post("/api/client/publish").status_code == 200
    assert client.get("/api/client/site").json()["domain_active"] is True
    assert "Updated menu" in client.get("/", headers={"host": "kopi.example.com"}).text


def test_domain_draft_does_not_interrupt_live_domain(client, monkeypatch, tmp_path):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.put("/api/client/site", json={"custom_domain": "old.example.com"}).status_code == 200
    assert client.post("/api/client/publish").status_code == 200
    client.post("/api/logout")
    login(client, "admin@example.com", "AdminPass123!")
    complete_domain_activation(client, monkeypatch, tmp_path)
    client.post("/api/logout")
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.put("/api/client/site", json={"custom_domain": "new.example.com"}).status_code == 200
    assert client.get("/", headers={"host": "old.example.com"}).status_code == 200
    assert client.get("/", headers={"host": "new.example.com"}).status_code == 404
    assert client.post("/api/client/publish").status_code == 200
    assert client.get("/", headers={"host": "old.example.com"}).status_code == 404


def test_upload_rejects_non_image(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    response = client.post("/api/client/upload", files={"file": ("bad.txt", b"hello", "text/plain")})
    assert response.status_code == 400


def test_career_poster_preview_save_and_publish(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    uploaded = client.post("/api/client/upload", files={"file": ("hiring.png", b"\x89PNG\r\n\x1a\nposter", "image/png")})
    assert uploaded.status_code == 200
    image_url = uploaded.json()["url"]
    job = {"title": "Barista", "description": "Join our team", "contact": "jobs@kopi.test"}
    builder = client.get("/builder").text
    assert 'data-career-style="poster"' in builder
    assert 'id="career-poster-file"' in builder
    for style in ("cards", "list"):
        draft = {"career_enabled": True, "career_style": style, "careers": [job]}
        preview = client.post("/api/client/preview", json=draft)
        assert preview.status_code == 200
        assert "Barista" in preview.text
        assert f'src="{image_url}"' not in preview.text
    draft = {"career_enabled": True, "career_style": "poster", "career_poster_url": image_url, "careers": [job]}
    preview = client.post("/api/client/preview", json=draft)
    assert preview.status_code == 200
    assert f'src="{image_url}"' in preview.text
    assert '<h3>Barista</h3>' not in preview.text
    assert client.put("/api/client/site", json=draft).status_code == 200
    assert client.get("/api/client/site").json()["career_poster_url"] == image_url
    assert client.post("/api/client/publish").status_code == 200
    assert f'src="{image_url}"' in client.get("/s/kopi").text
    for bad_url in ("https://example.com/hiring.png", "/uploads/2/" + "a" * 32 + ".png"):
        bad = {**draft, "career_poster_url": bad_url}
        assert client.post("/api/client/preview", json=bad).status_code == 400
        assert client.put("/api/client/site", json=bad).status_code == 400
    assert client.put("/api/client/site", json={"career_poster_url": ""}).status_code == 200
    assert client.post("/api/client/publish").status_code == 200
    assert "No hiring poster yet" in client.get("/s/kopi").text


def test_previous_role_image_is_available_as_poster(client, tmp_path):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    old_image = "/uploads/1/" + "a" * 32 + ".png"
    with sqlite3.connect(tmp_path / "site.db") as con:
        row = con.execute("SELECT content FROM sites WHERE id=1").fetchone()
        content = json.loads(row[0])
        content.pop("career_poster_url", None)
        content["careers"] = [{"title": "Barista", "description": "", "contact": "", "image_url": old_image}]
        con.execute("UPDATE sites SET content=? WHERE id=1", (json.dumps(content),))
    assert client.get("/api/client/site").json()["career_poster_url"] == old_image
    assert client.put("/api/client/site", json={"career_enabled": True, "career_style": "poster"}).status_code == 200
    assert f'src="{old_image}"' in client.get("/preview").text


def test_footer_contact_email_preview_save_and_publish(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    builder = client.get("/builder").text
    assert 'id="contact-email"' in builder[builder.index('id="panel-content"'):builder.index('id="panel-hero-content"')]
    assert 'id="contact-email"' not in builder[builder.index('id="panel-footer-content"'):builder.index('id="panel-settings"')]
    for style in ("information", "simple"):
        draft = {"footer_style": style, "contact_email": "hello@kopi.test"}
        preview = client.post("/api/client/preview", json=draft)
        assert preview.status_code == 200
        assert 'href="mailto:hello@kopi.test"' in preview.text
    assert client.put("/api/client/site", json=draft).status_code == 200
    assert client.get("/api/client/site").json()["contact_email"] == "hello@kopi.test"
    assert client.post("/api/client/publish").status_code == 200
    assert 'href="mailto:hello@kopi.test"' in client.get("/s/kopi").text
    for bad_email in ("not-an-email", "bad@example.com\" onclick=\"alert(1)"):
        assert client.post("/api/client/preview", json={"contact_email": bad_email}).status_code == 400
        assert client.put("/api/client/site", json={"contact_email": bad_email}).status_code == 400


def test_header_promotion_and_careers_appear_on_published_site(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    response = client.put("/api/client/site", json={
        "header_style": "center",
        "promotion": {"title": "Lunch Special", "description": "Weekdays only"},
        "career_enabled": True,
        "careers": [{"title": "Barista", "description": "Join our team", "contact": "jobs@kopi.test"}],
    })
    assert response.status_code == 200
    assert response.json()["promotion_enabled"] is True
    assert response.json()["promotions"][0]["title"] == "Lunch Special"
    client.post("/api/client/publish")
    page = client.get("/s/kopi")
    assert 'header-center' in page.text
    assert "Lunch Special" in page.text
    assert "Barista" in page.text


@pytest.mark.parametrize("style", ["announcement", "banner", "cards"])
def test_promotion_template_previews_and_publishes_each_layout(client, style):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    offers = [
        {"title": "Lunch Special", "description": "Weekdays only", "image_url": "/uploads/1/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.png", "button_label": "See menu", "button_url": "#menu", "starts_on": "", "ends_on": ""},
        {"title": "Weekend Treat", "description": "Saturday and Sunday", "image_url": "", "button_label": "", "button_url": "", "starts_on": "", "ends_on": ""},
    ]
    draft = {"promotion_enabled": True, "promotion_style": style, "promotions": offers}
    preview = client.post("/api/client/preview", json=draft)
    assert preview.status_code == 200, preview.text
    assert f'promotion-{style}' in preview.text
    assert "Lunch Special" in preview.text and "Weekend Treat" in preview.text
    if style != "announcement":
        assert '/static/image-placeholder.svg' in preview.text
    assert client.put("/api/client/site", json=draft).status_code == 200
    assert client.post("/api/client/publish").status_code == 200
    live = client.get("/s/kopi").text
    assert f'promotion-{style}' in live
    assert "Lunch Special" in live and "Weekend Treat" in live
    assert 'href="#menu"' in live
    assert client.put("/api/client/site", json={"promotion_enabled": False}).status_code == 200
    assert "Lunch Special" not in client.get("/preview").text
    assert "Lunch Special" in client.get("/s/kopi").text
    assert client.post("/api/client/publish").status_code == 200
    assert "Lunch Special" not in client.get("/s/kopi").text


def test_promotion_dates_and_page_navigation(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    draft = {"promotion_enabled": True, "promotion_style": "cards", "navigation_mode": "pages", "promotions": [
        {"title": "Current", "description": "Now", "image_url": "", "button_label": "See menu", "button_url": "#menu", "starts_on": "", "ends_on": ""},
        {"title": "Expired", "description": "Before", "image_url": "", "button_label": "", "button_url": "", "starts_on": "2000-01-01", "ends_on": "2000-01-02"},
    ]}
    assert "Expired" in client.post("/api/client/preview", json=draft).text
    assert client.put("/api/client/site", json=draft).status_code == 200
    assert client.post("/api/client/publish").status_code == 200
    home = client.get("/s/kopi").text
    assert 'href="?page=promotions"' in home
    assert "Current" not in home
    offers = client.get("/s/kopi?page=promotions").text
    assert "Current" in offers and "Expired" not in offers
    assert 'data-nav-page="menu"' in offers
    assert 'href="?page=menu"' in offers


def test_promotion_dates_are_displayed_in_preview_and_live_site(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    start = date.today() - timedelta(days=1)
    end = date.today() + timedelta(days=2)
    draft = {"promotion_enabled": True, "promotion_style": "cards", "promotions": [{
        "title": "Lunch Special", "description": "Limited offer", "image_url": "",
        "button_label": "", "button_url": "", "starts_on": start.isoformat(), "ends_on": end.isoformat(),
    }]}
    label = f"{start.day} {start.strftime('%b %Y')} \u2013 {end.day} {end.strftime('%b %Y')}"
    preview = client.post("/api/client/preview", json=draft)
    assert preview.status_code == 200
    assert label in preview.text
    assert client.put("/api/client/site", json=draft).status_code == 200
    assert client.post("/api/client/publish").status_code == 200
    assert label in client.get("/s/kopi").text


@pytest.mark.parametrize("change", [
    {"promotion_style": "unknown"},
    {"promotion_enabled": "yes"},
    {"promotions": [{"title": "Offer", "description": "", "image_url": "https://example.com/a.png", "button_label": "", "button_url": "", "starts_on": "", "ends_on": ""}]},
    {"promotions": [{"title": "Offer", "description": "", "image_url": "/uploads/2/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.png", "button_label": "", "button_url": "", "starts_on": "", "ends_on": ""}]},
    {"promotions": [{"title": "Offer", "description": "", "image_url": "", "button_label": "Click", "button_url": "javascript:alert(1)", "starts_on": "", "ends_on": ""}]},
    {"promotions": [{"title": "Offer", "description": "", "image_url": "", "button_label": "", "button_url": "", "starts_on": "2026-12-31", "ends_on": "2026-01-01"}]},
    {"promotions": [{"title": "x", "description": "", "image_url": "", "button_label": "", "button_url": "", "starts_on": "", "ends_on": ""}] * 7},
])
def test_promotion_rejects_invalid_settings(client, change):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.put("/api/client/site", json=change).status_code == 400
    assert client.post("/api/client/preview", json=change).status_code == 400


def test_builder_exposes_promotion_template_choices(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    page = client.get("/builder").text
    assert 'data-panel="promotion-style"' in page
    assert 'data-promotion-style="announcement"' in page
    assert 'data-promotion-style="banner"' in page
    assert 'data-promotion-style="cards"' in page


def test_client_can_preview_draft_without_publishing(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.get("/preview").status_code == 200
    assert client.get("/s/kopi").status_code == 404


def test_saved_draft_stays_out_of_live_site_until_republished(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.put("/api/client/site", json={"business_name": "First name", "description": "First draft"}).status_code == 200
    assert client.post("/api/client/publish").status_code == 200
    assert client.put("/api/client/site", json={"business_name": "New name", "description": "New draft"}).status_code == 200
    assert "New draft" in client.get("/preview").text
    live = client.get("/s/kopi").text
    assert "First draft" in live and "New draft" not in live
    assert "First name" in live and "New name" not in live
    assert client.post("/api/client/publish").status_code == 200
    assert "New draft" in client.get("/s/kopi").text


def test_optional_about_section_previews_and_publishes_between_hero_and_menu(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.get("/api/client/site").json()["about_enabled"] is False
    assert 'id="about"' not in client.get("/preview").text
    preview = client.post("/api/client/preview", json={
        "about_enabled": True, "about_style": "centered",
        "about": {"title": "Our story", "description": "Family recipes since 1998", "image_url": ""},
    })
    assert preview.status_code == 200
    assert 'about-centered' in preview.text
    assert 'class="about-image" src="/static/image-placeholder.svg"' in preview.text
    assert preview.text.index('id="home"') < preview.text.index('id="about"') < preview.text.index('id="menu"')
    assert 'Family recipes since 1998' in preview.text
    assert 'href="#about"' in preview.text
    assert client.put("/api/client/site", json={
        "about_enabled": True, "about_style": "split",
        "about": {"title": "Our story", "description": "Family recipes since 1998", "image_url": ""},
    }).status_code == 200
    assert client.post("/api/client/publish").status_code == 200
    live = client.get("/s/kopi").text
    assert 'about-split' in live and 'Family recipes since 1998' in live
    assert client.put("/api/client/site", json={"about_enabled": False}).status_code == 200
    assert 'id="about"' in client.get("/s/kopi").text
    assert client.post("/api/client/publish").status_code == 200
    assert 'id="about"' not in client.get("/s/kopi").text


def test_about_separate_page_and_invalid_image(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.put("/api/client/site", json={"about_enabled": True, "navigation_mode": "pages"}).status_code == 200
    assert client.post("/api/client/publish").status_code == 200
    assert 'href="?page=about"' in client.get("/s/kopi").text
    assert 'id="about"' in client.get("/s/kopi?page=about").text
    assert 'id="menu"' not in client.get("/s/kopi?page=about").text
    assert client.put("/api/client/site", json={"about_style": "unknown"}).status_code == 400
    assert client.put("/api/client/site", json={"about": {"title": "Hi", "description": "There", "image_url": "https://example.com/photo.png"}}).status_code == 400


def test_builder_has_sidebar_stages_and_info_sections(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    page = client.get("/builder")
    assert page.status_code == 200
    for stage in ('template', 'info', 'publish'):
        assert f'data-stage="{stage}"' in page.text
    assert 'data-stage="bookings"' not in page.text
    assert 'id="panel-bookings"' not in page.text
    assert 'data-stage="domain"' not in page.text
    assert 'id="panel-locations"' in page.text
    assert 'data-panel="about-style"' in page.text
    assert 'id="panel-about"' in page.text


def test_menu_template_examples_stay_out_of_saved_and_published_site(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    preview = client.get("/preview")
    assert preview.status_code == 200
    assert "Menu item 1" in preview.text
    assert '/static/image-placeholder.svg' in preview.text
    assert client.get("/api/client/site").json()["menu"] == []
    assert client.post("/api/client/publish").status_code == 200
    published = client.get("/s/kopi")
    assert "Menu item 1" not in published.text
    assert "Menu coming soon." in published.text


def test_draft_upload_is_private_until_publish(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    uploaded = client.post("/api/client/upload", files={"file": ("logo.png", b"\x89PNG\r\n\x1a\nsample", "image/png")})
    assert uploaded.status_code == 200
    url = uploaded.json()["url"]
    assert client.get(url).status_code == 200
    client.post("/api/logout")
    assert client.get(url).status_code == 404
    login(client, "owner@kopi.test", "OwnerPass123!")
    client.post("/api/client/publish")
    client.post("/api/logout")
    assert client.get(url).status_code == 200


def test_uploaded_images_can_be_removed_from_draft_and_published_site(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    uploaded = client.post("/api/client/upload", files={"file": ("photo.png", b"\x89PNG\r\n\x1a\nsample", "image/png")})
    assert uploaded.status_code == 200
    url = uploaded.json()["url"]
    with_images = {
        "logo_url": url, "hero_url": url, "theme": "custom", "page_background_mode": "picture",
        "background_image_url": url, "about_enabled": True,
        "about": {"title": "Our story", "description": "Welcome", "image_url": url},
        "menu": [{"name": "Lunch", "description": "", "price": "RM 12", "category": "Mains", "image_url": url}],
        "locations": [{"name": "Central", "address": "Main Street", "hours": "Daily", "image_url": url}],
    }
    assert client.put("/api/client/site", json=with_images).status_code == 200
    assert url in client.get("/preview").text
    without_images = {
        "logo_url": "", "hero_url": "", "page_background_mode": "color", "background_image_url": "",
        "about": {"title": "Our story", "description": "Welcome", "image_url": ""},
        "menu": [{**with_images["menu"][0], "image_url": ""}],
        "locations": [{**with_images["locations"][0], "image_url": ""}],
    }
    assert client.put("/api/client/site", json=without_images).status_code == 200
    saved = client.get("/api/client/site").json()
    assert all(not saved[key] for key in ("logo_url", "hero_url", "background_image_url"))
    assert saved["about"]["image_url"] == ""
    assert saved["menu"][0]["image_url"] == ""
    assert saved["locations"][0]["image_url"] == ""
    assert url not in client.get("/preview").text
    assert client.post("/api/client/publish").status_code == 200
    assert url not in client.get("/s/kopi").text


def test_hero_upload_has_its_own_website_info_tab(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    builder = client.get("/builder").text
    assert 'data-panel="hero-content"' in builder
    business_panel = builder.split('id="panel-content"', 1)[1].split('id="panel-hero-content"', 1)[0]
    hero_panel = builder.split('id="panel-hero-content"', 1)[1].split('id="panel-about"', 1)[0]
    assert 'id="logo-file"' in business_panel
    assert 'id="hero-file"' not in business_panel
    assert 'id="business-name"' in business_panel
    assert 'id="description"' not in business_panel
    assert 'id="hero-file"' in hero_panel
    assert 'id="description"' in hero_panel
    assert 'id="business-name"' not in hero_panel
    assert 'id="remove-hero-image"' in hero_panel
    assert client.put("/api/client/site", json={"description": "Fresh food every day"}).status_code == 200
    assert "Fresh food every day" in client.get("/preview").text


@pytest.mark.parametrize("style", ["simple", "information", "visit"])
def test_social_links_follow_footer_layout_and_publish_only_checked_urls(client, style):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    builder = client.get("/builder").text
    assert 'data-panel="footer-content"' in builder
    assert builder.count('class="social-row"') == 11
    links = {
        "facebook": {"enabled": True, "url": "https://facebook.com/kopi"},
        "tiktok": {"enabled": True, "url": "https://tiktok.com/@kopi"},
        "x": {"enabled": False, "url": "https://x.com/kopi"},
    }
    draft = {"footer_style": style, "social_links": links}
    preview = client.post("/api/client/preview", json=draft)
    assert preview.status_code == 200
    assert 'aria-label="Social media"' in preview.text
    assert '<h3 class="footer-social-heading">Social media</h3>' in preview.text
    assert 'href="https://facebook.com/kopi"' in preview.text
    assert 'aria-label="Facebook"' in preview.text
    assert '<span>Facebook</span>' not in preview.text
    assert 'social-facebook.svg' not in preview.text
    assert '<svg aria-hidden="true"' in preview.text
    assert 'href="https://tiktok.com/@kopi"' in preview.text
    assert 'href="https://x.com/kopi"' not in preview.text
    if style == "information":
        footer = preview.text.split('<footer class="restaurant-footer', 1)[1].split('</footer>', 1)[0]
        assert 'Find a branch' not in footer
        assert footer.count('>Locations</a>') == 1
        assert 'footer-social-group' not in footer.split('<div class="footer-about">', 1)[1].split('</div>', 1)[0]
        assert 'footer-social-group' in footer.split('<div class="footer-contact">', 1)[1]
    assert client.put("/api/client/site", json=draft).status_code == 200
    assert client.post("/api/client/publish").status_code == 200
    live = client.get("/s/kopi").text
    assert 'href="https://facebook.com/kopi"' in live
    assert 'href="https://x.com/kopi"' not in live
    links["facebook"]["enabled"] = False
    assert client.put("/api/client/site", json={"social_links": links}).status_code == 200
    assert 'href="https://facebook.com/kopi"' not in client.get("/preview").text
    assert 'href="https://facebook.com/kopi"' in client.get("/s/kopi").text
    assert client.post("/api/client/publish").status_code == 200
    assert 'href="https://facebook.com/kopi"' not in client.get("/s/kopi").text


@pytest.mark.parametrize("navigation_mode", ["single", "pages"])
def test_information_footer_explore_matches_navigation_links(client, navigation_mode):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    draft = {"footer_style": "information", "navigation_mode": navigation_mode,
             "about_enabled": True, "promotion_enabled": True, "career_enabled": True,
             "booking_enabled": True, "promotions": [{
                 "title": "Lunch Special", "description": "Today", "image_url": "",
                 "button_label": "", "button_url": "", "starts_on": "", "ends_on": "",
             }]}
    preview = client.post("/api/client/preview", json=draft)
    assert preview.status_code == 200
    header_links = preview.text.split('<header class="restaurant-nav', 1)[1].split('<nav>', 1)[1].split('</nav>', 1)[0]
    footer_links = preview.text.split('<nav aria-label="Footer links"><h3>Explore</h3>', 1)[1].split('</nav>', 1)[0]
    assert header_links == footer_links
    assert [header_links.index('>' + label + '</a>') for label in
            ('About', 'Promotions', 'Menu', 'Locations', 'Careers', 'Book a table')] == sorted(
                header_links.index('>' + label + '</a>') for label in
                ('About', 'Promotions', 'Menu', 'Locations', 'Careers', 'Book a table'))
    assert ('?page=promotions' if navigation_mode == 'pages' else '#promotions') in footer_links
    assert client.put("/api/client/site", json=draft).status_code == 200
    assert client.post("/api/client/publish").status_code == 200
    live = client.get("/s/kopi").text
    assert live.split('<header class="restaurant-nav', 1)[1].split('<nav>', 1)[1].split('</nav>', 1)[0] == \
        live.split('<nav aria-label="Footer links"><h3>Explore</h3>', 1)[1].split('</nav>', 1)[0]


@pytest.mark.parametrize("links", [
    {"facebook": {"enabled": True, "url": "javascript:alert(1)"}},
    {"facebook": {"enabled": True, "url": "http://facebook.com/kopi"}},
    {"facebook": {"enabled": "yes", "url": "https://facebook.com/kopi"}},
    {"unknown": {"enabled": True, "url": "https://example.com"}},
])
def test_social_links_reject_invalid_settings(client, links):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.post("/api/client/preview", json={"social_links": links}).status_code == 400
    assert client.put("/api/client/site", json={"social_links": links}).status_code == 400


def test_checked_social_link_requires_url_before_saving(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    links = {"facebook": {"enabled": True, "url": ""}}
    assert client.post("/api/client/preview", json={"social_links": links}).status_code == 200
    response = client.put("/api/client/site", json={"social_links": links})
    assert response.status_code == 400
    assert "Add a URL" in response.json()["detail"]


def test_demo_mode_creates_requested_admin_and_client_logins(tmp_path, monkeypatch):
    monkeypatch.setenv("TABLEFRONT_DEMO_ACCOUNTS", "1")
    monkeypatch.delenv("ADMIN_EMAIL", raising=False)
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    app = create_app(tmp_path / "demo.db", tmp_path / "uploads")
    with TestClient(app) as demo:
        assert login(demo, "admin@gmail.com", "Test@1234").status_code == 200
        demo.post("/api/logout")
        assert login(demo, "client@gmail.com", "Test@1234").status_code == 200
        site = demo.get("/api/client/site").json()
        assert site["slug"] == "your-restaurant"
        assert site["menu"] == []
        assert site["locations"] == []
        assert site["published"] is False


def test_live_preview_renders_unsaved_content_without_persisting(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    response = client.post("/api/client/preview", json={
        "description": "Unsaved description",
        "header_style": "center",
        "menu": [{"name": "Preview Dish", "description": "Sample", "price": "RM 10", "category": "Mains"}],
    })
    assert response.status_code == 200
    assert "Unsaved description" in response.text
    assert "header-center" in response.text
    assert "Preview Dish" in response.text
    assert client.get("/api/client/site").json()["description"] == ""


def test_template_preview_keeps_design_but_uses_example_content(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    draft = {
        "theme": "bold",
        "business_name": "Kopi House",
        "description": "Our secret family recipe",
        "menu": [{"name": "Nasi Lemak Special", "description": "Family recipe", "price": "RM 12", "category": "Mains"}],
        "locations": [{"name": "Bukit Bintang", "address": "123 Example Road", "hours": "9 to 6"}],
    }
    example = client.post("/api/client/preview?mode=template", json=draft)
    assert example.status_code == 200, example.text
    assert "theme-bold" in example.text
    assert "Example Restaurant" in example.text
    assert "Preview template - This is not the published website." in example.text
    for private_text in ("Kopi House", "Our secret family recipe", "Nasi Lemak Special", "Bukit Bintang"):
        assert private_text not in example.text

    live_draft = client.post("/api/client/preview", json=draft)
    assert live_draft.status_code == 200, live_draft.text
    assert "Kopi House" in live_draft.text
    assert "Nasi Lemak Special" in live_draft.text
    assert "Website preview - This is not the published website." in live_draft.text


def test_new_client_starts_with_optional_sections_off_and_can_save_progress(client):
    make_client(client, ready=False)
    login(client, "owner@kopi.test", "OwnerPass123!")
    progress = client.get("/api/client/site").json()["template_progress"]
    assert {key for key, chosen in progress.items() if chosen} == {"about", "promotion", "booking", "career"}
    progress["header"] = True
    saved = client.put("/api/client/site", json={"template_progress": progress})
    assert saved.status_code == 200, saved.text
    assert client.get("/api/client/site").json()["template_progress"] == progress
    assert client.put("/api/client/site", json={"template_progress": {"header": True}}).status_code == 400
    progress["booking"] = False
    assert client.put("/api/client/site", json={"booking_enabled": True, "template_progress": progress}).status_code == 200
    assert client.get("/api/client/site").json()["template_progress"]["booking"] is False
    assert client.put("/api/client/site", json={"booking_enabled": False, "template_progress": progress}).status_code == 200
    assert client.get("/api/client/site").json()["template_progress"]["booking"] is True


def test_legacy_client_keeps_existing_template_choices(tmp_path, monkeypatch):
    monkeypatch.setenv("ADMIN_EMAIL", "admin@example.com")
    monkeypatch.setenv("ADMIN_PASSWORD", "AdminPass123!")
    db_path = tmp_path / "legacy.db"
    with TestClient(create_app(db_path, tmp_path / "uploads")) as legacy:
        make_client(legacy)
        with sqlite3.connect(db_path) as con:
            content = json.loads(con.execute("SELECT content FROM sites WHERE slug='kopi'").fetchone()[0])
            content.pop("template_progress", None)
            con.execute("UPDATE sites SET content=? WHERE slug='kopi'", (json.dumps(content),))
        login(legacy, "owner@kopi.test", "OwnerPass123!")
        progress = legacy.get("/api/client/site").json()["template_progress"]
        assert all(progress.values())
        assert legacy.put("/api/client/site", json={"description": "Still editable"}).status_code == 200
        assert all(legacy.get("/api/client/site").json()["template_progress"].values())


def test_new_template_preview_starts_with_guided_canvas(client):
    make_client(client, ready=False)
    login(client, "owner@kopi.test", "OwnerPass123!")
    progress = client.get("/api/client/site").json()["template_progress"]
    initial = client.post("/api/client/preview?mode=template", json={"template_progress": progress})
    assert initial.status_code == 200, initial.text
    assert "template-next-step" not in initial.text
    assert 'class="ghost-nav"' in initial.text
    assert 'class="ghost-page"' in initial.text
    assert ".restaurant-nav{display:none!important}" in initial.text
    progress["header"] = True
    header = client.post("/api/client/preview?mode=template", json={"template_progress": progress, "header_style": "center"})
    assert header.status_code == 200, header.text
    assert ".restaurant-nav{display:none!important}" not in header.text
    assert "header-center" in header.text
    assert 'class="ghost-nav"' not in header.text
    assert ">Menu</a>" in header.text and ">Locations</a>" in header.text
    assert 'class="ghost-page"' in header.text
    progress["hero"] = True
    main = client.post("/api/client/preview?mode=template", json={"template_progress": progress, "header_style": "center"})
    assert '#home{display:none!important}' not in main.text
    assert '#menu{display:none!important}' in main.text
    assert 'class="ghost-page"' not in main.text


def test_full_photo_template_preview_uses_matching_simple_illustration(client):
    make_client(client, ready=False)
    login(client, "owner@kopi.test", "OwnerPass123!")
    progress = client.get("/api/client/site").json()["template_progress"]
    progress["hero"] = True
    preview = client.post("/api/client/preview?mode=template", json={"template_progress": progress, "hero_layout": "full"})
    assert preview.status_code == 200
    assert 'class="restaurant-hero hero-full hero-size-wide"' in preview.text
    assert "--hero-photo:url('/static/image-placeholder.svg')" in preview.text
    assert ".restaurant-hero.hero-type{background:#f1f1ef!important" in preview.text


def test_navigation_mode_saves_and_separate_pages_render(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.get("/api/client/site").json()["navigation_mode"] == "single"
    response = client.post("/api/client/preview", json={"navigation_mode": "pages"})
    assert response.status_code == 200
    assert 'href="?page=menu"' in response.text
    assert client.get("/api/client/site").json()["navigation_mode"] == "single"
    assert client.put("/api/client/site", json={"navigation_mode": "pages"}).status_code == 200
    assert client.get("/api/client/site").json()["navigation_mode"] == "pages"
    assert client.post("/api/client/publish").status_code == 200
    home = client.get("/s/kopi")
    menu = client.get("/s/kopi?page=menu")
    assert 'href="?page=menu"' in home.text
    assert '<section id="menu"' in menu.text
    assert '<section id="home"' not in menu.text
    assert '<section id="menu"' not in home.text
    assert client.put("/api/client/site", json={"navigation_mode": "invalid"}).status_code == 400


def test_location_layouts_preview_save_and_publish(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.get("/api/client/site").json()["location_style"] == "map"
    for style in ("cards", "list", "map"):
        preview = client.post("/api/client/preview", json={"location_style": style})
        assert preview.status_code == 200
        assert f'location-layout-{style}' in preview.text
        assert "Sample branch" in preview.text
        if style == "cards":
            assert '/static/image-placeholder.svg' in preview.text
    assert client.get("/api/client/site").json()["location_style"] == "map"
    assert client.put("/api/client/site", json={"location_style": "map", "locations": [
        {"name": "Main Branch", "address": "12 Jalan Example, Kuala Lumpur", "hours": "Daily 9-9"},
    ]}).status_code == 200
    assert client.get("/api/client/site").json()["location_style"] == "map"
    client.post("/api/client/publish")
    page = client.get("/s/kopi")
    assert 'location-layout-map' in page.text
    assert "Main Branch" in page.text
    assert "Sample branch" not in page.text
    assert "maps?q=12%20Jalan%20Example" in page.text
    assert client.put("/api/client/site", json={"location_style": "invalid"}).status_code == 400


def test_location_storefront_image_appears_on_cards_only(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    uploaded = client.post("/api/client/upload", files={"file": ("front.png", b"\x89PNG\r\n\x1a\nsample", "image/png")})
    assert uploaded.status_code == 200
    image_url = uploaded.json()["url"]
    branch = {"name": "Main Branch", "address": "12 Jalan Example", "hours": "Daily 9-9", "image_url": image_url}
    preview = client.post("/api/client/preview", json={"location_style": "cards", "locations": [branch]})
    assert preview.status_code == 200
    assert f'src="{image_url}"' in preview.text
    assert client.get("/api/client/site").json()["locations"] == []
    assert client.put("/api/client/site", json={"location_style": "cards", "locations": [branch]}).status_code == 200
    assert client.get("/api/client/site").json()["locations"][0]["image_url"] == image_url
    client.post("/api/client/publish")
    cards = client.get("/s/kopi")
    assert f'src="{image_url}"' in cards.text
    assert client.put("/api/client/site", json={"location_style": "list"}).status_code == 200
    assert f'src="{image_url}"' in client.get("/s/kopi").text
    client.post("/api/client/publish")
    assert f'src="{image_url}"' not in client.get("/s/kopi").text
    assert client.put("/api/client/site", json={"location_style": "cards", "locations": [{**branch, "image_url": "https://example.com/front.png"}]}).status_code == 400


def test_footer_layouts_preview_save_and_publish(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.get("/api/client/site").json()["footer_style"] == "simple"
    for style in ("simple", "information", "visit"):
        preview = client.post("/api/client/preview", json={"footer_style": style})
        assert preview.status_code == 200
        assert f'footer-{style}' in preview.text
    assert client.get("/api/client/site").json()["footer_style"] == "simple"
    assert client.put("/api/client/site", json={"footer_style": "information", "navigation_mode": "pages", "phone": "+60123456789"}).status_code == 200
    client.post("/api/client/publish")
    information = client.get("/s/kopi")
    assert 'footer-information' in information.text
    assert 'href="?page=menu"' in information.text
    assert "+60123456789" in information.text
    assert client.put("/api/client/site", json={"footer_style": "visit", "booking_enabled": True}).status_code == 200
    assert 'footer-information' in client.get("/s/kopi").text
    client.post("/api/client/publish")
    visit = client.get("/s/kopi")
    assert 'footer-visit' in visit.text
    assert 'href="?page=book"' in visit.text
    assert client.put("/api/client/site", json={"footer_style": "invalid"}).status_code == 400


def test_booking_and_career_layouts_are_template_choices(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    site = client.get("/api/client/site").json()
    assert site["booking_style"] == "split"
    assert site["career_style"] == "cards"
    assert site["booking_enabled"] is False
    assert site["career_enabled"] is False
    preview = client.post("/api/client/preview", json={"booking_enabled": True, "career_enabled": True, "booking_style": "centered", "career_style": "list"})
    assert preview.status_code == 200
    assert 'booking-centered' in preview.text
    assert 'career-list' in preview.text
    assert 'Sample role' in preview.text
    assert client.get("/api/client/site").json()["career_style"] == "cards"
    assert client.put("/api/client/site", json={"booking_enabled": True, "career_enabled": True, "booking_style": "centered", "career_style": "list"}).status_code == 200
    assert client.get("/api/client/site").json()["booking_style"] == "centered"
    assert client.get("/api/client/site").json()["career_enabled"] is True
    assert client.put("/api/client/site", json={"booking_style": "invalid"}).status_code == 400
    assert client.put("/api/client/site", json={"career_style": "invalid"}).status_code == 400
    assert client.put("/api/client/site", json={"career_enabled": "yes"}).status_code == 400


def test_template_navigation_respects_booking_and_careers_choices(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    hidden = client.post("/api/client/preview", json={"navigation_mode": "pages", "header_style": "sidebar"})
    assert 'href="?page=careers"' not in hidden.text
    assert 'href="?page=book"' not in hidden.text
    assert 'id="careers"' not in hidden.text
    assert 'id="book"' not in hidden.text
    preview = client.post("/api/client/preview", json={"navigation_mode": "pages", "header_style": "sidebar", "booking_enabled": True, "career_enabled": True})
    assert preview.status_code == 200
    assert 'header-sidebar' in preview.text
    assert 'href="?page=careers"' in preview.text
    assert 'href="?page=book"' in preview.text
    assert 'data-nav-page="careers"' in preview.text
    assert 'data-nav-page="book"' in preview.text
    assert client.put("/api/client/site", json={"booking_enabled": True, "career_enabled": True}).status_code == 200
    client.post("/api/client/publish")
    published = client.get("/s/kopi")
    assert 'href="#careers"' in published.text
    assert 'href="#book"' in published.text
    assert 'No open roles right now.' in published.text
    assert client.put("/api/client/site", json={"booking_enabled": False, "career_enabled": False}).status_code == 200
    assert 'href="#careers"' in client.get("/s/kopi").text
    client.post("/api/client/publish")
    hidden_again = client.get("/s/kopi")
    assert 'href="#careers"' not in hidden_again.text
    assert 'href="#book"' not in hidden_again.text


def test_theme_and_hero_layouts_preview_save_and_publish(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    site = client.get("/api/client/site").json()
    assert site["theme"] == "warm"
    assert site["hero_layout"] == "type"
    for theme in ("warm", "modern", "bold"):
        for hero in ("full", "split", "type"):
            preview = client.post("/api/client/preview", json={"theme": theme, "hero_layout": hero})
            assert preview.status_code == 200
            assert f'theme-{theme}' in preview.text
            assert f'hero-{hero}' in preview.text
            assert "/static/image-placeholder.svg" in preview.text
    assert client.put("/api/client/site", json={"theme": "modern", "hero_layout": "split"}).status_code == 200
    assert client.get("/api/client/site").json()["theme"] == "modern"
    client.post("/api/client/publish")
    published = client.get("/s/kopi")
    assert 'theme-modern' in published.text
    assert 'hero-split' in published.text
    assert "/static/image-placeholder.svg" not in published.text
    assert client.put("/api/client/site", json={"theme": "unknown"}).status_code == 400
    assert client.put("/api/client/site", json={"hero_layout": "unknown"}).status_code == 400


def test_new_customer_preview_uses_simple_graphics_and_one_illustrated_location(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    site = client.get("/api/client/site").json()
    assert (site["hero_layout"], site["menu_style"], site["grid_columns"], site["location_style"], site["footer_style"]) == (
        "type", "list", 1, "map", "simple"
    )
    preview = client.get("/preview")
    assert preview.status_code == 200
    assert '<link rel="icon" href="/static/site-icon.svg">' in preview.text
    assert '/static/image-placeholder.svg' in preview.text
    assert '/static/map-placeholder.svg' in preview.text
    assert 'Sample branch · Central' in preview.text
    assert 'Sample branch · North' not in preview.text
    assert 'maps.google.com/maps' not in preview.text
    assert '/static/hero-sample.png' not in preview.text
    assert '/static/promotion-layout-sample.jpg' not in preview.text


def test_existing_hero_image_keeps_photo_layout(client, tmp_path):
    make_client(client)
    with sqlite3.connect(tmp_path / "site.db") as con:
        row = con.execute("SELECT id, content FROM sites WHERE slug='kopi'").fetchone()
        content = json.loads(row[1])
        content.pop("hero_layout")
        content["hero_url"] = "/uploads/existing-photo.png"
        con.execute("UPDATE sites SET content=? WHERE id=?", (json.dumps(content), row[0]))
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.get("/api/client/site").json()["hero_layout"] == "full"
    assert 'hero-full' in client.get("/preview").text


def test_admin_assigns_template_to_new_client(client):
    assert login(client, "admin@example.com", "AdminPass123!").status_code == 200
    templates = client.get("/api/admin/templates").json()
    assert [t["key"] for t in templates] == ["fnb", "products", "services"] and templates[0]["name"] == "F&B Website"
    r = client.post("/api/admin/clients", json={"name": "Cafe", "slug": "cafe", "email": "o@cafe.test", "password": "OwnerPass123!", "template": "fnb"})
    assert r.status_code == 201 and r.json()["template"] == "fnb"
    assert client.post("/api/admin/clients", json={"name": "Bad", "slug": "bad", "email": "b@x.test", "password": "OwnerPass123!", "template": "nope"}).status_code == 400
    row = next(c for c in client.get("/api/admin/clients").json() if c["slug"] == "cafe")
    assert row["template"] == "fnb" and row["owner_email"] == "o@cafe.test"
    client.post("/api/logout")
    assert login(client, "o@cafe.test", "OwnerPass123!").status_code == 200
    assert client.get("/builder").status_code == 200


def test_template_unlocks_info_once_and_publish_needs_info(client):
    make_client(client, ready=False)
    login(client, "owner@kopi.test", "OwnerPass123!")
    site = client.get("/api/client/site").json()
    assert site["template_complete"] is False and site["info_saved"] is False
    assert client.post("/api/client/publish").status_code == 400
    progress = {step: True for step in site["template_progress"]}
    saved = client.put("/api/client/site", json={"template_progress": progress, "info_saved": True})
    assert saved.status_code == 200, saved.text
    assert saved.json()["template_complete"] is True
    assert saved.json()["info_saved"] is True
    assert client.post("/api/client/publish").status_code == 200


def test_publish_blocked_until_info_saved_and_flags_never_revert(client):
    make_client(client, ready=False)
    login(client, "owner@kopi.test", "OwnerPass123!")
    progress = {step: True for step in client.get("/api/client/site").json()["template_progress"]}
    done = client.put("/api/client/site", json={"template_progress": progress})
    assert done.json()["template_complete"] is True and done.json()["info_saved"] is False
    blocked = client.post("/api/client/publish")
    assert blocked.status_code == 400 and "website info" in blocked.json()["detail"]
    assert client.put("/api/client/site", json={"info_saved": True}).json()["info_saved"] is True
    assert client.post("/api/client/publish").status_code == 200
    progress["menu"] = False
    again = client.put("/api/client/site", json={"template_progress": progress}).json()
    assert again["template_complete"] is True and again["info_saved"] is True
    assert client.post("/api/client/publish").status_code == 200


def test_info_saved_is_ignored_before_template_is_complete(client):
    make_client(client, ready=False)
    login(client, "owner@kopi.test", "OwnerPass123!")
    result = client.put("/api/client/site", json={"info_saved": True}).json()
    assert result["template_complete"] is False and result["info_saved"] is False


def test_hero_size_defaults_by_layout_and_is_a_saved_choice(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.get("/api/client/site").json()["hero_size"] == ""
    def preview(layout, size):
        response = client.post("/api/client/preview", json={"hero_layout": layout, "hero_size": size})
        assert response.status_code == 200
        return response.text
    assert "hero-size-wide" in preview("full", "") and "hero-size-card" not in preview("full", "")
    assert "hero-size-card" in preview("split", "") and "hero-size-card" in preview("type", "")
    assert "hero-size-card" in preview("full", "card") and "hero-size-wide" in preview("split", "wide") and "hero-size-wide" in preview("type", "wide")
    assert client.put("/api/client/site", json={"hero_layout": "split", "hero_size": "wide"}).status_code == 200
    assert client.get("/api/client/site").json()["hero_size"] == "wide"
    assert client.put("/api/client/site", json={"hero_size": "huge"}).status_code == 400
    assert client.post("/api/client/preview", json={"hero_size": "huge"}).status_code == 400


def test_hero_and_about_videos_survive_save_and_publish(client, tmp_path):
    created = make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    movie = b"\x00\x00\x00\x18ftypisom" + b"\x00" * 64
    uploaded = client.post("/api/client/video", files={"file": ("story.mp4", movie, "video/mp4")})
    assert uploaded.status_code == 200, uploaded.text
    video_url = uploaded.json()["url"]
    about = {"title": "Our story", "description": "First chapter", "image_url": "", "media": "video", "video_url": video_url}
    extra = {"title": "Our team", "description": "Second chapter", "layout": "split", "media": "video", "image_url": "", "video_url": video_url}
    draft = {"hero_layout": "full", "hero_media": "video", "hero_video_url": video_url,
             "about_enabled": True, "about_count": "multiple", "about": about, "about_sections": [extra]}
    saved = client.put("/api/client/site", json=draft)
    assert saved.status_code == 200, saved.text
    reloaded = client.get("/api/client/site").json()
    assert reloaded["hero_video_url"] == video_url
    assert reloaded["about"]["video_url"] == video_url
    assert reloaded["about_sections"] == [extra]
    preview = client.post("/api/client/preview?mode=info", json=draft)
    assert preview.status_code == 200, preview.text
    assert preview.text.count(f'src="{video_url}"') == 3
    assert client.post("/api/client/publish").status_code == 200
    assert wait_for_publish(client)["state"] == "live"
    released = next(path for path in (tmp_path / "releases" / str(created["id"])).iterdir() if path.is_dir())
    assert (released / "index.html").is_file()
    assert (released / "index.html").read_text(encoding="utf-8").count(f'src="{video_url}"') == 3
    assert (released / video_url.lstrip("/")).read_bytes() == movie


def test_video_upload_and_site_references_are_validated(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.post("/api/client/video", files={"file": ("bad.mp4", b"not a video", "video/mp4")}).status_code == 400
    assert client.put("/api/client/site", json={"hero_media": "video", "hero_video_url": "/uploads/999/" + "a" * 32 + ".mp4"}).status_code == 400


def wait_for_publish(client, states=("live", "failed", "offline"), timeout=10):
    import time
    deadline = time.time() + timeout
    while time.time() < deadline:
        status = client.get("/api/client/publish-status").json()
        if status["state"] in states:
            return status
        time.sleep(0.05)
    raise AssertionError(f"publish did not finish: {status}")


def test_publish_runs_in_the_background_and_ends_live(client, tmp_path):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.get("/api/client/publish-status").json()["state"] == "idle"
    assert client.put("/api/client/site", json={"business_name": "Published Name"}).status_code == 200
    published = client.post("/api/client/publish")
    assert published.status_code == 200
    assert published.json()["publish"]["state"] in ("building", "uploading", "live")
    status = wait_for_publish(client)
    assert status["state"] == "live" and status["live_at"] and status["host"] == "webaas" and status["uploads"] is False
    releases = [path for path in (tmp_path / "releases" / "1").iterdir() if path.is_dir()]
    assert len(releases) == 1
    published_html = (releases[0] / "index.html").read_text(encoding="utf-8")
    assert "Published Name" in published_html
    assert "Made with webaas" not in published_html
    assert '<link rel="icon" href="/static/site-icon.svg">' in published_html
    assert (releases[0] / "static" / "site-icon.svg").is_file()
    assert (releases[0] / "static" / "style.css").is_file()
    assert not (releases[0] / "static" / "builder.js").exists()


def test_release_keeps_only_last_three_and_ignores_unpublished_edits(client, tmp_path):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    for _ in range(4):
        assert client.post("/api/client/publish").status_code == 200
        wait_for_publish(client)
    assert client.put("/api/client/site", json={"business_name": "Unpublished Draft Name"}).status_code == 200
    folders = [path for path in (tmp_path / "releases" / "1").iterdir() if path.is_dir()]
    assert len(folders) == 3 and not any(path.name.startswith(".") for path in folders)
    assert "Unpublished Draft Name" not in (sorted(folders)[-1] / "index.html").read_text(encoding="utf-8")


def test_failed_build_reports_failure_but_keeps_the_site_published(client, monkeypatch):
    import app as app_module
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    def broken(*args, **kwargs):
        raise OSError("disk full")
    monkeypatch.setattr(app_module, "export_site", broken)
    assert client.post("/api/client/publish").status_code == 200
    status = wait_for_publish(client)
    assert status["state"] == "failed" and status["error"] == "disk full" and status["step"] == "preparing"
    assert client.get("/api/client/site").json()["published"] is True


def test_hosting_provider_can_be_swapped_and_receives_each_release(client, tmp_path):
    from hosting import FolderHosting
    client.app.state.hosting = FolderHosting(tmp_path / "webroot")
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.put("/api/client/site", json={"business_name": "First Version"}).status_code == 200
    client.post("/api/client/publish")
    status = wait_for_publish(client)
    assert status["state"] == "live" and status["host"] == "Web folder" and status["uploads"] is True
    assert "First Version" in (tmp_path / "webroot" / "kopi" / "index.html").read_text(encoding="utf-8")
    assert client.put("/api/client/site", json={"business_name": "Second Version"}).status_code == 200
    client.post("/api/client/publish")
    wait_for_publish(client)
    assert "Second Version" in (tmp_path / "webroot" / "kopi" / "index.html").read_text(encoding="utf-8")
    assert not [path for path in (tmp_path / "webroot").iterdir() if path.name.startswith(".")]


def test_failed_upload_keeps_the_previous_live_version(client, tmp_path):
    from hosting import DeployResult, FolderHosting
    class Flaky(FolderHosting):
        fail = False
        def deploy(self, site_key, release_dir):
            return DeployResult(False, "connection lost") if self.fail else super().deploy(site_key, release_dir)
    provider = Flaky(tmp_path / "webroot")
    client.app.state.hosting = provider
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.put("/api/client/site", json={"business_name": "Stable Version"}).status_code == 200
    client.post("/api/client/publish")
    wait_for_publish(client)
    provider.fail = True
    assert client.put("/api/client/site", json={"business_name": "Broken Update"}).status_code == 200
    client.post("/api/client/publish")
    status = wait_for_publish(client)
    assert status["state"] == "failed" and status["step"] == "sending" and status["error"] == "connection lost"
    assert "Stable Version" in (tmp_path / "webroot" / "kopi" / "index.html").read_text(encoding="utf-8")


def test_unpublish_takes_hosted_copy_offline_and_removes_releases(client, tmp_path):
    from hosting import FolderHosting
    client.app.state.hosting = FolderHosting(tmp_path / "webroot")
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    client.post("/api/client/publish")
    wait_for_publish(client)
    response = client.post("/api/client/unpublish")
    assert response.status_code == 200 and response.json()["publish"]["state"] == "offline"
    assert "temporarily unavailable" in (tmp_path / "webroot" / "kopi" / "index.html").read_text(encoding="utf-8")
    assert not (tmp_path / "releases" / "1" / "index.html").exists()
    assert not [path for path in (tmp_path / "releases" / "1").glob("*") if path.is_dir()]


def test_admin_downloads_generated_website_files(client):
    import io
    import zipfile
    created = make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    client.post("/api/client/publish")
    wait_for_publish(client)
    client.post("/api/logout")
    assert client.get(f"/api/admin/clients/{created['id']}/export.zip").status_code in (401, 403)
    login(client, "admin@example.com", "AdminPass123!")
    row = next(item for item in client.get("/api/admin/clients").json() if item["id"] == created["id"])
    assert row["release_built_at"]
    response = client.get(f"/api/admin/clients/{created['id']}/export.zip")
    assert response.status_code == 200 and response.headers["content-type"] == "application/zip"
    assert 'filename="kopi-website.zip"' in response.headers["content-disposition"]
    with zipfile.ZipFile(io.BytesIO(response.content)) as bundle:
        assert "index.html" in bundle.namelist() and "static/site.js" in bundle.namelist()
        assert "static/builder.js" not in bundle.namelist()
    assert client.get("/api/admin/clients/9999/export.zip").status_code == 404


def test_basic_plan_cannot_use_video(client):
    make_client(client, plan="basic")
    login(client, "owner@kopi.test", "OwnerPass123!")
    video = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 64
    assert client.post("/api/client/video", files={"file": ("a.mp4", video, "video/mp4")}).status_code == 403
    assert client.put("/api/client/site", json={"hero_layout": "full", "hero_media": "video"}).status_code == 403
    assert client.put("/api/client/site", json={"about": {"title": "", "description": "", "image_url": "", "media": "video", "video_url": ""}}).status_code == 403
    ok = client.put("/api/client/site", json={"hero_layout": "full", "hero_media": "photo"})
    assert ok.status_code == 200, ok.text


def test_about_media_positions_save_preview_publish_and_validate(client, tmp_path):
    created = make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    extra = {"title": "Our team", "description": "Meet us", "layout": "split", "media": "photo", "image_url": "", "video_url": "", "image_position": "left"}
    draft = {"about_enabled": True, "about_count": "multiple", "about": {"title": "Story", "description": "Hello", "image_url": "", "image_position": "right"}, "about_sections": [extra]}
    assert client.put("/api/client/site", json=draft).status_code == 200
    saved = client.get("/api/client/site").json()
    assert saved["about"]["image_position"] == "right"
    assert saved["about_sections"][0]["image_position"] == "left"
    preview = client.post("/api/client/preview?mode=info", json=draft)
    assert 'concept-about-extra media-left' in preview.text
    assert client.post("/api/client/publish").status_code == 200
    assert wait_for_publish(client)["state"] == "live"
    release = next(path for path in (tmp_path / "releases" / str(created["id"])).iterdir() if path.is_dir())
    assert 'concept-about-extra media-left' in (release / "index.html").read_text(encoding="utf-8")
    for payload in [{"about": {**draft["about"], "image_position": "top"}}, {"about_sections": [{**extra, "image_position": "top"}]}]:
        assert client.put("/api/client/site", json=payload).status_code == 400
        assert client.post("/api/client/preview", json=payload).status_code == 400


@pytest.mark.parametrize("plan", ["basic", "premium"])
def test_multiple_about_sections_require_premium(client, tmp_path, plan):
    make_client(client, plan=plan)
    login(client, "owner@kopi.test", "OwnerPass123!")
    page = client.get("/builder").text
    assert ('name="concept-about-count" value="multiple"' in page) == (plan == "premium")
    assert client.put("/api/client/site", json={"about_enabled": True, "about_count": "one", "about_sections": []}).status_code == 200
    extra = {"title": "Team", "description": "People", "layout": "split", "media": "photo", "image_url": "", "video_url": ""}
    expected = 403 if plan == "basic" else 200
    for changes in ({"about_count": "multiple"}, {"about_sections": [extra]}):
        assert client.post("/api/client/preview", json=changes).status_code == expected
        assert client.put("/api/client/site", json=changes).status_code == expected
    if plan == "basic":
        # Plan restrictions apply when saving inputs, not when publishing an existing draft.
        with sqlite3.connect(tmp_path / "site.db") as con:
            raw = json.loads(con.execute("SELECT content FROM sites WHERE slug='kopi'").fetchone()[0])
            raw.update(about_count="multiple", about_sections=[extra])
            con.execute("UPDATE sites SET content=? WHERE slug='kopi'", (json.dumps(raw),))
        assert client.post("/api/client/publish").status_code == 200
