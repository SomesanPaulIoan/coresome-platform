# Coresome.ai Phase 2A.1 Report

Date: 2026-12-17 UTC

## Executive result

Phase 2A.1 investigated whether the native Docker architecture can be hardened
for controlled commercial GPU workloads. The result is a qualified yes for
**trusted/internal and explicitly reviewed low-sensitivity workloads**, with
no change to the public-launch security decision.

Native CDI Docker now provides the strongest tested GPU-UUID isolation in this
repository:

- exact one-GPU CDI on RTX 4080 SUPER and RTX 4090;
- exact two-GPU CDI on RTX 5080 cards sharing IOMMU group 32;
- kernel device-cgroup denial of generic and unallocated NVIDIA minors;
- root in the container without Docker/host/credential/Tailscale access;
- measured CPU, RAM, PID, tmpfs, and encrypted-storage enforcement;
- CUDA, PyTorch, NCCL distributed training, and vLLM single/TP2 workloads.

gVisor/nvproxy remains unqualified because it exposed all host GPUs to an
exact-UUID container. Kata Containers and QEMU/VFIO remain future production
isolation candidates; consumer GeForce passthrough and shared IOMMU groups
require dedicated hardware qualification before adoption.

Public customer onboarding remains blocked until independent security review,
owner risk acceptance, hardware sanitization decisions, and a stronger
workload boundary are completed where required.

## Public architecture research

Public Vast.ai documentation describes unprivileged Docker containers with
separate namespaces, cgroups, network, filesystems, and processes, and lists
KVM virtual machines as an optional smaller product. Host setup documents
Docker, `nvidia-ctk`, dedicated XFS Docker storage, port requirements, and
host verification.

The public material does not prove daemon-wide user-namespace remapping,
specific seccomp/AppArmor profiles, device-cgroup denial tests, GPU reset
between tenants, image signature admission, or kernel-escape resistance.
Vast.ai's documented use validates the market model, not every security claim
relevant to Coresome.

## Safe improvements implemented

Agent `0.2.3` now enforces:

- explicit CDI devices `nvidia.com/gpu=<UUID>` and native `runc`;
- no `--gpus=all`, wrapper runtime, or mutable image tag at execution;
- local SHA-256 image ID resolution after `--pull=never`;
- explicit Docker seccomp, `docker-default` AppArmor, and
  `no-new-privileges`;
- eight minimal capabilities; `CAP_AUDIT_WRITE` removed;
- private IPC/cgroup namespaces, read-only root, hard RAM/swap/CPU/PID limits,
  OOM score protection, and bounded tmpfs/logging;
- bounded `/root/.cache`, `/root/.config`, and `/root/.triton` tmpfs while
  large caches target encrypted `/workspace`;
- post-create and post-start inspection that rejects runtime security drift;
- per-instance network and block-I/O counters for monitoring;
- an official vLLM-derived image pinned to
  `sha256:d825baf9ce4b1b6bfc5ecc7b79880c7e6748c65a72d697ce3d47607aafa84c6e`,
  adding only OpenSSH.

The container-security probe is versioned at
`scripts/phase2a/container-security-probe.py`.

## Measured authorization and isolation

### GPU and device cgroup

The CUDA Driver API, not an environment variable, was queried for device
UUIDs.

| Test | Measured result |
| --- | --- |
| RTX 4080 SUPER, Rig 1 | one exact CUDA UUID; one allocated `nvidiaN` |
| RTX 4090, Rig 2 | one exact CUDA UUID; one allocated `nvidiaN` |
| 2 RTX 5080, Rig 3 shared IOMMU group | exact two CUDA UUIDs, no other GPU |
| allocated NVIDIA minor open | allowed |
| unallocated NVIDIA minor open | `EPERM` |
| generic char device open | `EPERM` |
| `mknod`, `mount`, raw socket from normal customer root | `EPERM` |

The direct minor test used an audited test-only `CAP_MKNOD` grant; production
customers do not receive `CAP_MKNOD`.

### Root and host containment

Inside a provisioned root container:

- `NoNewPrivs=1`, seccomp mode 2 with a filter, AppArmor enforce;
- only the eight allowlisted capabilities;
- distinct PID, IPC, mount, network, UTS, and cgroup namespaces;
- same host user namespace in rootful mode (no userns-remap);
- Docker socket, agent credentials, mining environment, and Tailscale socket
  absent;
- host root/runtime files read-only or absent;
- another instance's SSH port and workspace inaccessible;
- host Tailscale, LAN, gateway, metadata, VPS public address, and unsupported
  outbound ports blocked.

### Resource exhaustion

| Control | Measurement |
| --- | --- |
| 0.5 CPU limit | four busy loops reached 49.76% |
| 2 GiB memory limit | `memory.current == memory.max`; host unaffected |
| 5.179 GB encrypted workspace | 6 GiB write failed `ENOSPC` |
| host free-space delta during fill | 16 KiB |
| PID/tmpfs/log/swap controls | present in cgroup/Docker inspection |

### Mining continuity

Only the selected GPU miner was stopped for each canary. All unrelated Pearl
container IDs matched before and after. A failed vLLM provision was rolled
back automatically and all five Rig 2 GPUs resumed mining.

## Workload compatibility and performance

### NCCL on shared IOMMU topology

Rig 3 GPUs 42 and 43 share IOMMU group 32. With two explicit CDI devices:

- all-reduce: `3.85025 GB/s` on both ranks;
- distributed training: `99,920.92 samples/s`;
- both miners restored immediately after the test.

### vLLM

Official image: `vllm/vllm-openai:v0.33.0`, digest
`sha256:d825baf9ce4b1b6bfc5ecc7b79880c7e6748c65a72d697ce3d47607aafa84c6e`.

The upstream image lacks `sshd`, so the versioned derived
`coresome/vllm-cuda:phase1` adds OpenSSH only. Its local image ID was
`sha256:532ac6c770d0c5fb12333dfc3e04094e58175ddeaaa6217a829246903c06a4d0`
at validation time.

Tests:

- single RTX 4090: vLLM `0.33.0`, PyTorch `2.14.0+cu130`, generation passed;
- tensor parallel 2 on two RTX 4090: two devices, generation passed;
- read-only root survived by redirecting durable caches into `/workspace`
  and bounding framework fallback caches in tmpfs;
- cached instance provisioning remained about 8.2-8.5 seconds total after
  GPU preparation; container creation was about 0.4-0.5 seconds.

## Rootless and user namespace results

Daemon-wide `userns-remap` was not enabled because Docker documents storage
remapping and a daemon restart would disrupt the validated mining runtime.

An isolated rootless Docker 29.6 daemon was tested without touching the
production daemon:

- CDI selected one exact RTX 4090;
- charging device-node creation returned `EPERM` through the user namespace;
- AppArmor reported `rootlesskit (unconfined)`;
- I/O weight/rate controls were unavailable.

Rootless is therefore a promising future design for a dedicated customer
daemon, but not a drop-in replacement yet. Test packages and state were
removed.

## gVisor issue relationship

The RTX 4080 SUPER failure matches gVisor issue #13621's over-exposure mode:
CDI/DRA supplies scoped device nodes and `NVIDIA_VISIBLE_DEVICES=void`, native
`runc` sees only the assigned device, but bare nvproxy treats `void` as access
to all host GPUs.

This is the same security-contract failure even though Coresome tested Docker
rather than Kubernetes DRA. gVisor remains disabled and must not be selected
unless a dedicated fleet proves exact UUID/device and ioctl denial.

## GPU memory sanitization

A 4 GiB RTX 4090 marker write followed by a fresh 4 GiB uninitialized
allocation found zero marker matches. This does not prove secure erase.

NVIDIA guidance requires a supported reset or sanitization procedure before
device reassignment. Coresome did not reset GPUs while adjacent devices could
be mining. Native Docker remains unsuitable for workloads requiring verified
hardware wipe until a safe per-GPU reset workflow is qualified.

## Architecture decision

See [`CONTAINER_SECURITY.md`](CONTAINER_SECURITY.md) for the complete
comparison.

- **Hardened native Docker:** recommended for trusted/internal workloads and
  a possible controlled-commercial lower-sensitivity tier only after
  independent review and explicit owner approval.
- **gVisor/nvproxy:** rejected due measured GPU over-exposure.
- **Kata Containers:** candidate for public untrusted workloads using tested
  VFIO/mediated GPU support; requires separate hardware/IOMMU qualification.
- **QEMU/KVM VFIO:** strongest straightforward VM boundary but highest
  operational cost and incompatible with concurrent host mining on the same
  GPU.

No public-launch blocker was silently removed.

## Repository and final state

Implementation commits:

- `1bd3ab3` — native CDI hardening, image pinning, cache support, drift
  verification, security probe, and pinned vLLM derived image;
- `601e441` — bounded executable Triton tmpfs required by multi-GPU vLLM.

Final state after validation:

- 4/4 hosts `ONLINE`, agents `0.2.3`;
- 20/20 GPUs mining, 19 commercially qualified;
- 0 active instances, customer containers, or LUKS mappings;
- `zecelaexamene.ro`, VPS control plane, backup, and monitoring preserved;
- 48 automated tests pass.

## Remaining gates

1. Independent security review and explicit owner acceptance of the shared
   host kernel/NVIDIA/rootful-daemon trust boundary for any lower-sensitivity
   commercial native-Docker tier.
2. Supported GPU reset/sanitization procedure for sequential reuse.
3. Image registry authentication, signature admission, SBOM, and ongoing
   vulnerability scanning.
4. Egress proxy, per-tenant abuse detection, rate limits, centralized audit,
   and incident response.
5. Dedicated canary hardware for Kata/QEMU VFIO qualification, including
   shared-IOMMU groups and consumer-card driver/reset behavior.
6. A dedicated rootless customer daemon design if user namespaces are chosen,
   with enforced outer LSM and equivalent I/O controls.
7. Controlled kernel/Docker/NVIDIA patch cadence; Rig 2's prepared
   `6.8.0-155-generic` reboot remains pending.
