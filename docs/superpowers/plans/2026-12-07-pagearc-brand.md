# PageArc Brand Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Replace the visible SiteGenie brand with PageArc and a reusable page-and-arrow symbol.

**Architecture:** Use a small SVG as the portal logo and favicon. Update portal and exported-site copy. Preserve internal provider IDs, database values, environment variable names, and storage keys for compatibility.

**Tech Stack:** FastAPI, Jinja, JavaScript, CSS, SVG.

**Spec:** User chose the recommended PageArc name and requested a designed icon in the current chat.

## Global Constraints

- Client website logos remain owned by each client and are not replaced.
- Keep `sitegenie` provider IDs and `SITEGENIE_*` settings working.

## Review Focus

- Old published sites must still resolve their hosting provider.
- Browser tabs and small header icons must remain legible.
- Both admin and client pages must display the same brand.
- Public exported pages must not retain the old footer credit.
- Publishing tests must continue to cover the same status paths.

---

### Task 1: Brand asset and portal

**Files:** Create `static/pagearc-mark.svg`; modify `templates/login.html`, `templates/builder.html`, `templates/admin.html`, `static/style.css`.

- [x] Add the SVG and render it in all portal headers and sign-in.
- [x] Add a favicon link and update document titles and sign-in copy.
- [x] Verify the SVG parses and templates render.

### Task 2: Visible publishing and footer copy

**Files:** Modify `static/builder.js`, `static/admin.js`, `templates/site.html`, `static/layout-footer-information.svg`, `hosting.py`, `app.py`, relevant tests.

- [x] Replace user-visible SiteGenie wording with PageArc.
- [x] Preserve internal identifiers and deployment settings.
- [x] Run focused publishing and app tests, then `git diff --check`.
