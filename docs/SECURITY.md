# Security Architecture and Phase 1 Boundaries

## Current trust boundary

Phase 1 is an internal test platform. Operators and customers are trusted not
to attack the host kernel or Docker daemon. The controls below prevent
accidental cross-instance access, unauthenticated control, secret leakage, and
double allocation. They do not make ordinary Docker containers suitable for
unrestricted public multi-tenancy.

## Control-plane protection

- Host listener: TLS 1.2+, Coresome private CA, per-host client certificate,
  certificate fingerprint mapped to one host ID.
- Enrollment: one-time random token, SHA-256 hash stored, short TTL, bound to
  host ID, invalidated on use.
- Administration listener: loopback only, bearer token from a root-only file.
- Dashboard: loopback origin, no external assets, no-store caching, content
  security policy, frame denial.
- Agent commands: outbound long poll, allocation fence token, idempotency key,
  persisted result replay.

The Phase 1 API is not published to the public internet. Tailscale protects
management reachability between the controller and rigs.

## Secret handling

The following stay outside Git with root-only permissions:

- private CA key and server key;
- admin bearer token;
- agent private keys and enrollment tokens;
- instance private SSH keys (customer-owned);
- generated container host keys;
- mining wallet/pool configuration;
- local storage key files;
- encrypted Phase 0 backups and their key.

Application environment validation rejects reserved control variables and NUL
bytes. Logs are bounded and passed through redaction before being returned by
the admin API. Reports and tests use public paths, synthetic keys, and
non-secret telemetry only.

## Instance isolation controls

Each compute container:

- receives only exact allocated NVIDIA GPU UUIDs, never `all`;
- has a read-only root filesystem;
- drops all Linux capabilities and adds only the minimum set needed for SSH;
- uses `no-new-privileges`;
- has CPU, memory, PID, shared-memory, tmpfs, and log-size limits;
- mounts a narrow read-only runtime directory, a read-only `/root`, and its
  own writable `/workspace`;
- does not receive the host Docker socket, host filesystem, host keys, mining
  configuration, or other instances' volumes;
- runs on a Docker bridge with inter-container communication disabled;
- publishes SSH only on the host Tailscale address.

The hard workspace quota is the ext4 filesystem inside that instance's LUKS2
volume. Container stdout/stderr is bounded by Docker's local log driver.

## Mining protection

The validated Phase 0 miner is kept as one container per GPU. Reservation
disables and runtime-masks only selected systemd miner units. The agent
snapshots unrelated container IDs and power limits before each lifecycle action
and fails if any change. Cleanup unmaskes released units and starts mining
independently per released UUID.

Agent-local claim inventory is reported on every heartbeat. Unknown claims
quarantine their GPUs and are not schedulable until cleanup is acknowledged.
This prevents a database restore or control-plane outage from double-allocating
a GPU that may still host a customer workload.

## Production requirements before public customers

Ordinary Docker containers share the host kernel. Public multi-tenant access
therefore requires stronger isolation, at minimum VM or microVM GPU
passthrough with one security domain per trusted tenant or instance. The
following must be implemented before public launch:

- separate public authentication, tenant identities, and fine-grained
  authorization;
- VM/microVM isolation and reviewed IOMMU/VFIO topology for that mode;
- per-tenant firewall and egress policy, including metadata and control-plane
  denial;
- customer SSH ingress through controlled gateways or isolated addresses;
- image registry authentication, immutable digests, signing, scanning, and
  admission policy;
- certificate rotation, revocation, device enrollment, and key recovery;
- rate limiting, quotas, abuse detection, and audit-log tamper protection;
- encrypted backups, restore tests, and a highly available database;
- secrets management outside host files;
- signed agent releases with rollback and staged rollout;
- monitoring/alerting for GPU Xid, row remap, PCIe, SMART/NVMe, temperature,
  disk pressure, and control-plane availability;
- secure erase/retention policy validated for the selected NVMe topology.

## Kernel and storage caution

Local encrypted volume provisioning depends on `cryptsetup`, device mapper,
and host filesystem behavior. Stress testing on kernel `6.8.0-147-generic`
triggered repeated kernel `do_shared_fault` Oopses and hung storage I/O.
Rigs 1, 3, and 4 now run `6.8.0-155-generic` with the validated NVIDIA driver.
The kernel and matching DKMS module are installed on Rig 2 and selected for
its next planned controller reboot. Kernel changes remain controlled because
they can affect NVIDIA, networking, and boot.

Rig 1 also reproduced an intermittent unusable LUKS2 header with the default
Argon2id KDF on 5 GiB preallocated images. Explicit PBKDF2 passed repeated
large-volume trials and is pinned for instance formatting.

NVIDIA CDI specifications contain device-node paths such as `/dev/nvidiaN`,
whose numbering can change between boots. A persisted `/etc/cdi` specification
therefore created swapped UUID-to-GPU mappings after reboot. The fleet now
regenerates `/var/run/cdi/nvidia.yaml` before Docker starts and verifies that
the UUID visible in every container equals the UUID requested by the workload.
See `PHASE_1_REPORT.md` for the incident evidence and remediation.
