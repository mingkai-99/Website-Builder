# Full-screen Menu Reader Implementation Plan

> **For agentic workers:** Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Read uploaded menus in a full-screen single-page dialog with touch and button zoom.

**Architecture:** A separate reader script owns the dialog and gestures. Existing viewers expose their current zero-based page through `data-current-page`; templates include the dialog and assets for uploaded menus. Existing static export discovery copies referenced assets.

**Tech Stack:** Jinja, vanilla JavaScript/CSS, FastAPI, pytest, Node tests.

**Spec:** `docs/superpowers/specs/2026-12-10-menu-fullscreen-reader-design.md`

## Global Constraints

Reuse uploaded images. Preserve flip animations. Support previews, published pages, and static exports. Fit width initially; zoom from 1 to 4 times fit width; reset on page change.

## Review Focus

- Cover and odd final pages must open the correct reader page.
- Image loading and viewport resizing must preserve usable dimensions.
- Pinching must not flip the underlying book or strand pointer state.
- Escape and Close must restore focus and background scrolling.
- Narrow screens must keep page and zoom controls accessible.

### Task 1: Reader and viewer integration

**Files:** Create `templates/menu_reader.html`, `static/menu-reader.js`, `static/menu-reader.css`, `tests/test_menu_reader.mjs`; modify `templates/site.html`, `static/site.js`, `tests/test_app.py`, `tests/test_site_export.py`.

**Interfaces:** Viewers produce `dataset.currentPage`; reader consumes that index and its own ordered `[data-reader-page]` sources.

- [x] Add regression coverage for uploaded-layout markup and reader behavior: current page, boundaries, reset, zoom limits, pointer cancellation, focus/scroll restoration, image sizing and keyboard input.
- [x] Run new tests and confirm failure before implementing.
- [x] Implement dialog, controls and bounded gesture zoom, viewport sizing, current-page integration and conditional assets.
- [x] Run Node tests, relevant pytest tests and JavaScript syntax checks. Verify exported reader assets.
- [x] Inspect desktop and phone layouts and review the final diff. Leave changes in the current development checkout for the user's running app.

## Execution record

Ruling: Work in the existing `dev` checkout; the user's requested feature is for this workspace and there are no tracked code edits to isolate. No merge, publish or dependency changes are required.

Verification: 109 Node tests passed; uploaded-menu integration tests and static-export tests passed. Desktop (1440×900) and phone (390×844) browser checks covered dialog dimensions, page selection, zoom/reset, focus wrapping/restoration, Escape, dragging and single/scroll layout integration. Raw touch injection verified 200% pinch zoom and one-finger panning; browser-native taps verified phone page navigation independently. Immediate taps after raw injected dragging are swallowed even in an unrelated minimal native scroller fixture, so that automation quirk was isolated from reader behavior.

Review: Independent code review found inaccessible horizontal keyboard panning; fixed with documented Shift + arrow keys and regression coverage. Follow-up review found no remaining concrete issues.

Ruling: SVG preview pages fill the viewport without the raster natural-width cap because their browser-reported intrinsic width is only 106px. Raster uploads retain the approved cap.

Final verification: Full Python suite passed (283 passed, 3 skipped); full Node suite passed (109 passed). JavaScript syntax checks and git diff whitespace checks passed.
