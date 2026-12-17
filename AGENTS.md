# Coresome Platform Engineering Rules

## Scope and non-negotiables

- Treat all four GPU rigs as production infrastructure. Preserve SSH, Tailscale,
  console recovery, host networking, NVIDIA drivers, and working PCIe/BIOS
  tuning unless a change is explicitly required by the task.
- Never publish secrets in Git, logs, reports, screenshots, or commit history.
  This includes private SSH keys, database credentials, wallet private keys,
  passwords, API tokens, Tailscale node state, and decrypted backups.
- Do not expose Docker, PostgreSQL, mining, or administrative APIs on an
  unauthenticated interface.
- Never persist a CDI specification that maps UUIDs to `/dev/nvidiaN` across a
  reboot. Generate `/var/run/cdi/nvidia.yaml` before Docker starts on every
  boot and verify requested UUIDs against the UUIDs visible inside containers.
- Never delete unknown data. Before deleting a path, establish its owner and
  purpose, back up anything required, and use an exact path rather than a broad
  recursive target.
- Reboot rigs one at a time. Before a reboot, verify SSH and Tailscale are
  enabled and confirm the host can be reached again over Tailscale.

## GPU and container architecture

- Identify each GPU by its stable NVIDIA UUID. PCI bus addresses are aliases,
  not durable identifiers.
- Every GPU must be bound to the host NVIDIA driver. VFIO and guest passthrough
  are not part of the Coresome baseline.
- Run at most one Pearl miner process per GPU and keep that GPU in an isolated
  container. Do not pass `all` GPUs to a shared miner container.
- Preserve the Phase 0 architecture permanently: exactly one independent mining
  container per physical GPU. Never consolidate multiple GPUs into one mining
  container or replace the validated mining units with an orchestrator-owned
  mining implementation.
- A customer request for N GPUs must atomically reserve exactly N qualified GPU
  UUIDs, disable automatic mining restart only for those UUIDs, and stop only
  their individual mining containers. A customer compute instance may receive
  those N GPU UUIDs in one container, but it must never receive any other GPU.
- Reserve GPU UUIDs, CPU, RAM, storage, and one SSH port in one authoritative
  database transaction. GPU claims, allocation ports, and active instance
  resources must be protected by unique constraints as well as scheduler
  checks. Never rely on UI availability.
- A RESERVED allocation may expire before provisioning only when the agent has
  never claimed its preparation command. Once agent interaction is possible,
  keep the resource fenced and require an acknowledged, idempotent cleanup;
  never release uncertain resources merely because a timeout or heartbeat
  expires.
- Reserve CPU, RAM, and storage proportionally to the requested GPU count.
  Account for existing reservations, actual host pressure, infrastructure
  margins, and capacity needed by remaining qualified GPUs.
- Normal instance provisioning and termination must never restart the Docker
  daemon, NVIDIA driver, unrelated containers, or the physical host. Every
  unallocated GPU must retain its mining container ID, miner process, mining
  session, and power setting without interruption.
- After instance termination, clean only that instance and restart mining
  independently on each released GPU UUID.
- Runtime-mask each claimed GPU's `coresome-miner@<UUID>` unit and verify that
  no mining container exists. An explicit mining start attempt must fail while
  the GPU remains reserved or rented. Unmask only when reconciling release.
- Persist mining enable/disable intent per GPU. A manually stopped or reserved
  GPU must remain stopped after reboot until an operator explicitly enables it.
- Pin validated miner images by digest or immutable tag. Do not silently upgrade
  drivers, kernels, CUDA, NVIDIA Container Toolkit, or the miner during routine
  maintenance.
- Keep the validated per-GPU power limits and inspect temperature, power, PCIe
  link state, VRAM, hashrate, and accepted shares before and after changes.
- Native Linux Docker workloads must not be disqualified from commercial
  qualification solely because GPUs share an IOMMU group or a bifurcated
  physical PCIe slot. Record NUMA, PCIe ancestry, negotiated link state, and
  IOMMU group as scheduler/security topology; preserve IOMMU grouping for any
  future VM-based isolation decision.
- Automated and live validation must explicitly prove that a four-GPU
  allocation on Rig 2 leaves its fifth mining container uninterrupted and that
  concurrent independent customers can run on the same physical host while all
  remaining unallocated GPU containers keep their original IDs.

## Local storage architecture

- Phase 1 compute instances use only local NVMe/SSD storage on the same host as
  their GPUs. Do not depend on centralized NAS, cross-host volumes, or future
  object storage for instance lifecycle correctness.
- Use bytes as the authoritative internal storage unit. Reserve GPU count, CPU,
  RAM, and storage together in one database transaction; never overcommit
  physical capacity.
- Apply a configurable fair-share policy proportionally to requested GPU count.
  A single-GPU request must not consume storage, CPU, or RAM needed to preserve
  allocatable capacity for the remaining qualified GPUs.
- Enforce storage at the storage-backend/filesystem level per instance. The
  writable container root is read-only; writable customer storage must have a
  hard quota and be removed on permanent termination, while a temporary
  container restart must preserve its files.
- Generate local LUKS2 keys as 64 ASCII hexadecimal bytes and pass an explicit
  64-byte key-file length to both format and open. Do not rely on cryptsetup's
  implicit binary key-file handling.
- Format instance LUKS2 volumes with the explicit PBKDF2 KDF. The default
  Argon2id path intermittently produced an unusable header when formatting
  multi-GiB preallocated images on Rig 1; PBKDF2 passed repeated large-volume
  trials and remains a supported LUKS2 KDF.
- Keep host system files, Docker infrastructure, mining containers, and other
  customers isolated from disk exhaustion. Report physical capacity, actual
  availability, infrastructure/Docker usage, reservations, actual customer
  consumption, unused reservations, and uncommitted commercial capacity.
- Keep local encrypted storage behind a small storage-backend interface so
  future network or object storage can be added without rewriting GPU
  scheduling and instance lifecycle state.

## Change management

- Put reusable automation in `scripts/` and non-secret configuration templates
  in version-controlled files. Keep real credentials and secrets outside Git.
- Make one focused, validated change at a time. Commit atomically only after
  verification succeeds, then push to `origin`.
- Record operational evidence and remaining risks in `docs/`. Report measured
  values; do not infer successful state from a unit merely being enabled.
- Prefer reversible changes. If a step risks SSH loss, unrecoverable data, or
  essential configuration, stop that step, document it, and continue with safe
  work.

