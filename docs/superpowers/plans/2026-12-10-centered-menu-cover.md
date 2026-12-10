# Centered Menu Cover Implementation Plan

> **For agentic workers:** Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Center the cover, open smoothly without a blank white panel, and remove visible text below the flipbook.

**Architecture:** Preserve the existing page-flip state machine and hinge geometry. Translate the closed spread by one quarter of its width, hide page surfaces with hidden images throughout animation, and make the live counter visually hidden.

**Tech Stack:** Existing CSS, JavaScript/Jinja integration, Node, pytest and browser checks.

**Spec:** `docs/superpowers/specs/2026-12-10-centered-menu-cover-design.md`

## Global Constraints

Preserve existing local reader refinements, page ordering and reduced-motion behavior. Work in the existing dev checkout; no deployment is included.

## Review Focus

Empty left page during opening, absent final right page, reverse transition, cover-only uploads, and narrow-screen centering.

### Task 1: Cover presentation

**Files:** `static/style.css`, asset versions in `templates/site.html`; existing `tests/test_site_flip.mjs` and menu integration tests.

**Interfaces:** Preserve `.cover`, hidden image flags, `.book-count` live announcements and `dataset.currentPage`.

- [x] Reproduce failed cover-centering/empty-page checks in the browser before changing product code.
- [x] Implement translated cover, smooth opening/closing, hidden empty surfaces and visually hidden count. Bump asset versions.
- [x] Run Node and uploaded-menu/export Python checks and inspect opening/closing at desktop/mobile sizes, reduced motion and odd page counts.
- [x] Review the final changes and record verification.

## Verification

111 Node tests passed. Eight uploaded-menu/cover Python integration tests and five static-export tests passed. Browser checks at 1440px and 390px widths verified cover centering, hidden count, transparent empty left surface at 10/50/90% of opening, centered spread and reverse closing. Reduced motion, cover-only upload, absent final right page and return navigation passed. Initial markup now includes the cover state to prevent a first-paint slide from the right. Independent review found no concrete important issues. Existing local full-screen-reader refinements remain intact.
