# F&B Site Platform Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a runnable first version of a multi-client F&B website platform.

**Architecture:** FastAPI serves admin and client pages and public restaurant sites. SQLite stores tenants, content, sessions, and bookings; uploaded images live under a local uploads directory.

**Tech Stack:** Python 3.11+, FastAPI, Jinja2, SQLite, pytest.

**Spec:** `docs/superpowers/specs/2026-11-24-fnb-site-platform-design.md`

## Global Constraints
- Keep client data isolated by authenticated client ID.
- Public pages show only published restaurants.
- Menu styles are list, flipbook, and categories, with small settings after style selection.

## Review Focus
- Cross-client updates must be rejected.
- An unpublished site must not be public.
- Duplicate slugs and domains must be rejected.
- Invalid upload types must be rejected.
- Booking must be unavailable when disabled.

---

### Task 1: Data and authentication
**Files:** `app.py`, `tests/test_app.py`, `requirements.txt`
**Interfaces:** `create_app(db_path, upload_dir) -> FastAPI`; role-aware session helpers.
- [x] Write failing tests for admin login, client creation, client login, and invalid inputs.
- [x] Run tests and confirm expected failures.
- [x] Implement database schema, password hashing, sessions, and role checks.
- [x] Run tests to green.

### Task 2: Builder and public content
**Files:** `app.py`, `templates/*.html`, `static/style.css`, `static/builder.js`, `tests/test_app.py`
**Interfaces:** Client save/publish endpoints; public slug and host routes.
- [x] Write failing tests for content saving, unpublished visibility, and domain routing.
- [x] Run tests and confirm expected failures.
- [x] Implement pages, API routes, and three-style menu setup.
- [x] Run tests to green.

### Task 3: Media and bookings
**Files:** `app.py`, `templates/*.html`, `tests/test_app.py`, `README.md`
**Interfaces:** Upload endpoint and booking request/status endpoints.
- [x] Write failing tests for upload validation and booking enabled/disabled behavior.
- [x] Run tests and confirm expected failures.
- [x] Implement uploads and bookings.
- [x] Run tests, compile checks, and a live HTTP smoke test.
