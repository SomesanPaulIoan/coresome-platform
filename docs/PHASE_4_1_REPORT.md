# Phase 4.1 Report — Email Alerting, Production Hardening and Readiness

## Outcome

Phase 4.1 implemented and deployed the complete email alerting and
administration layer while preserving the owner-selected Docker-only runtime,
the 20 qualified GPUs, all application/model workflows, the public site and
all unrelated VPS services.

The deployed production state is healthy:

- 4/4 hosts online and 20/20 qualified GPUs mining;
- zero active customer instances, deployments, GPU claims, storage claims,
  browser grants and public SSH leases;
- control, commercial and gateway SQLite databases pass `integrity_check`;
- public website, commercial API and public SSH checks pass;
- protected `zle-prod` container IDs remain exactly
  `27f3c9f251b1`, `66e392389e1f` and `d9ae6154d8f2`;
- no rig reboot, NVIDIA driver change, Docker daemon restart, global Docker
  operation or `zle-prod` restart was performed.

Real email delivery is **not claimed operational**. The fixed owner recipient
is `paul.somesan02@gmail.com`, and the implementation, templates, settings,
deduplication, retries, reminders, recovery, test queue and local SMTP
integration are deployed. The official `coresome.ai` sender and credentials
are intentionally deferred to Phase 5 by the owner. The live administration
test therefore correctly reports `pending_credentials` and sends no email.

## Implemented and deployed

### Email alerting

- shared `coresome/alerting.py` engine with 35 categories across hardware,
  workloads, platform and backup/security;
- fixed server-side recipient validation;
- Coresome-branded responsive HTML and plain-text templates;
- Europe/Bucharest and UTC timestamps, severity, category, affected
  host/service/GPU, detection time, duration, measured values, explanation,
  recommended action, incident reference and administration URL;
- minimum durations, deduplication, grouping, reminders, recovery
  notifications, maintenance suppression, bounded retry backoff and failed
  delivery accounting;
- one-shot delivery for discrete provisioning failures without false
  recovery messages;
- strict field allowlists and redaction of passwords, tokens, secrets,
  API keys, authorization data and private keys;
- authenticated SMTP using STARTTLS or implicit TLS, with plaintext allowed
  only for an explicit loopback mock server;
- root-only password-file loading, mode checks and credential-free API/state
  representations;
- controlled loopback SMTP integration test using the real Python `smtplib`
  client and an authenticated mock ESMTP server.

See [`EMAIL_ALERTING.md`](EMAIL_ALERTING.md).

### Independent Rig 2 monitoring

- the monitor remains outside the VPS failure domain;
- parallel checks cover mTLS control plane, Coresome public website, public
  commercial API, public SSH protocol/host-key fingerprint, `zecelaexamene.ro`
  and encrypted backup age/SHA-256;
- lifetime-aware TLS expiration warnings support the short-lived public IP
  certificate without false alarms throughout its validity;
- mTLS nonce/timestamp-protected sync exchanges settings, pending test
  messages and bounded fleet observations;
- the control plane records monitor reports and exposes combined delivery
  health/history to administration;
- the monitor caches validated settings and fleet observations outside the
  VPS so a complete VPS outage can still be detected locally;
- Telegram is no longer a mandatory or production dependency.

See [`EXTERNAL_MONITORING.md`](EXTERNAL_MONITORING.md).

### Administration Security & Alerts interface

- added the private administration **Security & alerts** tab
  (`/admin?tab=notifications`, alias `/admin?tab=security`);
- added fixed-recipient/delivery health, category/severity/minimum-duration
  controls, thresholds, grouping, reminder interval and maintenance windows;
- added one-click controlled test-message queueing and recent delivery/test
  history;
- added local QR-code TOTP enrollment, verification and one-time recovery-code
  display without a remote QR service;
- server-side role checks, bound CSRF validation, versioned settings and
  commercial audit events are enforced;
- customer sessions receive `403 ADMIN_REQUIRED`; public admin routes remain
  unavailable;
- existing Operations and Support Queue navigation was preserved.

The owner has not been enrolled automatically and must complete MFA enrollment
and store recovery codes securely.

### Database and configuration changes

- control migration `018_phase4_1_email_alerting` stores mirrored settings,
  test requests and the latest sanitized external-monitor report;
- commercial migration `022_phase4_1_email_notifications` stores versioned
  settings and mirror-sync state;
- no existing business table, account, billing history, pricing snapshot,
  catalog qualification or deployment state was recalculated or deleted.

## Controlled production rollout

Before rollout:

- verified zero active workloads/claims and all three database integrity
  checks;
- verified 4 hosts online and 20 GPUs mining;
- verified protected `zle-prod` container IDs and public site HTTP 200;
- created and verified a fresh all-service encrypted backup on Rig 2 and its
  independent Rig 4 ciphertext replica;
- kept the previous immutable releases and service-specific SQLite snapshots
  for rollback.

The deployment used the existing single-service immutable release installer.
It stops only the affected Coresome unit, snapshots its SQLite database,
activates the new release, applies migrations, checks health and verifies that
the complete Docker container ID list did not change. A live monitor canary
against production caught and corrected stale historical failure and
short-lived TLS false positives before the final monitor activation.

| Component | Production release |
|---|---|
| Control plane | `phase41-457e9c0-control` |
| Commercial API + UI | `phase41-16650b5-commercial` |
| External Rig 2 monitor | `phase41-16650b5-external` |
| Browser gateway | `phase3d1-270c662-gateway` retained |
| Public SSH | `phase4-fdaad2e-public-ssh` retained |
| Host agents | `0.4.13` retained |

Repository commit: `16650b5`. The control-plane runtime of `16650b5` differs
from the deployed `457e9c0` control release only in the Rig 2 monitor
threshold correction and its tests; server-side control behavior is
identical.

Pre-release all-service backup:

```text
/var/backups/coresome/vps/control-plane-20261220T113643Z.tar.gz.gpg
integrity=ok, restore_drill=ok, second_replica_verified=true
```

Latest per-service SQLite snapshots:

```text
/var/backups/coresome-control/phase41-457e9c0-control-before.db
/var/backups/coresome-commercial/phase41-16650b5-commercial-before.db
```

Evidence: `docs/evidence/phase4_1-production-rollout.json`.

## Validation results

### Automated backend

- complete Python suite: **277 tests passed**;
- focused alerting/control/monitor tests: **28 tests passed**;
- mock SMTP/ESMTP test verifies authenticated real-client delivery, branded
  HTML/text rendering, retries, deduplication, reminders and recovery;
- HTTP tests verify admin-only authorization, CSRF enforcement, versioned
  settings, test queueing and cross-account denial;
- 70-GPU synthetic observation coverage verifies there is no fixed host/GPU
  count assumption and exact UUID attribution remains intact.

### Frontend and browser

- strict TypeScript and both Vite production builds passed;
- `npm audit`: zero vulnerabilities;
- live Security & Alerts browser validation passed for the fixed recipient,
  pending credential state, all 35 categories, MFA enrollment entry point,
  test queue, `pending_credentials` monitor report, light/dark themes and
  mobile overflow;
- existing Operations browser control/navigation walkthrough passed;
- the full 25-page public/customer/private-administration regression passed
  with zero browser console/network/HTTP errors.
- the controlled four-GPU Rig 2 public-SSH allocation preserved the fifth
  miner's original container ID during allocation, exposed exactly four GPUs
  to the workload, terminated cleanly, restored 20/20 mining and preserved
  the unrelated miner identity after termination.

Evidence:

- `docs/evidence/phase4_1-security-alerts-browser.json`
- `docs/evidence/phase4_1-public-ssh-mining-preservation-4gpu.json`
- `docs/evidence/phase4-operations-browser.json`
- `docs/evidence/phase3d1-production-regression.json`

### Live operational checks

- production control and commercial health endpoints return 200;
- databases `integrity_check=ok`; migrations `018` and `022` applied;
- Rig 2 monitor all six checks `ok=true`, control context/report sync `ok`;
- active monitor incidents: zero;
- notification status: `configured=false`, `credentials_pending=true`,
  `ready=false`, recipient `paul.somesan02@gmail.com`;
- final fleet: 4/4 hosts online, 20/20 GPUs mining, zero claims/instances;
- public SSH key fingerprint unchanged:
  `SHA256:Vbg88RcVOIZkrmitYPiandl5J81QOfz4J90aIQZdtUs`;
- `zecelaexamene.ro` HTTP 200 and protected `zle-prod` IDs unchanged.

## Phase 4.1 requirements that remain unresolved

### PostgreSQL production cutover

Production remains SQLite. The Phase 4 migration converter/rehearsal loaded
all 57 tables with matching row counts/digests in an isolated PostgreSQL 17
run, but the services still use SQLite-specific connections, placeholders,
transactions and integrity queries. A real PostgreSQL adapter and full
regression suite are not yet implemented or qualified.

The current VPS also has only 1 vCPU, approximately 3.8 GiB RAM, no swap and
already hosts the protected `zle-prod` service including PostgreSQL. Installing
a second production database there would create a material resource and
failure-domain risk. No shared or new PostgreSQL service was installed, and
`zle-prod-postgres-1` was not touched. Production cutover remains blocked on a
dedicated database failure domain/capacity plus the application adapter.

See [`POSTGRESQL_PRODUCTION_CUTOVER.md`](POSTGRESQL_PRODUCTION_CUTOVER.md) and
[`POSTGRESQL_BENCHMARKS.md`](POSTGRESQL_BENCHMARKS.md).

### GPU sanitization

No production GPU reset was executed. All 20 GPUs remain explicitly
`qualified_unsanitized`; sanitization-sensitive workloads remain prohibited
and the scheduler gate remains in place. Rig 3's shared IOMMU group 32 and
Rig 2's historical Remapped Rows counter remain documented. A disruptive
reset on production hardware requires owner approval for a specific GPU and
maintenance procedure, and is not safe while adjacent GPUs are mining.

This is a hardware/security gate, not an email-alerting blocker. It must not be
waived solely to preserve the 20-GPU availability target.

### Independent monitoring failure domain

Rig 2 now detects complete VPS failure independently and can send email once
credentials exist. Rig 2 itself remains a single external-monitoring failure
domain. A second watcher in a distinct failure domain is recommended; no
additional paid infrastructure was purchased.

### High-bandwidth data path and HA

The existing File Manager, streaming downloads, resumable uploads, public SSH
and private registry paths remain operational. The one-vCPU VPS is not
approved as the permanent 70-GPU bulk-data bottleneck. A dedicated
authenticated data gateway/private per-rig ingress requires additional
network/DNS/ingress capacity and owner approval; no raw rig endpoint was
exposed and no NAS was introduced.

Production HA is not claimed. One VPS, one scheduler authority and local rig
SSDs remain single points of failure. The existing encrypted backup and Rig 4
ciphertext replica reduce data-loss risk, not service downtime.

### Scheduler/PostgreSQL 70-GPU benchmark

The existing 70-GPU benchmark proves allocation/fencing invariants on SQLite
and measured a P95 scheduler-create latency of 1,056.5 ms under one CPU and
32 clients. A post-migration PostgreSQL comparison cannot be honestly
reported until the PostgreSQL production-compatible application path exists
and runs in an isolated test cluster.

## Exact owner decisions still required

1. Complete owner MFA enrollment in **Administration → Security & alerts** and
   store the one-time recovery codes offline. The coding agent must not enroll
   MFA on the owner's behalf.
2. In Phase 5, provide an official `coresome.ai` sender and appropriately
   scoped authenticated SMTP credentials, configure SPF/DKIM/DMARC, then send
   and confirm one test message before declaring real email operational.
3. Approve or reject dedicated PostgreSQL/HA capacity (separate failure domain
   from `zle-prod`, estimated at least 2 vCPU/8 GiB per database node and
   independent stateless app nodes) and fund the adapter/cutover work.
4. Approve a specific isolated canary reset/maintenance procedure per GPU
   family, or keep sanitization-sensitive workloads prohibited.
5. Approve a second independent external watcher failure domain if required.
6. Approve the future authenticated data-gateway infrastructure/network plan
   before bulk public transfers scale toward 70 GPUs.
7. Record explicit risk acceptance or rejection after independent review of
   the Docker-only shared-kernel, rootful-daemon and NVIDIA-driver boundary.
8. Keep hostile public multi-tenancy, real payments, public registration and
   tax/commercial onboarding disabled until the above gates and independent
   review are complete.

## Deliverable index

- [`EMAIL_ALERTING.md`](EMAIL_ALERTING.md)
- [`EXTERNAL_MONITORING.md`](EXTERNAL_MONITORING.md)
- [`MONITORING_AND_ALERTING.md`](MONITORING_AND_ALERTING.md)
- [`POSTGRESQL_PRODUCTION_CUTOVER.md`](POSTGRESQL_PRODUCTION_CUTOVER.md)
- [`POSTGRESQL_BENCHMARKS.md`](POSTGRESQL_BENCHMARKS.md)
- [`DATA_GATEWAY_ARCHITECTURE.md`](DATA_GATEWAY_ARCHITECTURE.md)
- [`GPU_SANITIZATION_MATRIX.md`](GPU_SANITIZATION_MATRIX.md)
- [`BACKUP_AND_DISASTER_RECOVERY.md`](BACKUP_AND_DISASTER_RECOVERY.md)
- [`SECURITY_RISK_REGISTER.md`](SECURITY_RISK_REGISTER.md)
- [`SECURITY_AUDIT_PACKAGE.md`](SECURITY_AUDIT_PACKAGE.md)
- [`PUBLIC_LAUNCH_CHECKLIST.md`](PUBLIC_LAUNCH_CHECKLIST.md)
