# Security model and isolation boundaries

Coresome uses explicit resource ownership, hardened containers, protected administration and private infrastructure paths to protect customer workloads and data. This page explains the threat model, implemented controls and the boundaries that customers should account for when choosing a workload.

The platform does not claim that native containers are virtual machines, that exclusive GPU allocation proves hardware memory sanitization, or that internal testing is an independent audit or certification.

## Threat model

Coresome designs controls around these threats:

- one account discovering or modifying another account's instance, files, telemetry, support thread, payment history or invoice;
- a container reaching host credentials, the container daemon, another workload, a private network or an unallocated GPU;
- duplicate GPU allocation or stale lifecycle state after concurrency, retry or network failure;
- mutable, unsigned or vulnerable images entering the qualified catalog;
- forged payment events, duplicated credits, altered checkout amounts or incorrect invoices;
- loss of infrastructure state through host failure, backup failure or credential compromise.

The main shared boundary is the Linux kernel, rootful container daemon and NVIDIA driver on each physical GPU host. Those components can affect every container on that host if compromised. Coresome reduces their reachable surface with defensive controls and treats the boundary as a material limit.

## Defense in depth

Security is applied at several independent layers:

1. the browser submits intent while the backend derives account, price, host, GPU identity and qualification;
2. the scheduler validates capacity and commits ownership in one database transaction;
3. database constraints and unique indexes protect the same invariants as application checks;
4. each host agent authenticates commands, enforces a fence and reconciles acknowledged state;
5. the host verifies image identity, exact GPU devices, the container profile and customer session readiness;
6. customer networking blocks host, private, metadata and peer destinations;
7. encrypted, quota-controlled storage keeps durable workspace data local;
8. monitoring and audit events detect drift, abuse and failure;
9. encrypted backups support recovery of platform state.

## Container security

Each customer instance runs in a native Linux Docker container with a restricted profile.

The container has:

- a non-privileged runtime mode, Linux PID, IPC, mount and network namespaces and a read-only root filesystem;
- read-only `/etc`, `/root` and platform runtime files;
- a capability allowlist limited to the permissions required for the supported developer and OpenSSH workloads: `CHOWN`, `DAC_OVERRIDE`, `FOWNER`, `KILL`, `SETGID`, `SETUID`, `SYS_CHROOT` and `NET_BIND_SERVICE`;
- Docker's built-in seccomp profile and the `docker-default` AppArmor profile;
- `no-new-privileges`;
- explicit CPU, memory, swap, process, tmpfs, log and OOM controls;
- bounded fallback cache mounts while durable writes remain under `/workspace`;
- no host Docker socket, host filesystem, administrative credential or host device outside its exact GPU reservation.

The host inspects the created container before readiness. A drift in runtime, image, capabilities, seccomp, AppArmor, mounts, namespaces, resource limits or network mode blocks the instance.

Customer SSH forwarding is disabled. The OpenSSH runtime uses a checksum-pinned compatibility layer for the supported Ubuntu image and removes trusted loader variables before customer commands execute.

## GPU security

### Exact allocation

Every GPU is identified by a stable NVIDIA UUID. The scheduler reserves the exact UUIDs and writes uniqueness constraints so another allocation cannot claim them simultaneously. The host uses native NVIDIA CDI device names and verifies that the UUIDs visible in CUDA equal the requested set.

A multi-GPU container receives only the physically allocated set on one host. The platform never uses a broad "all GPUs" selector or trusts a model name as proof that a particular device is present.

### What exact allocation provides

For the supported environment, exact allocation provides:

- exclusive scheduling ownership of the selected devices for the instance lifetime;
- exact single-UUID device exposure verified inside the container;
- prevention of duplicate database claims;
- independent instance and mining lifecycle for each GPU;
- clean release of the selected resources at termination.

### What it does not provide

Exclusive allocation does not make residual GPU memory disappear or protect against a kernel, container-daemon or NVIDIA-driver vulnerability. Coresome does not currently claim verified hardware GPU erasure, safe reset on production mining hosts or a virtual-machine security domain.

Workloads that require hardware-verified GPU memory sanitization are not offered. Treat a shared physical host as part of the trust boundary, avoid leaving unnecessary secrets in long-lived GPU memory and do not run code whose sensitivity exceeds the documented boundary.

Two allocated GPUs also do not form one unified memory pool. Multi-GPU software must explicitly distribute the model and use a qualified topology; same-NUMA rules remain mandatory where the catalog specifies them.

## Infrastructure security

### Public and private separation

Public traffic reaches only the reviewed website/API and customer SSH endpoints. Scheduler, database, host-agent, container-daemon, mining, registry and administrative services are not exposed as public listeners.

Infrastructure management uses private authenticated networking. Host agents connect outbound over mutually authenticated TLS, verify a fresh nonce and timestamp, reject replays and honor rotation or revocation. Customer containers have no route to those management services.

### Host and service isolation

Coresome services run under separate users, release directories, systemd restrictions and database roles. The commercial service holds a narrow scheduler credential and never receives host devices, the container socket or the infrastructure administrator token. The workspace gateway is separate and cannot select an arbitrary destination.

A normal customer deployment or termination does not restart the host, container daemon, NVIDIA driver, database, unrelated containers or other customers' workloads.

### Administrative access

The Coresome administration interface is available through the same public HTTPS origin as the customer application. After signing in and completing the account's existing TOTP MFA, an authorized administrator can open Administration from the dashboard without a VPN, separate private network or second-origin login.

Administrator authority is checked on the server against the immutable account identity and stored role for every administrative API request. Hiding navigation from ordinary customers is only a user-interface convenience; it is not an access control. Unauthenticated requests fail with an authentication error, ordinary customers receive a permission error, and administrator requests require completed MFA.

Ordinary administration navigation reuses the existing authenticated session without repeated challenges. State-changing administrator actions require a recent MFA confirmation. When that confirmation has expired, Coresome asks for one authenticator or recovery code in the current browser session, then retries the original action. This step-up does not create another session, email, instance, storage claim or billing record. Administrator writes also have bounded rate limits, CSRF and exact-origin checks, and audit events.

Scheduler, database, host-agent and infrastructure administration remain on private authenticated paths. The public administration route cannot reach Docker, PostgreSQL, mining units, private infrastructure services or another customer's resources. Recovery codes are hashed, single-use and intended for offline storage. Passwords, private keys, API credentials, webhook secrets, backup keys and session values remain outside Git, browser bundles and reports.

### Monitoring

Monitoring covers host-agent availability, GPU temperature, power, VRAM, PCIe state and Xid events, allocation and mining consistency, database capacity, backup integrity, payment queues, invoice and email delivery and public service health. An external monitor runs outside the primary service failure domain. Email alerting is operational; independent paging and a secondary on-call rotation are not claimed.

## Application security

### Authentication and authorization

Registration is invitation-only. A valid, unconsumed invitation can create an activated but unverified account in the same transaction that consumes the invitation and allocates any campaign promotional credit. Infrastructure access requires verified email. Invalid, expired, revoked or previously redeemed invitations cannot create or activate an account, and historical pending accounts are never approved automatically.

Sessions use HttpOnly, SameSite=Strict cookies and transport protection. Authenticated mutations require a bound CSRF value and exact-origin validation. Passwords are stored with a memory-hard hash, and login attempts are rate-limited.

Every resource is authorized against the authenticated account on the server. Changing an instance, file, log, support, payment, usage or invoice identifier cannot reveal another account's resource. Cross-account requests return not-found or a generic denial.

### Browser workspaces

Web Terminal, File Manager, JupyterLab and guided application links use one-time grants and short-lived deployment- or tool-scoped credentials.

- The browser never supplies a destination host, port or arbitrary remote command.
- The gateway resolves only the authoritative deployment and an allowlisted tool.
- JupyterLab runs on container loopback behind a fixed bridge and uses a separate browser origin from the dashboard.
- The reusable Jupyter secret remains inside the container and is not exposed in browser JavaScript or shareable URLs.
- File operations are rooted at encrypted `/workspace` and reject traversal, symlink escapes and reserved paths.
- Terminal input, output and customer file contents are not recorded for analytics.
- Grants are revoked on logout, suspension, Stop, Restart, Terminate, non-ready state and expiry.

### Public SSH

The public SSH service authenticates with customer public keys, resolves only a READY deployment, checks deployment identity and issues a fresh short-lived workload credential. The ingress and each deployment have verifiable host-key fingerprints. Password login, forwarding, SOCKS, agent, X11 and tunnel channels are disabled.

## Payment security

Coresome does not collect or store card numbers or CVV values. Card and bank authentication take place on Revolut Hosted Checkout.

The backend derives every trusted checkout value from account identity, an immutable quote, billing profile, active tax policy and provider state. Protection includes:

- HMAC-signed quotes with expiry;
- exact integer monetary arithmetic;
- a unique database claim that prevents concurrent duplicate provider orders;
- raw-body webhook signature and timestamp verification;
- a durable unique fingerprint for every provider event;
- authoritative provider lookup of order, amount, currency, reference and state;
- one idempotent paid-credit ledger entry per order;
- append-only ledger and invoice records;
- separate paid and promotional balances;
- refund and dispute identity and amount checks;
- one SmartBill `CORE` invoice per eligible payment;
- account ownership verification before invoice PDF download or resend.

A successful browser redirect, bank notification or unverified webhook does not grant credit. Replayed, duplicate, delayed or out-of-order events cannot create a second credit or invoice. Ambiguous provider or invoice responses stop for reconciliation rather than triggering a blind duplicate.

## Software supply-chain security

Customer images are pinned by immutable base and dependency versions. Before catalog activation, the release path records:

- dependency and container vulnerability results;
- an SPDX software bill of materials;
- a signature over the registry manifest digest;
- verification of the signed identity and the host's local image identity;
- exact hardware, GPU, topology and workload qualification;
- controlled requalification after image, driver, toolkit or kernel changes.

Mutable tags are not used as the runtime identity. Remote image pulls are disabled for customer starts. Unaccepted HIGH or CRITICAL image findings block publication. Customer environments cannot override the control that prevents Transformers from downloading unreviewed hub kernel packages at runtime.

## Data protection and recovery

### Workspace data

Each workspace is a separate encrypted local volume with a filesystem-enforced hard quota.

- Files under `/workspace` persist through supported Stop/Start and Restart operations.
- Stop keeps the reserved SSD and applies the documented storage-only rate.
- Terminate permanently destroys the selected workspace and its key; no automatic customer recovery copy exists.
- A local disk or host failure can affect the workspace, and Coresome does not provide automated cross-host workspace backup.
- Shared model caches contain only approved public artifacts and are separate from customer data.

### Infrastructure data and backups

Platform backups contain the control, commercial and gateway databases and required configuration. They are encrypted off-host, checksum-verified, restored into an isolated database environment and tested by starting a restored controller. A second location retains only ciphertext, and encryption keys remain outside the primary host and Git.

Backups do not contain customer workspaces. They also do not make the current single-service-host deployment highly available.

## Assurance status

Coresome distinguishes three forms of evidence:

- **Functional validation:** the production path has been tested with 20 concurrent single-GPU instances, lifecycle, files, SSH, JupyterLab, billing, backup restoration and mining recovery.
- **Security regression testing:** automated and live checks verify exact device exposure, container profiles, network denial, account authorization, webhook handling and lifecycle cleanup.
- **Vulnerability and secret scanning:** repository, dependency and image checks apply the documented publication policy.

An independent security assessment has not been completed. Automated tests, live acceptance and scans are not certification and do not close the shared-kernel, NVIDIA-driver, sanitization, availability or paging limitations described above.

Coresome does not claim SOC 2, ISO 27001, PCI DSS, an uptime service-level agreement or another independent certification.

## Related controls

The [shared responsibility model](/docs/shared-responsibility) explains customer duties and data handling. The [platform architecture](/docs/platform-architecture) shows service boundaries. Report a suspected weakness through [Responsible vulnerability disclosure](/docs/responsible-disclosure).
