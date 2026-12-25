# Coresome.eu Domain Migration Report

Date: 2026-12-20 UTC

> Historical cutover record. The private-origin admin limitation below was
> superseded by the 2026-12-25 public HTTPS administration release; public
> admin still requires the same owner identity, role, MFA and fresh step-up.

## Outcome

The official Coresome address is live at **https://coresome.eu**, with
`https://www.coresome.eu` redirecting permanently to the apex and
`https://jupyter.coresome.eu` serving the isolated browser-application origin.
Public DNS resolves all three hostnames over IPv4 and IPv6, and all three
Let's Encrypt certificates validate successfully.

The existing legacy origin `https://31.97.46.227:8443` remains available for
rollback and continuity. Private administration remains Tailscale-only and is
not published through the public domain.

## Branding

The supplied Coresome.eu brand kit is deployed across the public site,
customer and administration interfaces, login and invitation pages, workspace
applications, email and invoice rendering, favicons, browser metadata and
social sharing assets. The source archive comparison remains **34/34 exact
matches** for supplied SVG, PNG and favicon files.

The two-state Light/Dark theme control remains icon-only. Legacy `system`
values normalize to dark and are not accepted by the API.

Evidence: `docs/evidence/phase5/coresome-eu-brand-assets.json`.

## DNS verification

Authoritative and public resolver checks confirmed:

| Host | Verified records |
|---|---|
| `coresome.eu` | A `31.97.46.227`; AAAA `2a02:4780:41:78d::1` |
| `www.coresome.eu` | CNAME `coresome.eu.`; inherited A/AAAA answers |
| `jupyter.coresome.eu` | A `31.97.46.227`; AAAA `2a02:4780:41:78d::1` |

The VPS public IPv4 is `31.97.46.227` and its public IPv6 address is
`2a02:4780:41:78d::1`. IPv6 delivery through Caddy was verified with the
protected hostname before the final records were accepted.

Email-hosting records are maintained separately from this domain-routing
cutover. The Purelymail DNS and mailbox validation is documented in
`PHASE_5_1_REPORT.md`.

## HTTPS and reverse proxy

`scripts/phase5/configure-coresome-domain.sh` completed against the existing
Caddy process on the shared Hostinger VPS. It:

- preserved the `zecelaexamene.ro` and `www.zecelaexamene.ro` routes;
- added the marker-delimited Coresome.eu ingress block;
- redirected HTTP to HTTPS and `www` to the apex;
- routed the public website, API and authenticated workspace routes through
  `coresome.eu`;
- routed browser applications to the isolated `jupyter.coresome.eu` origin;
- returned HTTP 404 for `/admin*`, `/api/v1/admin*` and `/internal*` on the
  public origins;
- retained the legacy IP origin and private Tailscale routes;
- reloaded Caddy in place without restarting its container.

Configuration backup created before the change:

```text
/var/backups/coresome-domain/20261220T171903Z
```

Certificate checks confirmed publicly trusted Let's Encrypt certificates for
the apex, `www` and Jupyter hostnames, each valid through 2027-03-20.

## Production state

| Component | Deployed release / state |
|---|---|
| Control plane | `phase5-a8fb657-20261220`; active with PostgreSQL boolean fix |
| Commercial API/UI | `phase5-2e517f0-20261220`; active |
| Browser/public SSH gateway | `phase5-83c3024-20261220`; active |
| Public SSH ingress | `phase4-fdaad2e-public-ssh`; same host key and port 2222 |
| PostgreSQL | `coresome-postgres` healthy; all records preserved |
| External monitor | `phase5-83c3024-domain-staged`; all six domain-aware checks healthy |

Public SSH, SCP and SFTP instructions now use `coresome.eu:2222`. The
public-ingress fingerprint remains
`SHA256:Vbg88RcVOIZkrmitYPiandl5J81QOfz4J90aIQZdtUs`.

The protected educational containers retained their exact identities and start
times:

```text
zle-prod-app-1       27f3c9f251b1
zle-prod-caddy-1     66e392389e1f
zle-prod-postgres-1  d9ae6154d8f2
```

## Verification results

- **Page-by-page browser regression:** 25 public, customer and private
  administration routes passed with zero unexpected browser, API, CSP or
  network errors.
- **Production browser smoke:** 17/17 checks passed against the live domain.
- **Domain screenshots:** 7/7 browser checks and 8 desktop/mobile light/dark
  screenshots passed with zero browser errors.
- **Workspace acceptance:** terminal WebSockets, File Manager upload/download,
  retained-storage downloads while stopped and the isolated
  `jupyter.coresome.eu` application origin passed live.
- **Public SSH:** authenticated login, GPU visibility, PTY, SCP upload/download,
  SFTP upload/download, forwarding denial, dashboard domain instructions,
  unrelated-miner preservation, mining restoration, fleet restoration and key
  revocation all passed.
- **Full fleet regression:** 9/9 checks passed across Rig 1–4 and all 20 GPUs,
  including stop/start/restart, retained-storage billing, cross-account denial,
  zero residual instances and 20/20 restored mining.
- **Final hardware state:** 4/4 hosts online, 20/20 GPUs available, zero GPU
  claims, and original mining counts restored to 4 / 5 / 6 / 5.
- **Protected sites:** `zecelaexamene.ro` and `zecelainfo.ro` returned HTTP 200
  throughout and after the cutover.

Evidence:

- `docs/evidence/phase5/domain-production-regression.json`
- `docs/evidence/phase5/domain-workspace-regression.json`
- `docs/evidence/phase5/domain-public-ssh-regression.json`
- `docs/evidence/phase5/domain-fleet-regression.json`
- `docs/evidence/phase5/domain-migration-browser.json`
- `docs/evidence/phase5/production-browser.json`

Screenshots are stored under `screenshots/phase5/domain-migration/`.

## Status

| Area | Status |
|---|---|
| Coresome.eu branding and metadata | **IMPLEMENTED / TESTED / DEPLOYED / LIVE VERIFIED** |
| Public apex HTTPS and IPv6 | **DEPLOYED / LIVE VERIFIED** |
| `www.coresome.eu` redirect | **DEPLOYED / LIVE VERIFIED** |
| `jupyter.coresome.eu` isolated origin | **DEPLOYED / LIVE VERIFIED** |
| Customer public SSH hostname | **DEPLOYED / LIVE VERIFIED** |
| Legacy IP origin continuity | **RETAINED / LIVE VERIFIED** |
| Educational site preservation | **LIVE VERIFIED** |
| Domain-specific owner actions | **NONE REMAINING** |

Payment, invoicing, fiscal and unrestricted multi-tenancy activation gates
remain unchanged.
