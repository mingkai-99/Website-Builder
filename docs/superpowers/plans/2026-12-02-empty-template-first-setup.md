# Empty Template First Setup Implementation Plan

**Goal:** Let new clients choose template sections from an initially unselected state, starting with Header and ending with Theme, while preserving existing sites.

**Architecture:** Persist per-section choice progress alongside the existing style values. New sites start with every section unchosen; sites created before this field existed treat their current choices as complete. Template preview uses that progress to show a neutral guided canvas and progressively reveal chosen sections. The Info preview and public rendering keep their existing content behavior.

**Tech stack:** FastAPI, Jinja, vanilla JavaScript, CSS, pytest, Node test runner.

### 1. Persist first-time choice state

- [x] Write tests for new-site empty state, legacy-site completed state, save/reload, and invalid progress.
- [x] Add `template_progress` defaults and compatibility handling in API payload and draft validation.
- [x] Run focused backend tests.

### 2. Reorder and mark template choices

- [x] Write focused client tests for the new order and unselected controls.
- [x] Reorder navigation, start at Header, and mark sections only when the customer chooses them.
- [x] Run focused JavaScript tests.

### 3. Build preview progressively

- [x] Write tests for initial guided canvas and revealed sections after choices.
- [x] Filter template preview sections and use a neutral palette until Theme is chosen.
- [x] Run full tests and inspect new and existing sites in a browser.
