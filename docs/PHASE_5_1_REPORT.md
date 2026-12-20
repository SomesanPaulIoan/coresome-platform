# Phase 5.1 — Production Email Integration

## Status

| Capability | Status |
|---|---|
| Five Purelymail identities, routing and protected credential loading | **IMPLEMENTED / DEPLOYED / LIVE VERIFIED** |
| Transactional outbox, retries, templates and billing/account mail | **IMPLEMENTED / DEPLOYED / LIVE VERIFIED** |
| Support/contact IMAP synchronization, threading, attachments and enquiries | **IMPLEMENTED / DEPLOYED / LIVE VERIFIED** |
| Public contact page and private administration inbox | **IMPLEMENTED / DEPLOYED / LIVE VERIFIED** |
| Administration email health, test, retry and sanitized logs | **IMPLEMENTED / DEPLOYED / LIVE VERIFIED** |
| PostgreSQL migrations for email integration and cancelled notifications | **DEPLOYED / LIVE VERIFIED** |
| SMTP authentication and outbound delivery from all five identities | **LIVE VERIFIED** |
| Received SPF, DKIM and DMARC validation | **LIVE VERIFIED** |
| Incoming support/contact ingestion, ticket creation and threaded replies | **LIVE VERIFIED** |
| Operational alert delivery through Rig 2 | **LIVE VERIFIED** |
| Payment, checkout, fiscal and onboarding gates | **UNCHANGED — DISABLED** |

Purelymail domain signing was activated by the owner. All five identities now
send successfully, internal recipient delivery and external authentication
reports verify SPF/DKIM, the rejecting DMARC policy passes with aligned SPF and
DKIM, and live inbound support/contact and operational-alert paths have been
exercised in production.

## Production deployment

| Component | Deployed version / value |
|---|---|
| Source commit | `24a03d1` (`fix: complete live Purelymail validation`) |
| Control plane | `phase5-a8fb657-20261220` (unchanged) |
| Commercial platform | `phase51-035b4b4-20261220` |
| Browser gateway | `phase5-83c3024-20261220` (unchanged) |
| Rig 2 external monitor | `phase5-83c3024-domain-staged` (unchanged) |
| Commercial archive SHA-256 | `035b4b45b85765a04e8b02d9316ec86466e562f80901184bdca0c50b716de8d3` |
| PostgreSQL migrations | `postgres:003_phase5_1_email_integration`, `postgres:004_billing_notification_cancelled_status` |
| Pre-migration encrypted backup | `/var/backups/coresome/vps/control-plane-20261220T192116Z.tar.gz.gpg` |
| Backup SHA-256 | `5399ebe386f5c176a66ea3fd9e256dfe76f6c0c22f31375b6e244fd31a40cab7` |
| Backup verification | decryption, isolated restore, live controller start and Rig 4 replica checksum passed |
| Config rollback copy | `/var/backups/coresome-commercial/config-before-phase51.json` |

The service stayed on the authoritative `coresome_commercial` PostgreSQL
database. Only `coresome-commercial.service` was restarted. The control plane,
gateway, public SSH service, PostgreSQL container, Docker daemon, mining
containers and protected `zle-prod` containers were not restarted or modified.

## Identities and credentials

| Identity | Transport | Purpose | Secret location |
|---|---|---|---|
| `alerts@coresome.eu` | SMTP 465, implicit TLS | Operational incidents and recovery | Rig 2 `/etc/coresome-alerting` |
| `billing@coresome.eu` | SMTP 465, implicit TLS | Payments, receipts, invoices and refunds | Commercial VPS `/etc/coresome-commercial/email/billing` |
| `noreply@coresome.eu` | SMTP 465, implicit TLS | Verification, recovery, security, lifecycle and balance notices | Commercial VPS `/etc/coresome-commercial/email/noreply` |
| `support@coresome.eu` | SMTP 465 and IMAP 993 | Customer support conversations | Commercial VPS `/etc/coresome-commercial/email/support` |
| `contact@coresome.eu` | SMTP 465 and IMAP 993 | Public and commercial enquiries | Commercial VPS `/etc/coresome-commercial/email/contact` |

The five identities use separate Purelymail app passwords. `alerts@` exists only
on Rig 2, outside the VPS failure domain. Commercial files are `0600` owned by
`coresome-commercial` inside `0750` directories; alert files are `0600` in a
root-only `0700` directory. Passwords are separate from JSON and never appear
in Git, logs, reports, screenshots, URLs, browser storage or API responses.

`scripts/phase5/install_purelymail_credentials.py` prompts with echo disabled,
verifies SMTP and required IMAP login before writing, and atomically replaces
files for credential rotation:

```bash
# Hostinger commercial VPS: billing, noreply, support and contact
sudo /opt/coresome-commercial/current/scripts/phase5/install_purelymail_credentials.py --scope commercial

# Rig 2: alerts only
sudo /home/paul-ioan-somesan-rig-ai-2/coresome-platform/scripts/phase5/install_purelymail_credentials.py --scope alerting
```

## Implemented email and support behavior

- Durable per-identity routing, deduplication keys, retry backoff and atomic
  outbox claims prevent duplicate sends by concurrent processors.
- SMTP login probes report `AUTHENTICATED`; only a successful controlled send
  reports delivery readiness. Rejections remain `FAILED` with sanitized errors.
- Internal `.test`, `.invalid`, `.example` and `.localhost` recipients are
  suppressed in production and billing rows use an explicit `CANCELLED` state.
- Purelymail onboarding mail, authentication-report replies, mailer-daemon,
  postmaster, noreply local parts, own-domain mail, list/bulk mail and
  Auto-Submitted/X-Autoreply messages are ignored to prevent loops and noise.
- Inbound email conversations do not auto-reply. Workspace ticket creation and
  the public contact form retain explicit confirmations.
- `support@` and `contact@` use TLS-only IMAP with UID validity/progression,
  Message-ID/content deduplication, `Message-ID`/`In-Reply-To`/`References`
  threading, bounded fetches and a bounded sanitized delivery log.
- HTML-only inbound bodies are reduced to sanitized text. Attachments are size
  and count bounded, filename sanitized, executable/script types rejected and
  served only as octet-stream with `nosniff`, `no-store` and sandbox CSP.
- Verification and reset tokens are short-lived and single-use. Forgot-password
  and login paths enforce rate limits and resist account enumeration.
- Administrators can inspect connection health, mailbox state, outbox counts,
  failed messages, sanitized events and perform audited probe, test, sync and
  retry operations from the private Tailscale-only interface.

## Live validation

### Outbound delivery from all five identities

Controlled messages to the fixed owner recipient
`paul.somesan02@gmail.com` were accepted by Purelymail:

| Identity | Result | SMTP latency |
|---|---|---:|
| `billing@coresome.eu` | `ACCEPTED` | 1071.82 ms |
| `noreply@coresome.eu` | `ACCEPTED` | 1103.90 ms |
| `support@coresome.eu` | `ACCEPTED` | 1065.32 ms |
| `contact@coresome.eu` | `ACCEPTED` | 1059.44 ms |
| `alerts@coresome.eu` | external-monitor test `delivered` | accepted |

The administrative email status API returned HTTP 200, all five identities
configured, `failed_messages=0`, SMTP `AUTHENTICATED`/`READY`, support/contact
IMAP `READY` and all five last tests `ACCEPTED`.

### Received headers and authentication

A controlled message from each of the five identities was delivered to the
Coresome `contact@coresome.eu` mailbox and fetched over IMAP. Every message
contained `Authentication-Results: purelymail.com; auth=pass` and two valid
DKIM signatures: `d=coresome.eu; s=purelymail3` and
`d=purelymail.com; s=purelymail3`. All five signatures were independently
verified cryptographically against DNS.

An external Port25 authentication verifier report for `contact@coresome.eu`
returned:

- `SPF check: pass`, `smtp.mailfrom=contact@coresome.eu`, source IP
  `34.202.193.197`, HELO `sendmail.purelymail.com`;
- `DKIM check: pass`, `header.d=coresome.eu`;
- `iprev: pass`, matching `sendmail.purelymail.com`.

The published DMARC record is
`v=DMARC1; p=reject; ruf=mailto:dmarc@purelymail.com`. Both SPF and DKIM
identifiers align with the RFC 5322 From domain `coresome.eu`, so the rejecting
DMARC policy evaluates to **pass** under RFC 7489. Full evidence is in
`docs/evidence/phase5_1/received-authentication.json`.

### Incoming support and contact conversations

Controlled IMAP deliveries from the approved owner address exercised both
mailboxes:

- `support@` created email ticket `sup-380b649a-2633-47a1-987e-d6c353c72bcc`.
- `contact@` created enquiry `enq-4c659f16-f3b5-46cc-a737-5535daa251ca`.
- Re-appending the same Message-ID to each mailbox was ignored: ticket,
  enquiry and message counts did not increase.
- A follow-up with `In-Reply-To` and `References` joined the existing threads
  and increased each thread to two customer messages.
- No automatic reply was queued merely because an inbound email arrived.
- Administrator replies from the authenticated private UI were queued through
  the correct identity, accepted by Purelymail and recorded `SENT` with the
  latest inbound Message-ID in `In-Reply-To` and the full reference chain.
- A live public contact-form submission using the owner-approved address
  created an enquiry and delivered its `contact@coresome.eu` acknowledgement.

After evidence capture, all controlled messages and temporary tickets/enquiries
were removed. Only the pre-existing unrelated support ticket remains; no
customer data was modified.

### Operational alerts and billing outbox recovery

The private admin interface queued a real test through the control plane. Rig 2
processed it through the shared alert engine and Purelymail; the report shows
`notification.configured=true`, `ready=true`, `last_error=null`, a matched
`last_success_at`, and the test request marked `delivered`.

Sixteen notifications for internal `.test`/`.invalid` accounts were migrated
to `CANCELLED`. Four legitimate previously failed billing notifications were
retried through the audited admin API; all four were accepted and marked
`SENT`. Final administrative status shows no failed or credential-pending
messages.

## PostgreSQL and preservation

Migration `003` created the eight email/contact tables and routed historical
notifications. Migration `004` added the explicit `CANCELLED` billing-outbox
state. Objects remain owned by `coresome_commercial_owner`;
`coresome_commercial_app` has only the required DML privileges.

The pre-migration backup completed at `2026-12-20T19:21:39Z`, passed decryption,
restore and live control-plane start verification, and matched the Rig 4
replica checksum. The SQLite rollback database remains byte-identical to the
Phase 5 cutover snapshot. The protected `zle-prod` PostgreSQL container and
educational databases were not opened or modified.

Immediate migration checks preserved 38 users, 291 deployments, 18 historical
billing notifications, zero payment orders, zero real ledger entries and zero
invoices. Payment, checkout, fiscal invoicing and invite-only registration
settings remain unchanged and disabled.

## Automated and browser validation

- **332 standard Python tests passed**, with the 8 PostgreSQL-only tests
  skipped because host Python does not include `psycopg`.
- **8 PostgreSQL 17 runtime tests passed** with the pinned driver, including
  migrations 003/004, least-privilege privileges, financial flow and the 70-GPU
  scheduler benchmark.
- **340 unique backend tests passed** in total.
- TypeScript and both Vite production bundles built successfully.
- Phase 5.1 synthetic browser regression: **7/7 checks passed**, six screenshots.
- Live production administration email workspace: **8/8 checks passed**, light,
  dark and mobile, zero browser errors.
- Live production smoke: **17/17 checks passed**, including dashboard, billing,
  disabled payment gate, legal pages, icon-only two-state themes and private
  MFA enforcement.
- Live public contact page: **4/4 checks passed**, zero browser errors.

## Infrastructure and domain checks

- 4/4 Coresome hosts online, 20/20 GPUs accounted for and 20 independent mining
  containers running (4/5/6/5); zero active GPU claims or managed test
  instances.
- No rig was rebooted, no GPU reset was run and no driver or mining container
  was changed.
- `https://coresome.eu` returns 200, `www.coresome.eu` returns the apex redirect,
  `jupyter.coresome.eu` has a trusted certificate and returns its expected
  unauthenticated 404.
- Public `/admin`, `/api/v1/admin/overview` and `/internal/healthz` return 404;
  the Tailscale-only administration origin returns 200.
- `zecelaexamene.ro` and `zecelainfo.ro` remain HTTP 200; protected `zle-prod`
  container IDs and start times are unchanged.
- No real payment, payment order, real ledger credit or invoice was created.

## Evidence and screenshots

Machine-readable evidence is under `docs/evidence/phase5_1/`:

- `email-integration.json`
- `email-status-live.json`
- `received-authentication.json`
- `live-validation.json`
- `email-dns.json`
- `postgresql-migration.json`
- `production-verification.json`
- `production-email-health-browser.json`
- `production-browser.json` and `production-contact.json`

Verified screenshots are under `screenshots/phase5_1/`, including real
production email health in light/dark and mobile, plus synthetic payment-input
and contact/support error-state coverage.

## Remaining actions

Phase 5.1 has no remaining email integration blocker. Existing Phase 5 gates
remain unchanged: payments, checkout, SmartBill issuance, unrestricted
registration, hostile multi-tenancy, independent security review, GPU
sanitization, administrator MFA enrollment and high-availability decisions
remain separate owner-controlled gates.
