# Coresome Phase 4 Security Architecture

## Scope and decision

This document describes the deployed Coresome.ai architecture after the Phase
4 controls were added. The owner selected Docker as the exclusive commercial
workload runtime; KVM, QEMU, Kata Containers, and VM-backed workloads are not
part of this implementation. Residual shared-kernel and NVIDIA-driver risks
are recorded in [PHASE_4_ARCHITECTURE_DECISION.md](PHASE_4_ARCHITECTURE_DECISION.md)
and [SECURITY_RISK_REGISTER.md](SECURITY_RISK_REGISTER.md).

## Deployed components

```text
Internet
  |
  +-- HTTPS :8443 --> Caddy/relay --> 127.0.0.3:29480 commercial API/static UI
  |                                +--> 127.0.0.2:29444 control admin API (private/Tailscale only)
  |
  +-- SSH :2222 ----> coresome-public-ssh (separate unprivileged service)
  |                         | Unix socket
  |                         v
  |                   gateway broker --> commercial authorization
  |                                         |
  |                                         v
  |                                   control-plane mTLS
  |
  +-- HTTPS :9445 --> JupyterLab public hostname relay (authenticated workload)

Tailscale peer 100.119.169.43:9443
  |
  +--> Tailscale Serve --> 127.0.0.2:29443 mTLS agent API

Four GPU rigs (Rig 1-4, 20 GPUs)
  |  outbound mTLS + nonce/timestamp, never an inbound management listener
  v
coresome-agent --> exact-CDI host control --> Docker/runc/nvidia-container-toolkit
  |                                      +--> per-GPU coresome-miner@<UUID>
  |                                      +--> per-instance LUKS2 workspace
```

The VPS hosts both Coresome and the unrelated `zecelaexamene.ro` Compose
project. `zle-prod-*` is outside Coresome's blast radius. Coresome never
restarts the VPS Docker daemon, changes global firewall tables, or touches
`zle-prod` containers, volumes, networks, or configuration.

## Trust boundaries

| Boundary | Components | Authentication / authorization | Main controls |
|---|---|---|---|
| Public browser | Caddy/relay, static assets, public commercial API | Invitation-only accounts; scrypt passwords; HttpOnly `SameSite=Strict` sessions; CSRF cookie/header binding; optional admin TOTP | CSP, origin checks, bounded request concurrency, 15 s request timeout, login rate limiting, public admin routes return 404 |
| Public SSH | `coresome-public-ssh` on `:2222` | Account-owned deployment key, route lookup through broker, short-lived authorization lease | No password/KBI auth; no forwarding; IPv4 and IPv6 `/64` connection/auth limits; route and lease revocation |
| Commercial service | `commercial.service` on `127.0.0.3:29480` | Customer session or narrow `commercial` service token for control plane | Separate user, SQLite DB, systemd sandbox, no Docker socket, no admin token, server-side ownership checks |
| Gateway services | Browser workspace and public SSH broker | One-time connect codes, deployment-scoped cookies, short-lived access grants | Separate user/DB/network, no Docker/host devices, no raw destination routing, fixed tool adapters |
| Control plane | `coresome-control-plane.service` on `127.0.0.2:29443/29444` | Agent mTLS certificates; distinct admin/commercial/gateway/model-cache bearers | Single scheduler authority, nonce/timestamp replay protection, least-privilege routes, audited operator fencing |
| Host agent | `coresome-agent.service` on each rig | Per-host mTLS certificate and replay headers | Typed command allowlist; no arbitrary shell; exact CDI UUIDs; post-create drift inspection |
| Customer workload | Native Docker `runc` container | Customer access through controlled SSH/browser tools | Non-privileged; eight-capability allowlist; seccomp builtin; `docker-default` AppArmor; no-new-privileges; read-only root; private namespaces; CPU/RAM/swap/PID/I/O/log/tmpfs limits; encrypted `/workspace` |
| Storage | LUKS2 mapper and host-local filesystem | Root-owned key files, backend-managed unlock | Per-instance encryption, hard quota, storage-only access without GPU, removal on permanent termination; no workspace mount on VPS |
| Model cache | Host-local read-only cache | Root-managed manifest verification | Public artifacts only, immutable revisions, checksum/SHA-256 verification, read-only bind mounts; customer data cannot enter cache |
| Registry | Private Tailscale/loopback TLS registry | Registry credentials outside Git | Digest/signature/SBOM admission; deletion disabled; no public exposure |
| Mining | One `coresome-miner@<UUID>` and one container per GPU | Host systemd/root | Exact UUID mapping; runtime mask while reserved; unrelated container IDs remain unchanged |

## Privileged components and least privilege

The host agent, Docker daemon, NVIDIA runtime/driver, LUKS mapper, and systemd
are host-privileged. The control plane, commercial service, gateway, public
SSH service, and monitors use separate systemd users, `NoNewPrivileges`,
read-only system views, bounded resources, and minimal writable paths.
Administrative browser actions call typed endpoints; there is no unrestricted
remote shell or arbitrary command API.

The control plane is the single scheduler authority. Agents send outbound mTLS
heartbeats, commands are state-machine transitions with fencing tokens, and
uncertain local claims are quarantined rather than advertised. Host drain and
GPU quarantine affect future allocations and never stop a running workload.

## Authentication and session controls

- Customer passwords use scrypt with a per-password salt; only token hashes
  are stored for sessions, invitations, resets, and verification.
- Session cookies are HttpOnly and SameSite=Strict; authenticated mutations
  require a bound CSRF cookie/header pair and valid origin.
- Administrator TOTP uses RFC 6238 SHA-1/6 digits/30 seconds, a 160-bit random
  secret, ±1-step tolerance, step replay prevention, and ten one-time recovery
  codes stored as hashes. Enrollment is two-phase and preserves existing
  access until a valid code confirms it; confirmation revokes old sessions.
- The owner account is not force-enrolled because the owner must enroll the
  authenticator secret. This preserves access while leaving owner MFA
  enrollment as an explicit operational action.

## Network and storage boundaries

Customer containers use a dedicated IPv4-only bridge. IPv6 is rejected on
that bridge so it cannot bypass IPv4 policy. The forward chain permits
established replies and TCP/UDP 80/443 to Internet destinations after
blocking loopback, RFC1918, CGNAT/Tailscale, link-local metadata, multicast,
and reserved ranges. The host-input chain allows established replies and
drops new container-to-host traffic. Per-allocation nftables tables enforce
upload/download rates and are removed on release.

Workspaces are LUKS2/ext4 images on the owning rig, formatted with explicit
PBKDF2 and a 64-byte ASCII-hex key file. Destruction removes the mapper and
encrypted backing file. That is cryptographic erasure of the volume key and
local mapping, not proof of physical SSD media sanitization; SSD wear-leveling
and controller caches remain outside that guarantee.

## Evidence map

- Container profile and drift checks: `coresome/workloads.py`, `docs/CONTAINER_SECURITY.md`.
- Network chains: `coresome/network_policy.py`, `docs/NETWORK_SECURITY.md`.
- Public SSH isolation: `public_ssh/`, `gateway/public_ssh.py`, `docs/PUBLIC_SSH_SECURITY.md`.
- Storage and cache: `coresome/storage.py`, `coresome/model_cache.py`, `docs/STORAGE_LIFECYCLE.md`, `docs/MODEL_CACHE_DESIGN.md`.
- Backup and recovery: `scripts/phase2a/`, `docs/BACKUP_AND_DISASTER_RECOVERY.md`.
- Monitoring and alerts: `scripts/phase2a/monitor-control-plane.py`, `scripts/phase2a2/external-monitor.py`, `docs/MONITORING_AND_ALERTING.md`.
- Operations controls: `migrations/017_phase4_operations_state.sql`, `docs/PHASE_4_REPORT.md`.
- Migration and load evidence: `docs/POSTGRESQL_MIGRATION.md`, `docs/CAPACITY_AND_LOAD_TESTING.md`.

## Unresolved security gates

The architecture is not approved for unrestricted hostile multi-tenancy or
real payments. Open gates include independent review and owner risk
acceptance for Docker-only isolation; measured safe GPU reset/sanitization;
owner MFA enrollment; PostgreSQL cutover and independent controller failover;
configured external paging; an approved high-bandwidth model/data ingress;
and completion of the external reviewer's launch checklist.
