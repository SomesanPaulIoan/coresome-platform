# Domain and Email Setup — Phase 5

## Current state

`coresome.ai` has not been purchased or delegated in this phase. No public DNS
record, Caddy route, certificate, SMTP sender, SPF/DKIM/DMARC record, or live
transactional email was configured by the Phase 5 rollout. Existing
`zecelaexamene.ro`, `zecelainfo.ro`, and their protected infrastructure were
not changed.

The private administration origin remains Tailscale-only and is not part of
the public domain migration.

## Prepared domain migration

`scripts/phase5/configure-coresome-domain.sh` is a reviewed, reversible
preparation script. Without `--apply` it performs only DNS readiness checks
and prints the required records. With `--apply`, it:

1. verifies strict DNS A records for `coresome.ai` and
   `jupyter.coresome.ai` point to the approved public IP;
2. backs up the existing Caddyfile and Coresome commercial/gateway configs
   under `/var/backups/coresome-domain/<timestamp>/`;
3. appends a separate marker-delimited ingress block:

   ```text
   # BEGIN CORESOME AI DOMAIN INGRESS
   ...
   # END CORESOME AI DOMAIN INGRESS
   ```

4. preserves all existing `zecelaexamene.ro` and IP-based rules;
5. routes `/connect`, `/connect.js`, `/session/consume`, `/w/*`, and
   `/workspace-ui/*` to the isolated workspace gateway;
6. routes the public website, dashboard, public API and Revolut webhook to the
   commercial public relay;
7. routes `jupyter.coresome.ai` to the distinct Jupyter bridge origin;
8. blocks `/admin*`, `/api/v1/admin*`, and `/internal*` with HTTP 404 on the
   public domain;
9. validates the candidate Caddyfile before reloading Caddy's existing process
   through its admin API;
10. updates only Coresome allowed/secure origins and workspace origin maps,
    preserving the existing IP and private Tailscale origins;
11. verifies certificate health, private-path denial, protected Caddy
    container identity, all Docker container identities, and
    `zecelaexamene.ro` HTTP 200.

The script does not restart Docker, Caddy's container, `zle-prod`, Tailscale,
or the VPS. It never performs a global firewall or DNS operation.

Rollback is exact-config based:

```bash
scripts/phase5/rollback-coresome-domain.sh \
  /var/backups/coresome-domain/<timestamp>
```

## DNS records required from the owner

The owner must purchase/manage the domain and create DNS records. Coresome does
not purchase domains or paid services automatically.

| Name | Type | Value | Purpose |
|---|---|---|---|
| `coresome.ai` | A | approved public VPS IP (currently `31.97.46.227`) | Website, dashboard, API, Revolut webhook, inherited workspace routes |
| `jupyter.coresome.ai` | A | same approved public IP | Isolated Jupyter origin |
| `ssh.coresome.ai` | A (DNS only) | same approved public IP or reviewed rig ingress | Public SSH hostname; clients use the configured public port, currently `2222` |

The `ssh` hostname does not create an L4 route in the current HTTP Caddy
configuration. Public SSH remains on its reviewed dedicated ingress port and
firewall chain. Do not expose Docker or raw rig ports to make SSH work.

Public certificates are issued and renewed by Caddy through publicly trusted
ACME. The existing IP-based origins remain available during and after the
domain cutover for rollback. A later retirement requires a separate reviewed
change.

## Application configuration applied by the prepared script

The script keeps the private `public_origin` used for internal service calls,
and adds the domain while preserving existing origins:

- commercial allowed origins: existing private/public IP plus
  `https://coresome.ai`;
- commercial secure origins: existing HTTPS origins plus
  `https://coresome.ai`;
- trusted forwarded hosts: `coresome.ai` and `jupyter.coresome.ai`;
- workspace origin map for `https://coresome.ai`:
  - terminal/files: `https://coresome.ai`;
  - Jupyter: `https://jupyter.coresome.ai`;
- gateway workspace origins include `https://coresome.ai` and Jupyter origins
  include the distinct `https://jupyter.coresome.ai`.

This preserves HttpOnly/SameSite cookies, exact Origin/CSRF checks, and the
separate Jupyter cookie scope. Administration stays on the private Tailscale
origin.

## Email engine already present

Phase 4.1 supplies operational alerting with 35 categories, fixed owner recipient
`paul.somesan02@gmail.com`, deduplication, reminders, recovery, SMTP retry and
loopback ESMTP integration tests. Phase 5 adds transactional templates and a
durable queue for:

- payment confirmation;
- invoice issued;
- low balance and exhausted balance;
- retained-storage warning;
- welcome;
- email verification;
- password reset;
- password changed;
- security notification.

The commercial outbox has idempotent deduplication keys, attempt accounting,
bounded exponential retry and a bounded worker. One-time tokens are removed
from the stored variables after successful delivery. HTML input is escaped and
plain-text alternatives are provided.

The sender allowlist accepts only the configured domain, default `coresome.ai`.
A personal Gmail address is rejected as an application sender. The operational
alert recipient remains the fixed owner address; this is a recipient, not the
From identity.

## Owner-supplied SMTP secrets

Create the provider credentials outside Git:

```bash
install -d -m 0700 -o root -g root /etc/coresome-alerting
install -m 0600 -o root -g root /dev/null /etc/coresome-alerting/smtp-password
install -m 0600 -o root -g root /dev/null /etc/coresome-alerting/smtp.json
```

Put the provider password/token only in `smtp-password`. Configure non-secret
provider routing in `smtp.json` with an official sender such as
`noreply@coresome.ai` or `alerts@coresome.ai`; exact names remain owner
approval choices. Use authenticated STARTTLS or implicit TLS; plaintext SMTP is
allowed only for an explicit loopback test.

The commercial service's email-delivery flag remains `false` in this phase.
Setting it to true requires an HTTPS public origin, a valid HTTPS public base
URL, and the approved SMTP config file. The worker checks the sender domain.

## DNS authentication verification after provider setup

After the domain and mail provider exist:

1. add all provider-required SPF include/record and remove conflicting SPF
   records;
2. add provider DKIM public records and rotate private keys outside Git;
3. publish a DMARC policy appropriate for the owner's initial monitoring phase,
   then enforce only after alignment is measured;
4. configure A/AAAA, MX, SPF, DKIM and DMARC records at the owner's DNS provider;
5. send one controlled test only to the fixed owner recipient from Rig 2
   external monitoring;
6. inspect received headers for SPF, DKIM and DMARC pass;
7. test one synthetic transactional message through the loopback mock, then
   one controlled official-sender message after explicit approval;
8. never send tests to existing Zece la Info customers.

No SPF/DKIM/DMARC success is claimed before DNS and credentials exist.

## Current status

- Domain ingress script and rollback: **IMPLEMENTED; automated syntax checks
  only**.
- Public DNS and certificates for `coresome.ai`: **BLOCKED — OWNER ACTION
  REQUIRED** (domain purchase, DNS records and cutover approval).
- Transactional email renderer/outbox/retry: **IMPLEMENTED and AUTOMATED TESTS
  PASSED with a mock transport**.
- Live official email delivery and SPF/DKIM/DMARC: **BLOCKED — OWNER ACTION
  REQUIRED** (official sender address, SMTP provider, credentials and DNS).
