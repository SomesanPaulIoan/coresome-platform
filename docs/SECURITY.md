# Security Architecture and Phase 1 Boundaries

## Phase 2A superseding controls

The Phase 1 deployment-address paragraphs below are historical. Current
production controls are:

- exactly one controller on the Hostinger VPS; Rig 2's controller is stopped;
- mTLS host API bound to `127.0.0.2:29443`, exposed only as
  `100.119.169.43:9443` through Tailscale Serve;
- bearer admin API bound to `127.0.0.2:29444` and absent from Serve/public
  listeners;
- per-request 128-bit nonce and bounded timestamp replay protection;
- agent-initiated certificate rotation with bounded old-certificate overlap
  and administrative revocation/fencing;
- systemd isolation with an unprivileged user, no capabilities, strict
  filesystem protections, and 45%/768 MiB resource limits;
- separate `/opt/coresome`, `/etc/coresome`, `/var/lib/coresome`, PKI, token,
  service, logs, and backup procedure from `zecelaexamene.ro`;
- scoped customer egress and host-input chains that deny private management
  networks, host services, metadata, and cross-instance traffic;
- encrypted offsite backups on Rig 2 with checksum, SQLite integrity, and a
  live isolated restore drill;
- minute-level monitoring of VPS resources, controller/DB, agents, GPU
  inventory, backup freshness, and `zecelaexamene.ro` availability.

The VPS production Compose project `zle-prod` and its files/database/
certificates are outside the Coresome change scope. Coresome never runs global
Docker prune, restarts the VPS Docker daemon, replaces firewall tables, or
modifies DNS/TLS/reverse-proxy configuration.

### Phase 2A.1 native-container hardening

The Phase 2A.1 native-Docker profile was tested on root-in-container
workloads and remains the accepted runtime only for trusted/internal tests.
It uses explicit CDI UUID devices, a pinned local SHA-256 image ID, native
`runc`, read-only root, private namespaces, eight minimal capabilities,
`no-new-privileges`, built-in seccomp, enforcing AppArmor, hard cgroup/tmpfs
limits, bounded logs, scoped egress, and encrypted local storage.

The agent inspects every profile-v3 container after creation and start and
rejects drift. The CUDA Driver API and device-cgroup probes showed exact
requested GPU access; generic and unallocated device opens returned `EPERM`.
Root in the container could not see host processes, credentials, Docker
socket, Tailscale management, residential LAN, metadata, or another tenant.

This does not establish a public multi-tenant boundary. Rootful Docker and
every native container share the host kernel, NVIDIA driver, and Docker daemon
trust boundary. Rootless and daemon-wide user-namespace remapping were not
adopted: an isolated rootless test passed exact CDI GPU selection but reported
`rootlesskit (unconfined)` and lacked I/O controls; daemon-wide remap would
mask production Docker state and require a restart.

GPU memory marker tests do not establish sanitization. A supported reset or
device sanitization procedure is still required before claiming secure reuse
between customers. The full investigation and measured results are in
[`CONTAINER_SECURITY.md`](CONTAINER_SECURITY.md) and
[`PHASE_2A_1_REPORT.md`](PHASE_2A_1_REPORT.md).

### Phase 2A.2 additional controls

Phase 2A.2 added:

- CPU/RAM/network/block-I/O cumulative metrics and durable central
  `abuse_signal` events with cooldown;
- nftables per-instance upload/download byte-rate token buckets;
- public egress restricted to 80/443, with Docker DNS as the only resolver;
- authenticated TLS registry on Rig 2 Tailscale only, with tag deletion
  disabled;
- pinned Cosign/Syft/Trivy tools, digest signing, signed SPDX attestation,
  HIGH/CRITICAL scan gate, and agent signature/SBOM verification mode;
- RSA-4096 encrypted escrow of the backup key on Rig 1 and Rig 3;
- an independent Rig 2 monitor for controller mTLS, production site, and
  encrypted backup integrity, with external HTTPS webhook support.

The image publication gate never suppresses findings globally. For an Ubuntu
or Debian compiler image, Trivy maps kernel implementation advisories onto
the header-only `linux-libc-dev` package. `tools/image_vulnerability_policy.py`
may classify those specific unfixed findings as not affected only after
upgrading every fixable package and proving from the final image that the
package contains no ELF/executable, kernel image, kernel module, symlink, or
file outside its documented include and documentation paths. Every other
HIGH/CRITICAL finding still blocks publication, and the raw scan and
assessment are retained as signed-publication artifacts.

Phase 2B.2's four commercial catalog images now use signed registry manifest
digests and signed SPDX attestations. The scheduler requires the immutable
manifest and a per-host local Docker ID; the agent verifies both before
provisioning. Publication scans are serialized to avoid shared Trivy-cache
contention, and customer containers set `USE_HUB_KERNELS=NO` so model loading
cannot fetch unreviewed kernel packages at runtime.

RTX 5080 distributed qualification also records `require_same_numa=1` on Rigs
3 and 4. This is a measured safety constraint: cross-NUMA NCCL failed in the
NVIDIA driver on both the current and legacy images. It is enforced by the
catalog, scheduler and agent rather than left to customer configuration.

Read-only reset assessment found FLR advertised on all 20 GPUs, but no live
reset was executed without an isolated canary. A shared-IOMMU pair and bus
reset dependencies remain. GPU memory sanitization is therefore still open
and no marker-scan result is accepted as proof of sanitization.

The private registry currently has authenticated shared users but not
separate read/publish ACLs, and webhook delivery has no configured external
provider credential. Those limitations and the remaining launch blockers are
listed in [`PHASE_2A_2_REPORT.md`](PHASE_2A_2_REPORT.md).

### Phase 2C browser workspace controls

Phase 2C adds browser access only for explicitly approved accounts on the
private tailnet. It does not approve public access and does not complete the
independent review of shared-kernel native Docker.

The browser gateway is a third isolated VPS service:

- `coresome-gateway` has its own service user, systemd sandbox, release
  directory, SQLite database, TLS private key and loopback listeners;
- it has no scheduler ownership, Docker socket, host device, administrative
  token or unrestricted control-plane API access;
- its commercial and control-plane bearer tokens are distinct, narrowly
  scoped and stored only in service-readable files;
- Tailscale Serve publishes only the two private TCP mappings (`9444` and
  `9445`) and preserves the existing `8443` and `9443` mappings;
- the gateway uses a publicly trusted Tailscale-issued certificate; browsers
  are not told to bypass certificate validation.

Browser authorization is layered:

1. the commercial service checks the approved/verified account, live login
   session, deployment ownership, `READY` lifecycle state, scheduler state and
   template capability;
2. it creates a random one-time grant whose code is carried only in a URL
   fragment;
3. the gateway consumes the grant once against the exact Origin and creates
   HttpOnly, Secure, SameSite=Strict deployment/tool-scoped cookies plus a
   bound CSRF token;
4. every request or stream revalidates the commercial authorization record,
   with a cache of no more than one second and fail-closed behavior;
5. the gateway asks a narrow control-plane broker for a fresh ephemeral SSH
   key for one deployment/tool;
6. the host agent installs the public half only while that deployment is
   READY, with source-IP and expiry restrictions, and removes it on revocation.

The gateway never uses a host administrative private key or a universal
workload key. It derives the destination entirely from the authoritative
deployment, verifies the deployment's unique Ed25519 host key with
`StrictHostKeyChecking=yes`, and uses the existing private Tailscale path.
Terminal, files and Jupyter are fixed tool kinds rather than arbitrary proxy
destinations.

WebSocket and terminal controls include exact Origin validation, masked-frame
and version checks, a 64 KiB frame cap, per-account/per-deployment WebSocket
quotas, bounded upload/HTTP concurrency, PTY backpressure and a 4 MiB client
rendering budget. Terminal input/output is not recorded. Audit records contain
connection and authorization metadata rather than customer terminal or file
content.

File Manager runs through a fixed forced command inside the workload. The
container helper is rooted at `/workspace`, opens every component relative to
a directory descriptor with `O_NOFOLLOW`, rejects traversal/symlinks and
reserves `.coresome-transfers` from browser operations. Uploads are streamed
in at most 8 MiB chunks into the quota-controlled encrypted filesystem,
resumable by verified offset, SHA-256 checked and atomically renamed. The VPS
does not mount customer volumes or keep a permanent customer staging area.

JupyterLab remains loopback-only on port 8888 inside the workload. A
per-deployment token file supplies a container-side identity provider; the
fixed container bridge inserts the token header only after gateway
authorization. The reusable token is never sent to the browser, placed in a
URL or logged. Jupyter uses a separate origin/port and path-scoped cookies so
customer notebooks cannot read dashboard cookies, administrative endpoints or
another deployment's Jupyter session.

Logout, suspension, Stop, Restart and Terminate revoke browser sessions and
close active WebSockets/transfers. Push revocation is backed by polling;
gateway authorization-service failure is treated as inactive rather than
allowing an existing session to continue.

The file path traverses the VPS gateway and is not approved as the public
commercial bulk-transfer data plane. See
[`ACCESS_GATEWAY.md`](ACCESS_GATEWAY.md),
[`PHASE_2C_REPORT.md`](PHASE_2C_REPORT.md) and
[`PUBLIC_LAUNCH_CHECKLIST.md`](PUBLIC_LAUNCH_CHECKLIST.md).

### Phase 2C.1 public website controls

The owner authorized public publication of the website and approved-account
browser workspace at `https://31.97.46.227:8443`, with a separate JupyterLab
origin at `https://srv1988733.hstgr.cloud:9445`. No client Tailscale, VPN,
allowlist or additional access gate is required. Registration remains
invitation-only and compute access remains approval-gated.

The existing `zle-prod` Caddy process terminates trusted public TLS. Its
configuration received only a marker-delimited appended block; the original
`zecelaexamene.ro` routes were backed up and preserved byte-for-byte. Changes
are syntax-validated, applied with `caddy reload`, checked for unchanged
container identity and `zecelaexamene.ro` HTTP 200, and can be restored with
the checked-in rollback script without restarting the container.

Fixed `systemd-socket-proxyd` relays expose only 8443 and 9445 publicly and
connect the Docker bridge to the loopback commercial/gateway services. They
accept no destination from the browser. Public Caddy returns 404 for admin and
internal paths; controller, agent, database, Docker and Caddy admin listeners
remain private.

The dashboard/IP certificate has an IP SAN for `31.97.46.227`; Jupyter uses
the canonical Hostinger hostname over both IPv4 and IPv6. Different ports on
the same IP were explicitly rejected as insufficient cookie isolation. Both
certificates use the Let's Encrypt short-lived profile and are automatically
renewed by Caddy. A five-minute monitor checks expiry, both public endpoints,
IPv4/IPv6 Jupyter reachability and `zecelaexamene.ro`.

This public website release does not approve hostile public multi-tenancy,
real payments or public registration. Phase 3D adds an explicitly scoped
public conventional SSH ingress for approved account keys and owned READY
instances; it is documented in [`PUBLIC_SSH_SECURITY.md`](PUBLIC_SSH_SECURITY.md)
and does not weaken the browser gateway or expose host/private-network
services. The shared-kernel/NVIDIA TCB, sanitization, independent security
review, public-scale data path, WAF/DDoS/abuse controls
and remaining operating-company blockers remain open.

### Workload isolation decision

Native Docker remains for trusted internal testing only. The gVisor
`release-20261214.0` / nvproxy RTX 4080 SUPER canary requested one exact UUID
but exposed all four host GPUs to CUDA. The runtime was removed from the
candidate configuration and is not schedulable.

The owner selected Docker as the exclusive commercial runtime for Phase 4.
Public hostile multi-tenancy therefore remains blocked unless an independent
review and explicit owner risk acceptance accept the shared kernel, rootful
Docker, and NVIDIA driver trust boundary after measured isolation and
sanitization evidence. The coding agent cannot approve that boundary itself.

The full decisions and acceptance evidence are in
`TENANT_ISOLATION.md`, `NETWORK_ARCHITECTURE.md`,
`BACKUP_AND_RECOVERY.md`, `RUNTIME_BENCHMARKS.md`, and
`PHASE_2A_REPORT.md`.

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

## Phase 2B.1 SSH security controls

Ubuntu OpenSSH in the pinned workload image links Linux audit support and
aborts session setup when `CAP_AUDIT_WRITE` is unavailable. Customer
containers do not receive that capability, because it permits writing forged
records to the host-global kernel audit stream.

Runtime profile `v3` adds a checksum-pinned compatibility shim that makes only
`audit_open()` return `EPROTONOSUPPORT`. The original eight-capability
allowlist, built-in seccomp, `docker-default` AppArmor,
`no-new-privileges`, read-only root, private namespaces, mount restrictions,
and cgroup limits are unchanged. The trusted entrypoint selects the shim; the
forced session wrapper removes loader variables before customer code runs.

Customer SSH forwarding is disabled at the server (`DisableForwarding=yes`
plus explicit TCP, stream-local, agent, X11, and tunnel denials). This prevents
using SSH to bypass the container egress/host-input policy or create a listener
through the rig. Shell, remote command, SCP, and SFTP remain usable.

Readiness requires the agent to authenticate with a temporary probe key,
allocate a PTY, execute a bounded marker command, and restore the exact
customer `authorized_keys`. A TCP port accept alone cannot mark an instance
`READY` or start billable usage.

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

Ordinary Docker containers share the host kernel. The owner selected Docker as
the exclusive commercial runtime, so public multi-tenant access requires an
independent review of that shared-kernel/rootful-daemon/NVIDIA boundary and
explicit risk acceptance. The following must be implemented before public
launch:

- separate public authentication, tenant identities, and fine-grained
  authorization;
- measured exact-GPU, capability, filesystem, namespace, and network denial
  evidence for the Docker-only runtime;
- per-tenant firewall and egress policy, including metadata and control-plane
  denial;
- customer SSH ingress through controlled gateways or isolated addresses;
- independent review and public capacity design for the browser/file/Jupyter
  ingress, including a data path that does not make the control VPS the
  permanent bulk-transfer bottleneck;
- image registry authentication, immutable digests, signing, scanning, and
  admission policy;
- certificate rotation, revocation, device enrollment, and key recovery;
- rate limiting, quotas, abuse detection, and audit-log tamper protection;
- encrypted cross-site backups, restore drills, and a highly available
  PostgreSQL database with independent failover;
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

## Phase 3A support and timestamp security

Support tickets are isolated in the commercial database. Customer reads,
replies, closes, and instance associations are authorized against the session
owner on the server. Cross-account ticket and deployment requests return 404.
Administrator support endpoints remain under the Caddy-denied `/api/v1/admin*`
namespace and require the administrator role on the private route.

Message bodies are stored as bounded text and rendered only as React text.
Content limits, per-account rate limits, and rejection of obvious private-key
blocks reduce abuse and accidental secret submission. Audit events record
metadata rather than message bodies.

API timestamps are normalized before display: SQLite Unix seconds, legacy Unix
milliseconds, ISO strings with offsets, null, and invalid values are handled
explicitly in UTC. This fixes historical security events that had rendered as
January 1970.

## Phase 3B application workspace security

Coresome Apps does not expose ComfyUI, Ollama, Open WebUI or another
application listener on a rig interface. The only browser route is the
existing authenticated gateway origin and deployment path. The commercial
service validates account ownership, `READY` state, template capability and a
server-derived application kind before issuing a one-time grant; the gateway
rechecks authorization during HTTP streaming and WebSockets.

The application bridge strips gateway cookies, authorization headers,
referers and internal headers and connects only to the fixed loopback API on
`127.0.0.1:8899`. That API accepts only reviewed model IDs, bounded prompts,
image uploads, dimensions, steps and output paths. It never accepts a remote
URL, host path, command or arbitrary proxy destination. ComfyUI starts with
all third-party custom, partner and external API nodes disabled. Ollama binds
to container loopback and is reached through the fixed API or the same
isolated workspace. Neither service weakens the existing container profile,
capabilities, seccomp/AppArmor settings, read-only root, namespace policy,
egress restrictions or mining isolation.

Model artifacts are pinned by repository revision, exact byte length and
SHA-256 in the image-side application server. Interrupted downloads resume
only when the server confirms the exact range; mismatched ranges restart the
file, and final content is checksum-verified before it enters the model
directory. Models, inputs, outputs and partial files all remain in `/workspace`
under the existing filesystem quota. The VPS never stages customer application
data.

Revoking logout, suspension, Stop, Restart, failed health or termination
invalidates the deployment-scoped browser session. Opening or reconnecting an
application does not call the reservation API and creates no additional GPU,
storage or billing claim.

Creative-app file transfer extends the existing workspace bridge rather than
inventing a second file service. The gateway permits only
`/ComfyUI/input` and `/ComfyUI/output` paths, rejects traversal, reserved
transfer paths and unnormalized names, sanitizes upload filenames, and keeps
chunk requests bounded. Downloads stream 64 KiB chunks and ZIP archives use
session-bound, single-use tokens; they never buffer a whole file or archive
in VPS memory. Cancellation and revocation close the active subprocess and
both the application and file transport leases.
