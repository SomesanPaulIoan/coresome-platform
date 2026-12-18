# Coresome design system

## Product direction

Show what a customer can rent, what it costs and what they can do next. Keep hardware identity, capacity, price and operational state legible at a glance. Reserve technical detail for the places where it helps someone make a decision.

The original three-cell glyph and wordmark remain the identity. The homepage illustration in `web/src/ComputeDie.tsx` uses that geometry on a layered axonometric package. SVG patterns repeat the compute cells and pins. It is decorative, has no external assets, and makes no claim about the physical layout of any NVIDIA part.

## Foundations

The commercial app and separate gateway import `web/src/styles.css`. The two entry points read the same local theme preference before React mounts. The header switches the theme. A fresh browser defaults to dark. Terminal chrome follows the preference and the xterm canvas retains its high-contrast dark ANSI palette.

| Role | Dark | Light |
| --- | --- | --- |
| Canvas | #0B0B0E | #F8F8FA |
| Panel | #121215 | #FFFFFF |
| Inset | #18181C | #EEF1F8 |
| Text | #F7F7F9 | #111827 |
| Supporting text | #C1C1CB | #4A556D |
| Muted text | #9C9CA9 | #565766 |
| Focus and accent text | #B1A5FF | #5240C5 |
| Primary action fill | #6049DB | #6049DB |
| Success | #48D597 | #087249 |
| Warning | #E5B85C | #855909 |
| Danger | #F07482 | #C73749 |

Use the semantic CSS variables for surfaces, feedback, borders and shadows. Reserve elevation for dialogs and transient controls. Shared metrics sit in a single divided strip. Standard radii are 6, 8 and 12 px. The base spacing unit is 8 px, with tighter spacing for related labels and values. The maximum content width is 1180 px and the console gutter scales from 16 to 32 px.

Inter Variable handles prose, controls and tabular figures. IBM Plex Mono marks commands, timestamps in technical contexts, identifiers and terminal text. Latin WOFF2 assets from Fontsource 5.3.2 and both SIL Open Font License texts live in `web/src/fonts`. Use the fallback stacks for other scripts. No font requests go to third parties.

## Interaction

- Use `Button` for operations and `LinkButton` for navigation. Keep a single prominent action in a decision group. Use text labels alongside icons for consequential actions.
- Use `PageHeader`, `Stat`, `StatusBadge`, `Notice`, `Field`, `Tabs` and `Modal` from `components.tsx`. Pair color with status text. Explain blocked choices and keep a way back.
- Keep the 2 px focus ring and 3 px offset visible. Section tabs accept arrow keys, Home and End. Dialogs trap focus, support Escape and restore focus to the trigger. Keep the dialog mounted during polling.
- Use 150 ms transitions for control feedback. Honor reduced motion. Show real lifecycle states and transfer progress only.
- Navigation collapses at 820 px. Marketplace rows reflow at 1100 and 740 px. Small screens use a filter disclosure and a sticky wizard price link. Dense operations tables scroll inside their own region. Keep long technical values from expanding the document.

## Data contracts

- The offer is a specific model at a specific site. `useOfferTemplates` requires the exact offer and quantity response, compatibility, and the template's declared count range. Treat the marketplace as a snapshot. Recheck constraints, price and approval at deployment.
- Include CPU, system memory and base SSD in the package. Display totals and line items from the pricing service. Describe all balances, credits and rates as simulated. Reservation charges continue while stopped under the current policy.
- Show a gap for missing samples. Normalize CPU to the entitlement supplied by the backend. A rejected driver reading is diagnostic only. Chart positions follow sample order and the range is in UTC.
- Browser tools require the deployment's own capabilities. Keep JupyterLab on its separate origin. Never store connect grants, session data, customer files or terminal contents in UI preferences or evidence.
- Public pages may describe invitation requirements. Keep administrator inventory and actions private. The public website release does not authorize unrestricted compute access or real payments.

See [the redesign report](UI_UX_REDESIGN_REPORT.md) for visual evidence, validation and release details.
