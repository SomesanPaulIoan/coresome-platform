# Tenant Isolation Matrix

This matrix records the implemented controls and current verification. Native Docker is the selected runtime; shared-kernel isolation is not equivalent to a VM.

| Dimension | Implemented control | Required verification | Current status |
| --- | --- | --- | --- |
| Exact GPU selection | Native `nvidia.com/gpu=<UUID>` devices; local image SHA-256; remote pull disabled | CUDA device UUIDs equal the exact reservation | Verified for 20 concurrent production instances; repeat after runtime/driver change |
| GPU claims | Atomic unique database claim per UUID | Concurrent overlap and retry tests | PostgreSQL transaction and constraint tests; zero duplicate claims in fleet runs |
| Host runtime | Non-privileged `runc`; protected runtime profile v3 | Inspect privileges, runtime, image and profile; attempt drift | Enforced at create and every start/restart |
| Host kernel and NVIDIA driver | Shared TCB with pinned versions and controlled patches | Canary driver/runtime isolation and stability | Shared boundary explicitly accepted only for documented scope; not VM isolation |
| Host filesystem | Read-only root and allowlisted mounts; per-instance encrypted workspace | Inspect mounts; attempt host path and Docker socket access | Enforced and tested; host-root/driver compromise remains high impact |
| PID/IPC/UTS/mount namespaces | Private namespaces; no host namespace flags | Inspect `HostConfig` and container configuration | Enforced by host verification |
| Cgroups and capabilities | CPU/RAM/swap/PID/OOM limits; eight-capability allowlist | Inspect limits and capabilities; pressure tests | Enforced and verified live |
| LSM and privilege escalation | Built-in seccomp, `docker-default` AppArmor, no-new-privileges | Inspect and targeted syscall tests | Enforced; a kernel/runtime vulnerability remains a residual risk |
| Container network | Dedicated IPv4-only bridge; 80/443 Internet path; host/private/metadata/peer denial | Network denial and rate tests | Automated and live; edge abuse scale controls remain incomplete |
| Public SSH | Approved key, exact route, short lease, unique host key, no forwarding | Cross-account, revoked key, lifecycle and source-limit tests | Go/Python tests and 8/8 live concurrent burst |
| Browser gateway | One-time grants, scoped cookies, fixed adapters, exact origin | IDOR, CSRF, origin, replay, revocation and quota tests | Automated/live; independent ingress review remains required |
| Jupyter | Loopback in container; separate origin; path-scoped cookies; private bridge secret | Cross-origin, token, redirect and cross-account tests | Implemented and live-tested |
| File operations | Workspace root; fd-relative/no-follow; traversal/symlink rejection; streaming quota | Escape, archive, quota and concurrent-transfer tests | Automated and live File Manager/SSH checks |
| Storage encryption | Per-instance LUKS2 PBKDF2; explicit 64-byte key length; ext4 quota | Stop/Start persistence, quota, termination cleanup | Implemented and live-tested; physical remanence is not claimed |
| Model cache | Immutable revision and SHA-256; read-only mount; separate budget | Tamper, write-denial and manifest verification | Implemented; customer data never enters shared cache |
| Mining independence | One miner per GPU; conditional stop; sibling identity/power comparison | Preserve untouched IDs during 4-GPU and 20-GPU acceptance | Verified by fleet and lifecycle evidence |
| Scheduler state | PostgreSQL transactions, unique constraints, idempotency and fences | Concurrent allocation, restart and stale-state tests | 70-GPU benchmark and 20-instance production acceptance |
| Sanitization-sensitive reuse | `qualified_unsanitized` policy and per-job gate | Hardware reset/erase evidence | Not qualified; workloads remain prohibited |
| Failure domains | Local storage/mining; encrypted backup and second ciphertext copy | Controller/database/host failure and restore | Restore verified; single service host, DB and local SSD remain failure points |

The native profile prevents accidental cross-account access and common resource escapes. It does not eliminate kernel, rootful-daemon or NVIDIA-driver compromise. Workloads needing VM separation or verified hardware GPU erasure remain outside the current service.
