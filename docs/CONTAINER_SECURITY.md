# Container Security

## Decision

Coresome uses native Linux Docker containers as the selected commercial workload runtime for a documented approved-account scope. Exact NVIDIA CDI allocation, a hardened runtime profile, database ownership checks and host network policy prevent accidental cross-account access and duplicate device use.

The runtime is not a virtual-machine boundary. The host kernel, rootful Docker daemon, NVIDIA driver and available GPU firmware remain shared trust anchors. This limitation is material and is not removed by container hardening.

## Runtime profile v3

Each customer container uses:

- a non-privileged `runc` runtime;
- an immutable local `sha256:` image identity with remote pulls disabled;
- explicit native CDI names for the exact reserved GPU UUIDs;
- read-only root, `/etc`, `/root` and platform runtime paths;
- Linux PID, IPC, mount, UTS and cgroup namespaces;
- a dedicated IPv4-only bridge without inter-container communication;
- only `CHOWN`, `DAC_OVERRIDE`, `FOWNER`, `KILL`, `SETGID`, `SETUID`, `SYS_CHROOT` and `NET_BIND_SERVICE`;
- Docker's built-in seccomp profile;
- `docker-default` AppArmor;
- `no-new-privileges`;
- CPU, RAM, swap, PID, tmpfs, log and OOM controls;
- no Docker socket, host filesystem, management credential or unallocated device.

Durable writes belong under encrypted `/workspace`. Framework fallback caches use hard-bounded tmpfs only where qualified. The OpenSSH audit compatibility layer is checksum-pinned, removes loader variables before customer execution and disables forwarding.

The host inspects the container after creation and before readiness or restart. A mismatch blocks the lifecycle transition.

## Verified authorization

Measured tests and live acceptance cover:

- exact single UUID in CUDA and the container device set;
- multi-GPU same-host allocations;
- an unrequested GPU not appearing in the container;
- absence of `SYS_ADMIN`, `MKNOD`, `SYS_PTRACE` and host-network capabilities;
- baseline seccomp, AppArmor and no-new-privileges;
- read-only root and mount allowlist;
- cgroup limits and hard workspace quota;
- network denial for loopback, private networks, private overlay, metadata, host services and peer instances;
- independent per-GPU mining transition;
- cross-account API/file denial.

The 2026-12-25 acceptance checked the profile and exact CDI exposure in 20 concurrent production instances.

## Storage and filesystem

A separate LUKS2 volume is prepared with the validated PBKDF2 path and explicit 64-byte ASCII-hex key length. The ext4 filesystem provides the hard quota. The key stays under host storage control and is removed during permanent termination.

File Manager and forced commands are rooted at `/workspace` with fd-relative, no-follow behavior. Traversal, symlink escapes and reserved transfer paths are rejected. Customer files never require staging on the control service host.

## Network policy

Customer bridges are IPv4-only. Host-forward and host-input chains block private, metadata, loopback, multicast, private-overlay, host and peer destinations. Per-instance rate tables are added and removed with the instance. Containers do not receive a host-network route or the Docker socket.

## Alternatives evaluated

### gVisor/nvproxy

A canary requested one exact RTX 4080 SUPER UUID but exposed all host GPUs to CUDA. The failure matches known CDI/GPU over-exposure behavior and violates the exact-allocation invariant. nvproxy is not schedulable.

### Rootless Docker

An isolated rootless test preserved GPU selection but exposed `rootlesskit` as unconfined and lacked equivalent block-I/O controls. It is not the fleet baseline. Any future rootless daemon would need a separate mining and recovery design.

### User-namespace remapping

Daemon-wide remapping was not adopted because the fleet hosts mining and multiple operational components and the material security benefit did not cover the shared NVIDIA driver boundary. Capability, LSM and namespace controls are enforced per container instead.

## GPU sanitization boundary

A container stop or delete does not prove that stale VRAM was erased. Memory-marker scans are not sanitization evidence. All 20 GPUs remain `qualified_unsanitized` and workloads requiring verified hardware erase are prohibited.

Reset or driver-unload experiments on production mining hosts are prohibited. Isolated canary work remains insufficient for a product claim until a supported lifecycle preserves adjacent workloads and proves hardware semantics.

## Patch and compromise model

Kernels, Docker, NVIDIA drivers, firmware and the Container Toolkit are pinned production assets. Updates require canary qualification, remote-console verification and an ordered maintenance plan. A host/runtime/driver compromise is contained by revoking the affected host credential, fencing its allocations and removing it from scheduling; it is not represented as prevented by container configuration.

## Evidence

- [Tenant isolation matrix](TENANT_ISOLATION_MATRIX.md)
- [GPU sanitization evidence](GPU_SANITIZATION_EVIDENCE.md)
- [Security audit package](SECURITY_AUDIT_PACKAGE.md)
- [Phase 14 acceptance](PHASE_14_FINAL_PRODUCTION_ACCEPTANCE.md)
- Historical runtime investigation: [PHASE_2A_1_REPORT.md](PHASE_2A_1_REPORT.md)
