# Coresome.eu Domain Migration Report

Date: 2026-12-20 UTC

## Outcome

The official Coresome identity is **Coresome — European GPU Cloud** at
**https://coresome.eu**. The supplied brand kit is implemented, automated tests
pass, and the branding/configuration is deployed on the existing production
services.

The final public domain cutover is **BLOCKED — OWNER DNS ACTION REQUIRED**.
The registrar still resolves `coresome.eu` to the parking address
`2.57.91.91`, and `jupyter.coresome.eu` has no DNS record. No DNS record,
nameserver, certificate, Caddy route, mail record or live financial integration
was changed as part of this report. The verified legacy origin
`https://31.97.46.227:8443` remains active during the transition.

## Branding implementation

The owner-supplied `~/Coresome_EU_Brand_Kit.zip` was inspected and integrated
without redesigning the product layout. A comparison of the supplied SVG,
transparent PNG and favicon files against the repository found **34/34 exact
matches**, with no mismatches. Two additional generated web artifacts were
added for social sharing and the application manifest.

The new assets are applied to:

- public homepage, header and footer;
- customer dashboard and private administration;
- login and invitation registration;
- browser terminal, File Manager and ComfyUI/guided application shell;
- favicons, application icons, theme-aware browser icons and web manifest;
- Open Graph/Twitter metadata and canonical URLs;
- transactional emails, invoice rendering and documentation.

Light and dark artwork is selected from the active two-state theme. The
switcher remains icon-only with only **Light** and **Dark** states; legacy
`system` preferences normalize to dark and are not accepted by the API.

Evidence: `docs/evidence/phase5/coresome-eu-brand-assets.json`.

## Domain implementation and production deployment

The application, scripts, templates and living configuration defaults now use
`coresome.eu`. Historical reports, evidence, immutable financial/security
records and the old migration comment were not rewritten.

| Component | Deployed release | State |
|---|---|---|
| Control plane | `phase5-178922c-20261220` | active; unchanged |
| Commercial API/UI | `phase5-2e517f0-20261220` | active; Coresome.eu branding, defaults and cutover tooling |
| Browser/public SSH gateway | `phase5-83c3024-20261220` | active; Coresome.eu branding and origin support |
| Public SSH ingress | `phase4-fdaad2e-public-ssh` | active; host key and port preserved |
| PostgreSQL | `coresome-postgres` | healthy; existing data preserved |

The production commercial configuration contains:

- `https://coresome.eu` in allowed/secure origins and the workspace origin map;
- `https://jupyter.coresome.eu` as the distinct workspace application origin;
- payment return, cancellation and webhook URLs under `https://coresome.eu`;
- `https://coresome.eu` as the transactional-email base and allowed sender domain;
- `coresome.eu:2222` as the post-cutover customer SSH target.

The public SSH hostname is deliberately still `31.97.46.227` in production
until DNS and TLS are independently verified. Payment, checkout, invoicing and
transactional-email activation gates remain disabled. SmartBill remains
configured for ZECE LA GRILE S.R.L. with the `CORE` series; no invoice or real
transaction was created. The existing Zece la Info webhook registrations and
credentials were not touched.

The stale public-status blocker claiming the PostgreSQL cutover was incomplete
was removed in this change. Public status now lists only the actual remaining
launch blockers: independent security review, GPU sanitization, browser-ingress
approval, and external paging/on-call ownership.

## DNS facts and exact owner changes

The Hostinger VPS public addresses were independently verified:

| Property | Verified value |
|---|---|
| Public IPv4 | `31.97.46.227` |
| Public IPv6 | `2a02:4780:41:78d::1` |
| HTTP/HTTPS listener | IPv4 and IPv6 on ports 80 and 443 |
| IPv6 end-to-end delivery | HTTP 200 with the protected hostname over the VPS IPv6 address |

At the audit time, `coresome.eu` had an A record for the parking address and
no AAAA record; `www` was a CNAME to `coresome.eu`; `jupyter` did not exist;
nameservers were `orbit.dns-parking.com` and `horizon.dns-parking.com`; MX was
`0 .`; and the SPF TXT record was `v=spf1 -all`.

Configure the following in the registrar DNS panel with TTL **300 seconds**:

| Type | Host/name | Destination/value | Action |
|---|---|---|---|
| A | `@` (`coresome.eu`) | `31.97.46.227` | **Replace** the parking A record `2.57.91.91` |
| AAAA | `@` (`coresome.eu`) | `2a02:4780:41:78d::1` | **Add**; IPv6 Caddy delivery was verified |
| CNAME | `www` | `coresome.eu.` | **Preserve** the existing CNAME |
| A | `jupyter` | `31.97.46.227` | **Add** |
| AAAA | `jupyter` | `2a02:4780:41:78d::1` | **Add** |
| NS | `@` | current parking nameservers | **Preserve**; do not change unnecessarily |
| MX | `@` | `0 .` | **Preserve** until the email provider is selected |
| TXT | `@` | `v=spf1 -all` | **Preserve** until exact provider SPF values are issued |
| CAA | `@` | none | **Preserve** unless the certificate policy is reviewed |

Add `AAAA` only for the apex and `jupyter`; the `www` CNAME inherits them. No
`api.coresome.eu` or `ssh.coresome.eu` record is required. Customer SSH stays
on `coresome.eu:2222` so the tested ingress, host key, firewall and rate limits
are preserved without another origin.

## HTTPS and reverse-proxy cutover

`scripts/phase5/configure-coresome-domain.sh` prepares a marker-delimited Caddy
block for:

- HTTP-to-HTTPS redirects for `coresome.eu` and `www.coresome.eu`;
- permanent `www` to apex redirects;
- apex routing to the commercial service;
- `/connect`, `/connect.js`, `/session/consume`, `/w/*` and `/workspace-ui/*`
  routing to the isolated workspace gateway;
- `jupyter.coresome.eu` routing to the separate Jupyter/application origin;
- HTTP 404 responses for `/admin*`, `/api/v1/admin*` and `/internal*`;
- retention of the existing `zecelaexamene.ro`/`www.zecelaexamene.ro` routes,
  IP origins and private Tailscale routes.

The domain CNAME/A resolver was corrected to ignore CNAME target names in
`dig +short` output; without that fix, `www.coresome.eu` would have failed
preflight even after correct DNS. The final script now also requires both
`zecelaexamene.ro` and `zecelainfo.ro` to return HTTP 200 before and after the
apply operation.

The complete candidate Caddyfile was validated read-only through the existing
Caddy binary and returned `Valid configuration`. No Caddy reload was performed.

After DNS propagates, run on the VPS:

```bash
/opt/coresome-commercial/current/scripts/phase5/configure-coresome-domain.sh
/opt/coresome-commercial/current/scripts/phase5/configure-coresome-domain.sh --apply
```

The apply step backs up the Caddyfile and Coresome configurations under
`/var/backups/coresome-domain/`, verifies the candidate, reloads Caddy in
place without restarting it, restarts only the commercial and gateway
services, verifies TLS and redirects, checks both educational sites, and
confirms all Docker container IDs remain unchanged. Rollback is:

```bash
/opt/coresome-commercial/current/scripts/phase5/rollback-coresome-domain.sh \
  /var/backups/coresome-domain/<timestamp>
```

## External monitor staging

The domain-aware external-monitor release is staged on Rig 2 at
`/opt/coresome-external/releases/phase5-83c3024-domain-staged`. Its monitor and
alerting files match the repository exactly. The live symlink remains on the
pre-domain release so checks continue to hit the working IP origin until DNS
and TLS are verified. Switch the symlink atomically only after the Caddy
cutover passes, then run `coresome-external-monitor.service` and inspect the
first checks.

## Verification performed

| Check | Result |
|---|---|
| Python default suite | **316 run, 310 passed, 6 PostgreSQL-only skips, 0 failures** |
| Domain-migration focused tests | **4/4 passed** (CNAME filtering, parking rejection, AAAA rejection, origin separation) |
| PostgreSQL runtime suite | **6/6 passed in the earlier validated isolated run**; no database migration repeated |
| Frontend commercial/workspace build | **passed** |
| `npm audit --audit-level=high` | **0 high-severity vulnerabilities** |
| Synthetic billing browser | **15/15 checks**, zero browser errors |
| Production browser smoke on legacy origin | **17/17 checks**, zero unexpected browser/API/CSP errors |
| Domain screenshot browser pass | **7/7 checks, 8 screenshots**, zero browser/network errors |
| Brand-kit comparison | **34/34 exact matches** |
| Production state | 4/4 hosts online, 20/20 GPUs installed and available, 0 reserved/rented, 0 real payment orders |
| Protected containers | `zle-prod-app-1`, `zle-prod-caddy-1`, `zle-prod-postgres-1` IDs and start times unchanged |
| Protected sites | `zecelaexamene.ro` and `zecelainfo.ro` HTTP 200 |
| Legacy Coresome origin | `https://31.97.46.227:8443` HTTP 200 |

The live fleet regression, PostgreSQL migration, 70-GPU concurrency benchmark,
backup/restore drill and GPU inventory results from the preceding Phase 5
validation remain valid; this domain change did not allocate a GPU, reset a
GPU, reboot a rig, change mining settings or alter the database schema.

## Screenshots

Verified screenshots from the live legacy origin are stored under
`screenshots/phase5/domain-migration/`:

- `public-home-light-1440.png`;
- `public-home-dark-1440.png`;
- `public-home-light-390.png`;
- `public-home-dark-360.png`;
- `login-light-1440.png`;
- `login-dark-390.png`;
- `register-dark-1440.png`;
- `register-light-390.png`.

The shared billing/admin screenshots under `screenshots/phase5/` were regenerated
with the Coresome.eu branding and synthetic data only. The public screenshots
were captured after live API data finished loading; no credentials, customer
data, keys or secrets are present.

## Status classification

| Area | Status |
|---|---|
| Brand kit and Coresome.eu visual identity | **IMPLEMENTED / AUTOMATED TESTS PASSED / DEPLOYED** |
| Repository and application defaults for `coresome.eu` | **IMPLEMENTED / AUTOMATED TESTS PASSED / DEPLOYED** |
| Caddy candidate, reverse-proxy routing and rollback | **IMPLEMENTED / CANDIDATE VALIDATED / STAGED** |
| Public `https://coresome.eu` | **BLOCKED — OWNER DNS ACTION REQUIRED** |
| Public `www.coresome.eu` redirect | **BLOCKED — OWNER DNS ACTION REQUIRED** |
| `https://jupyter.coresome.eu` isolated origin | **BLOCKED — OWNER DNS ACTION REQUIRED** |
| Legacy IP origin continuity | **LIVE VERIFIED** |
| Payment, invoicing and email activation | **DISABLED — OWNER/FISCAL/SMTP GATES REMAIN CLOSED** |
| Fleet and PostgreSQL preservation | **LIVE VERIFIED READ-ONLY AFTER DEPLOYMENT** |

The domain is not declared live until the owner changes DNS, the independent
dry run reports `DRY_RUN`, the apply step confirms TLS and route isolation,
both protected sites remain healthy, and the post-cutover browser/fleet checks
are repeated against the final domain.
