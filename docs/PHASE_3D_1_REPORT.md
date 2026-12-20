# Phase 3D.1 Production Hotfix Report

Date: 2026-12-20 UTC

> Follow-up: the six-row catalog described in this historical hotfix report
> was subsequently consolidated so Rig 1 appears once as **RTX 4080 Series**.
> The implementation, live acceptance and deployment evidence are in
> [`PHASE_3D_1_RTX4080_SERIES_REPORT.md`](PHASE_3D_1_RTX4080_SERIES_REPORT.md).
>
> Navigation follow-up: cross-origin Operations now opens in the current tab,
> and `/admin` versus `/admin?tab=support` is URL-driven. This supersedes the
> new-tab behavior described in the historical root-cause section below. See
> [`PHASE_3D_1_ADMIN_NAVIGATION_REPORT.md`](PHASE_3D_1_ADMIN_NAVIGATION_REPORT.md).

## Outcome

Both reported production regressions are fixed, deployed and independently
verified in a real browser. GPU Cloud loads real inventory and filters;
Administration → Operations loads real fleet data on the private operations
origin; unauthorized administration remains denied. The fix did not expose
administration on the public website, change pricing, reboot a rig, restart
Docker, or alter unrelated production workloads.

## Exact root causes

### 1. GPU Cloud — `UnboundLocalError` in the template catalog API

The GPU Cloud page requests `/api/v1/public/templates` without an `offer_id`
to populate its Environment filter. In
`CommercialService.public_templates`, `template_max` was assigned only inside
`if offer is not None`, but the response builder always read it for
`max_gpu_count`. The production traceback was:

```text
File commercial/service.py, line 1922, in public_templates
    "max_gpu_count": template_max,
UnboundLocalError: cannot access local variable 'template_max' where it is not associated with a value
```

The offers endpoint itself returned HTTP 200. The template endpoint returned
HTTP 500, and the frontend rendered its generic error state. The fix computes
`template_max` for every template row before offer-specific logic.

A second inventory bug was found during the live audit: the GPU Cloud summary
summed `available_count` across overlapping model and mixed offers on Rig 1,
which displayed 24 available GPUs instead of the physical 20. `public_offers`
now returns deduplicated physical fleet counts by GPU UUID, and the page shows
`20 available · 20 commercially qualified fleet-wide` when idle.

### 2. Administration → Operations — public-origin navigation contract

The administrative API and page were healthy on the intended private origin:
`http://100.119.169.43:8443/api/v1/admin/overview` returned HTTP 200 with 4
hosts, 20 GPUs and a running controller. Public Caddy intentionally returns
HTTP 404 for `/admin*` and `/api/v1/admin*`, as required by the security
architecture.

The regression was that an administrator signed in on the public website saw
the **Administration → Operations** link. That link changed the client-side
route to `/admin` on the public origin; the resulting request to
`/api/v1/admin/overview` was correctly blocked by Caddy with HTTP 404, and the
API client masked the non-JSON 404 as a generic “Something went wrong” state.
The public block was correct; the frontend navigation and error contract were
wrong.

The fix adds a non-secret `admin_origin` configuration (defaulting to the
private operations origin), exposes it only in authenticated administrator
sessions, and makes the public-side Operations link open that private origin
in a new tab. A stale client-side `/admin` route on the public origin now
shows a clear private-origin instruction instead of calling the blocked API.

### 3. Contributing error-handling defects

- The API client discarded non-JSON error bodies and displayed the same
generic message for connection failures, 401 expiry, 403 authorization, 404
origin mismatch, and 5xx backend errors.
- Unexpected 5xx responses had no support reference. The commercial backend
now logs and returns a 12-hex `request_id`, and the client displays a safe
`Reference: ...` suffix.
- Guest theme toggles attempted an account-preferences PUT after clicking on
public pages, causing an expected-looking but unwanted 401. Theme persistence
now calls the account API only for authenticated sessions.
- Error states on customer/admin pages now use status-specific titles while
retaining safe retry buttons.

The two primary regressions did not share a single bad database row or
deployment artifact. They share a missing UI/API contract test: unscoped GPU
Cloud catalog loading and origin-specific administrator navigation were not
covered end to end before Phase 3D production rollout.

## Files changed

- `commercial/service.py` — initialize `template_max`, add deduplicated fleet
  counts, expose `admin_origin` only to administrators.
- `commercial/config.py`, `config/commercial-vps.json.example`,
  `scripts/phase2b/install-vps-commercial.sh` — validate and document
  `admin_origin`.
- `commercial/server.py` — add safe `request_id` to unexpected 500 responses
  and structured logs.
- `web/src/api.ts` — parse JSON/non-JSON errors, distinguish network/401/403/
  404/429/5xx states, carry request identifiers.
- `web/src/AppShell.tsx`, `web/src/AdminPage.tsx` — route public admin
  navigation to the private operations origin and guard stale public admin
  routes.
- `web/src/MarketingPages.tsx`, `web/src/types.ts` — load the unscoped template
  catalog safely, show deduplicated fleet counts, expose accessible filter
  labels, and handle empty inventory separately from failures.
- `web/src/components.tsx`, `web/src/DashboardPages.tsx`,
  `web/src/AppsPages.tsx`, `web/src/DeployPage.tsx`, `web/src/InstancePage.tsx`,
  `web/src/SupportPages.tsx` — status-specific error titles; authenticated-only
  theme persistence.
- `web/src/styles.css` — external-link affordance in the sidebar.
- `tests/test_commercial_platform.py` — regression coverage for unscoped
  templates, fleet deduplication, admin-origin authorization, HTTP 403, and
  diagnostic request IDs.
- `web/e2e/phase3d1-regression.mjs` — complete live browser regression audit.
- `docs/evidence/phase3d1-*`, `docs/PHASE_3D_1_REPORT.md` — deployment,
  browser, API and screenshot evidence.

## Tests performed

- `python3 -m unittest discover -q`: **233 tests passed**.
- `npm --prefix web run build`: passed for the commercial and workspace
  bundles.
- Live browser audit against the deployed release: **25 page/interaction
  checks passed**, with zero console, page, network or HTTP errors. It covered
  homepage, GPU Cloud, Apps, model catalog/model-first recommendations,
  pricing, docs, status, customer overview, instances, deployment wizard,
  billing, SSH keys, security, support, administrator Operations, all eight
  admin tabs, and the administrator support queue.
- GPU Cloud verified: 6 offers, 4 hosts, 20 available and 20 commercially
  qualified physical GPUs, GPU model/location/quantity filters, environment
  options, Ubuntu + CUDA multi-GPU configuration, and model-first multi-GPU
  choices.
- Error-state tests verified distinct UI for expired authentication, empty
  inventory, backend 5xx with reference ID, and temporary connection failure.
- Public Caddy regression check confirmed `/admin` and
  `/api/v1/admin/overview` still return 404 publicly. A customer account
  received HTTP 403 `ADMIN_REQUIRED` from the private admin API, while the
  administrator account received HTTP 200 real data.
- Full public SSH regression passed after the gateway release: two accounts,
  strict host-key verification, PTY, CUDA, SCP/SFTP and directory transfers,
  forwarding denials, key revocation/restore, Stop/Start/Restart, account
  suspension, two-account isolation, gateway restart and termination. Final
  grants/leases were zero and all 20 GPUs returned to mining.
- Final fleet state: 4/4 hosts online, 20/20 GPUs mining, 0 active instances,
  all agents at `0.4.13`.

## Production deployment and rollback

Before deployment, consistent SQLite snapshots of control, commercial and
gateway databases were written under
`/var/backups/coresome-phase3d1/20261220T074358Z/`; all reported
`PRAGMA integrity_check = ok`. The commercial installer also retained its own
pre-release copy at
`/var/backups/coresome-commercial/phase3d1-270c662-commercial-before.db`.

Active releases:

| Component | Release |
|---|---|
| Commercial | `phase3d1-270c662-commercial` |
| Gateway | `phase3d1-270c662-gateway` |
| Control plane | `phase3d-b33b005-control` (unchanged) |
| Public SSH ingress | `phase3d-10b8f39-public-ssh` (unchanged) |
| Host agents | `0.4.13` on all four rigs |

The protected `zle-prod` container identities remained
`27f3c9f251b1 zle-prod-app-1`, `66e392389e1f zle-prod-caddy-1` and
`d9ae6154d8f2 zle-prod-postgres-1`; `zecelaexamene.ro` returned HTTP 200. No
rig reboot, driver change, Docker daemon restart, global prune or mining
reset occurred. The interrupted first SSH acceptance run was cleaned up
through the real control API; its temporary instance was terminated, its two
test accounts were suspended, and the fleet returned to 20/20 mining before
the clean rerun.

## Before and after screenshots

Before the fix:

- [`gpu-cloud-public-error.png`](../screenshots/phase3d1/before/gpu-cloud-public-error.png)
- [`admin-operations-public-error.png`](../screenshots/phase3d1/before/admin-operations-public-error.png)

After deployment:

- [`gpu-cloud-after-light-1440.png`](../screenshots/phase3d1/after/gpu-cloud-after-light-1440.png)
- [`gpu-cloud-after-dark-1440.png`](../screenshots/phase3d1/after/gpu-cloud-after-dark-1440.png)
- [`gpu-cloud-after-light-390.png`](../screenshots/phase3d1/after/gpu-cloud-after-light-390.png)
- [`customer-model-first-after-light-1440.png`](../screenshots/phase3d1/after/customer-model-first-after-light-1440.png)
- [`admin-operations-after-light-1440.png`](../screenshots/phase3d1/after/admin-operations-after-light-1440.png)
- [`admin-operations-after-dark-1440.png`](../screenshots/phase3d1/after/admin-operations-after-dark-1440.png)
- [`admin-support-queue-after-light-1440.png`](../screenshots/phase3d1/after/admin-support-queue-after-light-1440.png)

Full evidence: [`evidence/phase3d1-production-regression.json`](evidence/phase3d1-production-regression.json),
[`evidence/phase3d1-production-rollout.json`](evidence/phase3d1-production-rollout.json) and
[`evidence/phase3d1-public-ssh-regression.json`](evidence/phase3d1-public-ssh-regression.json).

## Final commit and limitations

The hotfix implementation commits are `a9d63b5`, `d1d4325` and `270c662` on
`origin/main`; the documentation/evidence commit follows them. No Phase 4 work
was started.

Administration remains intentionally available only on the private Coresome
Tailscale origin; public Caddy continues to deny `/admin*` and
`/api/v1/admin*`. The existing broader limitations are unchanged: shared
kernel/NVIDIA trust boundary, GPU sanitization/reset, independent security
review, PostgreSQL/HA and real payments remain outside this hotfix.
