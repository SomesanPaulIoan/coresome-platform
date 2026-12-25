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

Commercial release `phase51-37d10f4-20261220`, gateway release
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

## Current DNS state

The domain migration and Purelymail migration have been completed. The
current records verified through the authoritative nameservers and public
resolvers are:

| Type | Host/name | Current value |
|---|---|---|
| A | `@` (`coresome.eu`) | `31.97.46.227` |
| AAAA | `@` (`coresome.eu`) | `2a02:4780:41:78d::1` |
| CNAME | `www` | `coresome.eu.` |
| A / AAAA | `jupyter` | Coresome VPS IPv4 and IPv6 |
| NS | `@` | `orbit.dns-parking.com`, `horizon.dns-parking.com` |
| MX | `@` | `50 mailserver.purelymail.com.` |
| TXT | `@` | `v=spf1 include:_spf.purelymail.com ~all` |
| CNAME | `purelymail1._domainkey` | `key1.dkimroot.purelymail.com.` |
| CNAME | `purelymail2._domainkey` | `key2.dkimroot.purelymail.com.` |
| CNAME | `purelymail3._domainkey` | `key3.dkimroot.purelymail.com.` |
| CNAME | `_dmarc` | `dmarcroot.purelymail.com.` |
| CNAME | `autoconfig` | `autoconfig.purelymail.com.` |
| CAA | `@` | none published |

Do not add `AAAA` records manually to `www`; its CNAME inherits the apex
addresses. Do not add `api` or `ssh` records. Mail changes are now governed by
the selected Purelymail provider and must not be replaced with invented
values.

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
8. routes `/admin*` and `/api/v1/admin*` on `coresome.eu` to the commercial
   service for role/MFA-protected administration, returns HTTP 404 for
   `/internal*`, and keeps all administration paths blocked on the Jupyter
   origin;
9. updates allowed/secure origins, trusted forwarded hosts, workspace origin
   maps, payment return/cancel/webhook URLs, the email base URL and sender
   domain, and the customer-facing public SSH hostname to `coresome.eu`;
10. validates the candidate Caddyfile before reloading Caddy's existing
    process through its admin API;
11. verifies TLS, redirects, public-administration fail-closed responses,
    private-path denial, IP-origin continuity,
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

## Purelymail production email integration

Purelymail is the selected provider for all five official mailboxes:

- `alerts@coresome.eu` — SMTP only; installed only on Rig 2;
- `billing@coresome.eu` — SMTP only;
- `noreply@coresome.eu` — SMTP only;
- `support@coresome.eu` — SMTP and IMAP;
- `contact@coresome.eu` — SMTP and IMAP.

The existing operational incident recipient remains
`paul.somesan02@gmail.com`. It is a recipient, never a sender.

The owner's DNS changes are present at both authoritative nameservers and
Cloudflare, Google and Quad9:

| Type | Host | Value |
|---|---|---|
| MX | `coresome.eu` | `50 mailserver.purelymail.com.` |
| TXT | `coresome.eu` | `v=spf1 include:_spf.purelymail.com ~all` |
| CNAME | `purelymail1._domainkey` | `key1.dkimroot.purelymail.com.` |
| CNAME | `purelymail2._domainkey` | `key2.dkimroot.purelymail.com.` |
| CNAME | `purelymail3._domainkey` | `key3.dkimroot.purelymail.com.` |
| CNAME | `_dmarc` | `dmarcroot.purelymail.com.` |
| CNAME | `autoconfig` | `autoconfig.purelymail.com.` |

The existing ownership-proof TXT record is preserved. Rig 2's local resolver
cache briefly served legacy Hostinger MX answers during verification, while
the authoritative servers and three independent public resolvers converged on
the Purelymail records above. No DNS edit was made by the deployment.

SMTP/IMAP settings are `smtp.purelymail.com:465` with implicit TLS and
`imap.purelymail.com:993` with TLS. Full email-address authentication uses
five separate Purelymail app passwords. The commercial four identities live
in mode-`0600` files under `/etc/coresome-commercial/email`; `alerts@` lives
only under root-only `/etc/coresome-alerting` on Rig 2. Rotation uses
`scripts/phase5/install_purelymail_credentials.py` with hidden prompts and
pre-write SMTP/IMAP verification.

The Phase 5.1 commercial release and PostgreSQL migration
`postgres:003_phase5_1_email_integration` are deployed. Support/contact IMAP
authentication passes, and the platform routes account, billing, support and
contact mail through the dedicated identities. The private administration
panel shows connection health, sanitized delivery logs and bounded retry
controls.

The owner completed the final **Save** step in Purelymail Account Admin.
Controlled messages from all five identities were accepted, and internal
delivery to `contact@coresome.eu` produced `Authentication-Results:
purelymail.com; auth=pass` plus valid `coresome.eu` and Purelymail DKIM
signatures. An external Port25 report returned `SPF: pass` and `DKIM: pass`
for `contact@coresome.eu`. The `_dmarc.coresome.eu` policy is
`v=DMARC1; p=reject; ruf=mailto:dmarc@purelymail.com`; aligned SPF and DKIM
therefore pass DMARC. Support/contact IMAP ingestion, duplicate prevention,
threaded replies, public contact acknowledgement and operational alert test
delivery were live-verified.

## Verified cutover checks

The following production checks passed:

- `coresome.eu`, `www.coresome.eu` and `jupyter.coresome.eu` resolve to the
  verified VPS addresses;
- Let's Encrypt certificates for `coresome.eu`, `www.coresome.eu` and
  `jupyter.coresome.eu` validate successfully and expire on 2027-03-20;
- HTTP redirects to HTTPS and `www` redirects permanently to the apex;
- home, login, registration, dashboard, GPU Cloud, catalog, billing,
  workspace, WebSocket, upload/download and streaming application routes work;
- At the original 2026-12-20 cutover, `/admin`, `/api/v1/admin/*` and
  `/internal/*` returned 404. The 2026-12-25 public-administration release
  intentionally changed the apex domain to serve the commercial administrator
  UI/API under server-side role, MFA and fresh-step-up enforcement. `/internal*`
  and admin paths on the Jupyter/legacy origins remain 404;
- the legacy IP origin still works;
- `zecelaexamene.ro` and `zecelainfo.ro` remain healthy and all `zle-prod`
  container IDs are unchanged;
- all 20 GPUs, PostgreSQL records, backups and mining processes remain intact.
- Purelymail live delivery, received SPF/DKIM, aligned DMARC evaluation,
  support/contact threading and Rig 2 operational-alert delivery passed.

The public domain and `coresome.eu:2222` SSH target are **LIVE VERIFIED**.
