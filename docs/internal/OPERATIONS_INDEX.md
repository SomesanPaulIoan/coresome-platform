# Coresome Operations Index

This index routes an on-call engineer or technical operator to the authoritative procedure. Read the linked runbook before acting. Do not infer success from a service being enabled, a browser redirect, a queued email or a stale dashboard cache.

## Before any production action

1. Identify the exact release/commit, affected service and current health.
2. Establish whether the action changes PostgreSQL, billing, frontend/static assets, GPU lifecycle, networking, credentials or only a read-only query.
3. Identify and protect unrelated services and data. On the shared VPS, `zle-prod` containers, databases, routes, certificates and volumes are outside the Coresome blast radius.
4. Confirm a verified encrypted backup when data or migrations are involved.
5. Record rollback target and the smallest service restart set before executing.

## Daily operations

| Check | Procedure / evidence | Expected invariant |
| --- | --- | --- |
| Public site and TLS | Public route smoke and certificate expiry check | `coresome.eu`, docs, pricing, GPU catalog and status respond over valid TLS |
| Protected sites | Read-only health of the unrelated production websites | Unchanged and healthy |
| Fleet | Scheduler overview / [ADMIN_GUIDE.md](../ADMIN_GUIDE.md) | Four hosts, twenty qualified GPUs, no unexplained offline state |
| Allocations | Scheduler and deployment queries | Zero duplicate claims; intentional customer allocations only |
| Mining | Per-GPU state and original container IDs | Every idle GPU has its independent miner; customer stop/start does not restart siblings |
| Database | PostgreSQL health and capacity | Connections, latency, disk and replication/backup state within thresholds |
| Webhook health | Payment operations console / [REVOLUT_PRODUCTION_RUNBOOK.md](../REVOLUT_PRODUCTION_RUNBOOK.md) | No unacknowledged critical event backlog; signature failures alert |
| Invoice and email queue | Billing operations / [PHASE_7_1_OPERATIONS_RUNBOOK.md](../PHASE_7_1_OPERATIONS_RUNBOOK.md) | Issued/PDF/download/delivery states visible; failed jobs retry safely |
| Backups | Backup verifier / [BACKUP_AND_DISASTER_RECOVERY.md](../BACKUP_AND_DISASTER_RECOVERY.md) | Fresh encrypted backup, successful integrity test and restore evidence |

## Deployment and rollback

- **Web/frontend:** use the release script for the commercial frontend. Build and validate docs before upload. Verify `/docs`, deep links, sitemap, assets and public APIs. Roll back by restoring the previous immutable frontend release pointer, without restarting PostgreSQL.
- **Commercial service:** inspect migration compatibility, back up PostgreSQL, deploy the immutable release, restart only the commercial service, then verify health and auth. Use [PHASE6_ROLLBACK_RUNBOOK.md](../PHASE6_ROLLBACK_RUNBOOK.md) or the current release-specific equivalent.
- **Scheduler/control plane:** preserve single authority, scheduler state and host reservations. Never run two write-capable schedulers; use [CONTROL_PLANE.md](../CONTROL_PLANE.md) and the scheduler rollback runbook.
- **Host agent:** qualify on a canary and preserve CDI/mining/image identity. Do not restart Docker or NVIDIA drivers as a convenience.
- **Documentation:** run `python3 scripts/docs/build_docs.py`, `python3 scripts/docs/validate_docs.py`, the frontend build and `npm --prefix web run test:phase8-docs`. Deployment changes only static assets if no shared application code changed.

## Financial operations

- **Phase 9 activation/rollback:** [PHASE_9_OPERATIONS_RUNBOOK.md](../PHASE_9_OPERATIONS_RUNBOOK.md). Covers Romanian policy activation, USD readiness, fiscal threshold alerts, e-Factura manual tracking and collection recording.

- **Revolut payment issue:** [REVOLUT_PRODUCTION_RUNBOOK.md](../REVOLUT_PRODUCTION_RUNBOOK.md). Use provider/server reconciliation before any manual action; never credit from a browser return or create a second provider payment.
- **SmartBill issuance/PDF issue:** [SMARTBILL_PRODUCTION_RUNBOOK.md](../SMARTBILL_PRODUCTION_RUNBOOK.md) and [PHASE_7_1_OPERATIONS_RUNBOOK.md](../PHASE_7_1_OPERATIONS_RUNBOOK.md). Retry the original PDF retrieval and delivery; do not issue a replacement invoice.
- **Ledger discrepancy:** [FINANCIAL_LEDGER.md](../FINANCIAL_LEDGER.md) and [BILLING_LIFECYCLE.md](../BILLING_LIFECYCLE.md). Compare provider, payment order, invoice, usage and ledger events. Corrections require the audited adjustment path.
- **BNR or tax snapshots:** [BNR_EXCHANGE_RATE_POLICY.md](../BNR_EXCHANGE_RATE_POLICY.md), [TAX_AND_EFACTURA_REVIEW.md](../TAX_AND_EFACTURA_REVIEW.md) and current approved tax-policy records. Do not infer approval from currency or country.

## Customer access and workspace

- **SSH incident:** [PUBLIC_SSH_ARCHITECTURE.md](../PUBLIC_SSH_ARCHITECTURE.md) and [PUBLIC_SSH_SECURITY.md](../PUBLIC_SSH_SECURITY.md). Revoke the exact key or lease; never disclose the ingress host key or host administrative route.
- **Browser workspace/Jupyter incident:** [ACCESS_GATEWAY.md](../ACCESS_GATEWAY.md), [JUPYTER_ACCESS.md](../JUPYTER_ACCESS.md) and [FILE_MANAGER.md](../FILE_MANAGER.md). Fail closed, revoke the deployment/tool grant and preserve audit metadata without customer file content.
- **Storage lifecycle:** [STORAGE_LIFECYCLE.md](../STORAGE_LIFECYCLE.md). Stop preserves storage and bills the reserved SSD. Terminate destroys the encrypted volume. Never delete an unknown path; identify ownership and backup requirements first.

## Infrastructure incidents

1. Declare impact and affected scope. Distinguish an application fault from a host, provider or unrelated-infrastructure issue.
2. Preserve logs and evidence without copying secrets or customer content into tickets.
3. Stop the cause rather than expanding access. Use the narrowest reversible containment: revoke a lease, disable a feature flag, stop an affected allocation or pause a queue consumer.
4. Follow [INCIDENT_RESPONSE_RUNBOOK.md](../INCIDENT_RESPONSE_RUNBOOK.md).
5. Record customer-visible impact, actions, approvals, timestamps, recovery and follow-up owners.
6. Update monitoring and tests so the same failure is observable and reproducible.

## Credential and MFA operations

- Use [ADMIN_GUIDE.md](../ADMIN_GUIDE.md) and [SECURITY_ARCHITECTURE.md](../SECURITY_ARCHITECTURE.md).
- MFA enrollment, TOTP secret entry and recovery-code receipt are completed by the authorized owner. Engineers do not silently enroll the owner or store recovery codes.
- Credential rotation: verify the replacement in the provider and target service first, deploy/activate the replacement, confirm success, and only then revoke the old secret. Update the rotation record without recording either value.
- A leaked credential is a compromise until rotation and audit review are complete. Check provider logs for use before revocation.

## Maintenance and capacity windows

- Use [PATCH_MANAGEMENT.md](../PATCH_MANAGEMENT.md) for host/OS/driver/toolkit/container maintenance.
- Never use unattended driver, kernel or host upgrades.
- A disruptive GPU or network test requires explicit owner approval, no external customer workload on the affected host and a rollback/restore plan.
- Preserve 320 W configured power limits unless a separately approved measured change says otherwise.
- Capacity work follows [CAPACITY_AND_LOAD_TESTING.md](../CAPACITY_AND_LOAD_TESTING.md); fleet expansion follows [HOST_ONBOARDING.md](../HOST_ONBOARDING.md).

## Escalation map

| Issue | Primary owner | Evidence required before escalation |
| --- | --- | --- |
| Security boundary or potential compromise | Security owner / account owner | Affected scope, UTC time, safe logs, containment action |
| Payment or ledger integrity | Finance/accounting owner and engineering owner | Provider reference, payment order, quote, ledger events, reconciliation result |
| Tax, e-Factura or invoice wording | Accounting owner | Provider document, approved policy reference, exact question |
| GPU hardware reset/sanitization | Infrastructure owner | Isolated canary qualification; never production trial |
| Independent launch review | External reviewer | Sanitized package, current risk acceptance and unresolved findings |

Keep [ENGINEERING_HANDBOOK.md](ENGINEERING_HANDBOOK.md) and [OWNERSHIP_AND_MAINTENANCE.md](OWNERSHIP_AND_MAINTENANCE.md) updated when a new service, provider or control is introduced.
