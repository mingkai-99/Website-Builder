# Customer DNS Guidance Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Show usable customer DNS instructions in the Premium builder.

**Architecture:** Pass a configured public IPv4 to the builder template. Update the displayed record when the customer edits their domain and allow copying it. Keep server setup and activation manual.

**Tech Stack:** FastAPI, Jinja2, browser JavaScript, pytest, Node test runner.

**Spec:** `docs/superpowers/specs/2026-12-02-customer-dns-guidance-design.md`

## Global Constraints

- Work locally; do not deploy to staging.
- Do not silently claim DNS or HTTPS are configured.

## Review Focus

- Empty domain should not display a misleading record.
- Missing configured IP should not show a guessed address.
- An entered domain must be treated as text, not HTML.
- Copying must include the exact record shown.
- Basic clients should not gain Premium controls.

---

### Task 1: Customer DNS guidance

**Files:** `app.py`, `templates/builder.html`, `static/builder.js`, `deploy/staging/sitegenie-staging.env.example`, `deploy/staging/README.md`, `tests/test_app.py`, `tests/test_builder_dns.mjs`.

**Interfaces:** `SITEGENIE_PUBLIC_IPV4` provides the A-record destination; builder DOM ids `custom-domain`, `dns-record`, `dns-name`, `dns-value`, and `copy-dns-record` provide display and copying.

- [x] Write tests for configured and missing destinations, dynamic domain display, and copying.
- [x] Run focused tests and confirm failure for missing feature.
- [x] Implement the backend template value and panel behavior.
- [x] Run focused tests, then the project test suite and syntax checks.
- [x] Inspect the diff and report local-only status.
