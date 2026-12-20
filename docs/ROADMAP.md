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

Completed initially for private internal testing and retained for the public
approved-account release:

- premium dark-first marketing site and responsive GPU marketplace;
- invitation/approval accounts, sessions, CSRF, rate limiting, security
  history, and SSH public key management;
- scheduler-backed 1–6 GPU offer filtering, guaranteed standard-package
  allocations, and scheduler-bounded additional SSD configuration;
- real deploy, SSH, monitoring, stop, start, restart, and permanent
  termination through the existing orchestrator;
- scoped telemetry, lifecycle events, and one authoritative simulated pricing,
  quote, credit, and usage engine;
- separate protected administration area for fleet, accounts, pricing,
  templates, events, backup/monitor state, and launch blockers;
- repeatable browser end-to-end validation and current live evidence.

Public access remains disabled. Native Docker remains trusted-internal only.

## Phase 2B.1 — acceptance remediation

Completed and deployed:

- OpenSSH audit-session failure fixed with runtime profile `v3`, no added
  container capabilities, forwarding disabled, and an authenticated PTY
  readiness probe;
- interactive SSH, remote commands, SCP, SFTP, environment propagation, and
  CUDA/PyTorch validated on live allocated GPUs;
- standard package of 8 vCPU, RAM equal to nominal VRAM, and 20 GiB SSD per
  GPU enforced by the commercial backend and scheduler;
- additional SSD priced per GiB per 720-hour month and billed while reserved;
- itemized quotes, versioned pricing snapshots, and explicit confirmation of
  price changes before deployment;
- guaranteed standard-package capacity qualification: 17 rentable GPUs from
  19 hardware-qualified, with Rig 1 at 3/4 and Rig 3 at 5/6 until host CPU
  capacity changes;
- confirmation-dialog focus and cursor position preserved during telemetry
  polling.

Public access and all launch blockers remain unchanged.

## Phase 2B.2 — customer experience and productive AI runtimes

Completed for approved internal accounts:

- signed, SBOM-attested and vulnerability-gated Phase 2B.2 images for Ubuntu +
  CUDA, PyTorch + CUDA, JupyterLab and vLLM, distributed to all four rigs;
- exact host/model/count/topology/driver/digest qualification shared by the
  catalog, quote path, scheduler and agent;
- same-NUMA RTX 5080 placement limits on Rigs 3 and 4 after measured
  cross-NUMA NCCL failures;
- working Python/pip/venv/toolchain environments, workspace caches and
  preinstalled AI libraries without privileged containers;
- verified Qwen2.5-7B BF16 inference, model-download recovery and vLLM
  single/TP2 inference;
- authoritative SSH fingerprints, stable deployment identity, entitlement-
  relative CPU telemetry, honest GPU utilization diagnostics and consistent
  pricing/lifecycle UX.

Jupyter browser ingress, `coresome-gateway`, and the approved-account Phase 2C
browser workspace were completed privately and then published through the
Phase 2C.1 public HTTPS release. Shared model-cache rollout and unrestricted
commercial/hostile-tenant launch remain gated.

## Phase 2C — commercial billing and production readiness

Completed for the approved private environment:

- real PTY Web Terminal, graphical File Manager and authenticated JupyterLab
  over a separate TLS gateway;
- browser-only deployments without a personal SSH key;
- deployment/tool-scoped grants, ephemeral SSH credentials and lifecycle
  revocation;
- bounded streamed file operations, resumable checksum-verified uploads and
  isolated Jupyter origins;
- controlled RTX 5080 same-NUMA NCCL/NUMA characterization without widening
  the qualification restriction.

Completed in Phase 2C.1:

- public HTTPS website at `https://31.97.46.227:8443` without client
  Tailscale, VPN, IP allowlist or extra gate;
- additive Caddy IP/hostname certificate automation, graceful reload,
  monitoring and rollback without restarting `zle-prod`;
- browser workspace on the public IPv4 origin and JupyterLab on the distinct
  public hostname `https://srv1988733.hstgr.cloud:9445`;
- external no-Tailscale acceptance on real GPU deployments, including two
  RTX 5080 GPUs, File Manager transfers and lifecycle/revocation tests.

Remaining Phase 2C public-production work:

- PostgreSQL migration with equivalent claims, fences, idempotency, and
  transaction semantics;
- production payments, reconciliation, invoices, tax, refunds, and ledger
  controls;
- public identity verification, onboarding policy, and support workflow;
- public ingress architecture with authenticated gateways and isolated data
  paths;
- independent review and owner risk acceptance of the Docker-only
  shared-kernel/NVIDIA trust boundary, plus managed GPU sanitization of the
  measured hardware.

## Phase 3 — local storage, advanced models and public SSH

Completed in Phase 3A–3D:

- encrypted local per-instance storage with storage-only Stop and File
  Manager without a GPU;
- shared host-local read-only model cache for approved public artifacts;
- unified browser workspace with terminal, File Manager, JupyterLab and
  guided Creative, Ollama and audio applications;
- measured advanced model catalog with exact configurations for FLUX.2 Klein
  4B, Wan 2.2 TI2V 5B, Whisper Large v3, Qwen3 14B/32B AWQ, Qwen 2.5 72B AWQ,
  Qwen3 Coder 30B FP8, five Ollama models and LoRA/QLoRA fine-tuning;
- genuine multi-GPU qualification across 2–6 GPUs, including TP/PP and
  explicitly labelled independent data-parallel replicas;
- conventional authenticated public SSH, SCP/SFTP and headless Remote-SSH
  transport at `31.97.46.227:2222` without Tailscale or VPN.

The following remain launch gates and are not completed by Phase 3D:

- independent hostile multi-tenant security review and owner risk acceptance;
- NVIDIA-supported GPU reset/sanitization for workloads that require verified
  hardware erase;
- PostgreSQL/HA migration and production payments/reconciliation;
- public-scale data-ingress separation and DDoS/edge protection;
- cross-host model sharding or distributed training beyond one physical host.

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
