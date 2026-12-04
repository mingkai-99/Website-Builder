# Admin Edit Client Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Let admins edit a restaurant's account details from the sidebar.

**Architecture:** Add one admin-only PATCH endpoint for name, owner email, and optional password. Add a sidebar view with a restaurant selector and edit form; refresh the client list after saving.

**Tech Stack:** FastAPI, SQLite/PostgreSQL database adapter, vanilla JavaScript, pytest, Node tests.

**Spec:** `docs/superpowers/specs/2026-12-02-admin-edit-client-design.md`

## Global Constraints

- Preserve site address, template, plan, website content, publication, domain, and sessions.
- Only an admin can update another client's account.
- Blank password means no password change.

## Review Focus

- Duplicate email leaves both site and user unchanged.
- Password updates authenticate with the new password; blank password preserves the old one.
- Unknown IDs and unauthorized requests make no changes.

---

### Task 1: Account update API

**Files:** `app.py`, `tests/test_app.py`.

- [x] Write and run failing API tests for a successful update, blank password, duplicate email, and authorization.
- [x] Implement the transactional admin PATCH endpoint.
- [x] Run focused API tests.

### Task 2: Admin edit view

**Files:** `templates/admin.html`, `static/admin.js`, `static/style.css`, `tests/test_admin_domain.mjs`.

- [x] Write and run failing UI tests for the sidebar view, form population, and save feedback.
- [x] Implement the edit view and selector using the existing admin client list.
- [x] Run Node and Python verification.
