# Admin Domain Activation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Make one admin action verify a customer's DNS, provision isolated Nginx and HTTPS routing, test the published site, and activate its domain only on success.

**Architecture:** The unprivileged web app queues a validated request and exposes status. A root-owned systemd worker processes requests from a dedicated directory, manages only SiteGenie customer Nginx files, obtains certificates with Certbot, atomically activates the still-published domain in PostgreSQL, and records outcomes. The admin UI polls to display progress; activation does not depend on an open browser.

**Tech Stack:** FastAPI, Python stdlib, systemd, Nginx, Certbot, browser JavaScript, pytest, Node tests.

**Spec:** `docs/superpowers/specs/2026-12-02-admin-domain-activation-design.md`

## Global Constraints

- No customer DNS changes and no staging deployment in this local implementation.
- Preserve `NoNewPrivileges=true` and the shared Waybia Nginx site.
- A failed setup leaves `domain_active=0` and gives the admin a retryable error.
- Use `SITEGENIE_PUBLIC_IPV4` and deployment settings, not a hardcoded customer target.

## Review Focus

- Changing a pending domain during provisioning cannot activate the old request.
- Two clicks cannot queue overlapping work.
- A domain already owned by another Nginx site cannot be taken over.
- Certbot or Nginx failure cannot mark a domain active or leave invalid Nginx configuration.
- The helper accepts only validated hostnames and fixed command arguments.

---

### Task 1: Admin activation request and status

**Files:** `app.py`, `tests/test_app.py`, `static/admin.js`, `templates/admin.html`.

**Interfaces:** `POST /api/admin/clients/{id}/domain/activate` queues; `GET /api/admin/clients/{id}/domain/status` reports pending, failed, or active. `SITEGENIE_DOMAIN_ACTIVATION_DIR` enables the worker path.

- [x] Write failing tests for unpublished, unconfigured, duplicate, and changed-domain requests, and successful helper result.
- [x] Run focused tests and confirm expected failures.
- [x] Implement queue, status reconciliation, and UI polling.
- [x] Run focused tests and syntax checks.

### Task 2: Scoped host helper

**Files:** `scripts/provision_custom_domains.py`, `tests/test_domain_provisioner.py`.

**Interfaces:** Reads request JSON from `requests/`, writes outcome JSON in `status/`; consumes deployment IP, certificate email, upstream, ACME webroot, and dedicated Nginx directory.

- [x] Write failing tests for DNS, hostname conflict, Nginx failure, certificate failure, and successful HTTPS check.
- [x] Run focused tests and confirm expected failures.
- [x] Implement isolated, retryable provisioning with fixed subprocess arguments and rollback of invalid configuration.
- [x] Run focused tests.

### Task 3: Staging installation and verification

**Files:** `deploy/staging/sitegenie-domain-provision.service`, `deploy/staging/sitegenie-domain-provision.path`, `deploy/staging/sitegenie-domain-provision.timer`, `deploy/staging/install-domain-provisioner.sh`, `deploy/staging/sitegenie-staging.env.example`, `deploy/staging/README.md`.

- [x] Add the one-time root installation and environment settings without changing Waybia's site.
- [x] Check shell syntax and systemd unit contents locally.
- [x] Run the full Python and Node suites, inspect diff, and report that a real certificate test remains for staging.
