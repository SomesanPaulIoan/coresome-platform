# Container Security Investigation

## Question and method

Phase 2A.1 asks whether the validated native Docker runtime can be hardened
enough for a controlled commercial GPU service, or whether Coresome must move
to gVisor, Kata Containers, or QEMU/KVM GPU passthrough.

The investigation used:

- public Vast.ai documentation;
- Docker Engine security, rootless, user-namespace, seccomp, AppArmor, and CDI
  documentation;
- NVIDIA Container Toolkit and CDI documentation;
- gVisor GPU/nvproxy documentation and issue #13621;
- only Coresome's four controlled rigs for live testing.

No third-party host was accessed, scanned, or tested.

## What Vast.ai publicly documents

Vast.ai's compliance page states that each workload runs in an unprivileged
Docker container with separate data, namespaces, cgroups, network, filesystem,
and process isolation. Its concepts page describes instances as almost always
Docker containers, with virtual machines as a smaller optional product.

Vast.ai's public host setup installs Docker and `nvidia-ctk`, uses a dedicated
XFS Docker filesystem with project quotas where available, requires public
port ranges, applies KYC/KYB, and recommends current kernels and NVIDIA
drivers. It separates Verified Hosts with Docker-level isolation from a Secure
Cloud tier with datacenter controls.

The public documentation does **not** establish that Vast.ai enables
daemon-wide user-namespace remapping, rootless Docker, a specific
AppArmor/seccomp policy, device-cgroup tests, GPU reset between tenants,
registry signature admission, or a particular kernel-escape security claim.
Docker isolation is a stated architecture choice, not evidence that ordinary
Docker is safe against a hostile tenant with a kernel or NVIDIA zero-day.

## Hardened native Docker profile delivered in Phase 2A.1

The Phase 2A.1 base profile created each customer container with:

- native `runc`, never privileged mode;
- explicit NVIDIA CDI devices by exact UUID:
  `--device nvidia.com/gpu=<GPU-UUID>`;
- no `--gpus=all` and no legacy NVIDIA wrapper in the workload path;
- a locally resolved `sha256:` image ID after `--pull=never`;
- a read-only root filesystem;
- private PID, mount, IPC, network, UTS, and cgroup namespaces;
- `no-new-privileges`, Docker's built-in seccomp profile, and
  `docker-default` AppArmor explicitly selected;
- all capabilities dropped, adding only:
  `CHOWN`, `DAC_OVERRIDE`, `FOWNER`, `KILL`, `SETGID`, `SETUID`,
  `SYS_CHROOT`, and `NET_BIND_SERVICE`;
- hard CPU, RAM/swap, PID, shared-memory, OOM-priority, tmpfs, and log limits;
- only the Coresome runtime mount, read-only `/root`, and the instance's own
  encrypted `/workspace`;
- the isolated `coresome-instances` bridge and scoped egress/host-input
  iptables chains;
- cache-constrained `/root/.cache`, `/root/.config`, and `/root/.triton`
  tmpfs mounts for libraries that ignore XDG paths, while large caches are
  directed into `/workspace`.

Before instance readiness, and again after start, the agent inspects the
created container and rejects drift in image ID, runtime, privileges, root
filesystem, namespaces, capabilities, security options, mounts, CPU/RAM swap,
PIDs, OOM priority, tmpfs limits, or network.

### Phase 2B.1 SSH profile v3 update

The pinned Ubuntu OpenSSH build links `libaudit.so.1`. With `CAP_AUDIT_WRITE`
removed, its post-authentication `audit_session_open()` path fails and closes
the session after PTY allocation. Adding `CAP_AUDIT_WRITE` would let customer
code write forged records into the host-global audit stream, so profile `v3`
does not restore that capability.

Instead, the agent mounts a checksum-pinned runtime shim that overrides only
`audit_open()` to return `EPROTONOSUPPORT`, which OpenSSH treats as a kernel
without audit support. The container retains the exact eight-capability
allowlist, seccomp, AppArmor, no-new-privileges, namespaces, mounts, read-only
root, and cgroup limits. The effective capability mask remains
`00000000000404eb`; bit 29 (`CAP_AUDIT_WRITE`) is absent.

The trusted entrypoint selects the pinned shim. A forced session wrapper
removes `LD_PRELOAD` before running customer shells, remote commands, or SFTP.
Reserved environment keys reject `LD_PRELOAD`, `LD_LIBRARY_PATH`, `LD_AUDIT`,
and `CORESOME_SSH_*`. OpenSSH is configured with `DisableForwarding=yes` plus
explicit TCP, stream-local, agent, X11, and tunnel denial.

Before declaring `READY` or opening billing, the agent authenticates with a
temporary ED25519 probe key, allocates a PTY, and executes a marker command
through the real SSH session path. It restores the original
`authorized_keys` bytes after the probe. A TCP accept alone is not accepted as
readiness evidence.

### Phase 2B.2 developer-runtime update

The developer-image work keeps the read-only root and the same eight
capabilities. Durable Python environments, pip/Hugging Face/PyTorch/Triton/CUDA
caches, temporary files and examples live under the encrypted, quota-limited
`/workspace`. The runtime entrypoint creates only those workspace directories
and does not make system paths writable.

Each deployment continues to have its own ED25519 SSH host key. Its public-key
SHA-256 fingerprint is returned through the authenticated control plane for
customer verification. On termination the agent shreds that private key
before deleting the exact deployment directory and destroying the LUKS key.
No host-key private material enters the workspace or commercial database.

Jupyter configuration binds to loopback and disables remote access. SSH
forwarding remains disabled. Phase 2C adds a fixed, authenticated gateway
bridge for approved private accounts; it does not publish the Jupyter port and
does not weaken the container profile. See
[`JUPYTER_ACCESS.md`](JUPYTER_ACCESS.md).

## Actual authorization and isolation results

### GPU device authorization

Tests used the CUDA Driver API UUID plus direct device-node and syscall checks;
they did not rely only on environment variables or `nvidia-smi` text.

On Rig 2, requesting one RTX 4090 returned:

- CUDA device count: 1;
- CUDA UUID: the requested UUID;
- `/dev/nvidia0` for host minor 0, plus shared control/UVM nodes;
- no `/dev/nvidia1..4` except nodes belonging to that allocation's CDI edit;
- a test container with `CAP_MKNOD` added could create and open the allocated
  NVIDIA minor, but opening generic major 240 or unallocated NVIDIA minor 1
  returned `EPERM` from the kernel device cgroup.

The RTX 4080 SUPER test on Rig 1 likewise exposed exactly one CUDA UUID.
The shared-IOMMU-group RTX 5080 pair on Rig 3 exposed exactly its two requested
UUIDs and no other GPU.

CDI currently injects same-GPU DRM and `nvidia-modeset` nodes in addition to
compute nodes. These do not expose another GPU, but they widen the NVIDIA/DRM
ioctl surface. A custom compute-only CDI generator may reduce that surface
only after CUDA, PyTorch, NCCL, vLLM, graphics compatibility, and toolkit
upgrade behavior are qualified.

### Root in the container

The in-container identity was UID 0, but:

| Check | Measured result |
| --- | --- |
| `NoNewPrivs` | true |
| seccomp | mode 2, one filter |
| AppArmor | `docker-default (enforce)` |
| effective capabilities | eight allowlisted capabilities only |
| `mknod` | `EPERM` |
| `mount` | `EPERM` |
| raw socket | `EPERM` |
| Docker socket | absent |
| agent/mining/Tailscale credential paths | absent |
| root, `/proc/sysrq-trigger`, runtime mounts | read-only |
| container PID/IPC/mount/network/UTS/cgroups | distinct namespace inodes |
| host user namespace | same inode; no user-namespace remap in this mode |

Direct reads were limited to the mounts granted to that instance. Network
tests from the root shell confirmed that host Tailscale, LAN, Docker gateway,
metadata, VPS public address, and another instance were timed out/blocked
while Internet HTTPS succeeded.

### Resource limits

- A 2 GiB container reached `memory.current == memory.max`; a 3 GiB touched
  allocation could not exceed the limit and the container remained responsive
  after the child was terminated.
- A 0.5 CPU container running four busy loops measured `49.76%` CPU.
- A 5 GiB LUKS workspace reached `ENOSPC` after writing 6 GiB. The host free
  space changed by only 16 KiB during the write; the preallocated backing
  file remained the hard quota boundary.
- PIDs, swap, tmpfs, log size, and shared-memory values were visible in the
  container cgroup or Docker configuration.

### Mining independence

Across CUDA, NCCL, vLLM, storage-fill, and security-probe tests, only the
selected GPU UUIDs were stopped. Unrelated Pearl container IDs were compared
before and after and remained identical.

## User namespaces and rootless Docker

### Daemon-wide `userns-remap`

The production daemon does not currently use `userns-remap`. Docker documents
that enabling it masks existing image/container storage and normally requires
a daemon restart. Doing this on the active mining daemon would violate the
Phase 0/1/2A availability constraints.

### Isolated rootless daemon test

A temporary rootless Docker 29.6 daemon was started on Rig 2 with separate
state, socket, data root, and CDI files while the production rootful daemon
and mining remained untouched.

Results:

- native CDI GPU injection selected exactly the requested RTX 4090 UUID;
- the daemon reported `rootless` and seccomp;
- AppArmor was `rootlesskit (unconfined)`, not enforced per container;
- `io.max`/I/O weight controls were unavailable;
- UID 0 in the container mapped through the user namespace;
- `mknod` of a char device returned `EPERM` from the user namespace;
- test only packages, daemon state, images, and sockets were removed
  afterwards.

Rootless is promising for removing daemon-root privileges and limits GPU node
forgery through the user namespace, but in this configuration it loses
AppArmor and block-I/O enforcement. It is not adopted as the fleet baseline.
A separate, dedicated rootless customer daemon could be reconsidered after
the host AppArmor/outer-profile and I/O controls are designed and tested.

## gVisor/nvproxy and issue #13621

Phase 2A tested gVisor `release-20261214.0`. The driver allowlist included our
`580.178.04` and `580.196.07`, the non-GPU runtime started, and CUDA/PyTorch
ran on RTX 4090.

On Rig 1, Docker was asked for one exact RTX 4080 SUPER UUID. Inside the
sandbox:

```text
NVIDIA_VISIBLE_DEVICES=void
CUDA device count=4
```

All four host GPUs were visible, including GPUs still mining. The runtime
registration and binaries were immediately removed without restarting Docker.

gVisor issue #13621 describes the same failure class with NVIDIA DRA/CDI:
when CDI scopes the allocation and sets `NVIDIA_VISIBLE_DEVICES=void`, bare
nvproxy exposes all host GPUs instead of honoring the injected CDI scope.
The issue also describes a second mode where a CDI wrapper prevents sandbox
creation or causes a panic.

Our failure occurred through Docker rather than Kubernetes DRA, but it has the
same observed contract violation: native `runc` honored CDI, while nvproxy
treated scoped CDI as permission to expose every GPU. Therefore nvproxy is
not qualified and remains disabled for customer scheduling.

## GPU memory sanitization

An empirical sequential-process test allocated 4 GiB on an RTX 4090, filled
it with a marker, exited, then allocated and scanned 4 GiB in a second
container. The second process found zero marker matches.

That result is useful evidence but is not a sanitization guarantee. NVIDIA's
security guidance requires a supported reset or sanitization procedure before
device reassignment; workspace/container reprovisioning alone is not proof
that VRAM, caches, and device state were cleared. A per-GPU GPU reset is not
clearly safe or independently available on every GeForce topology, especially
where devices share PCIe/IOMMU resources, so Phase 2A.1 did not perform resets
while adjacent GPUs were mining.

Until a supported, measured reset procedure is introduced, sequential
customers may be isolated by driver allocation boundaries but Coresome must
not promise secure erase of prior GPU state. This excludes workloads requiring
verified hardware sanitization.

## Image supply chain

Implemented controls:

- `--pull=never` prevents provisioning from pulling a mutable registry tag;
- after cache/pull validation, the agent resolves the local image to a
  `sha256:` ID and runs that ID;
- the container is rejected if its actual image ID differs;
- the vLLM base is pinned to the official upstream digest
  `sha256:d825baf9…`;
- `containers/vllm/Dockerfile` creates a local derived image by adding only
  OpenSSH to that pinned base.

Still required for public use:

- authenticated registry and signed image admission;
- SBOM generation and continuous vulnerability scanning;
- signature policy enforcement with revocation;
- reproducible image builds and retention/cleanup policy;
- separation between internal and customer-approved image catalogs.

## Network isolation, abuse, and monitoring

The Phase 2A egress and host-input chains remain active. The agent now records
container network and block-I/O counters in each instance metric snapshot in
addition to CPU, memory, PIDs, and encrypted disk usage.

This supports alerting and incident reconstruction, but it is not a complete
abuse-prevention service. Public deployment still requires:

- an external egress proxy with destination/DNS policy and connection limits;
- bandwidth and request-rate quotas;
- crypto-mining, malware, spam, scanning, and credential-abuse signals;
- centralized tamper-resistant logs, alert delivery, and an on-call incident
  runbook;
- host Xid/AppArmor/seccomp/audit correlation and automatic quarantine.

## Patch and compromise-containment model

Current verified fleet versions are intentionally mixed but pinned:

| Rig | Kernel | Docker | NVIDIA driver | Toolkit |
| --- | --- | --- | --- | --- |
| 1 | `6.8.0-155-generic` | `29.6.1` | `580.178.04` | `1.19.1` |
| 2 | `6.8.0-147-generic` | `29.6.0` | `580.178.04` | `1.19.1` |
| 3 | `6.8.0-155-generic` | `28.5.2` | `580.178.04` | `1.17.8` |
| 4 | `6.8.0-155-generic` | `28.5.2` | `580.196.07` | `1.20.1` |

No driver, kernel, Docker, or toolkit upgrade was performed in Phase 2A.1.
Patch management must monitor CVEs, test a canary rig, preserve NVIDIA/CDI
compatibility, and schedule a mining maintenance window. Automatic updates on
production rigs are forbidden.

Rig 2 still awaits its already-prepared `6.8.0-155-generic` controller reboot.

With hardened native Docker, compromise containment relies on host kernel,
Docker daemon, device cgroups, namespaces, seccomp, AppArmor, dropped
capabilities, and CDI. A kernel or privileged NVIDIA-driver exploit remains
inside the host trust boundary. The rootful Docker daemon is also part of that
trust boundary. This is the principal reason native Docker cannot yet be
accepted for hostile public multi-tenancy.

## Architecture comparison

| Criterion | Hardened native Docker | gVisor + nvproxy | Kata Containers | QEMU/KVM passthrough |
| --- | --- | --- | --- | --- |
| Primary boundary | namespaces/cgroups + kernel LSM/seccomp | user-space syscall sandbox | lightweight VM + guest kernel | full VM + IOMMU |
| Host kernel exposure | shared kernel/driver TCB | reduced syscall surface, NVIDIA ioctls proxied | isolated guest kernel; passthrough device driven in guest | isolated guest kernel and devices |
| Exact GPU result | measured 1/2/4 UUIDs, device cgroup `EPERM` | **failed: one UUID exposed four GPUs** | not live-tested; VFIO needed on GeForce | not live-tested; VFIO group constraints |
| CUDA/PyTorch | measured | functional, not isolatable | expected with guest NVIDIA driver; not measured | expected; not measured |
| NCCL | measured on shared-IOMMU 5080 pair | not qualified | requires VFIO/multi-GPU design and test | native VM topology; P2P depends on IOMMU/PCIe |
| vLLM | single and TP2 measured | not qualified | requires PCIe device/node and guest test | requires PCIe device/node and VM test |
| Provisioning | cached: about 8-9 s total agent provision; container create 0.4-0.5 s | not measured after isolation failure | VM boot + guest device setup; expected tens of seconds | full boot/device assignment; expected tens of seconds to minutes |
| Mining coexistence | other GPU containers uninterrupted; same GPU unavailable | unsafe until scope fixed | physical GPU must be unbound from host NVIDIA for VFIO | same; shared IOMMU group couples devices |
| Operational complexity | moderate; existing validated path | high while compatibility gaps remain | high: Kubernetes/containerd, shim, guest kernel/rootfs, VFIO | higher: host pinning, IOMMU groups, VFIO, guest drivers, networking/storage |
| Main residual risk | kernel/NVIDIA escape, no VRAM reset, rootful daemon | demonstrated cross-GPU exposure | device passthrough/IOMMU topology, guest driver, boot/operations | same plus management complexity and VM overhead |

Kata/NVIDIA documentation describes VFIO GPU passthrough and mediated vGPU.
Consumer GeForce cards are not a licensed vGPU/SR-IOV platform. The known
Rig 3 shared IOMMU group pair must be assigned as a group security domain
unless ACS/hardware topology changes. QEMU/VFIO has the same constraint, and
host mining cannot use a GPU while that device is bound to VFIO.

Those VM paths were not benchmarked live because unbinding consumer GPUs from
the validated NVIDIA production driver would interrupt mining and require a
hardware/power-cycle recovery plan. Estimates are therefore architectural,
not claimed measurements.

## Recommendation

Do not remove the public-launch blocker.

1. **Trusted/internal workloads:** retain hardened native Docker with exact
   CDI UUIDs, pinned image IDs, current runtime profile `v3` (including the
   audit shim and disabled forwarding, without `CAP_AUDIT_WRITE`), encrypted
   local storage, and continuous drift checks.
2. **Controlled commercial workloads:** native Docker is a viable low-cost
   option only after an independent security review and explicit owner
   approval accept the shared host kernel/NVIDIA trust boundary, absence of
   hardware VRAM sanitization, and rootful daemon risk. Limit it to
   non-sensitive workloads and trusted identities.
3. **gVisor/nvproxy:** rejected until exact CDI/DRA GPU isolation is fixed and
   verified by a dedicated test fleet. Never re-enable it based only on CUDA
   startup or performance.
4. **Untrusted public multi-tenancy:** remains prohibited under the owner's
   Docker-only Phase 4 decision unless an independent reviewer and the owner
   explicitly accept the shared-kernel, rootful-daemon, and NVIDIA risks
   after measured isolation and sanitization evidence. The Phase 4 work does
   not silently reintroduce a VM-backed runtime.
5. **GPU sanitization:** define and verify a supported reset flow before any
   claim of confidential sequential reuse. Otherwise state the limitation in
   product policy and prohibit sanitization-sensitive workloads.

This preserves Coresome's existing security blocker and makes native Docker
substantially harder to abuse without pretending it became a hypervisor.

## Public sources reviewed

- Vast.ai compliance: <https://vast.ai/compliance>
- Vast.ai official documentation repository:
  <https://github.com/vast-ai/docs>
- Vast.ai host setup: <https://cloud.vast.ai/host/setup/>
- Docker Engine security: <https://docs.docker.com/engine/security/>
- Docker user namespaces:
  <https://docs.docker.com/engine/security/userns-remap/>
- Docker rootless mode: <https://docs.docker.com/engine/security/rootless/>
- Docker seccomp: <https://docs.docker.com/engine/security/seccomp/>
- Docker AppArmor: <https://docs.docker.com/engine/security/apparmor/>
- NVIDIA Container Toolkit:
  <https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/>
- NVIDIA CDI support:
  <https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/cdi-support.html>
- gVisor GPU support: <https://gvisor.dev/docs/user_guide/gpu/>
- gVisor CDI/DRA scoping issue:
  <https://github.com/google/gvisor/issues/13621>
- NVIDIA device-sanitization guidance:
  <https://docs.nvidia.com/reference-architectures/secure-agent-workspace-reference-design/deployment-tiers>
