# Coresome Design System

## Direction

Coresome uses a premium, dark-first infrastructure aesthetic. The interface
should feel deliberate and calm: neutral surfaces, electric indigo focus, clear
technical typography, and restrained motion.

The design avoids:

- generic dashboard gradients;
- decorative glow on every surface;
- fabricated customer logos, testimonials, counts, uptime, or claims;
- dead-end buttons and placeholder metrics presented as live;
- public-launch language while launch blockers remain open.

The wordmark is a replaceable geometric glyph plus `coresome.ai`; no permanent
brand replacement was invented.

## Tokens

CSS custom properties in `web/src/styles.css` define:

- neutral background and surface levels;
- text, muted text, and border contrast;
- indigo accent and semantic green/amber/red/violet states;
- shadows, radii, spacing, container width, and header height.

A light theme overrides the same semantic tokens. It is selected explicitly
and stored only as a local UI preference.

## Typography and hierarchy

- system sans stack for reliable offline/private rendering;
- compact uppercase eyebrows for section context;
- large marketing display headings;
- smaller, tightly scoped operational headings inside product cards;
- tabular-style compact tables for inventory and billing;
- monospace only for commands, IDs, fingerprints, and code.

## Components

Reusable React primitives include:

- wordmark and site navigation;
- buttons at three sizes with primary, secondary, ghost, quiet, and danger
  variants;
- semantic badges and instance-state badges;
- cards, stats, page headers, notices, tabs, loading/error/empty states;
- labelled fields with hints and inline validation;
- keyboard-handled modal dialog with focus restoration and Escape close;
- inline SVG trend charts;
- responsive data tables with horizontal scrolling.

Destructive dialogs focus the explicit confirmation input when one is present.
Their open effect is isolated from callback identity changes, so background
telemetry refreshes cannot reset focus or cursor position. Pasted text,
ordinary typing, keyboard navigation, Escape handling, and focus restoration
remain supported.

Pricing is presented as an itemized quote rather than a single opaque amount:
GPU rental, included CPU, included RAM, included SSD, additional SSD quantity,
additional-SSD unit rate, and additional-SSD cost. Totals are shown per
minute, hour, 24 hours, and 30 days, with an explicit `SIMULATED TEST` label.

## Interaction and accessibility

- every actionable control is a real button or link;
- focus-visible outlines use the accent color with offset;
- dialogs expose `role="dialog"`, `aria-modal`, labelled titles, focus trap,
  Escape handling, and focus restoration;
- tabs use tab roles and selected state;
- forms use explicit `<label>`/`for` associations;
- status is conveyed by text in addition to color;
- semantic contrast is maintained in both themes;
- reduced-motion preferences collapse animations and transitions;
- the app provides a skip link;
- chart SVGs have accessible labels.

## Responsive behavior

Breakpoints at approximately 1050, 820, and 580 pixels:

- desktop keeps a four-column marketing/fleet grid and sticky dashboard side
  navigation;
- tablet collapses high-density grids, wizard summaries, and detail columns;
- mobile uses a full-width menu, single-column cards, stacked filters, stacked
  form actions, and horizontally scrollable operational tables.

Screenshots from desktop and 390-pixel mobile viewports are retained outside Git
for visual review.

## Status language

- `READY`: running workload and billable usage;
- `STOPPED`: resources and encrypted data remain reserved; compute stops, but
  the GPU package and additional SSD continue accruing reservation charges;
- `TERMINATED`: irreversible cleanup and resource release;
- `FAILED`: no ready usage, resources remain fenced until cleanup
  acknowledgement;
- `SIMULATED TEST`: all balances, top-ups, usage costs, and transactions;
- `INTERNAL`: template compatibility only, not commercial qualification.
