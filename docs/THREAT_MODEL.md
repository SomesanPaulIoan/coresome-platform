# Coresome Threat Model

This threat model describes the production Coresome platform as of the 2026-12-25 acceptance baseline. It covers customer compute, workspaces, public SSH, payments, invoicing, infrastructure control and recovery. Controls are cited as implemented behavior; residual risk is stated explicitly.

## Security objectives

1. Keep account-owned instances, files, telemetry, invoices, support records and balances unavailable to other accounts.
2. Preserve exact GPU ownership and prevent simultaneous double allocation.
3. Prevent one customer container from accessing host management, another tenant or an unallocated GPU through normal interfaces.
4. Protect host credentials, mining operations, control-plane state and unrelated shared-host services.
5. Protect customer sessions, administrator access, payment events, credits and invoice records.
6. Keep vulnerable, mutable or unsigned images out of the qualified catalog.
7. Detect availability, backup, financial and security failures and recover without silently releasing uncertain resources.
8. Describe security assurance without treating tests or scans as an independent audit.

## Assets

- customer code, files, models, datasets, prompts, outputs and workspace credentials;
- encrypted local workspaces and their generated keys;
- allocated GPU state and residual VRAM contents;
- account identities, approvals, sessions, SSH keys and support records;
- payment orders, provider events, balances, usage, invoices and collections;
- scheduler inventory, claims, fences, commands and usage intervals;
- host certificates, agent keys, administrative credentials and PKI;
- independent mining configuration and accepted-work state;
- private-registry images, signatures, SBOMs and scan evidence;
- encrypted backups, restore tooling and backup encryption keys;
- public website, documentation, APIs and unrelated co-hosted production services.

## Actors and capabilities

| Actor | Capability |
| --- | --- |
| Unauthenticated Internet client | Reach only explicitly public web and SSH endpoints; attempt abuse or credential attacks |
| Approved customer | Authenticated account with one or more allocated instances; may run arbitrary code inside assigned containers |
| Malicious tenant | Attempts kernel/runtime escape, unallocated-GPU access, network pivot, resource exhaustion or cross-account access |
| Compromised browser session | Attempts CSRF, origin bypass, workspace grant theft, account enumeration or sensitive actions |
| Malicious workload content | Runs with customer-container privileges and can exploit installed dependencies or the NVIDIA/container boundary |
| Compromised host credential | Controls one enrolled GPU host and its local claims |
| Compromised service credential | Acts within the narrow role attached to that credential |
| Supply-chain attacker | Attempts mutable tags, image tampering, weak dependencies or signing compromise |
| Provider/network attacker | Attempts webhook forgery, replay, amount substitution or transport compromise |
| Insider or host root | Broad infrastructure access; actions must be bounded and audited |
| Infrastructure failure | Loses connectivity, service host, database, storage host, backup or monitoring availability |

## Boundaries

~~~mermaid
flowchart TB
    internet["Internet"] --> publicEdge["Public HTTPS and SSH edge"]
    publicEdge --> services["Commercial and workspace services"]
    services --> scheduler["Scheduler and host control"]
    scheduler --> host["GPU host root / Docker / NVIDIA driver"]
    host --> tenant["Customer container"]
    host --> miner["Independent mining container"]
    host --> storage["Encrypted local workspace"]
    services --> db[("PostgreSQL")]
    services --> providers["Revolut, SmartBill and email"]
    backup["Encrypted backup"] --> replica["Second ciphertext replica"]
~~~

The most consequential boundary is the host root and NVIDIA/driver layer. Native containers share the Linux kernel and driver even when the scheduler and runtime profile are correct.

## Threat analysis

### T1 — Container escapes to the host kernel or NVIDIA driver

**Path:** malicious code exploits the kernel, rootful container daemon, runtime or NVIDIA ioctl path.

**Controls:** non-privileged `runc`, capability allowlist, seccomp, `docker-default` AppArmor, no-new-privileges, read-only root, private namespaces, no host mounts or socket, resource limits and drift verification.

**Residual:** kernel, daemon and driver remain in the shared TCB. This boundary requires independent review and appropriate workload sensitivity; it is not removed by container hardening.

### T2 — Container sees another or unallocated GPU

**Path:** a broad selector, stale CDI index or runtime bug exposes extra devices.

**Controls:** exact NVIDIA UUID claims, database uniqueness, native CDI names, boot-time CDI regeneration, CUDA-visible UUID comparison and post-start profile inspection. gVisor/nvproxy is excluded after it over-exposed GPUs.

**Residual:** a driver/kernel exploit could bypass device authorization. Functional tests do not prove resistance to a malicious GPU driver exploit.

### T3 — Customer accesses host credentials, Docker or mining data

**Path:** host paths, socket, environment or management network reaches credentials.

**Controls:** no Docker socket or host filesystem mount; host credentials remain outside the container; restricted mounts; private network denial; server-side runtime inspection.

**Residual:** host-root compromise defeats this boundary.

### T4 — Network pivot or abusive egress

**Path:** container reaches host services, metadata, private networks, sibling workloads or misuses Internet access.

**Controls:** dedicated bridge; deny loopback, RFC1918, private overlay, link-local, multicast, host and peer destinations; reviewed HTTP/HTTPS access; per-instance nftables rate enforcement; audit signals; no Docker/database/scheduler public listener.

**Residual:** distributed scanning, malware or application-layer abuse require product-level response and external edge capacity.

### T5 — Cross-account file or process access

**Path:** another account guesses an instance, file path, metric, ticket or workspace grant.

**Controls:** server-side ownership on every lookup; not-found responses; fd-relative file operations; no-follow and traversal rejection; deployment-scoped gateway routes; private mount/process namespaces; live two-account negative tests.

**Residual:** a gateway or authorization defect could expose a valid account's resource until revoked, so every new endpoint requires ownership regression coverage.

### T6 — GPU VRAM/state leakage between workloads

**Path:** a later tenant reads residual VRAM, GPU memory or context state.

**Controls:** exact UUID isolation; `qualified_unsanitized` policy; scheduler gate for sanitization-required workloads; no reset experiments on production mining hosts.

**Residual:** no supported hardware sanitization procedure is qualified. Workloads requiring verified erasure are prohibited; normal accepted use is limited to the documented shared-host trust boundary.

### T7 — Resource exhaustion or overcommit

**Path:** large allocations or writes starve other GPUs, host services or customers.

**Controls:** one transaction for GPU/CPU/RAM/storage/port; byte-based storage; filesystem hard quota; standard and capacity-balanced reservation margins; fair-share checks; cgroup limits; infrastructure reserve.

**Residual:** workload CPU or memory demand above its limit can slow its own instance; unexpected host failure can still affect local workloads.

### T8 — Image or dependency compromise

**Path:** mutable tag, vulnerable package, poisoned build or compromised registry credential.

**Controls:** private authenticated registry, disabled deletion, pinned base images, immutable digest catalog, manifest signature, SPDX SBOM attestation, vulnerability policy, exact local image ID and host-specific identity checks, `--pull=never`.

**Residual:** signing-key separation and HSM rotation remain part of independent assessment. A 0-finding scan does not prove absence of malicious content.

### T9 — Control-plane impersonation or command replay

**Path:** attacker impersonates a host or replays a command/result.

**Controls:** per-host mTLS certificates, unique nonce and bounded timestamp, persisted replay state, certificate binding, command idempotency, monotonic fences, persisted result replay and revocation.

**Residual:** compromise of a host private key permits actions for that host until revoked and contained.

### T10 — Shared service-host collateral damage

**Path:** a Coresome restart, resource spike or compromise affects unrelated co-hosted production.

**Controls:** separate users, releases, systemd limits, databases, credentials, logs and narrow deployment scripts; no global container prune, daemon restart or firewall replacement; pre/post protected-container checks.

**Residual:** the shared kernel, Docker daemon and host resources remain common dependencies at the infrastructure level.

### T11 — Backup loss, tamper or unrecoverable key

**Path:** host loss, corrupt archive, failed overwrite or lost encryption key.

**Controls:** encrypted all-database and configuration archive, checksum, isolated restore, restored-controller health and ledger check, atomic retention, second ciphertext copy, keys outside Git and the primary host.

**Residual:** the service remains single-failure-domain; restore time and offsite retention are operational objectives rather than HA.

### T12 — Monitoring blindness or missing response

**Path:** outage is not detected or an email goes unobserved.

**Controls:** external monitor outside the primary service host, GPU/service/database/backup/payment checks, deduplication, retries, recovery events and verified email delivery.

**Residual:** no independent pager or secondary on-call rotation; loss of the external monitor location reduces coverage.

### T13 — Workspace gateway becomes a general proxy

**Path:** browser supplies destination, port or command to reach internal systems.

**Controls:** fixed server-side tool adapters, opaque deployment IDs, account authorization, one-time fragment grants, exact origin, CSRF, bounded requests and separate gateway credentials.

**Residual:** an authorization or request-smuggling defect in the gateway is high impact and needs independent review.

### T14 — Jupyter reaches Coresome identity or another session

**Path:** notebook shares dashboard origin/cookies, token appears in URL/logs or bridge forwards arbitrary traffic.

**Controls:** Jupyter binds loopback; separate public origin; path-scoped cookies; per-deployment secret in container; fixed bridge; token query blocking; no browser exposure of the reusable secret.

**Residual:** malicious notebook code can still act within its own container and write files under its own workspace.

### T15 — File operation escapes workspace or amplifies memory

**Path:** traversal, symlink race, archive bomb, huge upload or unbounded ZIP allocation.

**Controls:** fd-relative/no-follow handling, workspace root enforcement, reserved-path rejection, bounded chunks, streaming ZIP and download, same quota enforcement, revocation and subprocess cleanup.

**Residual:** customer can consume authorized quota and bandwidth; scanner behavior depends on the customer's own tooling.

### T16 — Public ingress exposes management or damages shared services

**Path:** route mistake, TLS failure, Caddy reload error or direct exposure of an administrative listener.

**Controls:** fixed public route set, commercial admin paths restricted to the authenticated role/MFA application, `/internal*` denied, Jupyter and legacy IP origins kept admin-blocked, additive marker-delimited configuration when required, syntax validation, backup and graceful reload, automatic certificates, external health checks and protected-site verification.

**Residual:** public DDoS/WAF and edge capacity are not a complete product outside the current scale.

### T17 — Payment quote or provider order substitution

**Path:** browser changes amount, currency, account, tax, profile or reuses a quote.

**Controls:** server-derived identity/profile/policy/price; signed immutable quote; quote expiry and hash uniqueness; database creation claim; authoritative provider lookup against order, amount, currency and merchant reference.

**Residual:** provider creation lacks a universal idempotency header; lookup and the unique creation claim compensate but a lost-response ambiguity still requires reconciliation.

### T18 — Webhook forgery or replay

**Path:** attacker sends fake or repeated provider event.

**Controls:** raw-body HMAC signature, timestamp window, unique hashed event fingerprint, duplicate/idempotent state transitions and authoritative provider lookup.

**Residual:** compromise of the provider signing secret would require immediate rotation and full event reconciliation.

### T19 — Duplicate credit or ledger corruption

**Path:** browser refresh, concurrent callback, retry or correction posts credit twice.

**Controls:** exact integer ledger, append-only triggers, unique idempotency key per order, row locks and unique provider identifiers.

**Residual:** administrative adjustment remains a high-trust operation protected by role, MFA, confirmation and audit.

### T20 — Duplicate or incorrect invoice

**Path:** SmartBill timeout, ambiguous response, retry race or cross-account download.

**Controls:** one invoice row per payment order, unique external number, no automatic replacement after ambiguity, exact Decimal payload, manual reconciliation and owner-scoped PDF access.

**Residual:** SmartBill has no general lookup by Coresome reference; ambiguous outcomes require operator review.

### T21 — Administrator takeover

**Path:** stolen password, session fixation, CSRF or missing second factor.

**Controls:** scrypt password hash, HttpOnly Secure SameSite session, CSRF and origin checks, login limits, TOTP MFA on every administrator login, immutable user-ID role lookup, frozen MFA proof with fresh step-up for sensitive writes, hashed single-use recovery codes, replay prevention, write rate limits, security alerts and session revocation. Public edge enforcement keeps infrastructure administration private.

**Residual:** a compromised authenticated administrator or host root can perform authorized actions; audit and recovery depend on operational controls.

### T22 — Operator misuse or accidental fencing

**Path:** an operator stops, drains or quarantines the wrong resource.

**Controls:** exact deployment/host/GPU confirmation, typed actions, reason and audit events; no arbitrary shell route; normal customer lifecycle does not expose drain controls.

**Residual:** audited access does not make an intentional malicious administrator harmless.

### T23 — Provider, email or infrastructure credential compromise

**Path:** secret appears in Git, logs, browser bundle, screenshot or shared identity.

**Controls:** protected files, dedicated credentials, split alerting credentials, secret-pattern scans, bounded redaction, service isolation and verify-before-revoke rotation.

**Residual:** Purelymail replacement passwords are not yet installed and verified; old credentials must not be revoked until replacement works.

### T24 — Scheduler double-allocation or stale-state race

**Path:** concurrent requests, controller restart, stale heartbeat or uncertain host command.

**Controls:** single scheduler authority, PostgreSQL advisory serialization, unique constraints, transaction atomicity, host-local claims, fence epochs, idempotent cleanup and no timeout-based release after host contact.

**Residual:** database or service-host loss pauses scheduling; agents retain fences rather than creating unsafe local choices.

### T25 — Database or service failure without failover

**Path:** loss of the single service host or PostgreSQL instance.

**Controls:** bounded database, encrypted backup, restore drill, external monitor and outbound agents that retain local claims.

**Residual:** no automatic failover or HA claim. Restore is a recovery procedure, not continuous availability.

### T26 — Public SSH abuse or forwarding pivot

**Path:** Internet client guesses routes, rotates IPv6 prefixes or tunnels traffic through a customer session.

**Controls:** public-key authentication, exact deployment route, short-lived credentials, source IPv4 or `/64` limits, host-key verification, disabled forwarding and lifecycle revocation.

**Residual:** Internet-exposed port requires DDoS/edge controls and independent review at larger scale.

## Control mapping

| Control family | Location |
| --- | --- |
| Scheduler and database invariants | `coresome/scheduler.py`, `coresome/database.py`, PostgreSQL migrations |
| Runtime profile and CDI | `coresome/workloads.py`, `coresome/agent.py` |
| Storage encryption and cleanup | `coresome/storage.py` |
| Network policy | `coresome/network_policy.py` |
| Commercial authorization and payments | `commercial/server.py`, `commercial/service.py`, `commercial/financial_ledger.py`, `commercial/revolut.py`, `commercial/invoicing.py` |
| Workspace gateway | `gateway/`, `coresome/workspace_bridge.py`, `coresome/jupyter_bridge.py` |
| Public SSH | `public_ssh/` |
| Supply-chain policy | `tools/image_vulnerability_policy.py`, publication scripts, qualification records |

## Assurance categories

- **Functional validation:** live 20-instance occupancy, lifecycle, files, SSH, Jupyter, billing, backup and mining restoration in Phase 14.
- **Security regression testing:** automated and live authorization, profile, network, concurrency, webhook and cleanup checks.
- **Vulnerability and secret scanning:** repository and image scans under the publication policy; zero accepted HIGH/CRITICAL repository findings and zero repository secrets at the recorded baseline.
- **Independent assurance:** not complete. The current shared-kernel/NVIDIA boundary, ingress and data plane, sanitization limitation, failure domains and supply-chain policy require external review.

The detailed review inputs and current evidence are consolidated in [SECURITY_AUDIT_PACKAGE.md](SECURITY_AUDIT_PACKAGE.md).
