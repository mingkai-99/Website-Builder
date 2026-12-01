import json
import os
import sqlite3
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ADMIN_EMAIL", "admin@example.com")
    monkeypatch.setenv("ADMIN_PASSWORD", "AdminPass123!")
    app = create_app(tmp_path / "site.db", tmp_path / "uploads")
    with TestClient(app) as test_client:
        yield test_client


def login(client, email, password):
    return client.post("/api/login", json={"email": email, "password": password})


def make_client(client, name="Kopi & Co", slug="kopi", email="owner@kopi.test", password="OwnerPass123!", plan="premium"):
    assert login(client, "admin@example.com", "AdminPass123!").status_code == 200
    response = client.post("/api/admin/clients", json={"name": name, "slug": slug, "email": email, "password": password, "plan": plan})
    assert response.status_code == 201, response.text
    client.post("/api/logout")
    return response.json()


def test_builder_guides_menu_and_publishing(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    builder = client.get("/builder")
    assert builder.status_code == 200
    page = builder.text
    assert 'id="menu-layout-settings" class="panel subpanel inline-option-settings" hidden' in page
    assert 'id="publish-review"' in page
    assert 'id="live-site-link"' in page
    assert 'id="reset-draft"' in page
    assert 'data-template-panel="hero"' in page
    assert 'data-template-panel="about-style"' in page
    assert 'data-template-panel="promotion-style"' in page
    assert 'data-template-panel="style"' in page


def test_admin_creates_client_and_client_can_login(client):
    assert login(client, "admin@example.com", "wrong").status_code == 401
    created = make_client(client)
    assert created["slug"] == "kopi"
    assert login(client, "owner@kopi.test", "OwnerPass123!").status_code == 200
    assert client.get("/api/client/site").json()["name"] == "Kopi & Co"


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
    for blocked in ({"theme": "custom"}, {"promotion_enabled": True}, {"booking_enabled": True}, {"career_enabled": True}, {"custom_domain": "kopi.example.com"}):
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
    assert 'data-panel="hero">3. Main<' in page
    assert 'data-panel="promotion-style"' not in page
    assert 'data-panel="booking-style"' not in page
    assert 'data-panel="career-style"' not in page
    assert 'data-theme="custom" type="button" hidden' in page
    assert 'data-stage="domain"' not in page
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
    assert '/static/menu-upload-single.svg' in builder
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
    assert 'data-panel="booking-style">8. Reservation layout</button>' in template_tab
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


def test_domain_routes_only_published_site(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.put("/api/client/site", json={"custom_domain": "kopi.example.com"}).status_code == 200
    assert client.get("/", headers={"host": "kopi.example.com"}).status_code == 404
    client.post("/api/client/publish")
    assert client.get("/", headers={"host": "kopi.example.com"}).status_code == 404
    client.post("/api/logout")
    login(client, "admin@example.com", "AdminPass123!")
    assert client.post("/api/admin/clients/1/domain/activate").status_code == 200
    assert client.get("/", headers={"host": "kopi.example.com"}).status_code == 200


def test_domain_draft_does_not_interrupt_live_domain(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    assert client.put("/api/client/site", json={"custom_domain": "old.example.com"}).status_code == 200
    assert client.post("/api/client/publish").status_code == 200
    client.post("/api/logout")
    login(client, "admin@example.com", "AdminPass123!")
    assert client.post("/api/admin/clients/1/domain/activate").status_code == 200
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
        assert '/static/promotion-layout-sample.jpg' in preview.text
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
    assert 'class="about-image" src="/static/about-layout-sample.jpg"' in preview.text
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
    for stage in ('template', 'info', 'domain', 'publish', 'bookings'):
        assert f'data-stage="{stage}"' in page.text
    assert 'id="panel-locations"' in page.text
    assert 'data-panel="about-style"' in page.text
    assert 'id="panel-about"' in page.text


def test_menu_template_examples_stay_out_of_saved_and_published_site(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    preview = client.get("/preview")
    assert preview.status_code == 200
    assert "Menu item 1" in preview.text
    assert '/static/promotion-layout-sample.jpg' in preview.text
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
    assert client.get("/api/client/site").json()["location_style"] == "cards"
    for style in ("cards", "list", "map"):
        preview = client.post("/api/client/preview", json={"location_style": style})
        assert preview.status_code == 200
        assert f'location-layout-{style}' in preview.text
        assert "Sample branch" in preview.text
        if style == "cards":
            assert '/static/locations-layout-sample.jpg' in preview.text
    assert client.get("/api/client/site").json()["location_style"] == "cards"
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
            assert "/static/hero-sample.png" in preview.text
    assert client.put("/api/client/site", json={"theme": "modern", "hero_layout": "split"}).status_code == 200
    assert client.get("/api/client/site").json()["theme"] == "modern"
    client.post("/api/client/publish")
    published = client.get("/s/kopi")
    assert 'theme-modern' in published.text
    assert 'hero-split' in published.text
    assert "/static/hero-sample.png" not in published.text
    assert client.put("/api/client/site", json={"theme": "unknown"}).status_code == 400
    assert client.put("/api/client/site", json={"hero_layout": "unknown"}).status_code == 400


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
    assert [t["key"] for t in templates] == ["fnb"] and templates[0]["name"] == "F&B Website"
    r = client.post("/api/admin/clients", json={"name": "Cafe", "slug": "cafe", "email": "o@cafe.test", "password": "OwnerPass123!", "template": "fnb"})
    assert r.status_code == 201 and r.json()["template"] == "fnb"
    assert client.post("/api/admin/clients", json={"name": "Bad", "slug": "bad", "email": "b@x.test", "password": "OwnerPass123!", "template": "nope"}).status_code == 400
    row = next(c for c in client.get("/api/admin/clients").json() if c["slug"] == "cafe")
    assert row["template"] == "fnb" and row["owner_email"] == "o@cafe.test"
    client.post("/api/logout")
    assert login(client, "o@cafe.test", "OwnerPass123!").status_code == 200
    assert client.get("/builder").status_code == 200
