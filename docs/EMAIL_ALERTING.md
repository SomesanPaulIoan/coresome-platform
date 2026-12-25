# Coresome Operational Email Alerting

## Status

The Phase 4.1 email alerting engine is implemented and deployed on Rig 2. The
Phase 5.1 integration installed the protected `alerts@coresome.eu` Purelymail
credential on Rig 2, verified SMTP authentication and changed the monitor to
`configured=true`, `credentials_pending=false`, `ready=true`. The fixed owner recipient is
**paul.somesan02@gmail.com**.

The owner completed the Purelymail domain Save step. A controlled test queued
through the commercial administration page was delivered by the Rig 2
monitor, and the control-plane report shows `ready=true`, no last error and a
matched `last_success_at`. Alerts were tested without modifying any fleet or
mining workload.

### Operational ownership and DNS hardening

On 2026-12-25, Paul Somesan was recorded as the primary on-call owner in
`config/operations-ownership.json`. Operational notifications remain email-only
to `paul.somesan02@gmail.com`; Telegram is disabled. The same record states that
there is no independent pager or secondary rotation.

During Phase 14 final acceptance, the provider-supplied DHCP resolvers on Rig 2
intermittently degraded and caused monitor `gaierror` failures. The operational
uplink `eno1` now uses `8.8.8.8`, `8.8.4.4` and `208.67.222.222` with DHCP DNS
disabled. `scripts/phase14/configure-operational-dns.sh` applies the persistent
Netplan change and runtime resolver safely without restarting networking,
Tailscale, Docker or the monitor. The final monitor run passed every endpoint
check, delivered no pending messages and had zero failed deliveries.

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
- all 35 operational category enable/severity/minimum-duration controls;
- 13 independent founder business-notification controls, recipient/digest settings, delivery history and branded template previews;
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

## Purelymail configuration

Purelymail is the exclusive provider. The installed alert configuration uses
`smtp.purelymail.com` on port 465 with implicit TLS and full-address AUTH.
The root-only files are `/etc/coresome-alerting/smtp.json` and
`/etc/coresome-alerting/smtp-password`; the directory is `0700 root:root` and
the files are `0600 root:root`. Password values never enter Git, logs,
reports, the VPS or this repository.

Install or rotate the alerting credential interactively from Rig 2:

```bash
sudo /home/paul-ioan-somesan-rig-ai-2/coresome-platform/scripts/phase5/install_purelymail_credentials.py \
  --scope alerting
```

The script prompts with echo disabled, verifies SMTP login before writing,
and atomically installs the files with modes `0600`/`0700`. It does not put a
password in command arguments. The `alerts` identity is deliberately not
installed on the commercial VPS; the commercial service shows its status from
the independent monitor's signed report.

Required DNS records are published and verified through authoritative and
three public resolvers: MX `50 mailserver.purelymail.com.`, SPF
`v=spf1 include:_spf.purelymail.com ~all`, three `purelymailN._domainkey`
CNAMEs under `dkimroot.purelymail.com`, `_dmarc` CNAME under
`dmarcroot.purelymail.com`, and `autoconfig` CNAME.

The owner saved the verified domain in `https://purelymail.com/manage/domains`.
Outbound delivery, SPF, DKIM and aligned DMARC evaluation are live-verified;
the operational test request appears as `delivered` in the independent monitor
history.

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

The final Phase 5.1 run passed 340 unique backend tests, including the
PostgreSQL 17 runtime suite, plus the TypeScript/Vite builds and browser
regressions. The Rig 2 monitor report shows `configured=true`,
`credentials_pending=false`, `ready=true`, no `last_error` and a successful
test delivery. Evidence is stored in
`docs/evidence/phase5_1/email-integration.json`,
`docs/evidence/phase5_1/received-authentication.json`,
`docs/evidence/phase5_1/email-dns.json`, and
`docs/evidence/phase5_1/production-verification.json`.

## Remaining limitations

- SMTP login is verified, but a successful login is not reported as successful
  delivery; provider rejections remain visible as `FAILED` with sanitized logs.
- Provider bounce handling remains an external dependency and should be
  monitored over time even though the controlled delivery path is verified.
- A named primary on-call owner is recorded, but there is no independent pager
  destination or secondary rotation. If 24/7 off-email paging is required, that
  remains an owner decision and configuration task.
- Rig 2 is the independent watcher for VPS failure. Loss of Rig 2 itself is
  not independently alerted; a second monitor in a separate failure domain is
  recommended with the Phase 5/HA infrastructure.
- SMTP is an external dependency. Provider outages are tracked as failed
  deliveries, but a second notification channel may be added later if the
  owner requires provider redundancy. Telegram is not a dependency.
- Real email does not replace an independent security review or widen any
  public launch gate.
