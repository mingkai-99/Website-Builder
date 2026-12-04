# Guided Publish Screen Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the combined Premium URL and status screen understandable to a nontechnical customer.

**Architecture:** Reorganize the existing builder markup into a visible status summary and optional domain and droplet sections. Reuse the existing save, DNS, deploy, and publish endpoints; JavaScript controls disclosure and status copy.

**Tech Stack:** Jinja HTML, vanilla JavaScript, CSS, Node test runner, pytest.

**Spec:** `docs/superpowers/specs/2026-12-03-guided-publish-screen.md`

## Global Constraints

- Keep existing Premium publishing and droplet deployment behavior.
- Basic customers keep their current status screen.
- Existing domain and droplet settings must be visible on reopening the builder.
- DNS and server steps must remain available to a technical helper.

## Review Focus

- Existing custom domain: the optional domain section opens and shows its saved value.
- Existing droplet: its setup section opens and its connection state remains visible.
- No custom domain: DNS record detail stays out of the initial view.
- Droplet without domain: guidance explains the missing prerequisite before testing.
- Basic plan: Premium settings do not appear.

---

### Task 1: Guided page structure

**Files:** Modify `templates/builder.html`, `static/style.css`; test `tests/test_builder_url_status.mjs`, `tests/test_app.py`.

**Interfaces:** Keep existing element IDs consumed by `static/builder.js`. Add `#website-summary`, `#custom-domain-setup`, `#own-host-setup`, and `#dns-technical-details`.

- [ ] Write tests for the status summary, optional sections, and retained controls; run them and observe failure.
- [ ] Reorganize the Premium settings markup and styles into a short summary plus progressive sections.
- [ ] Run the focused tests and confirm they pass.

### Task 2: State and plain-language guidance

**Files:** Modify `static/builder.js`; test `tests/test_builder_dns.mjs`, `tests/test_builder_deploy.mjs`, `tests/test_builder_publish.mjs`.

**Interfaces:** Add `updateSetupGuide()` to open sections for saved values and show the next action. Reuse `updateDnsRecord()`, `renderDeployStatus()`, and `updatePublishStatus()`.

- [ ] Write tests for saved domain and droplet state, missing domain guidance, and clear status text; run them and observe failure.
- [ ] Implement disclosure, next-action copy, and DNS helper while keeping the existing API calls.
- [ ] Run focused and full Node tests, focused Python builder tests, and syntax checks.

### Task 3: Final verification

**Files:** No new source files.

- [ ] Check Basic and Premium rendered HTML, keyboard-accessible details, and `git diff --check`.
- [ ] Report the completed UI and any untested browser or droplet behavior.
