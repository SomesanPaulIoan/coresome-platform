# Coresome.ai Roadmap

The dates are intentionally absent until the operational prerequisites for each
stage are met.

## Phase 0 — infrastructure baseline

Completed:

- 18 CloudGaming QEMU guests and legacy orchestration removed;
- all 20 GPUs returned to the native Linux NVIDIA driver;
- one independent Pearl mining container per GPU;
- storage and configuration recovery documented and validated.

## Phase 1 — core GPU orchestrator

Current phase:

- central control plane and durable allocation state;
- mTLS-enrolled host agents;
- UUID-based GPU state machine and atomic scheduler;
- 1–6 GPU internal Docker instances;
- local encrypted ephemeral storage with hard quotas;
- automatic mining stop/recovery tied to individual GPU UUIDs;
- usage intervals, audit events, admin API and loopback dashboard;
- hardware qualification and recovery validation.

Public customer access remains disabled.

## Phase 2A — production controller and security qualification

Completed:

- controller migrated to the isolated Hostinger VPS service;
- Tailscale-only agent ingress, loopback-only administration, mTLS, replay
  protection, rotation, and revocation;
- hardened native-container profile, egress policy, private registry,
  signatures/SBOM, backup escrow, and independent monitoring;
- explicit public launch blockers retained.

## Phase 2B — private commercial platform

Completed for private internal testing:

- premium dark-first marketing site and responsive GPU marketplace;
- invitation/approval accounts, sessions, CSRF, rate limiting, security
  history, and SSH public key management;
- scheduler-backed 1–6 GPU offer filtering and dynamic fair-share
  configuration;
- real deploy, SSH, monitoring, stop, start, restart, and permanent
  termination through the existing orchestrator;
- scoped telemetry, lifecycle events, and simulated test pricing/credit/usage;
- separate protected administration area for fleet, accounts, pricing,
  templates, events, backup/monitor state, and launch blockers;
- repeatable browser end-to-end validation and current live evidence.

Public access remains disabled. Native Docker remains trusted-internal only.

## Phase 2C — commercial billing and production readiness

- PostgreSQL migration with equivalent claims, fences, idempotency, and
  transaction semantics;
- production payments, reconciliation, invoices, tax, refunds, and ledger
  controls;
- public identity verification, onboarding policy, and support workflow;
- public ingress architecture with authenticated gateways and isolated data
  paths;
- independent review, owner risk acceptance, managed GPU sanitization, and
  production VM/microVM isolation qualification.

## Phase 2 — market expansion prerequisites

- public identity, billing accounts, quotas, and abuse controls;
- VM-backed or microVM-backed GPU-passthrough isolation for untrusted
  workloads;
- per-tenant network policy and controlled ingress/egress;
- image registry, provenance, signing, caching, and vulnerability policy;
- highly available control-plane deployment and encrypted database backups;
- customer API/CLI/console, support workflows, and pricing;
- payment integration, credits, refunds, and provider commissions.

## Phase 3 — persistent storage

- storage-backend API implementations for network volumes and S3-compatible
  object storage;
- explicit attachment and detach lifecycle;
- encryption key management, snapshots, retention, and backup policy;
- per-GB/month subscriptions without changing GPU placement semantics.

## Phase 4 — distributed marketplace

- external provider enrollment and health attestation;
- location, hardware, price, and reputation-aware placement;
- capacity leases and provider-side fencing;
- workload preemption rules that never interrupt an active customer without a
  declared SLA.

## Later compute products

- cloud editing and rendering with persistent project storage;
- managed Jupyter and AI inference endpoints;
- multi-node training only after high-speed interconnect qualification;
- marketplace workloads with public-tenant isolation.

## Deferred deliberately

- centralized NAS;
- cross-host automatic data migration;
- Kubernetes or a service mesh before operational need;
- public Docker API access;
- persistent storage subscriptions inside Phase 1.
