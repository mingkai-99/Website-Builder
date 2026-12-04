# Separated Builder Previews Implementation Plan

**Goal:** Keep a fixed-content design preview beside Website template and provide an on-demand live preview while editing Website info.

**Architecture:** Reuse the existing preview renderer. A template preview mode substitutes fixed example content after validating the requested design settings; the ordinary preview mode keeps current unsaved content. The builder shows the existing preview inline for Template and as an on-demand pane beside the Info forms, while other steps use the full editor width.

**Tech stack:** FastAPI, Jinja, vanilla JavaScript, CSS, pytest, Node test runner.

### 1. Separate preview content

- [x] Add a failing API test showing that Template preview keeps design choices and ignores customer info, while Info preview uses current unsaved info.
- [x] Implement server-side example content for Template mode.
- [x] Run the focused API test.

### 2. Separate the builder views

- [x] Add focused client tests for preview mode selection and popup visibility.
- [x] Update the builder markup, stage switching, preview scheduling, and responsive styles.
- [x] Run focused and full relevant tests; inspect the page layout where possible.

**Constraints:** Preserve draft saving and publishing behavior. Keep the Info preview open during edits, with a close control and Escape support. The pane must not cover fields; on narrow screens, place it above the editor.
