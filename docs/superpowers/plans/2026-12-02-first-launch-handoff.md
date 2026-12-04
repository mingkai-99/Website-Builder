# First Launch Handoff Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Make first launch an explicit client review-link handoff followed by one admin domain approval.

**Architecture:** Preserve existing publishing and domain activation APIs. Update builder copy and button states for public review-link publishing. Update the admin table to distinguish review-ready sites from activated domains and put the review link beside the approval action.

**Tech Stack:** FastAPI, vanilla JavaScript, HTML, pytest, Node tests.

**Spec:** `docs/superpowers/specs/2026-12-02-first-launch-handoff-design.md`

## Global Constraints

- `/s/{slug}` is public after client publishing.
- Admin domain approval is required before custom-domain routing.
- Later client publishes on the same domain remain live without another approval.
- A domain change requires new approval.

## Review Focus

- Draft sites cannot be approved.
- Client copy must not imply the SiteGenie review link is private.
- Admin must have a clear link to inspect the published site before approval.
- Sites without a custom domain remain clearly live on SiteGenie.

---

### Task 1: Pin the launch boundary

**Files:** `tests/test_app.py`.

- [x] Add a test that later publishes keep an activated domain and changing domains requires new approval.
- [x] Run the focused backend tests.

### Task 2: Client and admin handoff copy

**Files:** `templates/builder.html`, `static/builder.js`, `templates/admin.html`, `static/admin.js`, `tests/test_admin_domain.mjs`, `tests/test_builder_publish.mjs`.

- [x] Write failing tests for review-link and admin approval states.
- [x] Implement labels, status copy, and the admin review link.
- [x] Run Node and Python tests.
