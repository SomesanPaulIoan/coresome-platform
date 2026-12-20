# Coresome.eu Domain and Email Migration

## Official identity

- Brand: **Coresome**
- Positioning: **European GPU Cloud**
- Official domain: **https://coresome.eu**
- Redirect host: **https://www.coresome.eu**
- Operating company: **ZECE LA GRILE S.R.L.**, CIF `53193948`

## Current state on 2026-12-20

The owner completed the production DNS configuration and the domain cutover
was applied at **2026-12-20 17:19 UTC**. Authoritative and public DNS answers
now resolve `coresome.eu`, `www.coresome.eu` and `jupyter.coresome.eu` to the
Coresome VPS over IPv4 and IPv6. The preserved `www` CNAME points to
`coresome.eu.`.

The existing VPS was independently measured at:

| Record | Verified value |
|---|---|
| Public IPv4 | `31.97.46.227` |
| Public IPv6 | `2a02:4780:41:78d::1` |
| IPv6 default route | present |
| Caddy HTTP/HTTPS bindings | `0.0.0.0` and `[::]` on ports 80 and 443 |
| IPv6 end-to-end test | HTTPS response `200` over the VPS IPv6 address |

IPv6 delivery was verified before AAAA records were accepted. The Caddy
cutover completed with an in-place reload; the Caddy container ID/start time
and the protected `zle-prod` containers were unchanged.

Commercial release `phase5-2e517f0-20261220`, gateway release
`phase5-83c3024-20261220`, and the PostgreSQL-safe control-plane update serve
the Coresome.eu brand, canonical/Open Graph metadata, domain-aware origins,
payment/email URLs and the validated cutover scripts. Public SSH remains on
the same ingress host key and port, with hostname `coresome.eu:2222`. The
legacy `https://31.97.46.227:8443` origin remains available as a rollback and
transition endpoint.

## Required hostname design

| Hostname | Purpose | Decision |
|---|---|---|
| `coresome.eu` | Public website, dashboard, API, Revolut webhook, Terminal, File Manager, WebSockets and uploads/downloads | Required primary origin |
| `www.coresome.eu` | Permanent redirect to `https://coresome.eu` | Required |
| `jupyter.coresome.eu` | Isolated Jupyter/guided-application origin and streaming responses | Required to preserve distinct-origin cookie isolation |
| `api.coresome.eu` | API | Not needed; API remains under `coresome.eu/api/...` |
| `ssh.coresome.eu` | Customer public SSH | Optional; not needed because `coresome.eu:2222` already provides a new hostname with an independent transport port |

The prepared production setting uses `coresome.eu:2222` for SSH, SCP, SFTP and
VS Code instructions while preserving the existing public SSH daemon, port
2222, host key, rate limits, authorization and revocation behavior. A
dedicated `ssh` subdomain adds no technical isolation and is intentionally not
required. The existing `jupyter.coresome.eu` separation is retained because it
protects account cookies from Jupyter and guided applications.

## Exact registrar/DNS changes

Use TTL **300 seconds** during the migration. After stability is verified, TTL
may be raised to the provider default.

| Type | Host/name | Destination/value | Action |
|---|---|---|---|
| A | `@` (`coresome.eu`) | `31.97.46.227` | **Replace** the current `2.57.91.91` parking record |
| AAAA | `@` (`coresome.eu`) | `2a02:4780:41:78d::1` | **Add**; IPv4 and IPv6 Caddy delivery were verified |
| CNAME | `www` | `coresome.eu.` | **Preserve** the existing CNAME; do not create a second conflicting A record |
| A | `jupyter` | `31.97.46.227` | **Add** |
| AAAA | `jupyter` | `2a02:4780:41:78d::1` | **Add** |
| NS | `@` | `orbit.dns-parking.com`, `horizon.dns-parking.com` | **Preserve** unless the registrar requires a separate DNS-panel migration; do not change nameservers unnecessarily |
| MX | `@` | `0 .` | **Preserve** until the email provider is selected |
| TXT | `@` | current `v=spf1 -all` | **Preserve for now**; replace only when the official mail provider supplies its SPF requirements |
| CAA | `@` | none | **Preserve**; no CAA restriction is currently published |

Do not add `AAAA` records manually to `www`; its CNAME inherits the apex
addresses. Do not add `api` or `ssh` records. Do not alter MX or mail TXT
records unless the owner has selected an official email provider and the
provider's required values are known.

## Applied reverse-proxy migration

`scripts/phase5/configure-coresome-domain.sh` is updated for `coresome.eu` and
was applied after the owner's DNS configuration passed the read-only
preflight. It:

1. requires `coresome.eu`, `www.coresome.eu` and `jupyter.coresome.eu` to
   resolve to `31.97.46.227`; CNAME target names in `dig +short` output are
   filtered so the preserved `www` CNAME validates correctly;
2. verifies that any published AAAA record equals `2a02:4780:41:78d::1`;
3. backs up the current Caddyfile and Coresome commercial/gateway configs under
   `/var/backups/coresome-domain/<timestamp>/`;
4. adds one marker-delimited Caddy block while preserving
   `zecelaexamene.ro`, `www.zecelaexamene.ro` and the existing IP-based
   Coresome origins;
5. redirects HTTP to HTTPS and `www.coresome.eu` to `https://coresome.eu`;
6. routes `coresome.eu` to the commercial service, with `/connect`,
   `/connect.js`, `/session/consume`, `/w/*` and `/workspace-ui/*` sent to the
   isolated workspace gateway;
7. routes `jupyter.coresome.eu` to the distinct Jupyter/application gateway
   with streaming disabled buffering where appropriate;
8. returns HTTP 404 for `/admin*`, `/api/v1/admin*` and `/internal*` on both
   public origins;
9. updates allowed/secure origins, trusted forwarded hosts, workspace origin
   maps, payment return/cancel/webhook URLs, the email base URL and sender
   domain, and the customer-facing public SSH hostname to `coresome.eu`;
10. validates the candidate Caddyfile before reloading Caddy's existing
    process through its admin API;
11. verifies TLS, redirects, private-path denial, IP-origin continuity,
    `zecelaexamene.ro` and `zecelainfo.ro` HTTP 200, and unchanged Docker
    container identities.

The complete candidate was validated read-only through Caddy and returned
`Valid configuration` before the apply. Its generated block adds
`https://coresome.eu` to the workspace origin set while
`https://jupyter.coresome.eu` remains the only new Jupyter origin. The
existing private Tailscale origins and legacy IP origins remain allowed.

The script never restarts Docker, the Caddy container, `zle-prod` or Tailscale.
It never performs a global firewall, DNS or container replacement operation.
It leaves the existing `https://31.97.46.227:8443` and private Tailscale routes
intact.

The applied cutover backed up the production configuration at:

```text
/var/backups/coresome-domain/20261220T171903Z
```

Rollback restores the exact Caddyfile and Coresome configurations captured by
the script:

```bash
scripts/phase5/rollback-coresome-domain.sh \
  /var/backups/coresome-domain/20261220T171903Z
```

## Web, payment and monitoring configuration

The application defaults now use `coresome.eu` for:

- canonical and Open Graph URLs;
- payment success return: `https://coresome.eu/dashboard/billing?payment=return`;
- payment cancellation: `https://coresome.eu/dashboard/billing?payment=cancelled`;
- Revolut webhook: `https://coresome.eu/api/v1/payments/revolut/webhook`;
- transactional-email links and allowed sender domain;
- customer public SSH instructions once the domain cutover is applied.

Revolut Merchant API version remains pinned to `2025-12-04`. Its create-order
payload uses the official `redirect_url` field for the successful hosted
checkout return. The cancellation URL is retained by Coresome for the
cancelled-return state and future provider-supported cancellation flow; no
unsupported field was added to the order payload. The existing Zece la Info
webhook registrations were not changed and no real transaction was initiated.

The official browser origin, `www` redirect and isolated Jupyter origin use
the same trusted Caddy architecture. The IP origin remains available until
the domain is fully verified. `Coresome.eu` replaces previous `coresome.ai`
values in active code, configuration, templates, scripts and living docs;
historical evidence, migration comments, Git history and immutable financial
or audit records are intentionally preserved.

## Email preparation

Proposed official addresses are:

- `alerts@coresome.eu`
- `noreply@coresome.eu`
- `support@coresome.eu`
- `billing@coresome.eu`

The existing operational incident recipient remains
`paul.somesan02@gmail.com`. It is a recipient, not the From address. The
personal Gmail address is not permitted as an application sender.

The email renderer, queue, retry policy, HTML/plain-text templates and sender
domain allowlist are implemented and use `coresome.eu`. Live delivery remains
disabled until the owner provides the selected provider's official SMTP
configuration and DNS values.

Once an email provider is selected:

1. install provider credentials only in root-owned files outside Git;
2. publish the provider's exact SPF include(s), replacing `v=spf1 -all` rather
   than creating multiple SPF records;
3. publish the provider's DKIM selectors and keep private keys outside Git;
4. publish one DMARC record after alignment is measured, starting with the
   provider/owner-approved monitoring or enforcement policy;
5. preserve the existing MX until the provider's exact MX requirements are
   confirmed;
6. send one controlled message to `paul.somesan02@gmail.com` and verify SPF,
   DKIM and DMARC pass headers;
7. never send tests to existing Zece la Info customers.

No SMTP hostname, credential, DKIM key, selector, SPF include or DMARC policy
is invented here. Those values depend on the provider selected by the owner.

## Verified cutover checks

The following production checks passed:

- `coresome.eu`, `www.coresome.eu` and `jupyter.coresome.eu` resolve to the
  verified VPS addresses;
- Let's Encrypt certificates for `coresome.eu`, `www.coresome.eu` and
  `jupyter.coresome.eu` validate successfully and expire on 2027-03-20;
- HTTP redirects to HTTPS and `www` redirects permanently to the apex;
- home, login, registration, dashboard, GPU Cloud, catalog, billing,
  workspace, WebSocket, upload/download and streaming application routes work;
- `/admin`, `/api/v1/admin/*` and `/internal/*` return 404 publicly and
  administration remains Tailscale-only with MFA and existing authorization;
- the legacy IP origin still works;
- `zecelaexamene.ro` and `zecelainfo.ro` remain healthy and all `zle-prod`
  container IDs are unchanged;
- all 20 GPUs, PostgreSQL records, backups and mining processes remain intact.

The public domain and `coresome.eu:2222` SSH target are **LIVE VERIFIED**.
