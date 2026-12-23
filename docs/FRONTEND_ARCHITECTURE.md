# Frontend Architecture

## Stack

- React 18;
- TypeScript in strict mode;
- Vite 5 for local development and reproducible production bundles;
- Lucide icons;
- plain CSS design tokens and components;
- Playwright browser validation against the deployed Tailscale service.

There is no client-side data store that duplicates authoritative infrastructure
state. The browser keeps only page state, the theme preference, and short-lived
form state. Authentication uses same-origin cookies.

## Source layout

```text
web/
  src/
    App.tsx                 route composition and session bootstrap
    router.tsx              small History API router
    api.ts                  typed fetch wrapper, CSRF, formatting
    types.ts                API contracts
    hooks.ts                bounded data loading
    components.tsx          logo, navigation, buttons, forms, dialogs, charts
    MarketingPages.tsx      landing, GPU, pricing, docs, status, legal, FAQ
    AuthPages.tsx           login, invitation, reset, verify
    DashboardPages.tsx      instances, usage, SSH keys, security
    DeployPage.tsx          scheduler-backed deployment wizard
    InstancePage.tsx        lifecycle, SSH, telemetry, logs, termination
    AdminPage.tsx           fleet, accounts, instances, pricing, templates
    styles.css              design system and responsive layouts
  e2e/
    confirmation-focus.mjs  live-polling dialog focus regression
    live-validation.mjs     real infrastructure/browser scenarios
```

Components are split by product responsibility instead of by arbitrary atomic
size. API and domain types live in one place and are shared across pages.

## Routing

Public routes:

- `/`
- `/gpus`
- `/pricing`
- `/docs`
- `/about`
- `/faq`
- `/contact`
- `/status`
- `/privacy`
- `/terms`

Account and compute routes:

- `/login`, `/register`, `/forgot-password`, `/reset-password`,
  `/verify-email`
- `/dashboard`
- `/dashboard/billing`
- `/dashboard/ssh-keys`
- `/dashboard/security`
- `/deploy`
- `/dashboard/instances/:id`
- `/admin`

The server returns `index.html` for non-API application routes. Unknown API
paths return JSON errors and never the SPA shell.

## Data loading

The public marketing and marketplace pages call:

- `/api/v1/public/status`;
- `/api/v1/public/offers`;
- `/api/v1/public/pricing`;
- `/api/v1/public/pricing/quote`;
- `/api/v1/public/templates`;
- `/api/v1/public/configuration`.

Authenticated pages use same-origin, credential-including requests. Mutations
send the `coresome_csrf` value as `X-CSRF-Token`. Deploy requests use a
cryptographically generated `Idempotency-Key`.

The instance page refreshes state every 15 seconds and refreshes telemetry only
for a running instance. Network counters are converted to rates by the
backend. There is no per-second polling of the VPS or host agents.

The deployment wizard gets all CPU, RAM, SSD, availability, and price values
from the backend. It renders the server's itemized quote for GPU rental,
included CPU/RAM/SSD, additional SSD, and totals per minute, hour, 24 hours,
and 30 days. There is no independent frontend pricing formula. CPU and RAM
are shown as included package resources rather than editable controls.

Price changes are not applied silently. If the backend returns
`PRICE_CHANGED`, the wizard replaces the visible quote with the authoritative
updated quote and requires explicit confirmation before resubmitting the
deployment.

The instance page retains its last successful data during background refresh.
Its confirmation dialog keeps the `onClose` callback in a ref and runs focus
setup only when the dialog opens, so telemetry polling cannot remount the
dialog or move focus away from the instance-name input.

## Error and state handling

The frontend distinguishes:

- loading;
- empty;
- API error with retry;
- offline/network error;
- unavailable offer after capacity changes;
- `PRICE_CHANGED` with an updated quote requiring confirmation;
- insufficient paid and promotional service credit;
- account approval or suspension;
- stopped versus terminated resources;
- exact offer/GPU-count template compatibility, with a disabled reason for
  every unavailable displayed entry;
- stale catalog, configuration and quote responses keyed to the request path
  so a previous offer or GPU count cannot remain actionable;
- telemetry freshness, entitlement-relative CPU use, and unavailable GPU
  utilization with its diagnostic reason.

Server errors are never converted into optimistic success. The scheduler's
response remains the lifecycle authority.

## Security

- no control-plane bearer token, customer password, or CSRF token is stored in
  `localStorage` or `sessionStorage`;
- session cookie is HttpOnly and SameSite=Strict;
- CSRF is a separate double-submit cookie bound to the session hash;
- all rendering uses React text nodes; no `dangerouslySetInnerHTML`;
- the server sends CSP, frame denial, `nosniff`, referrer policy, permissions
  policy, and HSTS when an HTTPS origin is configured;
- external scripts, fonts, and assets are prohibited by CSP;
- SSH private keys never enter the browser or backend.

## Browser workspace frontend

The instance detail page derives the **Browser workspace** card from the
backend's persisted capability snapshot and live lifecycle state. It shows
Open Terminal, File Manager, optional JupyterLab and optional conventional SSH
only when authorized.

`WorkspacePage.tsx` is served by the separate gateway origin and contains:

- xterm.js terminal tabs with fit/resize, fullscreen, clipboard, reconnect,
  connection status and a bounded rendering backlog;
- the File Manager with breadcrumbs, bounded search, sorting, multi-selection,
  guarded file mutations, drag/drop, resumable chunk uploads, streamed ranged
  downloads, visible progress, cancellation and storage usage;
- no dashboard polling: workspace tools run in their own protected tabs, so
  dashboard state refreshes cannot reset navigation or steal terminal focus.

Launch codes arrive in the fragment and are consumed once by the gateway's
minimal connect page. They are not stored in `localStorage`,
`sessionStorage`, application state or server access logs.

## Build and release

```bash
cd web
npm ci
npm run build
```

The Vite bundle is produced in `web/dist` and copied into an immutable release
under `/opt/coresome-commercial/releases/<release-id>/web/dist`.
`npm` and `node_modules` are not required on the VPS.

Generated screenshots and test reports are ignored by default. The sanitized
Phase 2C acceptance screenshots under `screenshots/phase2c-live/` are
explicitly versioned evidence. The source, lockfile, live-validation script
and browser-workspace test helpers are versioned.

`npm run test:focus` runs the browser regression against an accelerated
telemetry interval. It types an instance name one character at a time while
25 background poll responses arrive, verifies focus and cursor position after
each character, and validates paste-style entry.

## Live browser test

`npm run test:live` requires:

- `CORESOME_E2E_URL`;
- `CORESOME_E2E_OWNER_PASSWORD`;
- `CORESOME_E2E_CUSTOMER_A_PASSWORD`;
- `CORESOME_E2E_CUSTOMER_B_PASSWORD`;
- `CORESOME_E2E_ZERO_PASSWORD`.

The runner fetches no credentials itself. It uses an explicitly configured
Tailscale URL and a local Chrome binary. Results and screenshots are written
outside Git.

## Phase 3A application shell

`AppShell.tsx` provides the authenticated application frame: collapsible
sidebar, compact header, theme control, documentation link, support
notification bell, account menu, and an administration-specific navigation
variant. Protected routes plus authenticated GPU Cloud and documentation keep
the application shell; public visitors keep the marketing header and footer.

`DashboardPages.tsx` implements Overview, Instances, Usage & Billing, SSH Keys,
and Security activity. `SupportPages.tsx` implements customer ticket creation,
conversation, closure, and the administrator queue/detail workflow. The
Support navigation and bell are driven by `/api/v1/account/notifications`.

Dates are parsed by `datetime.ts`, which accepts Unix seconds, Unix
milliseconds, and ISO offsets and fails closed for null or invalid input.
`api.ts` exposes the shared UTC formatter. `Location` display comes from the
commercial API, never from host IDs or client-side mapping.

`npm run test:phase3a-ui` runs the mocked responsive product regression. The
live helpers are `test:phase3a-live`, `phase3a-screenshots.mjs`, and
`phase3a-workspace-evidence.mjs`; credentials are supplied only through
root-only files outside Git.

## Phase 3B Coresome Apps frontend

`AppsPages.tsx` provides the public/authenticated Apps catalog and the
application-first deployment wizard. `LandingPage` replaces the old notebook
configurator with the application discovery section while preserving the
existing hero, illustration, typography and blue/black/white palette.

The catalog renders real `/api/v1/public/apps` records: category filters,
availability-aware starting price, model/license badges and a disabled reason
for anything not deployable. The wizard derives compatible GPU choices from
the live scheduler-backed catalog, checks exact template compatibility,
calculates the package and authoritative quote, exposes SSD capacity and shows
the browser-access path before the single idempotent deploy request. It keeps
the GPU-first wizard available for advanced customers.

The application workspace itself is served by the gateway (not the React
bundle) from the isolated workspace origin. `gateway/static/application.html`
and `application.js` provide the guided model-download, ComfyUI workflow and
Ollama chat controls; they contain no service credentials and use only the
fixed loopback API proxy. The instance page selects the context-aware action
label and readiness copy from backend capability data.

For ComfyUI, the same static client adds Generate, Inputs and Outputs views.
Inputs uses drag/drop and a standard multi-file input, a three-worker chunked
upload pool with byte/speed progress, cancel/retry/resume state and the
workspace quota meter. Outputs provides lazy thumbnails, native video previews,
direct streamed download links, multi-selection and a server-streamed ZIP
action. No file operations use browser-side whole-file buffering or arbitrary
paths.

`web/e2e/phase3b-live.mjs`, `phase3b-screenshots.mjs`, and the
`scripts/phase3b/start-vps-staging.sh` / `stop-vps-staging.sh` helpers are
versioned qualification harnesses. They use test accounts, loopback staging
resources and TLS hostname validation; public tests run against the ordinary
HTTPS origin.
