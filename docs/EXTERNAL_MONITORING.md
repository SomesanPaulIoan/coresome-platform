# Independent External Monitoring

## Purpose and placement

Rig 2 is physically and logically outside the primary Hostinger VPS failure
domain. The independent monitor runs there as a root-owned systemd oneshot
service with a one-minute timer. A complete VPS outage therefore still leaves
the monitor able to perform local checks and send email once Phase 5 SMTP
credentials are installed.

The monitor is not a second scheduler authority and has no Docker socket,
customer workspace access, database credential or arbitrary shell interface.
It holds the existing Rig 2 mTLS agent certificate and a root-only monitor
state directory.

## Checks

Every run performs six checks in parallel:

| Check | Method | Failure category |
|---|---|---|
| Control plane | mTLS `POST /api/v1/agent/ping` with fresh nonce and UTC timestamp | `platform.control_plane` |
| `zecelaexamene.ro` | HTTPS status and certificate validity | `platform.public_website` |
| Coresome public website | HTTPS `https://31.97.46.227:8443/` until the `coresome.eu` DNS cutover; then `https://coresome.eu/`, HTML marker and certificate | `platform.public_website` |
| Commercial API | HTTPS `/api/v1/public/status`, HTTP status and JSON contract | `platform.commercial_api` |
| Public SSH | `ssh-keyscan` Ed25519 key plus exact SHA-256 host-key comparison | `platform.public_ssh` |
| Encrypted backup | Latest Rig 2 archive age, SHA-256 sidecar and streaming digest | `backup.failure` or `backup.integrity` |

The protected public SSH fingerprint is:

```text
SHA256:Vbg88RcVOIZkrmitYPiandl5J81QOfz4J90aIQZdtUs
```

It can be overridden only by root-controlled environment configuration when
an intentional host-key rotation is performed.

The Coresome public IP endpoint uses a short-lived CA/B IP certificate. The
monitor calculates the certificate lifetime from `notBefore`/`notAfter` and
uses the smaller of 14 days or 20% of lifetime (with a one-day floor) as the
warning window. A normal six-day IP certificate therefore does not alert
during most of its validity, while a stalled renewal still alerts.

## Control-plane context exchange

The monitor sends an authenticated report to:

```text
POST https://100.119.169.43:9443/api/v1/agent/external-monitor/sync
```

The request uses TLS client authentication, a fresh 128-bit nonce and a UTC
timestamp accepted once by the control plane. The configured monitor host
allowlist defaults to `rig2`; an ordinary host certificate cannot impersonate
the external monitor identity.

The control plane stores only bounded, sanitized fields and returns:

- validated notification settings;
- pending administration test-message requests;
- fleet observations derived from the authoritative scheduler snapshot;
- a generated-at timestamp.

Fleet observations cover host offline, critically low storage, unhealthy/Xid
GPU state, quarantine, elevated temperature, orphaned local claims, required
GPU recovery and unexpected mining interruption. GPU observations use exact
UUIDs. Failed provisioning is treated as a discrete one-shot event only when
the failure timestamp is within the last hour, so old test failures never
become recurring production pages.

The monitor caches the last sanitized settings and fleet observations in
`/var/lib/coresome-alerts/context-cache.json` mode `0600`. If the VPS is down,
cached settings and fleet context remain available and the controller outage
is detected locally.

## State and delivery

Monitor state is stored outside the repository:

- `/var/lib/coresome-alerts/email-state.json`: incidents, grouped outbox,
  bounded history, delivery health and deduplication receipts;
- `/var/lib/coresome-alerts/context-cache.json`: last validated settings and
  fleet observations;
- `/var/lib/coresome-alerts/last-check.json`: latest sanitized check report;
- `/etc/coresome-alerting/smtp.json`: root-only SMTP routing configuration;
- `/etc/coresome-alerting/smtp-password`: root-only provider credential.

No SMTP password, recovery code, private key or customer content is written
to state or reports. Check results use a strict field allowlist; arbitrary
checker fields are discarded before persistence or email rendering.

Telegram and webhook delivery are not required by the Phase 4.1 production
monitor. Email is the primary channel. The previous Phase 4 webhook file may
remain on disk for rollback, but it is not read by the deployed monitor.

## Failure and recovery behavior

- A failing check creates or updates a pending incident; the configured
  minimum duration prevents one-sample flapping pages.
- Repeated checks deduplicate by fingerprint and group related incidents.
- Unresolved incidents receive reminders at the configured interval.
- Recovery removes the incident and queues a branded `RESOLVED` message.
- Delivery retries are bounded; persistent failures remain visible in
  administration delivery health.
- Maintenance windows suppress expected events without deleting audit state.
- Missing SMTP configuration is reported as `pending_credentials`; it is not
  represented as successful delivery and does not by itself make the monitor
  service fail when infrastructure checks are healthy.

## Live production status

Release: `phase41-16650b5-external` (the final repository commit is
`16650b5`; the control-plane runtime was deployed at `457e9c0`, which differs
only in monitor-only fixes after that commit).

The domain-aware monitor code is staged separately at:

```text
/opt/coresome-external/releases/phase5-83c3024-domain-staged
```

Its `external-monitor.py` and `coresome/alerting.py` match repository commit
`83c3024` byte-for-byte. The live `/opt/coresome-external/current` symlink
intentionally remains on `phase41-16650b5-external`: switching before DNS and
TLS are verified would send the checks to the registrar parking address and
create false outages. After the cutover, switch the symlink atomically and
run `coresome-external-monitor.service` once before declaring monitoring
healthy.

On 2026-12-20 the live monitor reported:

- `controller`, `production_site`, `public_website`, `commercial_api`,
  `public_ssh` and `backup`: all `ok=true`;
- control context and final report sync: `ok`;
- active incidents: `0`;
- `notification.configured=false`, `credentials_pending=true`, `ready=false`;
- fixed recipient `paul.somesan02@gmail.com`.

The administration live test queued one clearly labelled test message. The
monitor processed it and reported `pending_credentials`; no email was sent.

Evidence: `docs/evidence/phase4_1-external-monitor.json`,
`docs/evidence/phase4_1-security-alerts-browser.json`.

## Controlled validation

Mock SMTP and loopback tests verify:

- real `smtplib` connection, EHLO, AUTH PLAIN and message acceptance;
- failure and recovery notifications;
- deduplication, grouping, reminders and bounded retries;
- maintenance suppression and secret redaction;
- missing-credential reporting without false delivery claims;
- separate public website/API, SSH host-key and backup checks;
- short-lived certificate handling.

No destructive production endpoint outage or production GPU reset was used
for validation. Failure paths were exercised with isolated loopback/synthetic
checks and mock SMTP.

## Remaining gaps

- Real email delivery awaits the owner's Phase 5 SMTP sender credentials.
- The external monitor remains on the legacy IP origin until the owner changes
  DNS, the Caddy cutover passes, and the staged domain release is activated.
- Rig 2 is still a single external monitoring failure domain; add a second
  independent watcher when separate infrastructure is approved.
- Long-term metric storage and dashboarding remain outside the one-vCPU VPS
  and require maintained external monitoring infrastructure at public scale.
