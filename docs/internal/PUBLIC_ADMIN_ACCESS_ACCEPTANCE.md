# Public Administration Access Acceptance

The owner administration interface is available through the existing public
Coresome application at `https://coresome.eu/admin`. This acceptance was
completed on 25 December 2026 from a direct public DNS route outside the
Tailscale subnet.

## Access architecture

The browser administration interface reuses the authenticated session on the
public commercial origin. The server resolves authority from the immutable
account identity, stored administrator role and completed MFA state on every
`/api/v1/admin/*` request. It never derives authority from a submitted email
address or from frontend visibility.

The session cookie is Secure, HttpOnly and SameSite=Strict. Its CSRF cookie is
bound to the session and every mutation requires the matching header and an
exact allowed origin. A separately signed, HttpOnly MFA-proof cookie is scoped
to `/api/v1/admin`. Ordinary navigation reuses a valid proof, while every
administrative mutation requires proof newer than the configured freshness
window. An expired proof returns `MFA_STEP_UP_REQUIRED`; one valid TOTP or unused
recovery code refreshes the existing session without creating another login.

Initial MFA enrollment and recovery remain on the private break-glass path and
are not exposed by the public interface. Failed MFA attempts share a bounded
per-account rate limit, are audited, and feed the external security-alert
observation path. Administrator writes have a separate per-account rate limit.

Tailscale remains the transport for host agents, scheduler, PostgreSQL, private
services, infrastructure maintenance and recovery. The public commercial
application cannot proxy to those interfaces. It does not expose Docker,
PostgreSQL, host agents, scheduler administration or private credentials.

## Live acceptance

The public owner browser was already authenticated on the public origin and
reported the stored administrator role with MFA enabled. The acceptance reused
that session and recorded no credentials, cookies, tokens or customer data.

- The dashboard link opened `https://coresome.eu/admin` on the same origin.
- Fleet and GPU monitoring, model cache, customer accounts, instances, pricing,
  templates, financial administration, invitations and promotions, audit
  events, security and alerts, and support all loaded.
- The support email inbox and every legal-operations view loaded: requests,
  compensation and billing corrections, legal holds, retention and vendor
  register.
- The financial overview serialized live PostgreSQL aggregates and rendered
  revenue, payments, invoices, refunds, disputes, reconciliation and accounting
  health.
- A protected write probe returned `403 MFA_STEP_UP_REQUIRED`, proving that the
  live owner session can read ordinary administration views without repeating
  MFA while sensitive writes still require a fresh confirmation.
- The mobile layout at 390 by 844 pixels had no horizontal overflow and kept the
  administration navigation usable.
- The separately retained browser suite verified desktop and mobile layouts,
  light and dark themes, customer navigation hiding, customer route denial,
  unauthenticated redirect, invalid-code fail-closed behavior, retry of the
  original request, modal focus and no repeated MFA during navigation.

Server integration tests cover missing MFA, stale MFA proof, TOTP replay,
recovery-code reuse, CSRF, origin checks, write rate limits, session expiry,
logout revocation, immutable administrator identity and attempted role
self-assignment. These tests did not destroy the live owner session solely to
exercise logout.

## Public-edge and preservation checks

Direct HTTPS requests outside Tailscale returned:

| Check | Result |
| --- | --- |
| `/admin` and `/docs` | `200` |
| Unauthenticated admin overview and financial APIs | `401 AUTH_REQUIRED` |
| Unauthenticated MFA step-up | `401 AUTH_REQUIRED` |
| `/internal/*` on the public origin | `404` |
| Administration on the Jupyter origin | `404` |
| Administration on the legacy IP origin | `404` |
| Protected co-hosted properties | `200` |

The final deployment switched the immutable commercial release and restarted
only `coresome-commercial.service`. The Caddy container identity, protected
containers, financial snapshot and active workload state remained unchanged.
Post-deployment inventory reported four online hosts, 20 physical GPUs,
20 mining GPUs, zero GPU claims and zero active customer instances.
Tailscale and the private recovery path remained active.

## Validation record

- Full Python discovery: 480 tests passed, 10 optional PostgreSQL-adapter tests
  skipped in the local SQLite harness, and zero failures.
- The changed financial overview was also executed read-only against the live
  production PostgreSQL database and serialized completely before deployment.
- Focused public-administration, authorization, MFA, financial and ingress
  tests passed.
- Commercial and workspace production frontend builds passed.
- Mocked public-administration browser acceptance passed all 10 checks.
- Live public owner-session browser acceptance passed all 10 checks.
- Public documentation validation passed for 38 articles, 300 headed sections,
  38 search records, 56 sitemap URLs and 57 example blocks.
- Legal package validation passed for 15 document pairs and 30 language
  versions.

This is functional validation and security regression evidence for the deployed
administration path. It is not an independent security audit, a vulnerability
scan, a certification or a claim that the shared-kernel and NVIDIA driver trust
boundary has been removed. Existing commercial launch and security gates remain
in force.

Sanitized evidence:
[browser acceptance](../evidence/public-admin-access/browser-acceptance.json),
[live owner-session acceptance](../evidence/public-admin-access/live/acceptance.json)
and [deployment verification](../evidence/public-admin-access/deployment.json).
