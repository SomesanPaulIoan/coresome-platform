# Coresome Threat Model

## Security objectives

1. Protect tenant files, models, credentials, processes, GPU contents, and
   billable resource ownership from other tenants.
2. Protect each rig's host OS, NVIDIA driver, Docker daemon, mining secrets,
   wallet/pool material, management keys, and unrelated mining workloads.
3. Protect control-plane allocation ownership, audit records, usage intervals,
   PKI, and encrypted backups.
4. Protect `zecelaexamene.ro`, its database, certificates, files, and service
   availability on the shared Hostinger VPS.
5. Protect image signing keys and prevent an unsigned or mutable image from
   entering an approved commercial catalog.
6. Detect outages, integrity failures, abuse, and security-policy drift outside
   the primary failure domain.

## Assets

- tenant data, code, model weights, environment variables, and SSH keys;
- encrypted local instance volumes and their generated key files;
- NVIDIA GPU state and VRAM contents across sequential allocations;
- Pearl mining wallet/pool configuration and accepted work;
- host SSH keys, Tailscale identity, agent private keys, and local claims;
- controller SQLite state, private CA, server key, admin token, and usage data;
- registry image blobs, signatures, SBOMs, scanner results, and credentials;
- image-signing private key and backup encryption/recovery keys;
- `zecelaexamene.ro` application, PostgreSQL data, uploads, TLS material, and
  Caddy/Docker configuration;
- operator accounts, Tailscale access, and incident-response records.

## Trust boundaries

```text
Internet
  |  TLS/IP-allowlist-free public website + approved browser workspace
  v
Hosting VPS
  |- zle-prod: app + private postgres + Caddy
  |    `- additive Coresome Caddy sites on IPv4:8443 and Jupyter hostname:9445
  |- isolated Coresome controller + SQLite
  |- isolated commercial service + SQLite
  `- isolated browser access gateway + SQLite
       |- Tailscale-only ingress (:9444 terminal/files, :9445 Jupyter)
       |- fixed deployment lookup + ephemeral workload SSH keys
       `- no Docker socket, host devices or administrative API authority
          ^
          | outbound agent mTLS + nonce
          |
Tailscale tailnet
  |- Rig 1: host / rootful Docker / NVIDIA / Pearl
  |- Rig 2: host / rootful Docker / NVIDIA / Pearl / private registry
  |- Rig 3: host / rootful Docker / NVIDIA / Pearl
  `- Rig 4: host / rootful Docker / NVIDIA / Pearl
          ^
          |
   customer container root
   (same host kernel and NVIDIA driver; least privilege + device cgroup)

Backups: VPS snapshot stream -> encrypted archive on Rig 2 -> recovery-key
escrow on Rig 1 and Rig 3.
Supply chain: approved image -> signed private registry -> digest-pinned host.
Alerts: Rig 2 external monitor -> local alert spool -> optional HTTPS webhook.
```

## Actors and capabilities

| Actor | Capability |
| --- | --- |
| Unauthenticated Internet user | Scans public addresses; can reach only explicitly exposed services |
| Approved tenant | Root inside one assigned container, arbitrary code, Internet on 80/443 |
| Malicious tenant | Attempts escape, GPU overreach, denial of service, abuse, data leakage |
| Malicious browser session | Forges origins, deployment/tool IDs, grants or WebSockets; attempts CSRF, cross-account access or exhaustion |
| Customer Jupyter/application code | Runs arbitrary JavaScript in a non-dashboard origin and attempts cookie, token, redirect or upstream escape |
| Compromised customer image | Runs with same container privileges and can attempt supply-chain attacks |
| Compromised rig user/operator | Host root unless contained by operational controls and audit |
| Compromised VPS | Can affect Coresome controller and potentially zle-prod through shared VPS |
| Supply-chain attacker | Attempts mutable tags, unsigned images, malicious layers, compromised tools |
| Network observer | Sees Tailscale/Internet metadata; cannot read mTLS or HTTPS payloads |
| Insider administrator | Holds or can request infrastructure access; actions must be auditable |

## Threat analysis and controls

### T1 — Tenant escapes to host kernel or NVIDIA driver

**Path:** customer root exploits a kernel, container runtime, Docker daemon, or
NVIDIA ioctl.

**Controls:** unprivileged `runc`, read-only root, no host mounts/socket,
capability allowlist, `no-new-privileges`, seccomp, AppArmor, private
namespaces, CDI, device cgroup, resource limits, patched host baselines.

**Residual:** rootful Docker, host kernel, and NVIDIA driver remain in the
trusted computing base. A kernel or privileged driver exploit can compromise
the rig and other tenants. No user-namespace remap is active. This is a
public-multi-tenancy launch blocker.

### T2 — Container reaches an unallocated GPU

**Path:** manipulate `NVIDIA_VISIBLE_DEVICES`, create device nodes, open an
existing unallocated minor, use `/dev/nvidiactl`, or exploit nvproxy scoping.

**Controls:** exact CDI device by UUID, no `--gpus=all`, Docker device cgroup,
no `CAP_MKNOD`, CUDA Driver API UUID check, `nvidia-smi` UUID verification,
unallocated-device open test.

**Residual:** `nvidiactl`, UVM, same-GPU DRM/modeset nodes are present.
nvproxy is rejected and disabled after exposing all GPUs.

### T3 — Tenant accesses host credentials, Docker, or mining data

**Path:** read host filesystem, Docker socket, agent key, Tailscale socket,
mining env/wallet, or signal host processes.

**Controls:** separate PID/mount/network namespaces, narrow read-only runtime
mount, private encrypted workspace, no host root/Docker sockets, dropped
capabilities, scoped network policy.

**Residual:** kernel/daemon compromise reverses these controls. Host operators
remain trusted for tenant plaintext.

### T4 — Lateral movement or abuse on networks

**Path:** reach Tailscale, LAN, router, metadata, VPS/control plane, another
tenant, or use arbitrary Internet ports for abuse.

**Controls:** non-ICC bridge, `CORESOME-EGRESS`, `CORESOME-HOST-INPUT`,
RFC1918/CGNAT/link-local denial, DNS embedded through Docker, only public
80/443, per-instance nftables byte-rate limits, closed public ingress.

**Residual:** HTTP/HTTPS can proxy abuse. Public launch requires an outbound
proxy/allowlist, malware/egress policy, connection limits, and external abuse
response.

### T5 — Cross-tenant file or process access

**Path:** shared mounts, process namespaces, same bridge, predictable paths, or
uncleared storage.

**Controls:** unique LUKS volume per allocation, no shared customer volumes,
private PID namespace, non-ICC bridge, secure removal, unique SSH/runtime
directories, exact container mounts.

**Residual:** physical SSD controller/underlying NVMe cells are not securely
erased between allocations. LUKS prevents ordinary filesystem access after key
destruction but not hardware-level forensic recovery.

### T6 — GPU VRAM/state leakage between sequential tenants

**Path:** next allocation observes residual VRAM, caches, or device state.

**Controls:** one tenant at a time per GPU, process termination, allocation
release check. Phase 2A.1 marker scan found zero matches.

**Residual:** marker recovery is not a hardware sanitization guarantee.
Supported NVIDIA reset/sanitization is required before reassignment. No live
reset was executed because the current rigs have no isolated canary and all
GPUs have active services. Sanitization-sensitive workloads are prohibited.

### T7 — Resource exhaustion

**Path:** CPU/memory/PID/tmpfs/disk/network exhaustion affects host, mining, or
another tenant.

**Controls:** cgroup CPU/RAM/swap/PIDs, OOM priority, tmpfs limits, read-only
root, LUKS hard capacity, bounded logs, fair-share reservations, nftables
250 Mbps upload / 1000 Mbps download defaults.

**Residual:** per-container rate limits do not guarantee fair aggregate
Internet usage under coordinated multi-tenant saturation; external shaping and
provider bandwidth accounting are required.

### T8 — Supply-chain compromise

**Path:** mutable tag, unsigned image, malicious layer, vulnerable package,
compromised build host or signing key.

**Controls:** private authenticated TLS registry, `--pull=never`, local
SHA-256 image identity, Cosign verification mode, signed SPDX SBOM, Trivy
high/critical gate, checksum-verified pinned security tools.

**Residual:** registry auth is shared admin for this phase; production needs
fine-grained publisher/reader identity, key rotation/HSM, policy admission,
and continuous rescanning of stored digests.

### T9 — Control-plane impersonation or replay

**Path:** stolen agent cert, replayed request, stale command, stale allocation
fence, admin endpoint exposure.

**Controls:** mTLS, one-time enrollment, certificate-to-host mapping, unique
nonce/timestamp, overlap-bounded rotation, revocation, loopback admin, fence
tokens, idempotency, durable PostgreSQL transactions with advisory write
serialization and append-only constraints.

**Residual:** the single PostgreSQL instance shares the VPS failure domain and
has no HA/failover; split-brain prevention still requires one controller
authority.

### T10 — VPS production collateral damage

**Path:** Coresome deployment/upgrade exhausts VPS, modifies Docker/Caddy/
firewall, or shares database/files with `zecelaexamene.ro`.

**Controls:** independent systemd service/user/dirs/DB/token/PKI, CPU/RAM
limits, no Docker dependency, loopback listeners, no reverse-proxy changes,
backup and rollback, production health monitoring.

**Residual:** shared VPS kernel, storage device, network, and host failure
domain. Coresome compromise as root on host would threaten production;
mandatory kernel isolation is outside current privileges.

### T11 — Backup loss, tampering, or key loss

**Path:** VPS or Rig 2 loss, corrupted DB, malicious backup replacement,
encryption-key loss.

**Controls:** consistent SQLite snapshot, GPG AES-256, offsite Rig 2 copy,
SHA-256, live restore drill, root-only key, RSA-4096 encrypted key escrow on
Rig 1 and Rig 3, external monitor checks age/checksum.

**Residual:** Rig 2 is single holder of backups; escrow keys allow key
recovery but not backup recovery if Rig 2 is lost. A second encrypted backup
copy off Rig 2 is still required.

### T12 — Monitoring blindness or delayed response

**Path:** monitor runs on failed VPS, alert silently lost, no human response.

**Controls:** independent Rig 2 monitor, local alert spool outside VPS,
optional authenticated HTTPS webhook, cooldown, backup/integrity checks.

**Residual:** no third-party alert destination has been configured; an
incident-response owner and escalation contact still require approval.

### T13 — Browser gateway becomes a general proxy or leaks credentials

**Path:** browser supplies a destination/command, steals a one-time grant,
replays a cookie, triggers cross-site requests or WebSockets, reads a reusable
token or compromises the gateway.

**Controls:** one-time fragment grant, exact Origin, tool/deployment-scoped
HttpOnly SameSite=Strict cookies, CSRF pair, fixed tool routes, authoritative
deployment lookup, fresh per-session ED25519 keys, exact workload host-key
verification, narrow broker/service tokens, systemd sandbox, concurrency and
rate limits, fail-closed authorization polling and connection-metadata audit.

**Residual:** the gateway is browser-facing code and needs independent review
and public load/denial-of-service qualification. The VPS is in the current
public file path; commercial scale requires a separated bulk-data path. A gateway
compromise must not grant scheduler or Docker authority, but it can expose
currently authorized workload sessions until revoked.

### T14 — Customer notebook reaches Coresome identity or another Jupyter session

**Path:** notebook JavaScript reads dashboard cookies, reuses a Jupyter token,
opens a cross-origin write/WebSocket, follows an upstream redirect or accesses
another deployment.

**Controls:** Jupyter on a separate listener/port and origin from the
dashboard; path-scoped gateway cookies; exact Jupyter Origin on writes and
WebSockets; stripping `token` from query strings and responses; token-cookie
removal; redirect confinement; container-side identity provider with a
per-deployment secret inserted only by the fixed bridge.

**Residual:** arbitrary customer Python remains trusted only inside its own
container security domain. Public launch still needs independent
origin/cookie/proxy review and stronger workload isolation.

### T15 — File transfer escapes workspace, exhausts quota or amplifies memory

**Path:** traversal, absolute path, symlink race, internal transfer-path
manipulation, cross-instance request, oversized chunk, whole-file buffering,
temporary-file quota bypass or residue from interrupted transfers.

**Controls:** forced container bridge, fd-relative operations, `O_NOFOLLOW`,
traversal and reserved-path denial, per-deployment SSH key, fixed bridge
operations, 8 MiB chunk cap, bounded readers, transfer locking, encrypted
filesystem quota for temporary and completed data, checksum verification,
atomic rename, cancellation cleanup and age-based receipt cleanup.

**Residual:** the central VPS remains a bandwidth/latency bottleneck for the
current public release. A separate authenticated data plane and external
abuse/bandwidth controls are launch requirements.

### T16 — Public Caddy ingress damages production or exposes management paths

**Path:** replace existing `zecelaexamene.ro` routes, restart the shared Caddy
container, expose admin/internal paths, use a certificate warning bypass, or
let a fixed relay become an arbitrary proxy.

**Controls:** original Caddyfile backup; marker-delimited additive block;
byte-for-byte preservation of the original prefix; syntax validation; graceful
admin-API reload; unchanged container ID/StartedAt checks; external
`zecelaexamene.ro` health monitoring; public 404 rules for admin/internal
paths; fixed systemd relay destinations; Let's Encrypt IP/hostname
certificates and short-lived renewal monitor.

**Residual:** public Caddy remains a shared production trust/failure domain
with `zle-prod`. The additive change received internal validation, not an
independent review of the full Caddy/runtime integration. Public traffic also
reaches the one-vCPU VPS file/gateway path and requires external WAF/DDoS and
data-plane work before commercial scale.

## Commercial tiers

### Coresome Compute

Proposed product: hardened native Docker on Coresome rigs or approved provider
hosts for customers/workloads that accept the shared host-kernel/NVIDIA trust
boundary.

Entry conditions:

- independent security audit completed;
- explicit owner risk acceptance for each allowed workload sensitivity;
- signed/image-verified catalog with registry ACL separation;
- managed GPU reset/sanitization decision;
- egress proxy/abuse response;
- PostgreSQL/billing migration before payment.

This tier is not enabled.

### Coresome Secure

Proposed product: VM/microVM security domain per tenant or approved group,
dedicated virtual CPUs/RAM, encrypted virtual disks, VFIO or supported
mediated GPUs, isolated virtual networking, and hardware-aware IOMMU/PCIe
placement.

Requirements:

- dedicated hardware canary, not a mining GPU in a shared production rig;
- IOMMU group and reset dependency map per GPU;
- no concurrent host mining on a VFIO-bound GPU;
- guest NVIDIA driver and CUDA/PyTorch/NCCL/vLLM qualification;
- GPU reset/sanitization before each reassignment;
- no consumer GeForce vGPU assumption;
- management/attestation and customer ingress separated from admin networks.

This tier is not implemented or enabled.

## Launch blockers

- no independent audit/owner approval for shared-kernel native Docker;
- no verified per-GPU sanitization workflow;
- no independent review/owner risk acceptance for the owner-selected
  Docker-only shared-kernel/NVIDIA boundary;
- no independent security review of the browser gateway, file bridge and
  Jupyter origin/token integration;
- no public-scale bulk-transfer data path; the control-plane VPS remains in
  the customer file path;
- no fine-grained registry identity/signing-key rotation/HSM;
- no production egress proxy and automated abuse enforcement;
- no externally configured alert destination/on-call owner;
- no independent PostgreSQL replication, automatic failover or HA-tested
  controller deployment.

These blockers must remain documented until evidence and approvals close them.

## Phase 4 addendum — Docker-only operations and reliability

The owner selected Docker as the exclusive commercial workload runtime. The
shared-kernel, rootful daemon, NVIDIA driver and VRAM-remanence threats remain
residual risks rather than a VM migration deliverable.

Phase 4 added these controls:

- **T19 — Administrator session takeover:** scrypt passwords, hashed session
  tokens, private admin origin, login rate limiting, CSRF/origin checks and
  optional RFC 6238 TOTP with replay prevention, one-time hashed recovery
  codes and a local audited break-glass reset. Residual: owner enrollment is
  still required.
- **T20 — Operator misuse or accidental fencing:** drain, maintenance, GPU
  quarantine and requalification require admin authorization, exact-ID
  confirmation, reason/evidence and audits in both services. Running
  workloads are never stopped by these controls.
- **T21 — Public SSH IPv6 limit evasion:** limits are keyed by IPv4 address or
  IPv6 `/64`, closing prefix-rotation bypass.
- **T22 — Slowloris/thread exhaustion:** commercial and control HTTP servers
  have bounded request slots, queued backlog limits, 15-second read timeouts
  and generic 500 responses.
- **T23 — Backup failure domain:** backups include all three PostgreSQL dumps
  (or SQLite fallback), config/PKI, a disposable PostgreSQL restore and live
  control start, and replicate ciphertext to Rig 4 without the decryption key.
- **T24 — Alerting blind spot:** Rig 2 external monitoring supports
  severity-filtered webhook/Telegram channels, retry, deduplication, reminders
  and recovery events; missing destinations report `ready=false`.
- **T25 — Shared-VPS saturation:** the 70-GPU PostgreSQL run preserved all
  allocation invariants and produced 70 unique claims with no duplicates.
  PostgreSQL is capped at 384 MiB RAM and 0.25 vCPU; Hostinger KVM 2 is the
  measured fallback if normal load threatens the protected educational
  services.
- **T26 — Local workspace loss:** control-plane backups do not cover customer
  local SSD files; there is no NAS or cross-host replication.
