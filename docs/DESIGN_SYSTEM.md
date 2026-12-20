# Coresome design system

## Product direction

Show what a customer can rent, what it costs and what they can do next. Keep hardware identity, capacity, price and operational state legible at a glance. Reserve technical detail for the places where it helps someone make a decision.

## Brand artwork

Use the owner's Coresome.ai symbol and lettering together as supplied. The interlocking dark and blue shapes, capital C and blue .ai form one image. Preserve the native aspect ratio of each variant. Keep the approved spacing between the mark and the letters. Use the complete name as the accessible label, even where space only permits the symbol.

The six source images in `~/coresome-logos/` were inspected at their original sizes. The following table maps them to the optimized renditions in [web/src/brand](../web/src/brand/). Source files remain unmodified. The web exports trim blank margins and scale the raster proportionally. WebP encoding is lossless at the exported size.

| Owner reference | Application |
| --- | --- |
| LogouriCoresome.png | Horizontal light reference. Its dominant ink and blue set the palette and the lettering guides headings. |
| LogouriCoresome1.png | Stacked logo on light sign-in, invitation, recovery and verification layouts at least 760 px tall. |
| LogouriCoresome2.png | Standalone mark on white with clear space. Both HTML entry points use a 64 px browser icon and a 180 px touch icon. |
| LogouriCoresome3.png | Transparent light-theme horizontal logo in navigation, footer and short authentication layouts. |
| LogouriCoresome4.png | Transparent symbol in compact light headers and browser tools. The illustration places it on the silver lid in the plane of the package. |
| LogouriCoresome5.png | Original dark horizontal logo on the near-black canvas. Its symbol also appears alone in compact dark layouts. |

Use the shared `Logo` home link. The horizontal image fits within 166 × 38 px in navigation and 138 × 32 px on mobile. At 365 px and below only the symbol appears in the header, keeping the invitation or dashboard action visible. The footer retains the full name. Browser tools use a non-interactive symbol so a click cannot accidentally navigate away from a running session.

## Foundations

The commercial app and separate gateway import `web/src/styles.css`. The two entry points read the same local theme preference before React mounts. The header and authentication pages share an icon-only switch between Light and Dark; the control shows only the current-state Sun/Moon icon, while accessible text remains in `aria-label`. The browser toolbar tracks the canvas color. A fresh browser defaults to dark. Terminal chrome follows the preference and the xterm canvas retains its high-contrast dark ANSI palette.

| Role | Dark | Light |
| --- | --- | --- |
| Canvas | #05070E | #F7F9FC |
| Panel | #0D121C | #FFFFFF |
| Inset | #131B28 | #ECF1F8 |
| Text | #F8FAFF | #070D16 |
| Supporting text | #C0CBDA | #42526A |
| Muted text | #9AA8BE | #51627A |
| Focus and accent text | #79B4FF | #004FCE |
| Brand blue | #0061FE | #0061FE |
| Primary action fill | #0059E8 | #0059E8 |
| Success | #48D597 | #087249 |
| Warning | #E5B85C | #855909 |
| Danger | #F07482 | #C73749 |

Keep brand blue for the artwork and large accents. Use the deeper action shade under white text and lighter blue for links on dark surfaces. Use the semantic CSS variables for surfaces, feedback, borders and shadows. Reserve elevation for dialogs and transient controls. Shared metrics sit in a single divided strip. Standard radii are 6, 8 and 12 px. The base spacing unit is 8 px, with tighter spacing for related labels and values. The maximum content width is 1180 px and the console gutter scales from 16 to 32 px.

Plus Jakarta Sans Variable gives headings geometric bowls and a compact, bold silhouette that complements the supplied lettering. The headline uses weight 720 and tracking of −0.046 em. The actual wordmark always comes from the artwork. Inter Variable handles prose, controls and tabular figures. IBM Plex Mono marks commands, timestamps in technical contexts, identifiers and terminal text. Latin WOFF2 files from Fontsource (Plus Jakarta Sans 5.3.1, Inter and IBM Plex Mono 5.3.2) and all three SIL Open Font License texts live in `web/src/fonts`. Use the fallback stacks for other scripts. No font requests go to third parties.

## Interaction

- Use `Button` for operations and `LinkButton` for navigation. Keep a single prominent action in a decision group. Use text labels alongside icons for consequential actions.
- Use `PageHeader`, `Stat`, `StatusBadge`, `Notice`, `Field`, `Tabs` and `Modal` from `components.tsx`. Pair color with status text. Explain blocked choices and keep a way back.
- Keep the 2 px focus ring and 3 px offset visible. Section tabs accept arrow keys, Home and End. Dialogs trap focus, support Escape and restore focus to the trigger. Keep the dialog mounted during polling.
- Use 150 ms transitions for control feedback. Honor reduced motion. Show real lifecycle states and transfer progress only.
- Navigation collapses at 820 px. Marketplace rows reflow at 1100 and 740 px. Small screens use a filter disclosure and a sticky wizard price link. Dense operations tables scroll inside their own region. Keep long technical values from expanding the document.

## Data contracts

- The offer is a specific model at a specific site. `useOfferTemplates` requires the exact offer and quantity response, compatibility, and the template's declared count range. Treat the marketplace as a snapshot. Recheck constraints, price and approval at deployment.
- Include CPU, system memory and base SSD in the running package. Display totals and line items from the pricing service. Describe all balances, credits and rates as simulated. Under the current policy, Stop releases compute and bills the entire reserved SSD at the storage-only rate.
- Show a gap for missing samples. Normalize CPU to the entitlement supplied by the backend. A rejected driver reading is diagnostic only. Chart positions follow sample order and the range is in UTC.
- Browser tools require the deployment's own capabilities. Keep JupyterLab on its separate origin. Never store connect grants, session data, customer files or terminal contents in UI preferences or evidence.
- Public pages may describe invitation requirements. Keep administrator inventory and actions private. The public website release does not authorize unrestricted compute access or real payments.

Run `npm run test:brand` from `web/` with `CORESOME_E2E_URL` set to the frontend origin to check the logo variants, browser icons, theme switching and responsive header.

See [the redesign report](UI_UX_REDESIGN_REPORT.md) for visual evidence, validation and release details.
