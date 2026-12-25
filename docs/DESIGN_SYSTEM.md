# Coresome design system

## Product direction

Show what a customer can rent, what it costs and what they can do next. Keep hardware identity, capacity, price and operational state legible at a glance. Reserve technical detail for the places where it helps someone make a decision.

## Brand artwork

The official company brand is **Coresome**, positioned as **European GPU
Cloud**, with the public domain **coresome.eu**. The owner-supplied
`Coresome_EU_Brand_Kit.zip` is the authoritative source for the revised
artwork. Preserve the native aspect ratio of every supplied SVG and keep the
approved spacing around the symbol.

Use the SVG originals for web display in [web/src/brand](../web/src/brand/):

| Asset family | Application |
| --- | --- |
| `coresome-eu-horizontal-{light,dark}.svg` | Public homepage, navigation, footer and short authentication layouts |
| `coresome-eu-stacked-{light,dark}.svg` | Stacked sign-in and verification layouts at least 760 px tall |
| `coresome-horizontal-{light,dark}.svg` | Brand-only Coresome wordmark in customer dashboard, administration, guided applications, documentation and invoices |
| `coresome-symbol-{light,dark}.svg` | Compact headers, browser terminal, File Manager and application icons |

The transparent PNG renditions are published under `web/public/brand/` for
omni-channel or email use. Favicons and application icons use the supplied
SVG Light/Dark variants plus the 16, 32, 48, 180, 192 and 512 PNG sizes and
multi-size ICO. The theme prepaint script switches the SVG favicon with the
selected Light/Dark theme.

Use the shared `Logo` home link with the accessible label **Coresome —
European GPU Cloud**. The domain lockup fits within 174 × 38 px in navigation
and 138 × 32 px on mobile. At 365 px and below only the symbol appears in the
header, keeping the invitation or dashboard action visible. The footer keeps
the domain lockup. Browser tools use a non-interactive symbol so a click
cannot accidentally navigate away from a running session.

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
| Brand blue | #005BFF | #005BFF |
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
- Include CPU, system memory and base SSD in the running package. Display totals and line items from the pricing service. Paid credit, promotional credit, pending usage and rates are real service values and must remain clearly separated. Stop releases compute and bills the entire reserved SSD at the storage-only rate.
- Show a gap for missing samples. Normalize CPU to the entitlement supplied by the backend. A rejected driver reading is diagnostic only. Chart positions follow sample order and the range is in UTC.
- Browser tools require the deployment's own capabilities. Keep JupyterLab on its separate origin. Never store connect grants, session data, customer files or terminal contents in UI preferences or evidence.
- Public pages may describe invitation and approval requirements. Keep administrator inventory, internal addresses and actions private. Approved-account checkout is operational, while public registration and unrestricted compute access remain disabled.

Run `npm run test:brand` from `web/` with `CORESOME_E2E_URL` set to the frontend origin to check the logo variants, browser icons, theme switching and responsive header.

See [the redesign report](UI_UX_REDESIGN_REPORT.md) for visual evidence, validation and release details.
