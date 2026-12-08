# Explicit Domain Setup Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Saved previews and visible, independently tracked domain actions.
**Architecture:** Extend existing routes and builder. Keep saved and published content separate; persist domain progress per site and hostname.
**Tech Stack:** FastAPI, Jinja, vanilla JavaScript, pytest, Node tests.
**Spec:** docs/superpowers/specs/2026-12-08-domain-setup-design.md

## Global Constraints
- Local implementation only; preserve existing uncommitted hosting fix.
- Admin-only Cloudflare registration; client checks never register or publish.
- Normalize HTTPS addresses; never generate a staging A record for Cloudflare.

## Review Focus
- Saved drafts cannot leak into the published /s route or Cloudflare.
- URL credentials, ports, paths, IPs and invalid hostnames must be rejected.
- Changing the address invalidates previous domain checks.
- Missing Cloudflare configuration and DNS failures must produce retryable errors.
- DNS verification must compare the assigned Pages target; HTTPS pending must stay pending.

### Task 1: Saved preview and address
Files: app.py, domain_setup.py, tests/test_domain_setup.py.
- [x] Write failing tests for saved preview isolation, independent save and URL normalization.
- [x] Implement GET /review/{slug}, PUT /api/client/domain and domain helper validation.
- [x] Run targeted tests.

### Task 2: Independent progress and checks
Files: app.py, domain_setup.py, hosting.py, tests/test_domain_setup.py.
- [x] Write failing tests for ownership, durable domain-specific state, DNS target matching and HTTPS pending.
- [x] Implement GET /api/client/domain, POST /api/client/domain/check-dns and check-https; retain admin registration endpoint and expose its state to client.
- [x] Run targeted tests.

### Task 3: Visible cards and verification
Files: templates/builder.html, static/builder.js, static/style.css, tests/test_builder_publish.mjs.
- [x] Add tests for Cloudflare wording, independent buttons and saved preview URL.
- [x] Implement visible preview/address/upload/connection/DNS cards, per-action pending/errors, refresh status on load and action completion.
- [x] Run Python suite, JS tests and syntax checks. Review diff and inspect local page.

Execution ruling: user requested implementation in their local environment; work in C:/Project4, preserve existing edits, and do not deploy or push. Implement inline without further approval because this flow was explicitly approved.

## Completion evidence
Local demo refinement implemented and reviewed. 14 domain-flow backend tests, 5 hosting tests and missing-DNS-destination regression passed (20 targeted checks); 77 JavaScript tests passed. Real Cloudflare activation compatibility checks also passed. Browser flow verified save address, demo upload, simulated admin connection, DNS verified, HTTPS ready, local website links and refresh persistence. Full Python run: 225 passed, 3 skipped, 2 failures; missing-DNS wording was corrected and passed rerun, while existing Edge hero-video layout failure remains (also failed on baseline earlier). No deployment or push.

Ruling: shared preview serves only media referenced by saved content; unused unpublished media stays private. Demo publication mode is tagged so it cannot authorize real activation. Windows status reads and atomic replacements share a reentrant lock after reproducing a polling/rename race.
