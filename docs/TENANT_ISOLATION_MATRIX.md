# Tenant Isolation Matrix

The matrix records implemented and measured controls. Docker is the
owner-selected runtime; shared-kernel isolation is not equivalent to a VM.
See `PHASE_4_ARCHITECTURE_DECISION.md` for the boundary decision.

| Isolation dimension | Native Docker implementation | Required verification | Current result / residual risk |
|---|---|---|---|
| GPU selection | `--device nvidia.com/gpu=<UUID>` per requested GPU; local image SHA-256; `--pull=never` | CUDA UUID query must equal exact allocation set; unallocated device access denied | Phase 2A/3 and live qualification cover RTX 4080/4080 SUPER/4090/5080; exact checks remain mandatory. |
| GPU device cgroup | NVIDIA CDI injection, no `--privileged`, no host `/dev` mounts | Attempt `mknod`, raw device open, and another GPU | Denied in isolated tests; repeat after runtime changes. |
| Host kernel/runtime | Linux namespaces + runc, seccomp builtin, AppArmor `docker-default`, no-new-privileges | Attempt mount, ptrace, keyctl, bpf, unshare, raw sockets, namespace escape | Capability/syscall layers passed targeted tests; kernel/runtime escape is not eliminated. |
| Host filesystem | Read-only root; only runtime, read-only `/root`, encrypted `/workspace`, approved cache binds | Attempt host path read, Docker socket access, unexpected mount | Mount allowlist and post-create inspection reject drift. Docker daemon remains host TCB. |
| Host PID/IPC/UTS | Private PID/IPC/cgroup/UTS; no host namespace flags | Inspect `HostConfig`; attempt host process visibility | Enforced at create and verified by `_verify_container_security`. |
| Capabilities | Drop all; add only CHOWN, DAC_OVERRIDE, FOWNER, KILL, SETGID, SETUID, SYS_CHROOT, NET_BIND_SERVICE | Inspect capability set; test host-control syscalls | Exact allowlist enforced; `SYS_ADMIN`, `MKNOD`, `PTRACE`, `NET_ADMIN`, `NET_RAW` absent. |
| CPU/RAM/swap/PID | vCPU, hard memory/swap, PIDs 512, OOM priority 500, nofile limit | Pressure tests near limits; inspect cgroups | Enforced in Docker arguments and post-create verification. |
| Temporary/writable storage | Read-only root; bounded tmpfs; encrypted `/workspace` with hard quota | Fill workspace/tmpfs; verify host free-space movement and ENOSPC | Existing 6 GiB write into 5 GiB workspace failed with host movement ~16 KiB. |
| Network | Dedicated IPv4-only bridge; private/metadata deny; host-input drop; 80/443 allow | Test loopback, RFC1918, Tailscale/CGNAT, metadata, gateway, cross-instance, unsupported ports, IPv6 | Phase 2A live tests; IPv6 on customer bridge explicitly rejected. |
| Public SSH | Gateway checks account-owned deployment key/route, short lease, no forwarding, revocation polling | Two-account, stale route, revoked key/session, stop/restart/terminate, gateway restart | Go tests/vet and Python public SSH tests; live evidence in `docs/evidence/phase3d-public-ssh*`. |
| Browser workspace | Deployment/tool origin-scoped one-time codes/cookies; fixed server adapters | Cross-account IDOR, stale grant, logout/stop/restart revocation, traversal, symlink | Phase 2C/3 tests and live evidence; browser never supplies upstream destination. |
| File Manager | Forced command rooted at `/workspace`; fd-relative/no-follow; transfer path denied | Traversal, symlink, quota, concurrent transfer, termination cleanup | Gateway/workspace bridge controls; hard quota enforced by filesystem. |
| Model cache | Host-local immutable revisions; read-only mount; checksum verification | Tamper/drift and customer-write attempts | Read-only bind mount and verifier; customer workspace cannot write cache. |
| Storage encryption | Per-instance LUKS2, explicit PBKDF2, 64-byte ASCII-hex key file | Quota, stop/start persistence, termination mapping removal | Implemented; physical SSD remanence is not guaranteed. |
| Scheduler state | Atomic transaction reserves exact GPU UUIDs, CPU/RAM/storage/port | Concurrent overlap, duplicate idempotency, stale heartbeat, restart | 251 automated tests and 70-GPU synthetic load passed; SQLite serializes writes. |
| Resource reassignment | Runtime mask per `coresome-miner@<UUID>`; independent mining recovery | Preserve unrelated container IDs and return released GPU to mining | Required invariant; final live tests must show 20/20 mining and unchanged IDs. |
| Sanitization-sensitive reuse | `qualified_unsanitized` by default; `require_gpu_sanitization` gate | Hardware reset/erase evidence per family | **Not qualified.** All GPUs remain non-sanitization-verified. |
| Failure domains | Workspace/mining local to rig; control plane separate | Controller loss, agent loss, host loss drills | Fencing works; single VPS/DB and local SSD remain single points of failure. |

Native Docker provides strong accidental-isolation and least-privilege controls
for the approved/internal platform. A public tier that accepts shared kernel,
rootful daemon, and NVIDIA driver risk requires independent review and owner
acceptance recorded in `PUBLIC_LAUNCH_CHECKLIST.md` and
`SECURITY_AUDIT_PACKAGE.md`.
