# PageArc Stitch Layout Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Apply the approved Stitch publishing layout using PageArc's existing theme.
**Architecture:** Keep the existing six cards and action endpoints. Add a compact linked progress overview, card headers with live status badges, consistent spacing, and scoped CSS using existing PageArc tokens and fonts.
**Tech Stack:** Jinja HTML, vanilla JavaScript, CSS, Node tests.
**Spec:** User-approved layout: Stitch project 17201190527034657216, screen node_16514875397516445098. Retain PageArc brown actions, cream surfaces, Playfair Display/DM Sans typography, branding, and local simulation behavior.

## Global Constraints
- Local checkout only; preserve all earlier uncommitted implementation.
- No backend, hosting, Cloudflare or DNS behavior changes.
- All six cards remain visible. Links support keyboard use, badges reflect real saved state, and status meaning is conveyed in text.
- Styling is scoped to the publishing step and respects reduced motion.

## Review Focus
- Missing status must show Not started, never imply completion.
- Active/failed uploads override stale persisted upload status.
- Changed or removed domains invalidate displayed connection completion.
- Optional domains must not look like a failure.
- Narrow screens must wrap navigation and long domain values without overflow.

### Task 1: Progress presentation
Files: static/builder.js, tests/test_builder_step_overview.mjs.
- [x] Write failing tests for initial, partial, complete, failed and changed-address states.
- [x] Implement pure publishingSteps(site, publication, setup) and renderPublishingOverview().
- [x] Run targeted Node tests.

### Task 2: Layout and theme
Files: templates/builder.html, static/style.css, static/builder.js.
- [x] Add linked six-step overview and status badges to existing cards without changing action IDs.
- [x] Add card headers/footers, readable DNS fields, primary/secondary button hierarchy and scoped theme styling.
- [x] Update asset versions and run full Node suite and syntax/diff checks.
- [x] Inspect local UI and complete demo flow; obtain fresh review and address important findings.

Execution: user explicitly approved this design and requested local implementation. Work in the existing local checkout without further approval; no deployment, push or new worktree.

Validation: 84 JavaScript tests passed, three builder render tests passed, syntax and diff checks passed. Browser inspection confirmed PageArc theme, visible six-step cards, copy-link control and anchor navigation. Fresh review found a reduced-motion selector issue; corrected the html scroll container. Added coverage for saved-address changes requiring a new upload.
