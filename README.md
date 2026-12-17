# Coresome.ai

Coresome.ai is an international GPU-cloud infrastructure platform under
controlled development. The long-term product includes GPU compute, local and
persistent cloud storage, cloud editing, AI inference/training, idle-GPU
mining, and a distributed GPU marketplace.

The current repository contains the Phase 0 operational baseline and the
Phase 1 GPU orchestration implementation for four self-operated Linux rigs
with 20 NVIDIA GPUs.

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
- [`docs/SECURITY.md`](docs/SECURITY.md): current trust boundary and public
  launch requirements.
- [`docs/API.md`](docs/API.md): internal agent/admin API and CLI.
- [`docs/PHASE_0_REPORT.md`](docs/PHASE_0_REPORT.md): infrastructure reset
  evidence.
- [`docs/PHASE_1_REPORT.md`](docs/PHASE_1_REPORT.md): orchestration
  implementation and measured validation results.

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
