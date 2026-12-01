# Custom Theme Colors Implementation Plan

**Goal:** Let restaurant clients choose custom brand and background colors, preview them, and publish them.

**Architecture:** Store two validated hex colors in site content. Derive a readable CSS palette on the server for the custom theme. Keep the three existing themes unchanged.

**Tech Stack:** FastAPI, Jinja, vanilla JavaScript and CSS, pytest.

**Scope:** Custom colors now. Menu hover effect choices are a separate follow-up feature in the menu step.

## Tasks

- [x] Add failing API tests for valid custom colors, invalid colors, preview, and published output.
- [x] Add validated defaults and palette derivation to the server.
- [x] Add a fourth theme choice and two color controls to the builder; persist them through autosave and preview.
- [x] Apply the custom palette to the public site and verify preview and published HTML.
- [x] Run the full test suite and JavaScript syntax checks.
