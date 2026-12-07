import pytest
from fastapi.testclient import TestClient

from app import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ADMIN_EMAIL", "admin@example.com")
    monkeypatch.setenv("ADMIN_PASSWORD", "AdminPass123!")
    with TestClient(create_app(tmp_path / "site.db", tmp_path / "uploads")) as test_client:
        yield test_client


def create_client(client, template, plan="premium"):
    assert client.post("/api/login", json={"email": "admin@example.com", "password": "AdminPass123!"}).status_code == 200
    response = client.post("/api/admin/clients", json={
        "name": "Example Business", "slug": "example", "email": "owner@example.test",
        "password": "OwnerPass123!", "template": template, "plan": plan,
    })
    assert response.status_code == 201, response.text
    client.post("/api/logout")
    assert client.post("/api/login", json={"email": "owner@example.test", "password": "OwnerPass123!"}).status_code == 200
    return response.json()


def publish(client):
    progress = {step: True for step in client.get("/api/client/site").json()["template_progress"]}
    assert client.put("/api/client/site", json={"template_progress": progress, "info_saved": True}).status_code == 200
    response = client.post("/api/client/publish")
    assert response.status_code in (200, 202), response.text


def test_admin_assigns_shared_product_template_and_plan(client):
    client.post("/api/login", json={"email": "admin@example.com", "password": "AdminPass123!"})
    templates = client.get("/api/admin/templates").json()
    assert {entry["key"] for entry in templates} >= {"fnb", "products", "services"}
    client.post("/api/logout")
    created = create_client(client, "products", "basic")
    assert (created["template"], created["plan"]) == ("products", "basic")
    site = client.get("/api/client/site").json()
    assert site["template"] == "products"
    assert site["menu_style"] == "list"
    assert site["grid_columns"] == 3
    builder = client.get("/builder").text
    assert "Products layout" in builder
    assert "Add product" in builder
    assert "Restaurant name" not in builder
    assert 'data-panel="booking-style"' not in builder
    assert client.put("/api/client/site", json={"booking_enabled": True}).status_code == 403


def test_product_site_uses_product_copy_and_cards(client):
    create_client(client, "products")
    assert client.put("/api/client/site", json={"booking_enabled": True}).status_code == 400
    item = {"name": "Canvas bag", "description": "Cotton", "price": "RM 25", "category": "Accessories"}
    assert client.put("/api/client/site", json={"menu": [item]}).status_code == 200
    preview = client.post("/api/client/preview", json={}).text
    assert "Our Products" in preview
    assert "Explore our products" in preview
    assert "Canvas bag" in preview
    assert "Book a table" not in preview
    publish(client)
    public = client.get("/s/example")
    assert public.status_code == 200
    assert "Our Products" in public.text
    assert "Canvas bag" in public.text


def test_service_appointment_request_uses_selected_service(client):
    create_client(client, "services")
    service = {"name": "Haircut", "description": "Cut and style", "price": "From RM 50", "category": "Hair", "duration": "45 minutes"}
    assert client.put("/api/client/site", json={"menu": [service], "booking_enabled": True}).status_code == 200
    builder = client.get("/builder").text
    assert "Services layout" in builder
    assert 'data-stage="bookings"' not in builder
    assert 'id="panel-bookings"' not in builder
    assert "Duration" in builder
    assert 'name="menu-source" value="upload"' not in builder
    preview = client.post("/api/client/preview", json={}).text
    assert "Our Services" in preview
    assert "45 minutes" in preview
    assert "Appointment enquiry" in preview
    assert "Guests" not in preview
    publish(client)
    booking = client.post("/api/public/example/bookings", json={
        "name": "Amira", "email": "amira@example.test", "phone": "+60123456789",
        "date": "2099-12-20", "time": "10:00", "service": "Haircut", "note": "Morning preferred",
    })
    assert booking.status_code == 201, booking.text
    saved = client.get("/api/client/bookings").json()[0]
    assert "Haircut" in saved["note"]
    assert saved["guests"] == 1
    assert client.post("/api/public/example/bookings", json={
        "name": "Amira", "email": "amira@example.test", "phone": "+60123456789",
        "date": "2099-12-20", "time": "10:00", "service": "Unknown",
    }).status_code == 400


def test_service_appointments_need_a_listed_service_before_publish(client):
    create_client(client, "services")
    progress = {step: True for step in client.get("/api/client/site").json()["template_progress"]}
    assert client.put("/api/client/site", json={
        "booking_enabled": True, "template_progress": progress, "info_saved": True,
    }).status_code == 200
    assert client.post("/api/client/publish").status_code == 400
