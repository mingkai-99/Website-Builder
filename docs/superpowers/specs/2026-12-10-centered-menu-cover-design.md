# Centered uploaded-menu cover

## Intent

The user approved removing text below the flipbook, centering its cover, and opening smoothly into two real pages without a blank white panel.

## Approaches

- Remove the blank page from layout: changes page widths and hinge geometry during every cover transition.
- Keep the two-page geometry, hide empty page surfaces, and translate the closed spread: selected because it preserves the existing flip animation and page order while keeping the visible cover centered.

## Behavior

- Show a single centered cover when the first upload is marked as a cover.
- Shift the spread smoothly to the right while opening; the resulting two-page spread remains centered. Reverse this motion on closing.
- Empty page containers must be transparent/hidden throughout the transition. An absent last page must not create a white filler either.
- Visually remove Cover and page-count text below the flipbook; keep live page announcements for assistive technology.
- Preserve page order, cover option, keyboard/swipe navigation, current-page tracking, reduced-motion behavior and the full-screen reader.
- Keep prior local reader refinements intact. This change is local implementation; deployment remains separate.

## Verification

Use real browser geometry and animation sampling to prove cover centering, centered open spreads, invisible empty surfaces, reverse closing, no visible count, and reduced-motion behavior. Run existing flipbook and reader tests plus uploaded-menu/export integration checks.
