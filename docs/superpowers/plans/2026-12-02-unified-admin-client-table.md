# Unified Admin Client Table Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Add, edit, and activate clients from one admin table.

**Architecture:** Keep existing create, edit, and activation APIs. Move the registration and edit forms into collapsible panels above the client table, and place Edit and Check & activate actions on each restaurant row.

**Tech Stack:** HTML, CSS, vanilla JavaScript, Node tests.

**Spec:** `docs/superpowers/specs/2026-12-02-unified-admin-client-table-design.md`

## Global Constraints

- Preserve create, edit, and activation API behavior.
- Preserve visible activation prerequisites for draft Premium sites.
- Keep the client table visible while either form is open.

## Review Focus

- Add and Edit open the correct form and close the other.
- Edit loads the clicked restaurant rather than another row.
- Cancel closes the form without saving.
- Domain activation still runs on the clicked row.

---

### Task 1: Unified client management view

**Files:** `templates/admin.html`, `static/admin.js`, `static/style.css`, `tests/test_admin_domain.mjs`.

- [x] Write and run failing tests for one table and row actions.
- [x] Rework template and interaction code.
- [x] Run Node tests and relevant Python tests.
