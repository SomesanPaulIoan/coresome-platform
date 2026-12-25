# Frontend Architecture

## Stack

- React 18;
- TypeScript strict mode;
- Vite 6 for development and production builds;
- Lucide icons;
- plain CSS design tokens and components;
- Playwright browser validation;
- a document-renderer that turns versioned Markdown into React elements without arbitrary HTML injection.

There is no client store that duplicates authoritative hardware, allocation, pricing or financial state. The browser keeps page state, theme preference and short-lived form state. Authentication uses same-origin cookies.

## Source layout

~~~text
web/
  src/
    App.tsx                 route composition and session bootstrap
    router.tsx              History API router
    api.ts                  typed fetch, CSRF and formatting
    types.ts                API contracts
    hooks.ts                bounded data loading
    components.tsx          shared UI primitives
    MarketingPages.tsx      public product, GPU, pricing, status and FAQ
    AuthPages.tsx           sign-in, invitation, recovery and verification
    DashboardPages.tsx      instances, usage, SSH keys and security
    DeployPage.tsx          scheduler-backed deployment workflow
    InstancePage.tsx        lifecycle, access, telemetry and logs
    AdminPage.tsx           fleet, accounts, catalog and finance controls
    AppsPages.tsx           qualified application catalog and deployment
    WorkspacePage.tsx       isolated browser workspace entry
    docs/                   documentation portal, renderer and content
    styles.css              responsive design tokens and layouts
  workspace/                terminal/files/Jupyter workspace frontend
  e2e/                      development and production browser evidence
~~~

## Routing

The commercial bundle serves public, authenticated and administrative routes. `/docs` is a dedicated documentation portal with article navigation, search, table of contents and a custom not-found page.

The browser workspace is a separate Vite build under `workspace/` and is served from an isolated route/origin model. A Jupyter tool uses its own public origin so notebook scripts do not share account-dashboard cookies.

The router is deliberately small and history-based. Deep links are handled by the server and verified in the production bundle.

## Data loading

The typed API client:

- sends credentials for same-origin account requests;
- attaches the CSRF header to mutations;
- applies timeouts and bounded error states;
- surfaces safe request identifiers;
- does not retry mutations blindly after an ambiguous response;
- distinguishes stale pricing/qualification conflicts from transient failures.

Public pricing, availability, template and model views read backend endpoints rather than embedding prices or qualification constants.

## Documentation

Documentation source lives in `web/src/docs/content/`. `scripts/docs/build_docs.py` validates the manifest, public boundary, links, heading anchors, article length and code fences, then generates:

- `generated.json`;
- `search-index.json`;
- `sitemap.xml`;
- `robots.txt`.

The renderer supports headings, paragraphs, lists, tables, images, links, callouts, language tabs and fixed dynamic components. It does not interpret arbitrary inline HTML or execute Markdown as React code.

Dynamic components read public APIs for prices, calculator data, model cards, fleet summary and architecture overview. The production bundle is scanned for internal terminology and secrets.

## Authentication and authorization UX

The frontend displays only actions returned by the server, but never treats UI visibility as authorization. Server checks own account, role, state and capability.

- Authentication uses HttpOnly, SameSite=Strict cookies.
- CSRF values are bound to the browser.
- Session expiration or 401 returns the user to sign-in.
- 403 and 404 are displayed without revealing cross-account object existence.
- PRICE_CHANGED presents the refreshed quote for confirmation.
- MFA_STEP_UP_REQUIRED opens one global administrator confirmation dialog,
  confirms the existing session and retries the original request once; ordinary
  reads and tab navigation do not trigger another challenge.
- Sensitive financial and infrastructure actions require explicit confirmation.
- MFA recovery codes are shown once in a protected flow.

## Responsive and theme behavior

The interface supports desktop and mobile layouts and explicit light/dark themes. Tests cover 390 px mobile width, navigation drawers, dialogs, tables, tabs, terminal focus, documentation search, theme persistence and horizontal-overflow detection.

The design system defines color, typography, spacing, focus and motion tokens. Reduced-motion and keyboard focus are part of acceptance.

## Browser acceptance

Tests use:

- deterministic mocked API responses for ordinary UI regressions;
- a production build served locally for exact asset checks;
- authenticated, isolated production sessions for live acceptance where authorized;
- screenshots with synthetic data only.

Live acceptance does not record customer input, files, Jupyter traffic or secrets. A successful build or browser test does not execute arbitrary production workflows or prove external security assurance.

Current production acceptance covers the commercial app, documentation portal, mobile/light/dark pages, File Manager, terminal, Jupyter, support, billing and administration. Commands and evidence are indexed in [DOCUMENTATION_INDEX.md](DOCUMENTATION_INDEX.md).
