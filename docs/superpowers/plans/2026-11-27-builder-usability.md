# Builder Usability Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Make template and content setup clearer, show publishing risks, and provide a direct live site link.

**Architecture:** Keep the existing Jinja builder and client-side state. Derive publish readiness from the same draft data the builder saves. Use contextual navigation buttons to switch the existing stage and panel, and show menu settings only after a source has been chosen.

**Tech Stack:** FastAPI, Jinja, vanilla JavaScript, CSS, pytest.

**Spec:** The four usability findings from the 2026-11-27 tester walkthrough in this chat.

## Global Constraints

- Keep existing drafts and published sites compatible.
- Allow intentional publishing with incomplete content after an explicit warning.
- Use the existing Website Template and Website Info panels.

## Review Focus

- Fresh sites must not show layout settings before choosing menu source.
- Flipbook settings must stay hidden for List and Categories.
- Publish review must reflect unsaved edits before publish automatically saves them.
- Published site link must be available only when the site is live.
- Context links must land on the matching panel without losing edits.

---

### Task 1: Menu choice clarity

**Files:** `templates/builder.html`, `static/builder.js`, `static/style.css`, `tests/test_app.py`

- [x] Add a failing builder test that expects menu settings initially hidden.
- [x] Run the test and confirm the expected failure.
- [x] Hide menu settings until a source is selected and make hidden controls reliably disappear.
- [x] Run the test and inspect List and Flipbook in the browser.

### Task 2: Context navigation

**Files:** `templates/builder.html`, `static/builder.js`, `tests/test_app.py`

- [x] Add a failing builder test for direct content-to-template links.
- [x] Run the test and confirm failure.
- [x] Add matching buttons and stage switching for Hero, About, Promotions, and Menu.
- [x] Run the test and check navigation in the browser.

### Task 3: Publish review and live link

**Files:** `templates/builder.html`, `static/builder.js`, `static/style.css`, `tests/test_app.py`

- [x] Add a failing builder test for readiness review and live site link.
- [x] Run the test and confirm failure.
- [x] Render missing-content warnings from the current draft, label the intentional publish action, and show the live link after publishing.
- [x] Run the test and verify the publish workflow against an isolated restaurant.

### Task 4: Final verification

- [x] Run the full pytest suite and JavaScript syntax check.
- [x] Stop the isolated test server and report any cleanup limitations.
