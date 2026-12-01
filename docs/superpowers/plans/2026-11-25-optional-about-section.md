# Optional About Section Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Let restaurant owners optionally place an About section between the hero and menu.

**Architecture:** Store visibility, layout, and content in the existing site JSON. The template builder controls visibility and layout; Website Info controls heading, story, and image. Preview and public rendering use the same section, while draft changes remain unpublished until Publish.

**Tech Stack:** FastAPI, Jinja, plain JavaScript, CSS, pytest.

**Spec:** User approved an About section between Hero and Menu and requested the same optional behavior as Booking and Careers.

## Global Constraints

- Existing sites keep About hidden by default.
- The section appears only when enabled, including its navigation link.
- Draft saves do not change the published site until Publish.

## Review Focus

- Empty About content should still preview clearly.
- Separate-page navigation should open About correctly.
- Uploaded About images should use the existing image URL validation.

### Task 1: Persist and render About

**Files:** `app.py`, `templates/site.html`, `static/style.css`, `tests/test_app.py`

- [x] Add a failing test for disabled, preview-enabled, and published About behavior.
- [x] Add defaults and validation for About fields and layout.
- [x] Render About between hero and menu, with responsive split and centered layouts.
- [x] Run the relevant tests.

### Task 2: Expose About in the builder

**Files:** `templates/builder.html`, `static/builder.js`, `static/site.js`

- [x] Add the optional template step between Hero and Menu.
- [x] Add About fields under Website Info and include them in preview and autosave.
- [x] Support About in the preview navigation for separate pages.
- [x] Check JavaScript syntax and run the full tests.
