# Coresome Security Controls and Boundaries

The repository-level security overview is [SECURITY.md](../SECURITY.md). This document records the engineering controls, current assurance state and residual boundaries used by operators and reviewers.

## Current position

Coresome runs approved customer workloads in hardened native Linux Docker containers on four self-managed GPU hosts. The `v3` container profile, exact NVIDIA CDI UUIDs, encrypted local workspaces, per-instance network policy, public SSH gateway, administrative MFA and financial controls are deployed.

The 2026-12-25 acceptance validated the real production path with 20 simultaneous single-GPU instances for 1,834.2 seconds. It also verified lifecycle independence, files, SSH, JupyterLab, cross-account denial, exact financial reconciliation, encrypted backup restore and mining recovery. See [PHASE_14_FINAL_PRODUCTION_ACCEPTANCE.md](PHASE_14_FINAL_PRODUCTION_ACCEPTANCE.md).

This is internal assurance, not an independent audit. The remaining shared-kernel, rootful-Docker, NVIDIA-driver, sanitization, HA and monitoring limitations in [PHASE_15_CLOSED_BETA_READINESS.md](PHASE_15_CLOSED_BETA_READINESS.md) remain material.

## Native-container trust boundary

The customer container is not a virtual machine. The host kernel, rootful container daemon, NVIDIA driver and GPU firmware are shared trust anchors. A kernel, runtime or NVIDIA-driver compromise can affect the physical host.

Within that boundary, the platform enforces:

- exact native CDI device names for each requested GPU UUID;
- local SHA-256 image identity with remote pulls disabled;
- non-privileged `runc` execution;
- read-only root, `/etc`, `/root` and runtime paths;
- private PID, IPC, mount and network namespaces;
- only `CHOWN`, `DAC_OVERRIDE`, `FOWNER`, `KILL`, `SETGID`, `SETUID`, `SYS_CHROOT` and `NET_BIND_SERVICE`;
- Docker built-in seccomp and `docker-default` AppArmor;
- `no-new-privileges`;
- CPU, RAM, swap, PID, tmpfs, log and OOM limits;
- no Docker socket, host filesystem, host device, administrative credential or private management network;
- post-creation profile and device verification before readiness.

The OpenSSH audit compatibility shim makes only `audit_open()` return `EPROTONOSUPPORT`. It does not add `CAP_AUDIT_WRITE`. Loader variables are reserved and stripped by the forced session wrapper. Forwarding, X11, agent and tunnel channels are denied.

## GPU boundary

Exact allocation prevents a container from being authorized to use a different GPU and prevents simultaneous scheduler claims. Native CDI is regenerated before Docker starts on every boot, avoiding stale `/dev/nvidiaN` mappings.

Two separate security limitations remain:

1. The NVIDIA driver is in the shared host trust boundary. Exact device authorization is not driver isolation.
2. Container termination is not verified hardware sanitization. All 20 GPUs remain `qualified_unsanitized`; a marker scan is not sanitization evidence. Workloads requiring verified erasure must not be scheduled.

gVisor/nvproxy is not available: a canary requesting one exact UUID exposed all host GPUs through CUDA. Rootless Docker was also rejected for the fleet because its measured profile and I/O controls were weaker.

## Network controls

Customer instances use dedicated bridges. The host policy allows ordinary Internet web traffic while denying loopback, RFC1918, private overlay, link-local metadata, multicast, host services and sibling instances. Per-instance nftables rate enforcement is created with the workload and removed during cleanup.

The public edge exposes the customer application, the commercial administrator UI/API under server-side role and MFA enforcement, and fixed SSH ingress. Scheduler, infrastructure administration, PostgreSQL, Docker, mining, registry and host-agent management interfaces are not public. `/internal*` remains denied, and the Jupyter origin does not serve administration.

Agents connect outbound with mTLS. Every request uses a unique nonce and bounded UTC timestamp. Persisted replay state rejects reuse. Certificate rotation has a bounded overlap and compromise revokes both credentials.

## SSH boundaries

The customer SSH ingress at `coresome.eu:2222` supports session, command, PTY and SFTP channels. It:

- looks up only an authoritative READY deployment;
- creates a fresh short-lived workload credential;
- verifies the stable ingress and unique deployment host keys;
- limits connection attempts by IPv4 address or IPv6 `/64`;
- revokes on key removal, account suspension and lifecycle transition;
- permits no forwarding, agent, X11 or tunnel channel.

Host administrative SSH remains a separate private function.

## Application controls

- Registration is invitation-only and creates a pending account.
- A verified email and explicit administrator approval are required for compute.
- Sessions use HttpOnly, SameSite=Strict, transport-protected cookies.
- Mutations require a CSRF cookie/header pair and exact origin.
- Server-side lookup enforces resource ownership; cross-account resources return not-found.
- Administrator routes require a role and TOTP MFA.
- Public administration resolves the immutable user identity and role, records login MFA in a signed HttpOnly proof, requires fresh MFA for sensitive writes and rate-limits administrator writes.
- Browser workspace tools use one-time grants and scoped cookies.
- Jupyter uses a separate origin and path-scoped cookies.
- File Manager uses fd-relative, no-follow operations rooted at encrypted `/workspace`.
- Terminal content and customer files are not recorded for analytics.

During the final review, two dormant test administrators without MFA were suspended. One approved administrator remained with MFA. The account, session, CSRF, file, workspace and cross-account controls passed automated and live checks.

## Payment controls

Real payments are active for approved accounts under the global checkout policy. Card credentials remain exclusively on Revolut Hosted Checkout.

The payment path requires:

- server-derived account, billing profile, tax policy, currency and amount;
- an immutable signed quote bound to an expiry;
- a database claim that prevents concurrent provider orders;
- raw-body webhook signature and timestamp verification;
- a unique hashed event fingerprint;
- authoritative provider lookup before credit;
- exact integer amount and currency comparison;
- one append-only paid-credit entry per order;
- separate paid and promotional ledgers;
- provider identity and cumulative-bound checks for refunds and disputes;
- one SmartBill `CORE` invoice per eligible payment;
- original PDF retrieval and authenticated, account-scoped download;
- exact reconciliation of provider, order, ledger and invoice state.

Promotional limits are enforced with row locks and database triggers. A disabled campaign cannot issue invitations. Promotional credit cannot be converted to paid credit or cash.

## Supply-chain controls

The private registry is authenticated, deletion-disabled and not publicly reachable. Publication uses immutable digests, signed manifest digests, SPDX SBOM attestations and vulnerability policy enforcement. Unaccepted HIGH/CRITICAL findings block publication. Mutable tags are never the runtime identity.

The commercial catalog verifies both the signed manifest identity and the host's resolved local image identity. The latest readiness record identifies 12 active templates and 55 active qualification rules that meet the commercial supply-chain contract. Legacy phase-labelled images remain cached only for rollback and are not active catalog entries.

Customer containers set `USE_HUB_KERNELS=NO`, and customer environment variables cannot override it.

## Storage and recovery controls

Each workspace is a per-instance LUKS2 volume formatted with PBKDF2 and opened using an explicit 64-byte key length. The ext4 filesystem provides the hard quota. The key stays outside the container and is destroyed on permanent termination.

Stop preserves the workspace on the original host. Terminate removes only that volume. Customer workspaces are excluded from platform backups.

Encrypted platform backups include the three PostgreSQL databases and required configuration. Verification includes checksum, isolated PostgreSQL restore, restored-controller health, ledger reconciliation and a matching ciphertext copy in a second location. Decryption keys remain outside Git and the primary service host.

The current service plane is not highly available. PostgreSQL, the scheduler and public services share a service-host failure domain. Recovery does not imply automatic failover.

## Monitoring and response

Host and platform monitoring covers:

- agent certificates and heartbeat;
- GPU power, temperature, VRAM, utilization, PCIe and Xid;
- allocation, container and mining identity;
- disk and PostgreSQL capacity;
- payment webhook, invoice, email and queue state;
- backup age, checksum and restore;
- public endpoints and protected services.

The external monitor runs outside the primary service host and email delivery is verified. Independent paging and secondary coverage are not configured.

Containment uses the narrowest reversible action: revoke a key or session, fence an allocation, quarantine a GPU or disable a scoped provider action. Uncertain allocations are never released on timeout. Evidence is preserved without customer contents or credentials.

## Outstanding security and operational work

| Area | Current limitation |
| --- | --- |
| Independent assurance | No independent review, penetration test or certification is complete for the current trust boundary and ingress |
| GPU reuse | No verified hardware sanitization procedure; sanitization-sensitive workloads are prohibited |
| Kernel/Docker/NVIDIA | Shared trusted computing base; no VM boundary |
| Availability | Single service-host failure domain and single PostgreSQL deployment |
| Paging | Email delivery only; no independent pager or secondary on-call rotation |
| Public data path | Browser and SSH transfer capacity still traverses the shared service host |
| Credential hygiene | Purelymail replacement app passwords have not yet been installed and verified before old credentials are revoked |
| Supply-chain assurance | Registry/signing-key identity separation and independent policy review remain assessment topics |

These are current engineering and operational limitations, not claims that the platform is inherently unsuitable. Each supported workload must be evaluated against the documented boundary.

## Evidence and review package

- [Phase 14 production acceptance](PHASE_14_FINAL_PRODUCTION_ACCEPTANCE.md)
- [Phase 15 readiness prerequisites](PHASE_15_CLOSED_BETA_READINESS.md)
- [Security audit package](SECURITY_AUDIT_PACKAGE.md)
- [Threat model](THREAT_MODEL.md)
- [Risk register](SECURITY_RISK_REGISTER.md)
- [Tenant isolation matrix](TENANT_ISOLATION_MATRIX.md)
- [Phase 14 security evidence](evidence/phase14/security-validation.json)
- [Backup evidence](evidence/phase14/backup-verification.json)
