# Coresome Operations Index

This is the entry map for an engineer or on-call operator. Read the linked procedure before acting. Do not infer success from a service being enabled, a browser redirect, a queued message or a stale cache.

## Before production action

1. Identify the exact release, affected service and observed health.
2. State whether the action changes PostgreSQL, commerce, frontend, GPU lifecycle, networking, credentials or only a read-only query.
3. Protect unrelated co-hosted services and their containers, databases, routes and certificates.
4. Verify an encrypted backup when data, schema, finance or broad configuration changes.
5. Record the rollback release and the smallest restart set.
6. Confirm active instances, GPU claims, miner state and the current financial snapshot.

## Daily checks

| Check | Evidence | Expected invariant |
| --- | --- | --- |
| Public site and docs | HTTPS smoke, sitemap, documentation routes | `coresome.eu` and `/docs` return valid content |
| Protected co-hosted services | Read-only health checks | Unchanged and healthy |
| Fleet | Scheduler overview | Four hosts and 20 qualified GPUs; no unexplained offline or quarantine state |
| Claims and instances | Authoritative database and scheduler | Only intentional allocations; no duplicate or uncertain release |
| Idle GPUs | Per-UUID miner containers | Independent miner on every eligible unallocated GPU within its approved adaptive limit |
| PostgreSQL | Health, connections, disk and capacity | Within limits; no unresolved migration or readiness state |
| Payments | Provider/order/ledger reconciliation | No unexplained pending or duplicate event; invalid signatures rejected |
| Invoices and email | Queue and provider state | Original PDF and delivery tracked independently; no blind duplicate |
| Backups | Backup verifier and restore evidence | Fresh encrypted archive, checksum and verified restore |
| External monitor | Latest successful outside-VPS run | No unreported active incident or delivery failure |

## Deployment and rollback

### Documentation/frontend

1. Run the backend, documentation, frontend and browser checks required by the change.
2. Build into the immutable release source.
3. Verify an encrypted backup and recorded financial/work snapshot.
4. Run the static documentation deployment procedure; it changes only the release symlink and restarts no service.
5. Confirm the served asset matches the build, public routes return 200, fleet/claims/finance are unchanged and protected containers retain identity.
6. Roll back by restoring the previous immutable release pointer.

Current commands are in [DOCUMENTATION_CONTRIBUTING.md](../DOCUMENTATION_CONTRIBUTING.md). Static deployment evidence is written outside Git; sanitized results go in the release record.

### Commercial service

Use the current release deployment script after backup, migration review and rollback preparation. Restart only `coresome-commercial.service`. Verify health, account/auth, billing summary, payment webhook, invoice queue, fleet and protected services. Never drop additive tables or delete ledger history to roll back code.

For public administration ingress or MFA-policy changes, use
`scripts/security/deploy_public_admin_access.py`. It verifies the encrypted
backup, updates only the isolated commercial release/configuration and the
marker-delimited Caddy route, restarts only the commercial service, reloads
Caddy without restarting its container, and verifies that `/internal*` and the
private infrastructure administration remain unreachable while `/admin` and
the commercial admin APIs fail closed without authentication.

The current deployed acceptance and its sanitized evidence are recorded in
[Public Administration Access Acceptance](PUBLIC_ADMIN_ACCESS_ACCEPTANCE.md).

### Scheduler/control plane

Preserve single authority. Never run two write-capable schedulers. Record claims and fences before any change. Move agents only after the controller is healthy and a consistent database boundary is maintained.

### Host agent

Qualify on a canary. Preserve exact CDI, image identity, miner containers, power limits and unrelated workloads. Do not restart Docker or the NVIDIA driver as a convenience.

For an approved shared model cache import, fence scheduling on the target host and confirm that no allocation is waiting for storage. Verify the approved revision, its checksums and the complete artifact size against the available SSD above the 20% reserve. Keep the fence until the import, integrity check and updated capacity report have completed. Read-only reuse continues during normal operation. The [Phase 20.1 release record](../PHASE_20_1_FINAL_AI_COMMERCIAL_ENABLEMENT_REPORT.md#cache-acceptance) documents the staged agent rollout, tested cache behavior and measurements.

## Commerce and finance

- **Legal publication:** [Legal publication and activation record](../legal/LEGAL_PUBLICATION_ACTIVATION_2026-12-25.md).
  The active framework is commercial-2026-12-25; preserve retired rows,
  acceptance evidence and historical archives on every future version change.

- **Revolut issue:** [REVOLUT_PRODUCTION_RUNBOOK.md](../REVOLUT_PRODUCTION_RUNBOOK.md). Reconcile authoritative provider state; never credit from a browser return or webhook payload alone.
- **SmartBill invoice/PDF issue:** [SMARTBILL_PRODUCTION_RUNBOOK.md](../SMARTBILL_PRODUCTION_RUNBOOK.md). Retry the original reference or reconcile the existing number. Do not automatically issue a replacement.
- **Ledger discrepancy:** [FINANCIAL_LEDGER.md](../FINANCIAL_LEDGER.md) and [PAYMENT_ARCHITECTURE.md](../PAYMENT_ARCHITECTURE.md). Compare provider, order, usage, invoice and append-only ledger. Corrections use audited entries.
- **BNR or tax policy:** [BNR_EXCHANGE_RATE_POLICY.md](../BNR_EXCHANGE_RATE_POLICY.md), [TAX_AND_EFACTURA_REVIEW.md](../TAX_AND_EFACTURA_REVIEW.md) and active policy records. Never infer filing or registration from currency or invoice creation.
- **Invitation campaign:** [INVITATIONS_AND_PROMOTIONS.md](../INVITATIONS_AND_PROMOTIONS.md). Campaigns start disabled. Verify optional administrator limits, code path and campaign state before issuance.
- **Founder notifications:** [FOUNDER_NOTIFICATIONS_RUNBOOK.md](FOUNDER_NOTIFICATIONS_RUNBOOK.md). Preserve the split `alerts` credential, inspect the durable event/outbox/relay path, and use audited retry actions instead of replaying SMTP by hand.

## Customer access

- **SSH incident:** [PUBLIC_SSH_ARCHITECTURE.md](../PUBLIC_SSH_ARCHITECTURE.md), [PUBLIC_SSH_SECURITY.md](../PUBLIC_SSH_SECURITY.md) and [SSH_ACCESS.md](../SSH_ACCESS.md). Revoke the exact key or lease; never expose host administration.
- **Browser/Jupyter incident:** [ACCESS_GATEWAY.md](../ACCESS_GATEWAY.md), [BROWSER_WORKSPACE.md](../BROWSER_WORKSPACE.md), [FILE_MANAGER.md](../FILE_MANAGER.md) and [JUPYTER_ACCESS.md](../JUPYTER_ACCESS.md). Fail closed, revoke the scoped grant and preserve metadata without customer files.
- **Storage:** [STORAGE_LIFECYCLE.md](../STORAGE_LIFECYCLE.md). Stop preserves files and storage billing. Terminate destroys only the selected workspace. Never delete an unknown path.

## Infrastructure incidents

For a GPU temperature trip, use the [thermal recovery decision table and supervised verification procedure](THERMAL_RECOVERY.md). See the [29 December fleet requalification and active limits](FLEET_REQUALIFICATION_2026-12-29.md). The [Rig 4 owner inspection and return report](RIG4_42_OWNER_REPORT_2026-12-29.md) covers the supervised tests and admission of 42:00.0 at 250 W.

Follow [INCIDENT_RESPONSE_RUNBOOK.md](../INCIDENT_RESPONSE_RUNBOOK.md).

1. Declare impact and affected scope.
2. Distinguish application, provider, host and unrelated-service causes.
3. Preserve sanitized evidence.
4. Contain with the narrowest reversible action.
5. Keep uncertain allocations fenced.
6. Record impact, actions, approvals, recovery and follow-up owners.
7. Add or correct the test and runbook that should have caught the event.

## Access and credential rotation

Administrator actions require the approved role and TOTP MFA. Never copy passwords, MFA secrets, recovery codes or private keys into tickets, logs or chat.

The browser administration interface uses the public `https://coresome.eu` origin and existing authenticated session. Ordinary navigation does not repeat MFA; sensitive writes prompt once for a fresh authenticator or recovery code within the configured freshness window. Private network access remains the recovery path for infrastructure maintenance and break-glass operations.

Credential rotation is verify-before-revoke:

1. install the replacement through the protected no-echo workflow;
2. test the exact consumer;
3. revoke the old credential;
4. re-test;
5. record location, owner, replacement date and verification evidence.

The Purelymail five-identity rotation remains open until replacements are supplied and verified. Do not revoke a working credential before that passes.

## Maintenance and escalation

Use [PATCH_MANAGEMENT.md](../PATCH_MANAGEMENT.md) for kernel, NVIDIA, Docker, toolkit and dependency changes. One host at a time, verified remote console and management access, measured rollback and preserved mining dominance apply.

Primary operations ownership and current escalation are maintained in [OWNERSHIP_AND_MAINTENANCE.md](OWNERSHIP_AND_MAINTENANCE.md) and `config/operations-ownership.json`. Email delivery is verified. Independent paging and secondary coverage are not configured.

## Current readiness

The current operational boundary and prerequisites are in [PRODUCTION_READINESS.md](../PRODUCTION_READINESS.md). Internal acceptance is complete. Do not activate public registration, sanitization-sensitive workloads, a second scheduler or an HA claim without separate evidence and approval.
