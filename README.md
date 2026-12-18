# Coresome.ai

Coresome.ai is an international GPU-cloud infrastructure platform under
controlled development. The long-term product includes GPU compute, local and
persistent cloud storage, cloud editing, AI inference/training, idle-GPU
mining, and a distributed GPU marketplace.

The repository contains the Phase 0 operational baseline, the Phase 1 GPU
orchestration implementation, the Phase 2A production-control migration, and
the Phase 2B/2B.1 private commercial platform for four self-operated Linux
rigs with 20 NVIDIA GPUs.

## Phase 0 baseline

- CloudGaming.ro runtime, 18 QEMU guests, legacy images, caches, and services
  removed;
- every installed GPU returned to the native Linux NVIDIA driver;
- one independently controlled Pearl mining container per healthy GPU;
- encrypted backups and inventory evidence preserved outside Git;
- every GPU identified by stable NVIDIA UUID.

## Phase 1 foundation

- central control plane with SQLite WAL as authoritative allocation state;
- mutually authenticated, outbound host agents;
- explicit persistent GPU state machine and atomic reservations for GPU UUID,
  CPU, RAM, storage, and SSH ports;
- 1–6 GPU placements using one physical host and preferably one GPU model;
- per-instance CPU, RAM, and local encrypted storage reservations with
  GPU-proportional fairness;
- hard local storage quotas through LUKS2/ext4 and a replaceable storage
  backend interface;
- automatic mining stop for only allocated GPU UUIDs and independent recovery
  after termination;
- internal Ubuntu+CUDA, PyTorch, Jupyter, and custom-image lifecycle;
- SSH/SCP/SFTP access, restart-safe ephemeral storage, usage metering, audit
  events, and loopback-only administration;
- qualification scripts and automated invariant tests.

The automated suite includes 1,000-request concurrency stress, duplicate
idempotency, deadline rollback, provisioning failure, termination during
provisioning, control-plane and agent restart recovery, network partition,
stale fencing, orphan claims, and mining-start prevention on claimed GPUs.

Phase 1 instances are for trusted internal testing. Ordinary Docker is not the
production isolation boundary for public multi-tenant customers.

## Phase 2A production preparation

- central controller migrated from Rig 2 to an isolated service on the
  existing Hostinger VPS, without changing `zecelaexamene.ro`;
- outbound mTLS, replay nonces, per-host certificate rotation, and revocation;
- loopback-only admin API and Tailscale-only agent ingress;
- encrypted offsite database/config backups with an automatic restore drill;
- CPU/RAM/disk/network, fleet, database, backup, and production-site monitor;
- customer egress and host-input isolation for management/private networks;
- single, four-GPU, and concurrent multi-customer live validation;
- gVisor/nvproxy evaluated and rejected after an exact-UUID isolation failure.

Public customer access remains disabled. Production workload isolation,
PostgreSQL migration/HA, public ingress, registry security, and abuse controls
remain explicit launch gates documented in
[`docs/PHASE_2A_REPORT.md`](docs/PHASE_2A_REPORT.md).

## Phase 2A.1 container security investigation

- native Docker hardened with exact NVIDIA CDI UUIDs, local SHA-256 image IDs,
  explicit seccomp/AppArmor, minimal capabilities, private namespaces, strict
  resource limits, and post-create drift verification;
- RTX 4080 SUPER, RTX 4090, and shared-IOMMU RTX 5080 authorization measured;
- CUDA, PyTorch, NCCL, vLLM single-GPU, and vLLM TP2 validated;
- rootless Docker tested but not adopted because per-container AppArmor and
  I/O controls were unavailable;
- gVisor/nvproxy failure linked to its CDI/DRA GPU over-exposure issue;
- Hardened native Docker remains trusted/internal until independent review and
  explicit owner risk acceptance;
- Kata/QEMU VFIO remain hardware-qualification candidates for untrusted public
  workloads.

The public security blocker remains in force. See
[`docs/CONTAINER_SECURITY.md`](docs/CONTAINER_SECURITY.md) and
[`docs/PHASE_2A_1_REPORT.md`](docs/PHASE_2A_1_REPORT.md).

## Phase 2A.2 final security qualification

- read-only FLR/reset assessment for all 20 GPUs; no unsafe production reset;
- per-instance egress rate limits, 80/443-only Internet access, and central
  abuse audit signals;
- private authenticated Tailscale registry with immutable digests, Cosign
  signatures, signed SPDX SBOM, and Trivy scan gate;
- RSA-4096 encrypted backup-key escrow on two independent rigs;
- independent Rig 2 external monitoring of VPS, `zecelaexamene.ro`, and
  encrypted backups;
- patch-management policy, threat model, independent audit checklist, and
  Coresome Compute/Secure architecture gates.

No public product is enabled and the launch blocker remains. See
[`docs/PHASE_2A_2_REPORT.md`](docs/PHASE_2A_2_REPORT.md),
[`docs/THREAT_MODEL.md`](docs/THREAT_MODEL.md), and
[`docs/INDEPENDENT_SECURITY_AUDIT_CHECKLIST.md`](docs/INDEPENDENT_SECURITY_AUDIT_CHECKLIST.md).

## Phase 2B private commercial platform

- premium React/TypeScript marketing site, GPU marketplace, docs, pricing,
  status, legal placeholders, and responsive dark/light design;
- invitation-only customer accounts with scrypt passwords, hashed sessions,
  CSRF, login rate limiting, approval states, security history, and SSH
  public-key management;
- scheduler-backed same-host GPU offers, dynamic fair-share resource limits,
  a versioned standard GPU package, configurable test pricing, and a
  qualified-template catalog;
- real deploy, authenticated-PTY-validated SSH/SCP/SFTP, live scoped
  monitoring, stop, start, restart, and acknowledged permanent termination;
- usage intervals, simulated test credit and transaction history, and
  balance-exhaustion stop without releasing resources;
- separate protected administration for fleet, accounts, pricing, templates,
  events, backup/monitor status, and launch blockers;
- isolated `coresome-commercial` service, database, user, systemd sandbox,
  loopback listener, and narrow controller token;
- agent `0.2.14` with profile `v3`, authenticated SSH session readiness,
  deployment host-key fingerprints, qualification-contract validation, and
  cross-checked GPU telemetry;
- repeatable live browser suite covering single-GPU, four-GPU,
  concurrent-customer, cross-account, storage, CUDA, telemetry, billing, and
  mining-recovery scenarios.

Phase 2B.2 adds exact host/GPU-model/count/driver/topology/template
qualification, signed and SBOM-attested Ubuntu/PyTorch/Jupyter/vLLM images,
workspace-backed Python environments, authoritative SSH host fingerprints,
entitlement-relative CPU metrics and honest GPU utilization diagnostics. The
final catalog enforces same-NUMA placement for RTX 5080 distributed software
on Rigs 3 and 4 after measured cross-NUMA NCCL failures. See
`docs/PHASE_2B_2_REPORT.md` and `docs/TEMPLATE_QUALIFICATION_MATRIX.md`.

## Phase 2B.1 acceptance remediation

- corrected the OpenSSH audit-session failure without adding
  `CAP_AUDIT_WRITE`; profile `v3` uses a checksum-pinned compatibility shim,
  preserves the original eight-capability policy, and disables customer SSH
  forwarding;
- made `READY` require a real authenticated PTY session probe instead of a
  TCP listener check, and validated interactive shell, remote command, SCP,
  SFTP, environment propagation, and CUDA/PyTorch access;
- replaced customer CPU/RAM selection and duplicated pricing formulas with
  one versioned backend engine. Every GPU includes 8 vCPU, RAM equal to nominal
  GPU VRAM, and 20 GiB encrypted local SSD; additional SSD is
  `$0.03/GiB/720-hour month` and remains billable while reserved;
- added itemized minute/hour/24-hour/30-day quotes, explicit confirmation when
  pricing changes before deployment, and immutable per-instance pricing
  snapshots;
- qualified guaranteed standard-package capacity per host. The fleet has 19
  hardware-qualified GPUs and 17 standard-package rentable GPUs: Rig 1 can
  guarantee 3 of 4 and Rig 3 can guarantee 5 of 6 without weakening host
  reserves;
- fixed the destructive-confirmation focus loss caused by telemetry polling
  resetting dialog focus, with a browser regression at an 80 ms poll interval;
- 72 automated backend tests, the strict TypeScript/Vite build, and the live
  single-GPU, four-GPU, security, SSH, storage, pricing, and mining tests
  passed.

The application is deployed privately at `http://100.119.169.43:8443` through
Tailscale. Public access, public registration, real billing, hostile-tenant
isolation, verified GPU sanitization, and the other launch gates remain
disabled. See [`docs/PHASE_2B_REPORT.md`](docs/PHASE_2B_REPORT.md),
[`docs/PHASE_2B_1_REPORT.md`](docs/PHASE_2B_1_REPORT.md), and
[`docs/COMMERCIAL_PLATFORM.md`](docs/COMMERCIAL_PLATFORM.md).

## Documentation

- [`AGENTS.md`](AGENTS.md): permanent engineering, safety, GPU, and storage
  rules.
- [`docs/INFRASTRUCTURE.md`](docs/INFRASTRUCTURE.md): hosts, networking,
  storage, and baseline services.
- [`docs/GPU_INVENTORY.md`](docs/GPU_INVENTORY.md): UUIDs, topology, health,
  and measured qualification results.
- [`docs/MINING.md`](docs/MINING.md): Phase 0 per-GPU Pearl operation.
- [`docs/PRODUCT_VISION.md`](docs/PRODUCT_VISION.md): product direction.
- [`docs/ROADMAP.md`](docs/ROADMAP.md): phase boundaries.
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md): component and technology
  decisions.
- [`docs/ORCHESTRATOR.md`](docs/ORCHESTRATOR.md): control-plane behavior.
- [`docs/HOST_AGENT.md`](docs/HOST_AGENT.md): host communication,
  reconciliation, and workload management.
- [`docs/GPU_SCHEDULER.md`](docs/GPU_SCHEDULER.md): placement, fairness, and
  topology.
- [`docs/INSTANCE_LIFECYCLE.md`](docs/INSTANCE_LIFECYCLE.md): provisioning,
  restart, termination, and local storage.
- [`docs/COMMERCIAL_PLATFORM.md`](docs/COMMERCIAL_PLATFORM.md): Phase 2B
  authority boundaries, isolation, deployment, and product behavior.
- [`docs/FRONTEND_ARCHITECTURE.md`](docs/FRONTEND_ARCHITECTURE.md): customer
  application structure, routing, data loading, and browser tests.
- [`docs/DESIGN_SYSTEM.md`](docs/DESIGN_SYSTEM.md): visual language and
  accessible components.
- [`docs/CUSTOMER_API.md`](docs/CUSTOMER_API.md): public and authenticated
  customer/admin HTTP contracts.
- [`docs/AUTHENTICATION.md`](docs/AUTHENTICATION.md): account lifecycle,
  password/session/CSRF controls, and audit.
- [`docs/PRICING.md`](docs/PRICING.md): test pricing, authoritative metering,
  simulated balances, and Phase 2C boundary.
- [`docs/CUSTOMER_GUIDE.md`](docs/CUSTOMER_GUIDE.md): approved internal test
  customer workflow.
- [`docs/ADMIN_GUIDE.md`](docs/ADMIN_GUIDE.md): operator surfaces, accounts,
  deployment, safety checks, and rollback.
- [`docs/PHASE_2B_REPORT.md`](docs/PHASE_2B_REPORT.md): implementation,
  screenshots, measured provisioning times, automated/live validation, and
  remaining blockers.
- [`docs/PHASE_2B_1_REPORT.md`](docs/PHASE_2B_1_REPORT.md): SSH root cause and
  profile v3 remediation, standard-package pricing, capacity qualification,
  dialog-focus fix, and Phase 2B.1 live evidence.
- [`docs/SECURITY.md`](docs/SECURITY.md): current trust boundary and public
  launch requirements.
- [`docs/API.md`](docs/API.md): internal agent/admin API and CLI.
- [`docs/PHASE_0_REPORT.md`](docs/PHASE_0_REPORT.md): infrastructure reset
  evidence.
- [`docs/PHASE_1_REPORT.md`](docs/PHASE_1_REPORT.md): orchestration
  implementation and measured validation results.
- [`docs/CONTROL_PLANE.md`](docs/CONTROL_PLANE.md): current authority and
  migration/rollback model.
- [`docs/VPS_DEPLOYMENT.md`](docs/VPS_DEPLOYMENT.md): isolated Hostinger VPS
  deployment and production protections.
- [`docs/NETWORK_ARCHITECTURE.md`](docs/NETWORK_ARCHITECTURE.md): Tailscale,
  ingress reservations, and customer egress.
- [`docs/TENANT_ISOLATION.md`](docs/TENANT_ISOLATION.md): current tenant
  boundaries and the gVisor failure/public VM design.
- [`docs/BACKUP_AND_RECOVERY.md`](docs/BACKUP_AND_RECOVERY.md): encrypted
  offsite backup and restore drill.
- [`docs/RUNTIME_BENCHMARKS.md`](docs/RUNTIME_BENCHMARKS.md): runtime
  compatibility and measured latency.
- [`docs/PHASE_2A_REPORT.md`](docs/PHASE_2A_REPORT.md): migration results,
  measured validation, commits, and remaining launch gates.
- [`docs/CONTAINER_SECURITY.md`](docs/CONTAINER_SECURITY.md): Vast.ai-style
  investigation, native hardening, and runtime architecture comparison.
- [`docs/PHASE_2A_1_REPORT.md`](docs/PHASE_2A_1_REPORT.md): Phase 2A.1
  measured security results and remaining gates.
- [`docs/PHASE_2A_2_REPORT.md`](docs/PHASE_2A_2_REPORT.md): final security
  qualification, registry, egress, reset, escrow, and remaining blockers.
- [`docs/THREAT_MODEL.md`](docs/THREAT_MODEL.md): assets, actors, boundaries,
  threats, products, and risks.
- [`docs/INDEPENDENT_SECURITY_AUDIT_CHECKLIST.md`](docs/INDEPENDENT_SECURITY_AUDIT_CHECKLIST.md):
  evidence and testing required for independent review.
- [`docs/PATCH_MANAGEMENT.md`](docs/PATCH_MANAGEMENT.md): approved versions and
  controlled patch/rollback policy.

## Repository layout

- `coresome/`: control plane, agent, scheduler, lifecycle, storage, PKI, CLI,
  and internal dashboard.
- `migrations/`: durable SQLite schema changes.
- `containers/`: reproducible internal compute images and benchmarks.
- `scripts/coresome/`: validated Phase 0 per-GPU mining controls.
- `scripts/phase0/`: infrastructure cleanup and backup automation.
- `scripts/phase1/`: control-plane/agent installation, image build, release
  deployment, and GPU qualification.
- `tests/`: automated lifecycle, scheduling, isolation, recovery, and storage
  tests.

## Safety

Private keys, wallet material, admin tokens, PKI secrets, decrypted backups,
and customer credentials must never enter Git. Do not restart Docker, NVIDIA,
Tailscale, unrelated containers, or a host during a normal instance lifecycle.
The detailed invariants are in [`AGENTS.md`](AGENTS.md).
