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
- Normal instance provisioning and termination must never restart the Docker
  daemon, NVIDIA driver, unrelated containers, or the physical host. Every
  unallocated GPU must retain its mining container ID, miner process, mining
  session, and power setting without interruption.
- After instance termination, clean only that instance and restart mining
  independently on each released GPU UUID.
- Persist mining enable/disable intent per GPU. A manually stopped or reserved
  GPU must remain stopped after reboot until an operator explicitly enables it.
- Pin validated miner images by digest or immutable tag. Do not silently upgrade
  drivers, kernels, CUDA, NVIDIA Container Toolkit, or the miner during routine
  maintenance.
- Keep the validated per-GPU power limits and inspect temperature, power, PCIe
  link state, VRAM, hashrate, and accepted shares before and after changes.
- Automated and live validation must explicitly prove that a four-GPU
  allocation on Rig 2 leaves its fifth mining container uninterrupted and that
  concurrent independent customers can run on the same physical host while all
  remaining unallocated GPU containers keep their original IDs.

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

