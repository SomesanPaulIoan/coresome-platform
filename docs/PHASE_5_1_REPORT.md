# Phase 5.1 — Production Email Integration

## Status

| Capability | Status |
|---|---|
| Purelymail identity configuration, routing and protected secret loading | **IMPLEMENTED / DEPLOYED** |
| Transactional email outbox, retries, templates and low-balance billing mail | **IMPLEMENTED / DEPLOYED / AUTOMATED TESTS PASSED** |
| Support and contact IMAP synchronization, threading, attachments and enquiries | **IMPLEMENTED / DEPLOYED / AUTOMATED TESTS PASSED** |
| Public contact page and private administration inbox | **IMPLEMENTED / DEPLOYED / BROWSER VERIFIED** |
| Administration email health, test, retry and sanitized logs | **IMPLEMENTED / DEPLOYED / BROWSER VERIFIED** |
| PostgreSQL migration `postgres:003_phase5_1_email_integration` | **DEPLOYED / LIVE VERIFIED** |
| SMTP authentication for all five identities | **LIVE VERIFIED** |
| IMAP authentication for `support@` and `contact@` | **LIVE VERIFIED** |
| End-to-end outbound email delivery | **BLOCKED — OWNER ACTION REQUIRED** |
| Received-message SPF, DKIM and DMARC header verification | **BLOCKED — OWNER ACTION REQUIRED** |

All software, schema, secure credential installation, UI, deployment and
automated validation work is complete. Purelymail accepts the five mailbox
credentials for SMTP login and both IMAP accounts, but rejects every outbound
message with:

```text
503 5.3.2 Cannot send mail from coresome.eu: check SPF or DKIM records
```

Purelymail's official troubleshooting documentation states that this specific
error means the verified DNS records have not been committed to the sending
cluster until **Save** is clicked in the Purelymail Account Admin domain form.
The owner must complete that one portal step. No message has been delivered
from any Coresome sender, so live email delivery is not marked complete.

## Production deployment

| Component | Deployed version / value |
|---|---|
| Source commit | `08b18f2` (`feat: integrate Purelymail email and support inboxes`) |
| Control plane | `phase5-a8fb657-20261220` (unchanged) |
| Commercial platform | `phase51-8ba586f-20261220` |
| Browser gateway | `phase5-83c3024-20261220` (unchanged) |
| Rig 2 external monitor | `phase5-83c3024-domain-staged` (unchanged) |
| Commercial archive SHA-256 | `8ba586fbf0b717e7690b4e65ca1ca3a14b960c6dbe19b765b02f2755c160e5a2` |
| PostgreSQL migration | `postgres:003_phase5_1_email_integration` |
| Pre-migration encrypted backup | `/var/backups/coresome/vps/control-plane-20261220T183522Z.tar.gz.gpg` |
| Backup SHA-256 | `cf41f6a59ad683ae7a1000aa7f78159a2665034c03f11e19f45316ed22fd2684` |
| Backup verification | decryption, isolated restore, live controller start and Rig 4 replica checksum passed |
| Config rollback copy | `/var/backups/coresome-commercial/config-before-phase51.json` |

The service remained on the authoritative `coresome_commercial` PostgreSQL
database. Only `coresome-commercial.service` was restarted. The control plane,
gateway, public SSH service, Docker daemon, mining containers and protected
`zle-prod` containers were not restarted or modified.

## Identity and routing

| Identity | Transport | Purpose | Where credentials live |
|---|---|---|---|
| `alerts@coresome.eu` | SMTP 465, implicit TLS | Operational incidents and recovery | Rig 2 `/etc/coresome-alerting` (`root:root`, `0700`/`0600`) |
| `billing@coresome.eu` | SMTP 465, implicit TLS | Payment, receipt, invoice, refund and chargeback mail | Commercial VPS `/etc/coresome-commercial/email/billing` |
| `noreply@coresome.eu` | SMTP 465, implicit TLS | Verification, recovery, security, lifecycle and low-balance notices | Commercial VPS `/etc/coresome-commercial/email/noreply` |
| `support@coresome.eu` | SMTP 465 and IMAP 993 | Customer support conversations | Commercial VPS `/etc/coresome-commercial/email/support` |
| `contact@coresome.eu` | SMTP 465 and IMAP 993 | Public and commercial enquiries | Commercial VPS `/etc/coresome-commercial/email/contact` |

The five identities are separate Purelymail accounts. `alerts@` exists only
on Rig 2, outside the VPS failure domain. The four commercial identities are
owned by `coresome-commercial` with mode `0600` inside `0750` directories.
Passwords are separate files, not embedded in JSON. No secret is present in
Git, reports, logs, API responses, screenshots or browser storage.

### Secure credential installer

`scripts/phase5/install_purelymail_credentials.py` prompts with echo disabled,
verifies SMTP login and required IMAP login before writing, then installs
atomic protected files. The scopes are intentionally separate:

```bash
# On the Hostinger commercial VPS, for billing, noreply, support and contact:
sudo /opt/coresome-commercial/current/scripts/phase5/install_purelymail_credentials.py --scope commercial

# On Rig 2, for alerts only:
sudo /home/paul-ioan-somesan-rig-ai-2/coresome-platform/scripts/phase5/install_purelymail_credentials.py --scope alerting
```

The same commands perform credential rotation without exposing passwords in
arguments or logs. The script verifies replacement credentials before an
atomic `os.replace`; failed verification leaves the existing files intact.

## Implemented behavior

### Transactional outbox

- Durable per-identity routing with deduplication keys and bounded exponential
  retry.
- Atomic row claiming with conditional status transitions, preventing duplicate
  delivery under concurrent processors.
- SMTP login probes report `AUTHENTICATED`; only a successful controlled send
  reports delivery readiness. A rejected send stays `FAILED` with a sanitized
  provider error.
- Credential and transport errors are redacted before storage.
- Production config suppresses reserved non-deliverable domains (`test`,
  `invalid`, `example`, `localhost`) to prevent bounces from internal accounts.
- Outbox and billing status are visible in private administration; failed
  messages can be retried with an audited action.

### Account and billing mail

- Account verification and password-reset tokens are short-lived and
  single-use. Requests that hit the rate limit return the same response as an
  unknown account to prevent enumeration.
- Account, login, security, deployment-lifecycle, account-status, low-balance
  and storage notices route through `noreply@coresome.eu`.
- Payment confirmations, receipts, invoices, payment failures, refunds and
  chargebacks route through `billing@coresome.eu`.
- Existing append-only ledger, payment verification and invoice idempotency
  remain authoritative. No real payment or invoice was created.

### Support and commercial enquiries

- `support@` and `contact@` synchronize through TLS-only IMAP with UID
  validity tracking, UID progression, message/content deduplication and
  bounded fetches.
- Thread matching uses `Message-ID`, `In-Reply-To`, `References`, sender and
  normalized subject. An `X-Coresome-Thread` header is emitted on replies.
- Automated provider mail, own-domain mail, bulk/list mail and `Auto-Submitted`
  messages are ignored. Email-originated conversations do not auto-reply,
  eliminating backscatter and response loops.
- Current workspace tickets and public contact form submissions retain their
  explicit confirmation messages.
- HTML-only bodies are converted to sanitized text; scripts, styles and active
  content are removed. Inbound attachments are bounded, filename-sanitized,
  type-limited and downloaded only as octet-stream with `nosniff` and a sandbox
  CSP. Executable/script extensions are rejected.
- Public contact submissions are rate-limited by source hash and email hash,
  require the privacy acknowledgement, and create a private administration
  enquiry without a customer account.
- Administrators can list, read, assign, reopen, close and reply to enquiries
  from the private Operations interface. Customers can retain support threads
  in their workspace and download only attachments belonging to their ticket.

### Branded design

All customer-facing templates have plain-text and responsive HTML versions
using the current Coresome.eu identity, official URL and legal footer. Email
text is English. The contact form and administration email panel use the
existing responsive light/dark design system.

## PostgreSQL migration and preservation

The migration created eight email tables, added identity/thread/attachment
columns, backfilled legacy outbox identities, and retained all historical
rows. The database objects are owned by `coresome_commercial_owner`;
`coresome_commercial_app` has only the required DML privileges. No missing
application table privilege was found after migration.

Immediate before/after checks:

| Record | Before | After migration |
|---|---:|---:|
| Users | 38 | 38 |
| Deployments | 291 | 291 |
| Billing notification rows | 18 | 18 |
| Transactional outbox rows | 0 | 0 |
| Payment orders | 0 | 0 |
| Real ledger entries | 0 | 0 |
| Invoice records | 0 | 0 |

The historical 18 balance-exhausted notifications were routed to `noreply`.
The SQLite rollback database remains byte-identical to the Phase 5 cutover
snapshot (`950ef9afd5b94abe9938a5d149d2025c829787c0b550e9212f82836d44f08aec`).
The protected `zle-prod-postgres-1` database was not opened or modified.

## Validation

### Automated and build checks

- **332 standard Python tests passed**, with the 8 PostgreSQL runtime tests
  skipped because the host Python does not include `psycopg`.
- **8 PostgreSQL 17 runtime tests passed** in an isolated PostgreSQL 17
  container with the pinned driver, including the Phase 5.1 schema migration,
  least-privilege application role, 70-GPU scheduler benchmark and financial
  flow.
- **340 unique backend tests passed** in total.
- Python compilation passed for `commercial`, `scripts/phase5` and `tests`.
- TypeScript and both Vite production bundles built successfully.

### Browser checks

- Phase 5.1 synthetic regression: **7/7 checks passed**, 6 screenshots under
  `screenshots/phase5_1/`, zero browser/console/network errors.
- Live production smoke: **17/17 checks passed**, including public brand,
  dashboard, billing, disabled payment gate, legal pages, icon-only two-state
  theme and private MFA gate.
- Live public contact page: **4/4 checks passed** at desktop and mobile,
  privacy checkbox initially unselected, zero browser errors.

Evidence is under `docs/evidence/phase5_1/`:

- `email-integration.json`
- `email-dns.json`
- `postgresql-migration.json`
- `production-verification.json`
- `production-browser.json`
- `production-contact.json`
- `email-browser.json`

### Infrastructure and domain checks

- `https://coresome.eu` returned HTTP 200; `www.coresome.eu` returned 301
  redirect; `jupyter.coresome.eu` is TLS-valid and returns the expected 404 at
  the unauthenticated root.
- Public `/admin`, `/api/v1/admin/overview` and `/internal/healthz` returned
  HTTP 404. The private Tailscale `/admin` page returned HTTP 200.
- `zecelaexamene.ro` and `zecelainfo.ro` returned HTTP 200.
- The three protected `zle-prod` container IDs and start times are unchanged.
- 4/4 Coresome hosts are online, 20/20 GPUs are commercially qualified and
  available, zero GPU claims are active, and all 20 unallocated mining
  containers are running (4/5/6/5).
- No rig was rebooted, no GPU reset was run, no driver or mining container was
  changed and no customer test allocation was created.

### Email and DNS checks

Authoritative DNS and Cloudflare, Google and Quad9 resolvers returned:

- MX `50 mailserver.purelymail.com.`
- SPF `v=spf1 include:_spf.purelymail.com ~all`
- `purelymail1`, `purelymail2` and `purelymail3` DKIM CNAMEs
- `_dmarc` CNAME to `dmarcroot.purelymail.com.`
- `autoconfig` CNAME to `autoconfig.purelymail.com.`

SMTP authentication succeeded for all five identities and IMAP authentication
succeeded for `support@` and `contact@`. Every controlled send to
`paul.somesan02@gmail.com` was rejected by Purelymail with
`SMTP_SMTPSENDERREFUSED` / HTTP SMTP status 503 and the SPF/DKIM domain message
above. The external monitor reports `configured=true`, `ready=false`, no
configuration error, and `SMTPSenderRefused` with its pending alert queue.

The initial IMAP synchronization saw two Purelymail onboarding messages. The
provider-noise filter now ignores that domain. Those two provider-generated
enquiries and their queued acknowledgements were removed/cancelled; no real
customer message was deleted. Invalid test-domain notifications were also
suppressed so future provider activation will not generate bounces.

## Required owner action

Complete the domain activation step that requires the Purelymail account
session:

1. Sign in at `https://purelymail.com/manage/login` and open **Domains**.
2. Select `coresome.eu`.
3. Click **Recheck DNS records**.
4. Confirm the SPF and DKIM checks are green, then click **Save** at the bottom
   of the domain form. Rechecking without Save does not activate outbound
   signing.
5. Tell the operator that Save is complete. The platform can then rerun the
   already deployed tests; no credential resupply is required.

The operator must then verify all five sends are accepted and inspect an
actual received message's `Authentication-Results`, DKIM signature, SPF and
DMARC results before changing live delivery to verified.

Payments, checkout, fiscal invoicing and unrestricted onboarding remain
disabled. The SmartBill `CORE` series under ZECE LA GRILE S.R.L. and existing
payment approval gates remain unchanged.

## Rollback

The additive database migration does not require removal for a code rollback.
To return the commercial service to the Phase 5 release:

1. Restore `/etc/coresome-commercial/config.json` from
   `/var/backups/coresome-commercial/config-before-phase51.json`.
2. Point `/opt/coresome-commercial/current` to
   `/opt/coresome-commercial/releases/phase5-2e517f0-20261220`.
3. Restart only `coresome-commercial.service` and verify its private health
   endpoint.

The PostgreSQL migration and its tables remain in place for diagnosis and
subsequent redeployment. Do not drop tables or modify `zle-prod` to roll back.
