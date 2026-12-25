# Coresome Engineering and Operations Handbook

This handbook is the repository entry point for engineers and operators who maintain Coresome. It maps current authority, invariants and procedures. It is not copied into the public web bundle and must not contain credentials, private keys, passwords, session data, customer files or decrypted backup contents.

## Current authority

Start with:

- [Architecture](../ARCHITECTURE.md) and [Security](../SECURITY.md)
- [Documentation index](../DOCUMENTATION_INDEX.md)
- [Production acceptance](../PRODUCTION_ACCEPTANCE.md)
- [Public administration access acceptance](PUBLIC_ADMIN_ACCESS_ACCEPTANCE.md)
- [Production readiness](../PRODUCTION_READINESS.md)
- [Operations index](OPERATIONS_INDEX.md)
- [Ownership and maintenance](OWNERSHIP_AND_MAINTENANCE.md)

Phase-labelled reports are historical evidence. Use them to understand decisions and regressions, but do not override newer implementation or acceptance evidence with an older release summary.

The platform has completed internal production acceptance with four hosts and 20 GPUs, including 20 concurrent single-GPU instances for 1,834.2 seconds, lifecycle and file persistence, cross-account denial, exact billing reconciliation, backup restore and mining restoration. Compute remains invitation-only. Independent security assessment, residual-risk acceptance, sanitization-sensitive workloads, independent paging and HA remain explicit boundaries.

## Service dependencies

| Service | Depends on | Must not access or control |
| --- | --- | --- |
| Public web | Commercial API and public documentation | Scheduler admin API, database, host files, payment secrets |
| Commercial service | PostgreSQL, narrow scheduler API, payment/invoice/email providers | Docker socket, host devices, mining, unrestricted control plane |
| Scheduler | PostgreSQL, host agents | Provider secrets, public browser authority |
| Host agent | Local Docker/CDI, storage, network policy and miners | Other hosts, customer browser or fleet-wide scheduling |
| Workspace gateway | Commercial authorization, deployment routing, fixed bridges | Arbitrary destination, scheduler writes or billing state |
| Public SSH broker | Commercial authorization and gateway broker | Host admin SSH or generic forwarding |
| External monitor | Health endpoints, GPU/commercial observations, email skill | Write access to customer or financial state |

There is one authoritative scheduler. The commercial application and browser are never allocation authority.

## Deployment and environments

Production services use immutable releases, separate users, systemd isolation and narrow credentials. The shared service host also runs unrelated production services. Coresome must not restart their containers, reverse proxy, database service, networking daemon or global firewall.

Release rules:

1. Record the exact source, build, migration and deployed configuration identity.
2. Verify a fresh encrypted backup when data or schema changes are involved.
3. Record unrelated container identities, active instance/claim state and the financial snapshot.
4. Restart or replace only the affected Coresome service.
5. Verify health, authentication, fleet state, financial reconciliation, docs and protected services.
6. Preserve the previous immutable release and exact rollback path.
7. Record observed results in sanitized evidence and the owning release record.

Static documentation changes replace only the frontend release target. They do not restart PostgreSQL, Caddy, host agents, Docker, NVIDIA or customer instances.

## PostgreSQL, migrations and recovery

PostgreSQL 17 is the production authority with separate control, commercial and gateway databases, owners and application roles. The service is bounded and shares the service-host failure domain; it is not HA.

Migration procedure:

1. Review locks, indexes, backfill, constraints, defaults and rollback compatibility.
2. Run against an isolated restored database.
3. Verify exact row counts and financial invariants.
4. Take and verify an encrypted backup.
5. Apply additive migrations before starting dependent code.
6. Verify schema version, application health, provider/ledger reconciliation and fleet state.
7. Prefer code-first rollback; never use destructive down migration to simplify rollback.

The paid and promotional ledgers, invoice history and correction entries are append-only. Never edit them directly. Use the audited adjustment or reconciliation route.

Backup verification includes checksum, isolated restore of all three databases, restored-controller health and ledger validation, and matching ciphertext in a second location. Keys stay outside Git and the primary service host.

## Host onboarding and GPU qualification

Read [HOST_ONBOARDING.md](../HOST_ONBOARDING.md), [FLEET_QUALIFICATION_MATRIX.md](../FLEET_QUALIFICATION_MATRIX.md), [TEMPLATE_QUALIFICATION_MATRIX.md](../TEMPLATE_QUALIFICATION_MATRIX.md) and [PATCH_MANAGEMENT.md](../PATCH_MANAGEMENT.md).

Onboarding requires:

- stable private SSH, console recovery and network management;
- the host NVIDIA driver and exact GPU UUID inventory;
- one independent miner per physical GPU and persisted enable intent;
- boot-time CDI generation rather than persistent device-index mappings;
- exact-scope qualification for advertised GPU counts, templates, models, drivers, topology and packages;
- proof that allocation affects only selected UUIDs and preserves sibling miner container IDs and power limits;
- measured CUDA, stability, temperature, power, Xid and recovery evidence before commercial activation.

Never reset, unload drivers or change GPU topology on a production mining host as an experiment. Sanitization work requires isolated canary hardware and a separately approved plan. Memory-marker scans do not prove hardware erasure.

## Runtime, network and storage

- Native hardened Docker is the selected workload runtime; never describe it as a VM or hardware-isolated tenancy.
- Use exact native CDI device names and immutable local image IDs.
- Preserve runtime profile v3, the eight-capability allowlist, seccomp, AppArmor, no-new-privileges, read-only root, namespaces, network policy and resource limits.
- Keep CDI generation boot-time and verify container UUIDs.
- Enforce CPU, RAM, storage and topology reserves with infrastructure margins.
- Workspace storage stays local, encrypted, byte-based and hard-quota enforced.
- Stop preserves storage; Terminate removes only the selected volume and key.
- Customer egress allows reviewed web traffic and denies host, private, metadata, multicast and peer destinations.
- Never expose Docker, PostgreSQL, mining, scheduler, registry or admin APIs on an unauthenticated interface.

## Payments and commerce

Read [PAYMENT_ARCHITECTURE.md](../PAYMENT_ARCHITECTURE.md), [FINANCIAL_LEDGER.md](../FINANCIAL_LEDGER.md), [REVOLUT_PRODUCTION_RUNBOOK.md](../REVOLUT_PRODUCTION_RUNBOOK.md) and [SMARTBILL_PRODUCTION_RUNBOOK.md](../SMARTBILL_PRODUCTION_RUNBOOK.md).

Approved-account checkout is active under the global rules: RON/BNR for Romania and direct USD for international profiles. Software behavior does not establish a statutory tax registration.

Rules:

- credit only from verified server/provider state;
- verify webhook signatures, timestamp and replay fingerprint;
- verify exact provider order, amount, currency and reference;
- store one append-only ledger effect per order;
- keep promotional credit separate and expiration-aware;
- issue at most one SmartBill `CORE` invoice per eligible payment;
- retrieve the original PDF; never issue a duplicate for delivery failure;
- keep invoice, collection, email and e-Factura states separate;
- never infer approval or filing from a PDF or email;
- never expose financial controls without administrator MFA, confirmation and audit.

## Security, assurance and incidents

Read [SECURITY.md](../SECURITY.md), [THREAT_MODEL.md](../THREAT_MODEL.md), [SECURITY_RISK_REGISTER.md](../SECURITY_RISK_REGISTER.md), [SECURITY_AUDIT_PACKAGE.md](../SECURITY_AUDIT_PACKAGE.md) and [INCIDENT_RESPONSE_RUNBOOK.md](../INCIDENT_RESPONSE_RUNBOOK.md).

An independent review is not complete until an external reviewer records it. Automated tests, live acceptance, penetration attempts and scans are internal evidence. Preserve findings, failed experiments and limitations.

Public browser administration uses the same `https://coresome.eu` commercial
origin and authenticated session. Every `/admin*` and `/api/v1/admin/*` request
is authorized server-side from immutable user identity plus stored role and
MFA. Sensitive writes require a recent MFA proof and otherwise refresh it once
through the in-session step-up dialog. Scheduler, PostgreSQL, Docker, host-agent
and infrastructure administration remain private, and Tailscale remains the
private recovery and infrastructure transport.

During an incident:

1. define impact and affected boundary;
2. preserve evidence without secrets or customer file content;
3. use reversible containment: revoke a key/session, fence an allocation, quarantine a GPU or disable a provider action;
4. do not release uncertain resources on a timeout;
5. follow the incident runbook;
6. record recovery, evidence and follow-up ownership.

Credentials rotate verify-before-revoke. The current Purelymail rotation is incomplete until replacement passwords are installed and delivery verified.

## Monitoring and scale

Read [MONITORING_AND_ALERTING.md](../MONITORING_AND_ALERTING.md), [EXTERNAL_MONITORING.md](../EXTERNAL_MONITORING.md), [HIGH_AVAILABILITY_ARCHITECTURE.md](../HIGH_AVAILABILITY_ARCHITECTURE.md) and [DATA_GATEWAY_ARCHITECTURE.md](../DATA_GATEWAY_ARCHITECTURE.md).

Monitor agents, GPUs, allocation/mining consistency, disks, PostgreSQL, payment and email queues, backups, public endpoints and protected services. External checks run outside the primary failure domain. Email delivery is verified; independent paging and secondary coverage are absent.

Scale only through measured host qualification and data-driven capacity. Do not claim HA, bulk-transfer capacity or wider GPU topology without evidence and the required design work.

## Engineering change procedure

1. Identify current behavior, evidence, affected boundaries and rollback.
2. Preserve scheduler, database, runtime, finance, ownership and public/private invariants.
3. Implement the smallest focused change; place reusable automation in `scripts/`.
4. Run relevant Python, PostgreSQL, frontend, browser, docs, Go and security checks.
5. Update public and internal documentation that describes behavior or limits.
6. Verify backup and rollback for every stateful release.
7. Deploy only changed services and verify protected services plus fleet/finance state.
8. Record sanitized measured evidence and limitations.
9. Commit after checks pass and push to `origin/main`.

See [DOCUMENTATION_CONTRIBUTING.md](../DOCUMENTATION_CONTRIBUTING.md) and [DOCUMENTATION_STYLE_GUIDE.md](../DOCUMENTATION_STYLE_GUIDE.md) for documentation-specific rules.
