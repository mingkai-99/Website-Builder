# Customer Droplet Static Deploy Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let a client host their published website on their own droplet. SiteGenie keeps the draft and master data, and pushes a static copy to the client's droplet on each publish.

**Architecture:** On publish, the app renders the published site to a self-contained static folder, then pushes it over SSH (rsync) to a client-owned droplet running Caddy. The droplet needs no database and no app. Booking submissions still POST to SiteGenie's API (CORS-limited to the client's domain). Clients without a deploy target keep today's behaviour (served from SiteGenie's droplet).

**Tech Stack:** Python/FastAPI (`app.py`), Jinja templates, PostgreSQL (`postgres_db.py`) and SQLite init path, rsync/ssh, Caddy, pytest.

**Spec:** None written yet. This plan is the working design; decisions are in Global Constraints. Confirm the three open decisions there before Task 4.

## Global Constraints

Decisions taken in this plan. Each is changeable, but changing one affects the tasks named:

- **Transport:** rsync over SSH push (not a pull agent). Affects Tasks 4, 6, 7.
- **Keys:** one platform deploy key pair for all sites. The client authorizes the platform **public** key on their droplet. No per-site private keys are stored. Affects Tasks 1, 4, 7.
- **Plan:** premium only, matching today's custom-domain restriction (`validate_plan_content`, `app.py:391`). Affects Tasks 5, 6.
- **Host key:** pinned on first successful "Test connection", then enforced (`StrictHostKeyChecking=yes` against the stored fingerprint). Affects Task 4.
- **Static only:** the exported site has no calls to SiteGenie except the booking POST. Every asset is local to the export.
- **Release layout on the droplet:** `/var/www/sitegenie/releases/<timestamp>/` with `/var/www/sitegenie/current` a symlink. The symlink swap is the only step that changes what is live. Keep the last 3 releases.
- **Booking failure copy (exact):** `Reservations are temporarily unavailable. Please call us.`
- **Unpublish on a deploy site:** push a one-page "temporarily unavailable" release rather than deleting files.
- **No existing-client breakage:** a site with no `deploy_targets` row behaves exactly as today. Existing tests must still pass.

## Review Focus

Inputs and conditions most likely to bite, with the behaviour a reasonable person expects. Each has a test in the owning task.

1. **Push fails midway (network drop, disk full):** the live site stays on the previous release; the failure is recorded and shown. (Task 4)
2. **Client changes the droplet IP after the first deploy:** the old host key is rejected until re-tested; no silent deploy to a new host. (Task 4, 6)
3. **Draft has unpublished edits at deploy time:** only `published_content` is exported, never the draft. (Task 2)
4. **Booking POST from a domain that is not the site's own domain:** rejected by CORS. A POST from the site's own domain succeeds. (Task 3)
5. **Pages navigation mode (`?page=menu` links) in a static export:** every link resolves to a real file; the site works with query strings absent. (Task 2)

---

## File Structure

- Create `site_export.py`: renders a published site to a folder. No network, no DB writes.
- Create `deploy_push.py`: SSH/rsync transport, host-key pinning, release swap. No rendering.
- Create `deploy/customer/setup-static-host.sh`: one-time setup the client runs on their droplet.
- Modify `app.py`: publish integration, deploy endpoints, CORS for the booking route, `render_site` refactor.
- Modify `postgres_db.py` and the SQLite init block in `app.py`: `deploy_targets` table.
- Modify `static/site.js`, `templates/site.html`: booking base URL and failure message.
- Modify `templates/builder.html`, `static/builder.js`: URL / DNS tab for the droplet.
- Modify `templates/admin.html`, `static/admin.js`: deploy status column.
- Tests: `tests/test_site_export.py`, `tests/test_deploy_push.py`, additions to `tests/test_app.py`, `tests/test_builder_deploy.mjs`.

---

### Task 1: Deploy target storage

**Files:**
- Modify: `postgres_db.py` (schema section near line 52), `app.py` (SQLite init block, near line 270)
- Test: `tests/test_app.py`, `tests/test_postgres.py`

**Interfaces:**
- Produces: table `deploy_targets(site_id INTEGER PRIMARY KEY REFERENCES sites(id), host TEXT NOT NULL, ssh_user TEXT NOT NULL DEFAULT 'sitegenie', host_key TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'untested', last_release TEXT NOT NULL DEFAULT '', last_error TEXT NOT NULL DEFAULT '', last_deployed_at TEXT)`. `status` is one of `untested`, `connected`, `deploying`, `deployed`, `failed`.
- Produces: `get_deploy_target(site_id: int) -> dict | None` and `save_deploy_target(site_id: int, **fields) -> dict`, inside `create_app`.

- [ ] **Step 1: Write the failing test** `test_deploy_target_roundtrip`: save host `203.0.113.10`, read it back with status `untested`; a site with no row returns `None`.
- [ ] **Step 2: Run it** `pytest tests/test_app.py::test_deploy_target_roundtrip -v`. Expected: FAIL (`save_deploy_target` undefined).
- [ ] **Step 3: Add the table** to both init paths and implement the two helpers. Idempotent (`CREATE TABLE IF NOT EXISTS`).
- [ ] **Step 4: Run it.** Expected: PASS. Run `pytest tests/test_postgres.py -v`; expected: pass or skip as before.
- [ ] **Step 5: Commit** `feat: add deploy target storage`.

### Task 2: Static exporter

**Files:**
- Create: `site_export.py`
- Modify: `app.py` (`render_site`, line 860): accept an explicit `page` argument so export does not depend on `request.query_params`
- Test: `tests/test_site_export.py`

**Interfaces:**
- Consumes: `site_payload(row, live=True)` and the template pack from `get_template_pack`.
- Produces: `export_site(app_ctx, row, out_dir: Path, api_base: str) -> list[str]` returning relative file paths written. Writes `index.html`, one `<page>/index.html` per page when `navigation_mode == "pages"`, `/static/...` (only files the site references), and `/uploads/<site_id>/...` images referenced by `published_content`.

- [ ] **Step 1: Write failing tests.**
  - `test_export_uses_published_content_not_draft`: publish, then edit the draft; the exported HTML contains the published business name, not the draft one. (Review Focus 3)
  - `test_export_has_no_preview_banner_and_no_absolute_system_urls`: no `preview-notice`, no `IS_PREVIEW=true`, every `src`/`href` starting with `/` points at a file that exists in the export.
  - `test_export_pages_mode_links_resolve` (Review Focus 5): site in pages mode; no link contains `?page=`; each internal link's target file exists.
  - `test_export_sets_api_base`: the HTML contains `window.SITE_API_BASE` equal to the `api_base` argument.
- [ ] **Step 2: Run them.** Expected: FAIL (module missing).
- [ ] **Step 3: Implement.** Render each page through the same Jinja templates as `render_site`. Rewrite `?page=<key>` links to `/<key>/` (`home` to `/`). Copy only referenced static and upload files. Check `static/site.js` for any code that reads the query string for the page and make it fall back to the path.
- [ ] **Step 4: Run them.** Expected: PASS. Run `pytest tests/test_app.py -q`; expected: all pass (the `render_site` refactor must not change output).
- [ ] **Step 5: Commit** `feat: export published site as static files`.

### Task 3: Booking from a static site

**Files:**
- Modify: `app.py` (route at line 837), `static/site.js` (line 127), `templates/site.html`
- Test: `tests/test_app.py`

**Interfaces:**
- Consumes: `window.SITE_API_BASE` set by Task 2.
- Produces: booking route answers `OPTIONS` and sets `Access-Control-Allow-Origin` only when the `Origin` header matches the site's `custom_domain` (https) or a deploy host mapped to it.

- [ ] **Step 1: Write failing tests.**
  - `test_booking_cors_allows_own_domain_only` (Review Focus 4): POST with `Origin: https://kopi.example.com` for that site returns the allow header; `Origin: https://evil.example` returns no allow header.
  - `test_booking_preflight_allowed_for_own_domain`.
  - `test_site_js_shows_unavailable_message`: the script file contains the exact string `Reservations are temporarily unavailable. Please call us.`
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement** the CORS check inside the route (no global wildcard), and update `site.js` to post to `(window.SITE_API_BASE||'') + '/api/public/<slug>/bookings'`, showing the message and the site's phone on network failure.
- [ ] **Step 4: Run them.** Expected: PASS; existing booking tests unchanged.
- [ ] **Step 5: Commit** `feat: allow bookings from client-hosted sites`.

### Task 4: Push transport

**Files:**
- Create: `deploy_push.py`
- Test: `tests/test_deploy_push.py`

**Interfaces:**
- Consumes: `export_site` output folder; a `deploy_targets` dict (Task 1).
- Produces:
  - `test_connection(host: str, ssh_user: str, key_path: Path) -> ConnectionResult(ok: bool, host_key: str, error: str)`
  - `push_release(export_dir: Path, target: dict, key_path: Path) -> DeployResult(ok: bool, release: str, error: str)`
  - Both go through one internal `run_ssh(args: list[str]) -> CompletedProcess`, the single seam the tests replace with a fake.

- [ ] **Step 1: Write failing tests** (fake `run_ssh`):
  - `test_push_failure_leaves_current_untouched` (Review Focus 1): rsync step fails; the symlink-swap command is never issued; result `ok=False` with an error.
  - `test_push_uses_pinned_host_key` (Review Focus 2): the ssh arguments contain `StrictHostKeyChecking=yes` and the stored fingerprint; a changed host returns `ok=False`.
  - `test_push_swaps_symlink_last_and_prunes_to_three_releases`.
  - `test_test_connection_returns_host_key_on_first_connect`.
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement.** Order: rsync into `releases/<timestamp>/`, then a single remote command that atomically swaps `current` and prunes old releases. All values passed as separate argv items, never through a shell string.
- [ ] **Step 4: Run them.** Expected: PASS.
- [ ] **Step 5: Commit** `feat: add ssh release push`.

### Task 5: Publish integration

**Files:**
- Modify: `app.py` (publish at line 733, unpublish at line 752, `site_payload`)
- Test: `tests/test_app.py`

**Interfaces:**
- Consumes: `export_site`, `push_release`, `get_deploy_target`, `save_deploy_target`.
- Produces: `POST /api/client/publish` response gains `deploy: {"state": "none"|"deployed"|"failed", "error": str}`. `site_payload` gains `deploy_state` and `deploy_host`.

- [ ] **Step 1: Write failing tests** (monkeypatch `push_release`):
  - `test_publish_without_target_is_unchanged`: no `deploy_targets` row; response has `deploy.state == "none"`; no push called.
  - `test_publish_with_target_pushes_and_records_release`.
  - `test_publish_push_failure_still_publishes_review_link_and_reports_failure`.
  - `test_unpublish_pushes_unavailable_page`.
  - `test_basic_plan_cannot_set_deploy_target` returns 403.
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement** the hook after the existing publish update. Record status `deploying`, then `deployed` or `failed`.
- [ ] **Step 4: Run them.** Expected: PASS; `pytest tests/test_app.py -q` all pass.
- [ ] **Step 5: Commit** `feat: deploy on publish`.

### Task 6: Builder droplet setup tab

**Files:**
- Modify: `app.py` (new endpoints), `templates/builder.html`, `static/builder.js`
- Test: `tests/test_app.py`, `tests/test_builder_deploy.mjs`

**Interfaces:**
- Produces endpoints: `PUT /api/client/deploy` (body `{host: str}`; validates an IPv4/IPv6 or hostname), `POST /api/client/deploy/test` (returns `{ok, error}`, stores the host key on first success), `GET /api/client/deploy/setup.sh` (the script with the platform public key inlined).

- [ ] **Step 1: Write failing tests.**
  - `test_deploy_host_validation_rejects_private_and_malformed` (reject `127.0.0.1`, `10.x`, empty, shell characters).
  - `test_deploy_test_stores_host_key_and_sets_connected`.
  - `test_deploy_setup_script_contains_public_key_not_private`.
  - JS: `test_builder_deploy.mjs` asserts the DNS tab shows the droplet IP the customer entered, not `SITEGENIE_PUBLIC_IPV4`, once a target exists.
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement** the endpoints and replace the DNS-tab record text for deploy sites. Keep the old text for sites without a target. Bump the `builder.js` cache version.
- [ ] **Step 4: Run them.** Expected: PASS; run all `tests/test_builder*.mjs`.
- [ ] **Step 5: Commit** `feat: builder droplet connection setup`.

### Task 7: Customer setup script

**Files:**
- Create: `deploy/customer/setup-static-host.sh`, `deploy/customer/README.md`
- Test: `tests/test_deploy_push.py` (script content checks only)

**Interfaces:**
- Produces: a script that installs Caddy, creates user `sitegenie` with no shell login except rsync, creates `/var/www/sitegenie/{releases,current}`, writes a Caddyfile for the client's domain, and appends the platform public key to that user's `authorized_keys`, restricted to the deploy command.

- [ ] **Step 1: Write failing test** `test_setup_script_is_idempotent_and_restricts_key`: the script text uses `command="..."`-style restriction on the key, `set -euo pipefail`, and guards each step so a second run changes nothing.
- [ ] **Step 2: Run it.** Expected: FAIL.
- [ ] **Step 3: Write the script** and README (what it installs, how to undo, firewall ports 22/80/443).
- [ ] **Step 4: Run it, then run the script on a throwaway Ubuntu 24.04 droplet.** Expected: second run prints "already configured" and exits 0.
- [ ] **Step 5: Commit** `feat: customer static host setup script`.

### Task 8: Admin visibility

**Files:**
- Modify: `app.py` (admin clients query at line 431), `templates/admin.html`, `static/admin.js`
- Test: `tests/test_app.py`, `tests/test_admin_domain.mjs`

**Interfaces:**
- Consumes: `deploy_targets` via a LEFT JOIN in the admin clients query.
- Produces: each client row gains `deploy_state`, `deploy_host`, `last_deployed_at`, `deploy_error`. The domain activation button is hidden for sites with a deploy target.

- [ ] **Step 1: Write failing tests:** `test_admin_clients_list_includes_deploy_status`; JS assertion that a deploy site shows status and no Activate button.
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run them.** Expected: PASS.
- [ ] **Step 5: Commit** `feat: show deploy status in admin`.

### Task 9: Existing clients and docs

**Files:**
- Modify: `README.md`, `deploy/staging/README.md`
- Test: `tests/test_app.py`

- [ ] **Step 1: Write failing test** `test_existing_published_site_still_served_from_host_lookup`: site with `domain_active=1` and no deploy target is still served at `/` by host.
- [ ] **Step 2: Run it.** Expected: PASS already; this pins the no-regression constraint.
- [ ] **Step 3: Document** the two hosting modes, the key model, and the rollback (remove the `deploy_targets` row to return a site to SiteGenie hosting).
- [ ] **Step 4: Run the full suite** `pytest -q` and all `node tests/test_*.mjs`. Expected: all pass.
- [ ] **Step 5: Commit** `docs: describe customer droplet hosting`.

---

## Self-Review

- **Spec coverage:** keep master in SiteGenie (Tasks 1, 5); static copy to client droplet (Tasks 2, 4, 5, 7); site survives SiteGenie downtime (Task 2 local assets, Task 3 failure copy); client buys own droplet (Tasks 6, 7); admin visibility (Task 8).
- **Type consistency:** `deploy_targets` fields, `export_site`, `push_release`, `test_connection` and the `deploy` response shape are named identically wherever used.
- **Proportion:** no function bodies are written out; steps carry names, signatures and assertions.

## Open Decisions (confirm before Task 4)

1. Premium only, or all plans?
2. Do clients run the setup script themselves, or does your team?
3. Is one shared platform deploy key acceptable, or do you want a key per site?
