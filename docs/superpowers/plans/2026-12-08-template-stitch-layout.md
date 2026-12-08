# Website Template Stitch Layout Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Apply the approved Website Template (Redesign) layout with PageArc's established theme.
**Architecture:** Preserve existing Jinja controls, data attributes, live iframe preview and saving. Add a scoped template-only stylesheet, visible selection badges, wrapping section navigation and a real completion indicator.
**Tech Stack:** Jinja, vanilla JavaScript, CSS, Node tests.
**Spec:** Stitch project 17201190527034657216, screen node_6956623273342510066. Use its sidebar, card picker, section tabs and preview frame structure; retain PageArc branding, brown actions, cream surfaces and Playfair Display/DM Sans.

## Global Constraints
- Local only, preserve previous uncommitted changes and domain demo.
- No changes to templates' actual website rendering, hosting, endpoints, plan entitlements or save semantics.
- Retain all working layout choices and attached option groups, including video, About and menu upload settings.
- Scope styles to template stage; maintain responsive layout, keyboard focus and reduced motion.

## Review Focus
- Completion is based on chosen visible sections, not merely visited tabs.
- Basic and Products/Services show only the sections they actually have.
- Selected badges track active cards after choices and reload.
- Preview and inline controls remain usable in short and narrow windows.
- Info and publishing stages retain their own layouts.

### Task 1: Presentation state
Files: static/builder.js, tests/test_template_redesign.mjs.
- [x] Add failing completion tests for empty, partial and plan-specific selections.
- [x] Add pure templateChoiceProgress and updateTemplatePresentation; synchronize selection badges and device pressed states.
- [x] Run Node tests.

### Task 2: Layout and verification
Files: templates/builder.html, static/builder-template.css.
- [x] Add progress markup, preview selection label, and scoped stylesheet while preserving existing control IDs.
- [x] Implement wrapping navigation, white picker cards, brown selected borders, sidebar and framed preview treatment.
- [x] Run full Node suite and targeted builder render tests; inspect Header, Main and responsive behavior in the browser.
- [x] Obtain fresh code review and fix important findings; leave local builder ready.

Execution ruling: this is the requested continuation of the approved Stitch-to-PageArc redesign. Implement in the current local checkout, with no additional approval, worktree, deployment or push.

Completion: 90 JavaScript tests and three builder render tests passed. Fresh scoped review found no important new issues. Desktop layout verified at 1280px via rendered geometry (two columns, no horizontal overflow); Header and Main controls, live preview and selected badges inspected in the browser. Viewport override restored afterward. User refinement: Required badges stay visible after sections are chosen; completion remains a separate indicator. Regression tests cover badges that already exist and badges created on reload for chosen sections. Local changes only.

## Latest user refinement: conditional requirements and dynamic totals
Supersedes the earlier persistent-badge request. Show Required only for incomplete core sections and enabled optional sections lacking a layout; remove it once chosen. Use a distinct red badge. Optional sections with No/default disabled are excluded from BOTH progress counts. Premium F&B therefore starts at 0/6 core sections, About Yes adds one (0/7), choosing an About layout gives 1/7, and About No returns to 0/6. Preserve saved choices and existing server skip behavior; the displayed total is a frontend calculation over enabled sections.

Verified: 95 JavaScript tests, two existing backend progress/legacy compatibility tests, and browser About transitions (saved 7/7 -> No 6/6 -> Yes 6/7 with Required -> original layout 7/7 without Required). Restored the original saved design after testing, without saving temporary changes. Scoped reviewer found no important issue.
