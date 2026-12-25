# Production Configuration Checklist

Reviewed: 2026-12-25 UTC

This checklist describes the current production configuration invariants. Secret values remain outside Git.

## Deployed architecture

| Area | Current configuration |
| --- | --- |
| Database | PostgreSQL 17 with separate control, commercial and gateway databases and least-privilege roles |
| Scheduler | Single authoritative GPU scheduler; no second write-capable scheduler |
| Agent protocol | Outbound mTLS with nonce, timestamp, replay protection, rotation and revocation |
| Commercial service | Separate sandboxed service with a narrow scheduler token |
| Workspace gateway | Separate service and database; fixed deployment routing |
| Public SSH | Dedicated broker; no forwarding, exact deployment lookup |
| Registration | Invitation-only and administrator-approved |
| Administrator security | Public same-origin UI/API, immutable account ID plus role, TOTP MFA, fresh step-up for sensitive writes and private recovery path |
| Payments | Revolut Hosted Checkout and signed production webhook |
| Invoicing | SmartBill `CORE` with original PDF retrieval and collection tracking |
| Transactional email | Purelymail identities with protected credentials |
| Fleet | Four online hosts and 20 qualified GPUs |
| Idle capacity | 20 independent per-GPU Pearl units at validated power limits |
| Public website | `coresome.eu` with public documentation and catalog |
| Backups | Encrypted PostgreSQL/config archive, verified restore and second ciphertext replica |

## Security invariants

- [ ] No Docker, PostgreSQL, scheduler, mining, registry or infrastructure-administration API is public.
- [ ] Commercial `/admin` and `/api/v1/admin/*` are served only by the public HTTPS application and enforce role, MFA, CSRF, origin, fresh step-up for writes and rate limits.
- [ ] No second scheduler accepts allocation writes.
- [ ] No host-agent command is trusted without a valid certificate, fresh nonce and timestamp.
- [ ] Every allocation reserves exact GPU UUIDs, CPU, RAM, storage and port in one transaction.
- [ ] A resource that may have reached a host remains fenced until cleanup is acknowledged.
- [ ] Customer containers use runtime profile v3 and exact native CDI UUIDs.
- [ ] CDI is regenerated before Docker on boot; no persistent device-index mapping is used.
- [ ] Container root and system paths remain read-only.
- [ ] Capabilities remain limited to the documented eight-capability allowlist.
- [ ] Seccomp, `docker-default` AppArmor and `no-new-privileges` remain enforced.
- [ ] Workspace storage is LUKS2 PBKDF2 with a hard quota and instance-scoped key.
- [ ] Public registration remains invite-only.
- [ ] Administrator MFA remains enrolled.
- [ ] Customer, administrator, payment and infrastructure secrets remain outside Git and browser bundles.

## Commerce invariants

- [ ] No alternate or simulated funding mode exists.
- [ ] Paid and promotional ledgers remain separate and append-only.
- [ ] Promotional limits remain enforced by database locks and triggers.
- [ ] Cards are collected only by Revolut Hosted Checkout.
- [ ] Webhooks verify signature, timestamp and replay fingerprint before reconciliation.
- [ ] A provider lookup, not a redirect or payload alone, authorizes paid credit.
- [ ] One payment order creates at most one paid-credit entry and one SmartBill invoice.
- [ ] Invoice, collection, PDF, email and tax-authority states remain separate.
- [ ] Global tax policies apply uniformly to the ISO country set; country allowlists are not runtime authority.

## Fleet invariants

- [ ] GPU identity uses NVIDIA UUID; PCI location is topology data.
- [ ] Every GPU is bound to the host NVIDIA driver.
- [ ] One independent miner exists per unallocated GPU.
- [ ] Reserving one GPU never stops a sibling miner.
- [ ] Normal lifecycle never restarts Docker, NVIDIA, the host or unrelated containers.
- [ ] Released UUIDs return to mining independently.
- [ ] Same-NUMA rules remain enforced for the measured RTX 5080 configurations.
- [ ] Hardware-qualified and standard-package-rentable counts remain separate.

## Operational invariants

- [ ] Production releases are immutable and have a rollback target.
- [ ] Static documentation deployment changes only the frontend release target.
- [ ] A failed backup does not replace the last known-good archive.
- [ ] Restore verification includes database integrity, controller health and ledger reconciliation.
- [ ] Unrelated co-hosted production containers and sites remain unchanged.
- [ ] Monitoring records observed state rather than service-enabled status alone.
- [ ] Public claims match current implementation and evidence.
- [ ] Unavailable checks are reported as unexecuted.

## Current unresolved configuration topics

- Purelymail replacement credentials must be installed and verified before old credentials are revoked.
- An independent paging destination and on-call rotation are not configured.
- The service plane has no automatic failover.
- Bulk customer data still traverses the shared service host.
- Sanitization-sensitive workloads remain disabled.
- Public registration remains disabled.

See [PHASE_15_CLOSED_BETA_READINESS.md](PHASE_15_CLOSED_BETA_READINESS.md).
