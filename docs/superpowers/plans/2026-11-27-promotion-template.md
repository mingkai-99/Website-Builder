# Promotion Template Implementation Plan

**Goal:** Add an optional Promotions template step with three layouts and editable offers.

**Architecture:** Store `promotion_enabled`, `promotion_style`, and a bounded `promotions` list in the existing site JSON. Preserve old `promotion` drafts by mapping their text into the new list. Render the same offers in the preview and published site, with date filtering only on the published site.

**Tech stack:** FastAPI, Jinja, vanilla JavaScript, CSS, SVG.

## Tasks

- [x] Add API tests for the three styles, visibility, saved and published content, legacy promotions, and rejected unsafe data.
- [x] Add defaults, migration, validation, and date filtering in `app.py`.
- [x] Add the Promotions template panel and offer editor in `templates/builder.html` and `static/builder.js`.
- [x] Render announcement, banner, and card layouts in `templates/site.html` and `static/style.css`.
- [x] Add three illustrative SVG choice previews using the existing preview generator.
- [x] Run the full test suite, JavaScript syntax checks, and visual inspection of the layout previews.
