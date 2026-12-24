# Coresome Engineering and Operations Handbook

This handbook is the private entry point for engineers and technical operators who maintain Coresome. It is versioned with the repository and is not copied into the public web bundle. Some procedures remain in specialized runbooks; this file provides the map, prerequisites, ownership and release checks without duplicating secrets or executable instructions.

> **Confidentiality boundary:** This handbook must never contain private keys, passwords, tokens, session cookies, decrypted backup data, customer personal information or live provider URLs with credentials. Record secret names and their approved storage location, not secret values.

## 1. System architecture and dependencies

Read first:

- [ARCHITECTURE.md](../ARCHITECTURE.md) — service and data-flow overview.
- [INFRASTRUCTURE.md](../INFRASTRUCTURE.md) — physical hosts, networking and storage.
- [CONTROL_PLANE.md](../CONTROL_PLANE.md) — scheduler, host communication and authority.
- [GPU_SCHEDULER.md](../GPU_SCHEDULER.md) — exact allocation, capacity and lifecycle rules.
- [COMMERCIAL_PLATFORM.md](../COMMERCIAL_PLATFORM.md) — customer application and service boundary.
- [HIGH_AVAILABILITY_ARCHITECTURE.md](../HIGH_AVAILABILITY_ARCHITECTURE.md) and [DATA_GATEWAY_ARCHITECTURE.md](../DATA_GATEWAY_ARCHITECTURE.md) — current constraints and future capacity work.

Dependency map:

| Service | Depends on | Must not access or control |
| --- | --- | --- |
| Public frontend | Commercial API, public TLS/static route | Scheduler admin APIs, payment secrets, host files |
| Commercial service | PostgreSQL, scheduler API, billing providers, email outbox | Host Docker socket, mining credentials, unrelated VPS projects |
| Authoritative scheduler | Control-plane database, host agents | Public browser input as scheduling authority |
| Host agent | Local Docker/NVIDIA CDI, encrypted local storage, host network policy | Other hosts, customer browser, admin token |
| Workspace gateway | Commercial authorization, deployment routing, workload session adapters | Arbitrary upstream destination from browser |
| Public SSH ingress | Commercial SSH authorization, delegated workload route | Host administrative SSH |

Never introduce a second scheduler or make the frontend authoritative for price, ownership, host selection, GPU UUID or readiness.

## 2. Deployment architecture and environments

Canonical references:

- [COMMERCIAL_PLATFORM.md](../COMMERCIAL_PLATFORM.md) and [FRONTEND_ARCHITECTURE.md](../FRONTEND_ARCHITECTURE.md).
- [VPS_DEPLOYMENT.md](../VPS_DEPLOYMENT.md) and the release-specific deployment scripts under `scripts/`.
- [PRODUCTION_CONFIGURATION_CHECKLIST.md](../PRODUCTION_CONFIGURATION_CHECKLIST.md).
- [PHASE6_OPERATIONS_RUNBOOK.md](../PHASE6_OPERATIONS_RUNBOOK.md) and [PHASE6_ROLLBACK_RUNBOOK.md](../PHASE6_ROLLBACK_RUNBOOK.md).

Production deployment rules:

1. Freeze unrelated work and record the current release, service state and protected container IDs.
2. Verify the exact source commit, generated assets, migrations and configuration diff.
3. Take and verify an encrypted database backup before a state-changing migration or billing deployment.
4. Deploy one affected service at a time. Restart only services whose binaries, assets or configuration changed.
5. Never restart the VPS Docker daemon, PostgreSQL, Tailscale, Caddy or unrelated `zle-prod` containers as a generic deployment step.
6. Verify health, TLS, auth, payments/webhooks, invoices, email, public docs and protected sites after each step.
7. Preserve a release-specific rollback path and record observed results, not intended results.

Environment configuration is owned by the service that consumes it. Templates belong in version control; values belong in root-only or service-user secret stores. Changing a secret name is a coordinated compatibility change for application, deployment and rollback.

## 3. PostgreSQL, migrations and recovery

References:

- [POSTGRESQL_MIGRATION.md](../POSTGRESQL_MIGRATION.md) and [POSTGRESQL_PRODUCTION_CUTOVER.md](../POSTGRESQL_PRODUCTION_CUTOVER.md).
- [FINANCIAL_LEDGER.md](../FINANCIAL_LEDGER.md) and [BILLING_LIFECYCLE.md](../BILLING_LIFECYCLE.md).
- [BACKUP_AND_DISASTER_RECOVERY.md](../BACKUP_AND_DISASTER_RECOVERY.md) and [BACKUP_AND_RECOVERY.md](../BACKUP_AND_RECOVERY.md).
- [POSTGRESQL_BENCHMARKS.md](../POSTGRESQL_BENCHMARKS.md).

Migration procedure:

1. Review schema locks, indexes, backfill volume, nullability, defaults and reversibility.
2. Run against an isolated restored copy first; verify row counts and financial invariants.
3. Record the database backup digest and restore-check result.
4. Apply migrations before starting code that requires them, using the release's tested runner.
5. Verify schema version, application readiness and financial reconciliation before removing rollback resources.
6. Rollback is code-first when possible. Destructive down migrations require a separately reviewed recovery plan.

PostgreSQL is authoritative for financial events and ledger effects. Never edit ledger rows directly to fix a UI issue. A correction uses the approved accounting adjustment workflow, idempotency key and audit trail.

## 4. Host onboarding and GPU qualification

References:

- [HOST_ONBOARDING.md](../HOST_ONBOARDING.md) and [FLEET_QUALIFICATION_MATRIX.md](../FLEET_QUALIFICATION_MATRIX.md).
- [GPU_INVENTORY.md](../GPU_INVENTORY.md), [TEMPLATE_QUALIFICATION_MATRIX.md](../TEMPLATE_QUALIFICATION_MATRIX.md) and [MODEL_QUALIFICATION_MATRIX.md](../MODEL_QUALIFICATION_MATRIX.md).
- [IMAGE_SECURITY_ASSESSMENT.md](../IMAGE_SECURITY_ASSESSMENT.md) and [CONTAINER_SECURITY.md](../CONTAINER_SECURITY.md).
- [PATCH_MANAGEMENT.md](../PATCH_MANAGEMENT.md) and [PHASE_2A_2_REPORT.md](../PHASE_2A_2_REPORT.md).

Onboarding requirements:

- Stable host identity, SSH and console recovery, approved networking and local encrypted storage.
- NVIDIA driver inventory and exact UUID mapping; do not treat PCI bus addresses as durable identity.
- One independent miner unit per physical GPU, with persisted enable/disable intent.
- Native CDI exposure mapping only current UUIDs; regenerate runtime CDI configuration on boot rather than persisting `/dev/nvidiaN` mappings.
- Qualification of every advertised GPU count, template, model, topology and CPU/RAM/SSD package.
- Measured verification that reserving a GPU stops only that UUID's miner and that release restores it without changing sibling containers.
- No reset experiments on a production mining host. Reset or sanitization work requires isolated canary hardware and a reviewed plan.

Keep the `qualified_unsanitized` classification accurate until a supported NVIDIA sanitization procedure is implemented and independently evaluated. A memory-marker scan is not hardware sanitization.

## 5. Runtime, network and storage

References:

- [NETWORK_SECURITY.md](../NETWORK_SECURITY.md), [TENANT_ISOLATION_MATRIX.md](../TENANT_ISOLATION_MATRIX.md) and [SECURITY_ARCHITECTURE.md](../SECURITY_ARCHITECTURE.md).
- [STORAGE_LIFECYCLE.md](../STORAGE_LIFECYCLE.md), [BROWSER_WORKSPACE.md](../BROWSER_WORKSPACE.md), [WEB_TERMINAL.md](../WEB_TERMINAL.md), [FILE_MANAGER.md](../FILE_MANAGER.md) and [ACCESS_GATEWAY.md](../ACCESS_GATEWAY.md).
- [PUBLIC_SSH_ARCHITECTURE.md](../PUBLIC_SSH_ARCHITECTURE.md) and [PUBLIC_SSH_SECURITY.md](../PUBLIC_SSH_SECURITY.md).

Operational invariants:

- Native rootful Docker remains the accepted runtime only for the documented restricted trust boundary; never describe it as a VM or hardware-isolated tenancy.
- Customer GPUs are exact CDI UUID devices. Never use `all`, a mutable wrapper runtime or a broad device selector.
- Keep the reviewed v3 container profile, least-privilege capabilities, seccomp/AppArmor, no-new-privileges, read-only root, resource limits, network policy and exact image digest checks.
- Storage is local to the GPU host, byte-based internally, hard-quota enforced and encrypted. Stop preserves it; Terminate deletes the key and volume.
- Workspace tools accept no arbitrary destination from the browser. Preserve one-time grants, scoped cookies, origin checks, revocation and fixed adapters.
- Keep customer egress limited to approved HTTP/HTTPS use through controlled DNS; block private networks, metadata, loopback, host services and sibling instances.
- Never expose Docker, PostgreSQL, mining, scheduler or admin listeners on an unauthenticated public interface.

## 6. Financial and provider operations

References:

- [PAYMENT_ARCHITECTURE.md](../PAYMENT_ARCHITECTURE.md), [REVOLUT_INTEGRATION.md](../REVOLUT_INTEGRATION.md) and [REVOLUT_PRODUCTION_RUNBOOK.md](../REVOLUT_PRODUCTION_RUNBOOK.md).
- [PHASE_9_OPERATIONS_RUNBOOK.md](../PHASE_9_OPERATIONS_RUNBOOK.md) — Romanian category activation, fiscal threshold alerts, SmartBill collection and manual e-Factura evidence.
- [BILLING_AND_INVOICING.md](../BILLING_AND_INVOICING.md), [PHASE_7_1_OPERATIONS_RUNBOOK.md](../PHASE_7_1_OPERATIONS_RUNBOOK.md) and [SMARTBILL_PRODUCTION_RUNBOOK.md](../SMARTBILL_PRODUCTION_RUNBOOK.md).
- [PHASE_7_1_REPORT.md](../PHASE_7_1_REPORT.md), [PHASE_7_2_REPORT.md](../PHASE_7_2_REPORT.md), [PHASE_7_3_REPORT.md](../PHASE_7_3_REPORT.md) and [PHASE_7_SIMULATED_FUNDING_REMOVAL_REPORT.md](../PHASE_7_SIMULATED_FUNDING_REMOVAL_REPORT.md).
- [BNR_EXCHANGE_RATE_POLICY.md](../BNR_EXCHANGE_RATE_POLICY.md) and [TAX_AND_EFACTURA_REVIEW.md](../TAX_AND_EFACTURA_REVIEW.md).

Financial rules:

- Credits are posted after verified provider/server state, never from a redirect or browser parameter.
- Store provider events durably, verify signatures and timestamps, and process idempotently. Preserve out-of-order and recovery handling.
- Match provider order, immutable checkout quote, account, exact currency/amount and tax snapshot before posting.
- Paid and promotional ledgers remain separate. Promotional grants expire and are consumed under the approved policy.
- SmartBill invoice issuance, PDF retrieval, email delivery and provider collection are separate observable states. Never create a replacement invoice to fix PDF retrieval or delivery.
- Preserve original invoice PDFs and immutable billing snapshots. Profile edits do not rewrite issued invoices.
- Record BNR and fiscal snapshots, e-Factura status and manual submission evidence where required. Email delivery is not proof of e-Factura submission.
- Customer-facing screens must not expose internal policy identifiers or approval terminology.

## 7. Email and communications

References:

- [DOMAIN_AND_EMAIL_SETUP.md](../DOMAIN_AND_EMAIL_SETUP.md), [EMAIL_ALERTING.md](../EMAIL_ALERTING.md), [MONITORING_AND_ALERTING.md](../MONITORING_AND_ALERTING.md) and [SUPPORT_SYSTEM.md](../SUPPORT_SYSTEM.md).

Mailboxes: `alerts@`, `billing@`, `contact@`, `noreply@`, `support@coresome.eu`. Operational infrastructure alerts use the approved external recipient and must stay independent from customer billing notices. Never implement an unapproved notification channel.

Transactional outbox behavior must distinguish queued, SMTP-accepted, failed and provider-confirmed delivery. Use unique idempotency keys, bounded retries and audit events. SMTP acceptance is not guaranteed inbox delivery.

## 8. Access, security review and incident response

References:

- [SECURITY.md](../SECURITY.md), [THREAT_MODEL.md](../THREAT_MODEL.md), [SECURITY_RISK_REGISTER.md](../SECURITY_RISK_REGISTER.md) and [INDEPENDENT_SECURITY_AUDIT_CHECKLIST.md](../INDEPENDENT_SECURITY_AUDIT_CHECKLIST.md).
- [PHASE_4_1_REPORT.md](../PHASE_4_1_REPORT.md), [PHASE_6_FINAL_RELEASE_REPORT.md](../PHASE_6_FINAL_RELEASE_REPORT.md) and [SECURITY_AUDIT_PACKAGE.md](../SECURITY_AUDIT_PACKAGE.md).
- [INCIDENT_RESPONSE_RUNBOOK.md](../INCIDENT_RESPONSE_RUNBOOK.md) and [ADMIN_GUIDE.md](../ADMIN_GUIDE.md).

Administrative access requires the approved role and TOTP MFA. Recovery codes are handled with the owner and stored securely; they are never enrolled or copied automatically by an engineering agent. Rotate credentials in a verify-before-revoke sequence and record only credential location, owner, replacement date and verification evidence.

An independent security audit is not complete until an external reviewer performs and records it. Internal tests, automated scans and penetration attempts are labeled as internal evidence. Public hostile multi-tenancy remains disabled until the unresolved shared-kernel/NVIDIA TCB, sanitization, network-abuse and independent-review gates are accepted.

## 9. Monitoring, capacity and fleet expansion

References:

- [MONITORING_AND_ALERTING.md](../MONITORING_AND_ALERTING.md), [EXTERNAL_MONITORING.md](../EXTERNAL_MONITORING.md) and [CAPACITY_AND_LOAD_TESTING.md](../CAPACITY_AND_LOAD_TESTING.md).
- [CONCURRENT_GPU_STABILITY_REPORT.md](../CONCURRENT_GPU_STABILITY_REPORT.md) and [GPU_BENCHMARKS.md](../GPU_BENCHMARKS.md).

Measure host health, GPU count and UUIDs, allocation/rental/mining state, storage headroom, service health, webhook lag/failures, invoice and email delivery, backup freshness, database health and external alerting readiness. A green component that has no external alert destination is not paged monitoring.

Capacity decisions use measured usable CPU, RAM, storage margin, topology and same-NUMA limits. Keep standard and capacity-balanced GPU counts separate. A new host or GPU count must pass the exact release, isolation, mining preservation and workload qualification suite before it is advertised.

## 10. Engineering change procedure

Use this sequence for every material release:

1. **Scope and evidence:** identify current behavior, existing reports and launch gates; do not rebuild working features or invent missing evidence.
2. **Design:** preserve atomic reservation, exact UUID/CDI, container profile, migration, billing and public/private boundaries.
3. **Implementation:** keep changes focused; add reusable automation under `scripts/`; add non-secret templates in Git.
4. **Tests:** include relevant unit, PostgreSQL concurrency, frontend type/build, browser, financial, lifecycle and security checks. Mark unexecuted tests as unexecuted.
5. **Documentation:** update public docs and this handbook when behavior, limits, APIs or operations change. Run `npm --prefix web run docs:validate`.
6. **Backup and rollback:** verify current backup and exact rollback target before deployment.
7. **Incremental deployment:** deploy only changed components; verify health and protected systems after each step.
8. **Production evidence:** record observed routes, states, counts, timestamps and limitations in `docs/evidence/` and the phase report.
9. **Commit and push:** commit only after the relevant checks pass; keep secrets and private evidence out of public assets.

For the documentation-specific workflow, see [DOCUMENTATION_CONTRIBUTING.md](../DOCUMENTATION_CONTRIBUTING.md) and [DOCUMENTATION_STYLE_GUIDE.md](../DOCUMENTATION_STYLE_GUIDE.md). For the navigation map to existing procedures, see [OPERATIONS_INDEX.md](OPERATIONS_INDEX.md) and [OWNERSHIP_AND_MAINTENANCE.md](OWNERSHIP_AND_MAINTENANCE.md).
