# Menu Reader Screen Fit Implementation Plan

> **For agentic workers:** Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Fit the entire menu page on opening and free the screen from large header/footer bars.

**Architecture:** Fit image dimensions to both viewport axes, center the image on a scrollable stage, and account for both centering offsets in focal-point zoom. Floating controls occupy compact clear areas outside the fitted page.

**Tech Stack:** Existing Jinja, JavaScript/CSS, Node and pytest tests.

**Spec:** `docs/superpowers/specs/2026-12-10-menu-fullscreen-reader-design.md`, updated following the user's approved reader refinement.

## Global Constraints

Keep original page proportions, current-page selection, 1–4× zoom, gestures, keyboard panning, focus containment and restoration. Work locally in the existing dev checkout; deployment is a separate step.

## Review Focus

Portrait and landscape pages must both fit; focal zoom must account for vertical centering; controls must fit narrow and short screens; Reset/page changes restore fit; loading a different aspect ratio must recalculate fit.

### Task 1: Fit and floating reader controls

**Files:** Modify `static/menu-reader.js`, `static/menu-reader.css`, `templates/menu_reader.html`, reader asset versions in `templates/site.html`, `tests/test_menu_reader.mjs`, and README reader wording.

**Interfaces:** Preserve all existing data-reader selectors and current-page integration. Stage dimensions reflect the larger of image and viewport dimensions along each axis.

- [x] Update behavioral tests for whole-page fit, landscape and small-image sizing, resizing, reset and centered zoom. Run them and confirm failures.
- [x] Implement fit math, both centering offsets, side arrows and floating close/zoom controls. Bump reader asset versions.
- [x] Run Node suite, uploaded-menu/static-export Python checks and JavaScript syntax checks.
- [x] Inspect desktop/phone portrait and landscape pages with browser bounds assertions and screenshots; review changes.

## Verification

111 Node tests passed; 7 uploaded-menu integration tests and 5 static-export tests passed. JavaScript syntax and diff whitespace checks passed. Browser assertions passed for portrait and landscape pages at 1440×900, 390×844, 320×568 and 844×390: whole page visible, no initial scrolling, correct aspect ratio, vertically centered side arrows, and controls clear of the page. Zoom, dragging, Reset/page-change fit, focus wrapping/restoration and Escape passed. Independent review found no concrete important issues.
