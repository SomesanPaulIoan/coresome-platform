# Phase 3D.1 Administration Navigation Regression Report

## Outcome

The administrator workspace now keeps its location in the URL and navigates
within the current browser tab. On the private operations origin:

- `/admin` renders the infrastructure **Operations** dashboard;
- `/admin?tab=support` renders the customer **Support queue** and its real
  ticket content;
- the active sidebar item and `aria-current` follow the rendered page;
- direct navigation, refresh, and browser back/forward preserve the page.

The public customer dashboard's **Administration → Operations** link still
uses the configured private Tailscale origin, but it now performs same-tab
navigation without an external-window icon. The private origin keeps its own
session cookie and login. The **Customer Workspace** link returns to the
customer `/dashboard` in the same tab.

## Root causes

### Support Queue rendered Operations

`AdminPage` initialized a local `tab` state from `?tab=support` only when the
component mounted. The sidebar used the React router to change the URL while
the same `AdminPage` instance remained mounted, so the query changed but the
local tab state stayed on `fleet`. Directly loading `?tab=support` worked,
which made the regression appear intermittent during ordinary navigation.

### Administration opened a new tab

The cross-origin Operations item was marked `external` in `AppShell`.
`SidebarLink` translated that into `target="_blank"`, an external-link icon,
and a router branch that skipped interception for `_blank` links. This was a
frontend target decision; the public reverse proxy was already behaving
correctly.

### Private login did not return to the requested route

The login page preserved `next` only for `/deploy`. When a customer-origin
administrator entered the private origin without an existing private-origin
cookie, signing in returned to `/dashboard` instead of the requested
`/admin`. Same-tab navigation made that gap visible.

## Implementation

- `web/src/AdminPage.tsx` derives the active administration tab from the URL
  query. Tab controls update browser history, the Support Queue has its own
  title and description, and customer-support panel behavior is unchanged.
- `web/src/AppShell.tsx` removes `_blank` from cross-origin administration
  navigation. The router handles the private absolute URL with a normal
  same-tab navigation while preserving origin-scoped cookies and guards. The
  external-window icon and unused external-item styling were removed.
- `web/src/AuthPages.tsx` accepts only safe same-origin `next` paths after
  login, including `/admin` and `/admin?tab=support`, and falls back to
  `/dashboard` for malformed or cross-origin destinations.
- `web/e2e/phase3d1-admin-navigation-local.mjs` provides deterministic mocked
  regression coverage for URL-driven tabs, active navigation, reload,
  history, Customer Workspace, same-tab attributes, and unauthorized access.
- `web/e2e/phase3d1-admin-navigation.mjs` performs the complete two-origin
  production acceptance, including private login return and real ticket
  rendering.
- `web/e2e/phase3d1-regression.mjs` now asserts that the cross-origin
  Operations link has no `_blank` target and no external-window icon.

No reverse-proxy, control-plane, gateway, agent, authentication-token,
cookie-scope, or public-admin restriction was weakened or changed.

## Automated validation

- `python3 -m unittest discover -q`: **233 tests passed**.
- `npm --prefix web run build`: commercial and workspace bundles passed.
- `npm run test:admin-navigation-local`: passed.
- Live navigation acceptance: **17/17 checks passed** with zero browser
  console, page, network, or HTTP errors.
- Full live browser regression: **25 pages/interactions passed** with zero
  errors, including public pages, customer pages, administrator Operations,
  all eight administration tabs, and the support queue.

## Live acceptance details

The production browser run verified:

1. Customer dashboard → Administration → Operations in the same tab and same
   browser page object.
2. A fresh private origin prompted for its own sign-in and returned directly
   to `/admin` after authentication.
3. Operations displayed real host, GPU, storage, audit and operational data.
4. Operations → Support Queue changed the URL to `/admin?tab=support`,
   displayed the existing production ticket and conversation, and activated
   the Support queue sidebar item.
5. Support Queue → Operations returned to `/admin` and the infrastructure
   dashboard.
6. Direct navigation and refresh preserved both pages.
7. Browser back and forward restored Support Queue and Operations correctly.
8. Administration → Customer Workspace moved to `/dashboard` in the same tab
   with the customer shell and the selected dark theme retained.
9. An approved customer account received **Administrator access required**;
   both `/api/v1/admin/overview` and `/api/v1/admin/support/tickets` returned
   HTTP 403 `ADMIN_REQUIRED` on the private origin.
10. Public Caddy continued returning HTTP 404 for `/admin`,
    `/api/v1/admin/overview` and `/api/v1/admin/support/tickets`.

## Production deployment

- Runtime commit: `def6c500c385306ef27644849b68d845b1942e70`
- Commercial release: `phase3d1-admin-nav-def6c50-commercial`
- Previous release: `phase3d2-6a54c43-commercial`
- Release artifact SHA-256:
  `c8e608917091f4a289efb6a50bd87f569eb96d7be1d676f4bd3d149c0e23b18c`

Consistent control and commercial SQLite snapshots were written under
`/var/backups/coresome-phase3d1-admin-navigation/20261220T093328Z/`; both
reported `PRAGMA integrity_check = ok`. The installer retained its separate
commercial pre-release backup at
`/var/backups/coresome-commercial/phase3d1-admin-nav-def6c50-commercial-before.db`.

Final production state: 4/4 hosts online, 20/20 qualified GPUs `MINING`, zero
active allocations, zero active instances, and the existing support ticket
preserved. Control and commercial database integrity remained `ok`. The
protected `zle-prod` container identities remained `27f3c9f251b1`,
`66e392389e1f` and `d9ae6154d8f2`; `zecelaexamene.ro` returned HTTP 200. No
rig reboot, driver change, Docker daemon restart, or global prune occurred.

## Evidence and screenshots

- [`phase3d1-admin-navigation-rollout.json`](evidence/phase3d1-admin-navigation-rollout.json)
- [`phase3d1-admin-navigation.json`](evidence/phase3d1-admin-navigation.json)
- [`phase3d1-admin-navigation-full-regression.json`](evidence/phase3d1-admin-navigation-full-regression.json)
- [Operations light](../screenshots/phase3d1-admin-navigation/after/operations-light-1440.png)
- [Operations dark](../screenshots/phase3d1-admin-navigation/after/operations-dark-1440.png)
- [Support queue light](../screenshots/phase3d1-admin-navigation/after/support-queue-light-1440.png)
- [Support queue dark](../screenshots/phase3d1-admin-navigation/after/support-queue-dark-1440.png)
- [Customer Workspace dark](../screenshots/phase3d1-admin-navigation/after/customer-workspace-dark-1440.png)

## Remaining limitations

The private administration origin still requires an independent origin-scoped
administrator session; this is intentional and preserves cookie isolation.
Public admin routes remain unavailable through Caddy. Existing shared-kernel,
NVIDIA trust-boundary, GPU sanitization, independent security review and
PostgreSQL/HA launch gates are unchanged.
