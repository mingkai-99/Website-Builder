# Full-width Menu Reader Implementation Plan

> **For agentic workers:** Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Remove the black side columns reserved for page buttons and let zoomed menu content use the full reader width.

**Architecture:** Keep the existing independent floating controls and full-page fit calculation. Change the viewport's left/right insets to device safe areas only, and give page arrows a translucent background over the content.

**Tech Stack:** Existing CSS/Jinja and browser verification.

**Spec:** `docs/superpowers/specs/2026-12-10-menu-fullscreen-reader-design.md`; the user approved full-width content with overlaid arrows.

## Global Constraints

Preserve whole-page fit, compact toolbar, close button, gestures and page navigation. Local changes only; deployment is separate.

## Review Focus

Narrow screens at 250% zoom must use the full content width; floating buttons must remain clickable and not pan the content; Reset must still fit the complete page.

### Task 1: Remove side columns

**Files:** `static/menu-reader.css`, stylesheet cache version in `templates/site.html`.

- [x] Verify the current viewport has reserved side columns using browser geometry.
- [x] Remove horizontal reservations, preserve safe areas and style floating arrows with translucent backgrounds. Bump the stylesheet version.
- [x] Check desktop/phone fit, full-width zoom, button navigation, Reset, and rendered/exported assets.

## Verification

The browser geometry check failed before the CSS change and passed afterward. Portrait and landscape pages passed at desktop, phone, narrow-phone and phone-landscape sizes. At 250% zoom the 390px-wide reader uses the entire 390px width and overlaid Previous/Next buttons remain clickable. Fit, Reset, dragging, focus wrapping/restoration, Escape and underlying page position passed. Three preview/published reader integration tests and five export tests passed; diff whitespace check passed.
