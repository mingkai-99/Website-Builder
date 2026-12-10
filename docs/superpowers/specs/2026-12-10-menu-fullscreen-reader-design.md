# Full-screen uploaded menu reader

## Intent

Make uploaded menu text easier to read, especially when the flipbook shows two pages in a limited width. The user selected a separate full-screen reader.

## Approaches

- Zoom inside the flipbook: preserves its appearance but introduces conflicts between panning and page turning.
- Full-screen flipbook: provides more room but can still make two pages small on phones.
- Full-screen single-page reader with zoom: selected by the user because it prioritizes readability while retaining the flipbook as the normal browsing view.

## Proposed behavior

- Add an Enlarge menu button to uploaded menu layouts, including both flipbook effects, single-page, and scrolling layouts.
- Open a full-viewport dialog showing one uploaded page at a time. This does not require the browser Fullscreen API.
- Start at the current flipbook or single-viewer page (the first visible page for a two-page spread). For scrolling layouts, start at the first page.
- Initially fit the entire page within both available width and height, centered with its original proportions. No cropping or scrolling is needed at the initial scale.
- Replace the visible title/instruction header and full-width footer with a small floating Close button and compact bottom toolbar containing the page counter, zoom and Reset. Keep the title and instructions available to assistive technology.
- Put Previous and Next at the vertical middle of the reader's left and right edges as translucent floating buttons. Reserve no side columns: zoomed content can use the full reader width, allowing only device safe-area insets.
- Reset returns to the initial whole-page scale. Zoom range: 1–4 times that scale.
- Support pinch zoom on touch screens and dragging to pan while enlarged. Page changes use explicit buttons or left/right keyboard arrows rather than swipe gestures.
- Reset zoom and pan on page changes. Keep the underlying viewer at its original position when the reader closes.
- Keep controls visible and usable on phones. Support Escape to close, focus containment, focus restoration, and background scroll locking.

## Constraints and scope

Reuse uploaded page images and the existing HTML/CSS/JavaScript stack. Apply the reader in builder previews, published pages, and exported sites. Zoom cannot recover detail absent from a low-resolution upload. Do not change uploads or flip animations.

## Verification

Check both flipbook effects, current-page selection, page boundaries, zoom limits, reset, touch panning and pinch zoom, desktop keyboard controls, dialog focus, and restoration after closing. Verify narrow screens and exported-site asset inclusion.
