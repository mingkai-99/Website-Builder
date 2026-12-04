# Fluid Laptop Layout Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make builder and customer site layouts scale comfortably between monitor and laptop widths without shrinking readable text excessively.

**Architecture:** Add bounded CSS sizing for desktop-to-laptop viewports, scoped to the builder and public site. Reflow the builder editor and preview at the width where their side-by-side minimums would crowd.

**Tech Stack:** CSS, HTML templates, Python app.

**Spec:** `docs/superpowers/specs/2026-12-03-fluid-laptop-layout-design.md`

## Global Constraints

- Preserve the current wide monitor and narrow mobile layouts.
- Keep body text at least 14 px in the laptop range.
- Preserve theme choices and preview controls.
- The working tree already contains unrelated user changes; keep edits scoped and do not commit those changes.

## Review Focus

- At 1366 px, builder editor and preview have usable widths.
- At 1024 px, builder panels stack and remain readable.
- At 760 px, existing narrow builder behavior remains.
- At 1024 px, public menu cards, hero, and section text have comfortable spacing.
- At 600 px, existing mobile site rules remain effective.

---

### Task 1: Public site laptop sizing

**Files:** Modify `static/style.css` and `templates/site.html`.

- [x] Add bounded public-site typography and spacing rules for widths 751–1440 px.
- [x] Preserve the existing 750 px and 600 px layout switches.
- [x] Refresh the stylesheet URL version in the public template.
- [x] Verify CSS parsing and computed layout at representative widths.

### Task 2: Builder laptop sizing and reflow

**Files:** Modify `static/style.css` and `templates/builder.html`.

- [x] Add bounded builder typography and spacing for laptop widths.
- [x] Stack editor and preview by 1200 px, restoring normal page scrolling.
- [x] Refresh the stylesheet URL version in the builder template.
- [x] Verify CSS parsing and computed layout at representative widths.
