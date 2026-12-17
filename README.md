# Coresome.ai

Coresome.ai is a GPU-cloud infrastructure platform being built in controlled
phases. Its long-term scope includes GPU compute, persistent cloud storage,
cloud editing, automated idle-GPU mining, and a GPU marketplace.

Phase 0 establishes the operational baseline on four dedicated Linux GPU
rigs:

- retirement of the CloudGaming.ro runtime and guest workloads;
- return of every installed GPU to the native Linux NVIDIA driver;
- verification of NVIDIA Container Toolkit and per-UUID Docker access;
- one independently controlled Pearl container per healthy GPU;
- encrypted preservation of essential configuration and user data;
- documented inventory, verification evidence, and operational procedures.

## Repository layout

- `AGENTS.md` contains permanent engineering and safety rules.
- `docs/INFRASTRUCTURE.md` documents hosts, storage, networking, and service
  state.
- `docs/GPU_INVENTORY.md` records stable GPU identifiers and hardware data.
- `docs/MINING.md` documents the per-GPU mining and control model.
- `docs/PHASE_0_REPORT.md` is the measured before/after completion report.
- `scripts/` contains versioned administration automation.

All host secrets, private keys, wallet secrets, and decrypted backups remain
outside Git. Operational backups are encrypted and stored with mode `0600`.

## Safety

The rigs carry no CloudGaming VMs, streaming services, or orchestration after
Phase 0. Future workload placement must use GPU UUIDs and persistent per-GPU
state. See `AGENTS.md` before changing hardware bindings, networking, Docker,
or mining policy.
