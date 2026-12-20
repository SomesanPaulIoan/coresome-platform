# Coresome Operational Email Alerting

## Status

The Phase 4.1 email alerting system is implemented, deployed on Rig 2 and
validated with an in-process SMTP server on loopback. The fixed owner
recipient is **paul.somesan02@gmail.com**.

Real email delivery is intentionally **pending Phase 5 credentials**. No
temporary personal sender, Gmail password, paid service or unverified domain
was used. The production monitor currently reports
`configured=false`, `credentials_pending=true`, `ready=false` in the
administration interface and control plane. That status is honest and does
not block other Coresome monitoring or operations.

## Architecture

```text
Commercial admin UI/API
  |  admin session + CSRF + server-side role check
  v
commercial.db settings/version -> control-plane mirror (narrow commercial token)
  |
  v
Control-plane alert settings + test queue + external-monitor report
  ^  mTLS agent certificate, fresh nonce + UTC timestamp
  |
Rig 2 external monitor (outside the VPS failure domain)
  |-- public HTTPS, commercial API, public SSH host key, zecelaexamene.ro
  |-- mTLS controller, encrypted backup, TLS certificate validity
  |-- authenticated SMTP
  v
paul.somesan02@gmail.com
```

The commercial database is the administration authority for settings and
keeps a monotonically increasing version. The control plane stores the
mirrored settings, pending test messages, bounded monitor reports, alert
history and recent incidents. The Rig 2 monitor caches the last validated
settings and fleet observations locally, so it can still send an outage
message when the VPS is completely unavailable.

The recipient is fixed on the server. A request to store any other recipient
is rejected by both commercial and control-plane validation. SMTP credentials
stay on Rig 2 outside Git and are never returned by the administration API.

## Alert catalogue

The engine contains 35 configurable categories across four groups:

### Hardware and fleet

- `fleet.host_offline`
- `fleet.agent_heartbeat_timeout`
- `fleet.gpu_failure`
- `fleet.gpu_xid`
- `fleet.gpu_quarantine`
- `fleet.gpu_temperature`
- `fleet.ssd_health`
- `fleet.storage_capacity`
- `fleet.mining_interruption`
- `fleet.gpu_release_failure`

### Customer workloads

- `workload.provisioning_failed`
- `workload.unexpected_termination`
- `workload.restart_failed`
- `workload.allocation_failed`
- `workload.orphaned_container`
- `workload.resource_inconsistency`
- `workload.failure_rate`

### Platform operations

- `platform.public_website`
- `platform.commercial_api`
- `platform.control_plane`
- `platform.public_ssh`
- `platform.gateway`
- `platform.database`
- `platform.api_errors`
- `platform.latency`
- `platform.scheduler_reconciliation`
- `platform.background_job`
- `platform.tls_certificate`

### Backup and security

- `backup.failure`
- `backup.integrity`
- `backup.restore_verification`
- `security.suspicious_auth`
- `security.authorization_anomaly`
- `security.agent_failure`
- `security.critical_vulnerability`

Each category has an enabled flag, a severity, a minimum firing duration and
an operator action. Global settings add minimum severity, grouping window,
reminder interval, thresholds and bounded maintenance windows.

## Incident lifecycle

The external monitor evaluates a complete observation set every minute:

1. **Pending:** an unhealthy observation must remain present for the
   category's minimum duration before it can fire. Transient deviations do
   not generate email.
2. **Deduplicated:** the fingerprint is `category + subject + condition`.
   Repeated observations do not create new incidents or messages.
3. **Grouped:** simultaneous incidents from the same group that are queued
   within the configurable window are combined into one email.
4. **Firing:** the branded message is queued once. Terminal delivery failure
   is not retried on every monitor tick; the reminder cadence begins the next
   bounded cycle.
5. **Reminder:** unresolved firing incidents produce a reminder after the
   configured interval (default six hours).
6. **Recovery:** an incident that disappears from the healthy observation
   set produces a distinct `RESOLVED` message. Maintenance suppression avoids
   misleading recovery traffic.
7. **Discrete event:** a failed provisioning event is delivered once and is
   never followed by a false recovery. Receipts are deduplicated for 14 days.

Retry delays are bounded at 60 seconds, 5 minutes, 15 minutes, 1 hour and 2
hours. After the fifth failed attempt the event is moved to failed history
and reported through the delivery-health counters. Delivery timestamps and
incident references remain available for operator diagnosis.

## Branded message design

Every message contains both plain-text and responsive HTML alternatives. The
HTML uses the existing Coresome dark-navy and blue visual identity without
remote images, tracking pixels or external assets.

Each incident section includes:

- severity and event state (`FIRING`, `REMINDER`, `RESOLVED`, `TEST`);
- incident category, affected service/host/GPU and incident reference;
- detection time in `Europe/Bucharest` and UTC;
- elapsed duration and relevant measured values;
- concise explanation and recommended operator action;
- the private administration link (`?tab=notifications`).

Examples:

```text
[Coresome] CRITICAL — Rig 3 is offline
[Coresome] RESOLVED — Rig 3 is back online
[Coresome] TEST — Email notification delivery
```

Monitor-provided report fields are bounded and sanitized before storage or
rendering. Password, token, secret, API-key, authorization and private-key
keys and inline `key=value` patterns are redacted. Customer file contents,
model weights, prompts and credentials are never included. Message bodies
contain no attachments.

## Administration interface

The private Operations page has a **Security & alerts** tab
(`/admin?tab=notifications`, with `/admin?tab=security` accepted as an alias).
It provides:

- fixed owner recipient and delivery health;
- SMTP configured/verified state, sender identity and SMTP security mode;
- queue depth, recent failure count, last attempt and last success;
- independent monitor identity, last report and failing check names;
- global enable, minimum severity, grouping window and reminder interval;
- GPU temperature and storage thresholds;
- all 35 category enable/severity/minimum-duration controls;
- bounded maintenance windows with reason and optional subject filters;
- a single clearly labelled test-message request;
- recent test status, active incidents and notification history;
- local QR-code MFA enrollment and one-time recovery-code display.

Settings writes require an administrator session and the bound CSRF header.
Customer sessions receive `403 ADMIN_REQUIRED`. Every settings change and
test request is recorded in the commercial audit log.

The QR code is generated locally in the browser by the MIT-licensed
`qrcode-generator` package. The provisioning secret is never sent to a remote
QR service.

## SMTP configuration for Phase 5

The owner will supply the official `coresome.eu` sender address and provider
credentials after purchasing and configuring the domain. Do not use a
personal Gmail sender and do not store a normal Gmail password.

On Rig 2, create the configuration outside Git:

```bash
install -d -m 0700 /etc/coresome-alerting
install -m 0600 /dev/null /etc/coresome-alerting/smtp-password
install -m 0600 /dev/null /etc/coresome-alerting/smtp.json
```

Place only the provider password/token in `smtp-password` and configure the
non-secret routing values in `smtp.json`:

```json
{
  "host": "smtp.provider.example",
  "port": 587,
  "from_address": "alerts@coresome.eu",
  "username": "provider-smtp-username",
  "password_file": "/etc/coresome-alerting/smtp-password",
  "security": "starttls",
  "timeout_s": 15
}
```

Use `security: "ssl"` for implicit TLS on port 465 and `starttls` for port
587. Plaintext SMTP is accepted only for explicit loopback mock testing and
is rejected for remote hosts. The monitor requires both files to be mode
`0600` or stricter when run as root. The password file must remain root-owned
and must never be copied into Git, logs, reports, the VPS or this repository.

The provider must authorize the exact sender address. Configure SPF, DKIM and
DMARC as required by the provider before public operation. Example provider
names and usernames above are placeholders, not active credentials.

After installing credentials:

1. Start `coresome-external-monitor.service` and verify
   `notification.configured=true` and no configuration error.
2. Use **Security & alerts → Send test email** once.
3. Confirm the message reaches `paul.somesan02@gmail.com` and that its test
   request reaches `delivered`.
4. Verify the headers/authentication results and only then treat real email
   delivery as operational.

The owner has not yet provided sender credentials, so real delivery remains
pending and is not claimed as complete.

## Verification

Automated coverage is in:

- `tests/test_alerting.py`: settings bounds, recipient lock, deduplication,
  grouping, minimum duration, reminders, recovery, maintenance suppression,
  bounded retry, secret redaction, discrete one-shot failures, atomic state,
  and real stdlib SMTP delivery to a loopback ESMTP server with AUTH PLAIN;
- `tests/test_phase4_1_email_integration.py`: commercial settings/versioning,
  CSRF/role isolation, control-plane mirroring, test queue, report redaction,
  stale report rejection, monitor-host allowlist, MFA session wrappers and
  70-GPU observation generation;
- `tests/test_phase4_monitoring.py`: independent endpoint checks, exact SSH
  host-key validation, backup checksum, outage/recovery email, test-email
  queue, proportional short-lived certificate thresholds and secret removal.

The Phase 4.1 focused run passed 28 tests; the complete backend suite passed
277 tests. Production live validation queued one test message through the
administration UI and confirmed that Rig 2 reported `pending_credentials`
without attempting delivery. Evidence is stored in
`docs/evidence/phase4_1-security-alerts-browser.json` and
`docs/evidence/phase4_1-external-monitor.json`.

## Remaining limitations

- Real SMTP delivery, SPF/DKIM/DMARC authentication and provider bounce
  handling cannot be qualified until the owner supplies Phase 5 credentials.
- Rig 2 is the independent watcher for VPS failure. Loss of Rig 2 itself is
  not independently alerted; a second monitor in a separate failure domain is
  recommended with the Phase 5/HA infrastructure.
- SMTP is an external dependency. Provider outages are tracked as failed
  deliveries, but a second notification channel may be added later if the
  owner requires provider redundancy. Telegram is not a dependency.
- Real email does not replace an independent security review or widen any
  public launch gate.
