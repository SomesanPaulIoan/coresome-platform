# Tenant Isolation

## Phase 2A boundary

Native Docker containers remain suitable only for trusted internal tests.
They share the host kernel and are not a public multi-tenant security
boundary. The Phase 2A controls prevent accidental cross-instance access,
management-network reachability, Docker-socket exposure, and common disk
exhaustion.

Each instance receives:

- only exact allocated NVIDIA UUIDs;
- dedicated CPU, memory, PID, shared-memory, tmpfs, and log limits;
- a read-only root filesystem;
- an individual LUKS2/ext4 volume mounted only as `/workspace`;
- its own SSH host key, authorized key, environment file, and runtime mount;
- a container on the non-ICC `coresome-instances` bridge;
- scoped private-network and host-input egress denial.

It does not receive the Docker socket, host root, mining configuration,
private agent key, Tailscale socket/credentials, or another customer volume.

## Phase 2A.1 strengthened native profile

Agent `0.2.3` replaces the legacy GPU wrapper with explicit CDI device names
for every allocated UUID, resolves the image to a local SHA-256 ID, and runs
native `runc`. The profile explicitly enforces:

- read-only root and private IPC/cgroup/network/PID/UTS namespaces;
- eight minimal capabilities, no-new-privileges, built-in seccomp, and
  `docker-default` AppArmor;
- CPU, RAM/swap, PIDs, OOM priority, shared memory, tmpfs, and log limits;
- only the runtime mount, read-only `/root`, and the encrypted instance
  workspace;
- post-create and post-start inspection with failure on security drift.

Direct tests against our rigs showed:

- exact CUDA UUIDs on RTX 4080 SUPER, RTX 4090, and two RTX 5080 cards sharing
  IOMMU group 32;
- kernel device-cgroup denial of generic and unallocated NVIDIA minors;
- `mknod`, `mount`, and raw sockets denied from customer root;
- no host Docker socket, agent/mining credentials, Tailscale access, LAN,
  metadata, VPS public address, or cross-instance communication;
- CPU capped at 49.76% for a 50% limit and memory stopped at its hard limit;
- a 6 GiB write into a 5 GiB encrypted workspace failed with `ENOSPC` while
  host free space moved by only 16 KiB.

CUDA, PyTorch, NCCL on the shared-IOMMU pair, vLLM single-GPU, and vLLM
tensor-parallel two-GPU workloads passed under this profile.

gVisor remains disabled for customer workloads, and GPU-memory scanning is
not accepted as hardware sanitization. The investigation and full comparison
are in [`CONTAINER_SECURITY.md`](CONTAINER_SECURITY.md).

## Verified isolation

Rig 2 native-Docker adversarial tests and live API provisioning verified:

- exact single-GPU and four-GPU UUID visibility;
- native CUDA execution and a four-GPU PyTorch workload;
- SSH key access to the assigned port;
- denial of Tailscale, LAN, Docker gateway, metadata, other instances, host
  management services, and unsupported outbound ports;
- allowed Internet HTTPS and DNS;
- independent concurrent workspaces and GPU sets on Rig 3;
- preservation of unrelated mining container IDs;
- no remaining customer container or LUKS mapping after termination.

The container root is read-only and `/workspace` is the dedicated encrypted
volume. The mount is preserved across container stop/start and removed on
permanent termination.

## gVisor/nvproxy evaluation

Official gVisor documentation lists T4, A100/A10G, L4, and H100 as supported.
It describes same-microarchitecture consumer GPUs as likely to work but not
officially supported. The driver list in gVisor `release-20261214.0` contains
our installed `580.178.04` and `580.196.07`.

An isolated canary on Rig 2 registered runsc as a secondary runtime, leaving
`runc` as the default and not restarting Docker. A single RTX 4090 container
ran PyTorch CUDA successfully. The non-GPU runtime also started successfully.

The next canary on an RTX 4080 SUPER failed the required isolation test:

```text
requested: --gpus device=GPU-3dd0c76b-...
NVIDIA_VISIBLE_DEVICES inside sandbox: void
GPU count visible in CUDA probe: 4
```

The sandbox could enumerate all four host GPUs even though only one was
requested. The test therefore did not qualify nvproxy, and no RTX 5080 GPU
test was run because continuing could expose mining GPUs on that rig.

The experimental secondary runtime was removed from Rig 1 and Rig 2, their
pre-canary Docker configuration was restored without restarting Docker, and
mining remained active. Existing baseline `/usr/bin/runsc` registration was
preserved; the tested nvproxy runtime path was not.

## Security decision

gVisor/nvproxy is **not qualified** and must not be selected by scheduling or
allowed for public customers. The failure is stronger than a CUDA
compatibility issue: exact UUID selection was not enforced.

Before reconsidering it, a separate test fleet must prove:

- exact device nodes and CUDA UUID visibility for every requested device;
- no visibility or ioctl access to unallocated GPUs;
- RTX 4080 SUPER, RTX 4090, and RTX 5080 CUDA/PyTorch;
- NCCL, multi-GPU, vLLM, and shared-PCIe behavior;
- existing and new miner-units remain untouched;
- encrypted storage, resource limits, SSH, network isolation, and termination;
- performance and GPU-driver attack-surface review;
- pinned runtime/driver pairs and a supported release process.

## Phase 4 runtime decision

On 2026-12-20 the owner selected Docker as the exclusive commercial workload
runtime. KVM, QEMU, Kata Containers, and other VM-backed runtimes are not part
of the Phase 4 implementation. The decision and its rationale are recorded in
[`PHASE_4_ARCHITECTURE_DECISION.md`](PHASE_4_ARCHITECTURE_DECISION.md).

The runtime interface therefore keeps the qualified native Docker path:

1. **native Docker (`runc`)**: the selected runtime, with the hardened profile
   above and per-instance exact UUID verification;
2. **gVisor/nvproxy**: remains disabled after the documented over-exposure
   failure;
3. **VM-backed runtimes**: out of scope for Phase 4 and not represented as a
   production fallback.

This is a deliberate security trade-off, not a claim of VM-equivalent
isolation. Public hostile multi-tenancy remains gated on independent security
review, measured container isolation, GPU handoff/sanitization evidence,
secure supply-chain controls, and explicit owner risk acceptance. Functional
tests and internal self-testing do not close that gate.
