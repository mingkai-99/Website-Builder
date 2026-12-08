# Automatic Pages Projects Implementation Plan

> Execute inline using superpowers:executing-plans; the user has requested local implementation of the agreed flow.

**Goal:** First upload provisions a client's Cloudflare destination and subsequent uploads reuse it.

**Architecture:** Add a persistent assignment table for SQLite and PostgreSQL; bind a per-site provider from that assignment. Provision only inside the background publisher under the existing deployment lock. Keep explicit environment mappings and demo behavior.

**Tech stack:** Python, FastAPI, SQLite/PostgreSQL, httpx, Wrangler, pytest.

- [x] Add failing provider tests for account-only configuration, API creation/recovery, invalid responses, denied access, and no upload on failed setup.
- [x] Add failing application tests for Basic/Premium first publish, unique client projects, no provisioning on reads/unpublish, persisted reuse after restart and failed uploads, and correct URL/DNS/domain use.
- [x] Implement provider project creation and a focused assignment module; initialize its table in both database backends and preserve it in SQLite migration.
- [x] Connect provisioning to the background publish job; keep failures actionable and redact credentials.
- [x] Update hosting documentation and run relevant Python and JavaScript checks. Review the final diff for tenant separation, retry recovery, legacy mappings, and demo isolation.

## Review focus

Tests must cover interrupted project creation using a durable reservation, reuse after server restart, separate clients/account changes, permission failures before Wrangler, and unchanged explicit mappings.

## Execution notes

Work stays in the user's current local checkout so the existing local server can load the change. No push or remote deployment is included.

Focused verification: 36 hosting/provisioning tests and 23 publishing/DNS JavaScript tests passed. The concurrency regression first reproduced duplicate SQLite reservations, then passed with an atomic reservation and validated recovery of an existing Cloudflare project. Follow-up code review found no remaining important issues.

Full Python suite: 252 passed, 3 PostgreSQL integration tests skipped, 1 unrelated Edge hero layout check failed because headless Edge returned no DOM. That check also fails on its own; an independent `about:blank --dump-dom` invocation returns exit 0 and zero output bytes. Its CSS, site JavaScript, and test source are unchanged. The full run started before the final concurrency refinement; all 36 focused hosting tests were rerun successfully after that refinement. Python compilation and diff whitespace checks passed.
