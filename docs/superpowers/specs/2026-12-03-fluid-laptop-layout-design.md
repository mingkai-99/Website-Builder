# Fluid laptop layout design

## Intent

Keep the large monitor presentation while making the builder and customer sites comfortable on laptop widths. Text must remain readable, and fixed card, gap, and column sizes must not pack content together.

## Approaches

- Scale the whole page with `transform`: rejected because text and controls would become too small and interaction coordinates would be awkward.
- Shrink font sizes alone: rejected because fixed spacing and columns would still pack the page.
- Use fluid CSS sizes with a bounded range, then reflow the builder panels before they crowd: chosen because it preserves the established visual style and readable controls.

## Design

- At wide monitor widths, preserve the existing CSS presentation.
- Across laptop widths, use bounded `clamp()` values for the public site's prominent text, section spacing, card padding, and grid gaps. Keep body text at least 14 px.
- Use bounded spacing and heading sizes in the builder. Stack its editor and preview when the available width cannot support both comfortably. Keep the existing narrow-screen layout.
- Keep theme choices, content, and desktop/mobile preview controls intact.

## Verification

Inspect public site and builder at wide monitor, laptop, and narrow widths. Confirm text remains legible, cards do not collide, and existing mobile layout rules still apply.
