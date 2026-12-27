# Coresome Security Architecture

Coresome protects customer workloads, data, usage and payments with layered controls across the public application, commercial service, scheduler, host agents, container runtime and GPU devices. This document explains those controls and the boundaries that remain.

Coresome does not claim that native containers are virtual machines, that exclusive GPU allocation proves hardware memory sanitization, or that internal testing is an independent audit or certification.

## Security objectives

Coresome is designed to:

1. keep account-owned instances, files, metrics, invoices and support records unavailable to other accounts;
2. allocate only exact qualified NVIDIA GPU UUIDs to an instance and prevent duplicate claims;
3. contain customer code with filesystem, capability, namespace, device, process and resource limits;
4. prevent customer containers from reaching host services, private infrastructure, metadata endpoints or another instance;
5. separate Internet-facing services from infrastructure management and host control;
6. protect payment, invoicing, session and administrative credentials;
7. prevent mutable, unsigned or vulnerable images from entering the qualified catalog;
8. preserve recoverable infrastructure state through encrypted backups and verified restore;
9. report health, lifecycle, resource use and financial state without inventing certainty.

## Threat model

The principal assets are customer workspaces and credentials, GPU state and VRAM contents, allocation ownership, payment and invoice data, account sessions, host and agent keys, container images, backup keys, infrastructure availability and audit records.

Relevant actors include unauthenticated Internet clients, approved customers, malicious workload code, compromised browser sessions, supply-chain attackers, network observers, compromised operators and infrastructure failures.

~~~mermaid
flowchart TB
    internet["Internet clients"] --> edge["Public HTTPS and SSH edge"]
    edge --> app["Customer and commercial services"]
    app --> data[("Account, usage and financial records")]
    app --> control["Private scheduler and agent path"]
    control --> host["Physical GPU host"]
    host --> runtime["Rootful container runtime and host kernel"]
    runtime --> tenant["Customer workloads"]
    runtime --> gpu["NVIDIA driver and assigned GPUs"]
    runtime --> workspace["Encrypted local workspaces"]
    runtime --> mining["Independent miners"]
~~~

The host kernel, rootful container daemon, NVIDIA driver and available GPU firmware form a shared trusted computing base for containers on that host. A vulnerability in that base can affect sibling workloads. Container hardening reduces reachable surface and prevents accidental cross-account access; it does not provide the isolation domain of a separately reviewed virtual machine.

## Defense in depth

Coresome applies independent controls so that one failure does not become the only barrier:

- the browser submits intent while the backend derives ownership, price, host, GPU count and qualification;
- the scheduler validates live capacity and commits one transaction;
- database constraints and unique indexes enforce the same invariants as application checks;
- host commands are authenticated, fenced and idempotent;
- the host verifies exact devices, image identity, runtime profile and session readiness;
- the container receives minimal capabilities, bounded resources and no host-management interfaces;
- network policy denies private and sibling destinations;
- storage is encrypted and quota-enforced;
- monitoring and audit events detect drift, failure and abuse;
- encrypted off-host copies support recovery.

## Container security

Customer instances run in native Linux Docker containers under runtime profile v3.

Implemented controls include:

- non-privileged execution under the standard container runtime;
- Linux PID, IPC, mount and network namespaces;
- CPU, memory, swap, PID, tmpfs and log limits;
- explicit OOM priority;
- read-only root filesystem, `/etc`, `/root` and runtime configuration;
- durable writes confined to `/workspace`;
- capability allowlist limited to `CHOWN`, `DAC_OVERRIDE`, `FOWNER`, `KILL`, `SETGID`, `SETUID`, `SYS_CHROOT` and `NET_BIND_SERVICE`;
- Docker's built-in seccomp profile;
- `docker-default` AppArmor enforcement;
- `no-new-privileges`;
- no Docker socket, host-management mount, host filesystem or host credentials;
- no host-network mode;
- bounded 1 MiB fallback tmpfs mounts for framework caches where required;
- a checksum-pinned OpenSSH audit compatibility shim for the Ubuntu runtime;
- forced SSH session handling that removes trusted loader variables before customer code runs.

The image is resolved to a local `sha256:` identity and started with image pulling disabled. Creation and readiness checks reject drift in runtime, image ID, privileged mode, root filesystem, namespaces, capabilities, seccomp, AppArmor, no-new-privileges, mounts, limits, OOM priority, tmpfs, networking or SSH policy.

### Filesystem boundary

File Manager, SCP, SFTP, downloads and archive operations are rooted at the instance's encrypted `/workspace`. The gateway uses fd-relative and no-follow handling and rejects traversal, symlink escapes and reserved transfer paths. Uploads and ZIP generation stream in bounded chunks instead of copying customer data to the control plane.

## GPU security

### Exact allocation

Each CPU/GPU reservation records stable NVIDIA UUIDs. A database uniqueness constraint prevents one UUID from appearing in more than one active claim. Multi-GPU instances receive one container with the exact reserved set on one host.

Native NVIDIA CDI supplies explicit device names. The host queries CUDA-visible UUIDs and verifies that the set matches the reservation. Broad selectors such as "all GPUs" are not used. CDI configuration is regenerated before the container runtime starts on each boot so device-node numbering cannot swap UUID mappings.

### What exact allocation guarantees

Within the documented, non-hostile multi-tenant boundary, exact allocation is intended to guarantee that:

- an instance receives only the GPUs reserved to it;
- no simultaneous scheduler claim exists for those UUIDs;
- GPU identity is verified after container creation;
- a single instance's lifecycle does not stop or restart sibling miners or containers;
- released GPU resources are cleaned before returning to the idle pool.

These are authorization and orchestration guarantees, not a claim that arbitrary malicious GPU code cannot attack the shared NVIDIA driver.

### What it does not guarantee

Exclusive allocation does not guarantee:

- verified hardware erasure of VRAM after a previous workload;
- protection from a kernel, container-runtime, rootful-daemon or NVIDIA-driver vulnerability;
- a VM security boundary between workloads on the same host;
- protection against a compromised host administrator;
- cross-host recovery of a local workspace after hardware loss;
- correctness or compatibility of customer-installed software.

A memory-marker scan is not sanitization. Current GPUs remain classified as qualified for the documented shared-host scope without verified hardware erasure. Workloads that require verified GPU sanitization are not offered. Reset or sanitization experiments are prohibited on production mining hosts and would require isolated canary hardware, complete PCIe/IOMMU mapping and independent evaluation.

## Infrastructure security

### Network separation

The public web edge, customer services, scheduler, host agents, container runtime and database are separated by network and service boundaries.

- Public traffic reaches only the reviewed HTTPS website/API and public SSH ingress.
- Scheduler, database, host-agent and infrastructure administration use private authenticated paths. The commercial administration interface is served by the public HTTPS application under strict server-side role and MFA enforcement.
- Host agents initiate outbound mutually authenticated TLS connections and reject replayed nonces and stale timestamps.
- PostgreSQL, scheduler, host agents, Docker, mining and registry services do not listen on unauthenticated public interfaces.
- Customer containers receive a dedicated bridge and a host policy that blocks loopback, private networks, link-local metadata, multicast, host services and sibling instances.
- Customer Internet access is limited to the reviewed HTTP/HTTPS egress path, with per-instance rate enforcement.
- Abuse detection records audited signals; it does not release reserved GPU, storage, CPU, RAM or port ownership.

### SSH architecture

Administrative SSH is private and key-based. Customer SSH uses a dedicated ingress at `coresome.eu:2222`:

- public-key authentication only;
- exact deployment lookup and short-lived workload credentials;
- stable ingress and per-deployment host-key verification;
- no generic proxy destination from the client;
- no TCP, remote, dynamic, stream-local, agent, X11 or tunnel forwarding;
- connection limits keyed by source IPv4 address or IPv6 `/64`;
- revocation on key removal, account suspension and lifecycle transitions.

### Administrative access

The owner accesses Coresome administration through the same public HTTPS origin and authenticated session as the customer application. The server resolves administrator authority from the immutable user identity and stored role; it never authorizes from a submitted email address or frontend visibility.

Administrator access additionally requires completed TOTP MFA. A signed, HttpOnly session proof records successful MFA or a later step-up without rotating the session. Ordinary administration navigation continues within that session. Sensitive write operations require proof confirmed within the configured freshness window and otherwise return a server-enforced step-up challenge; one valid authenticator or recovery code extends the existing session rather than creating a second login.

Every administrator request checks role, MFA state, CSRF, exact origin, rate limits and ownership on the server. Failed MFA and suspicious login activity feed security events and external alerting. Recovery codes are hashed, single-use and intended for offline storage. Administrator writes are rate-limited, and financial or infrastructure actions use explicit confirmation and audit events. The browser sessions exposed over the public origin are transported with HTTPS and Secure, HttpOnly, SameSite cookies.

The private infrastructure recovery route remains available outside the public browser flow. It preserves private-overlay agent, scheduler and recovery operations without exposing PostgreSQL, Docker, host agents, control-plane administration or credentials through the public edge.

### Secret handling

Private keys, API credentials, webhook secrets, database credentials, backup keys, registry credentials, private network state and decrypted backups remain outside Git and outside browser bundles. Production files use least-privilege ownership and restrictive permissions. Logs are bounded and redacted. Credential changes follow a verify-before-revoke sequence.

### Monitoring

Monitoring covers host and service availability, GPU temperature and power, VRAM, PCIe state, Xid events, allocation/mining consistency, PostgreSQL capacity, backup integrity, webhook and invoice processing, email delivery and public endpoint health. An external monitor runs outside the primary service host and sends operational alerts. Email delivery is configured and tested; independent paging and a secondary on-call rotation are not claimed.

## Application security

### Authentication and sessions

Passwords are stored using a memory-hard password hash. Sessions use HttpOnly, SameSite=Strict, transport-protected cookies. Mutating authenticated requests require a bound CSRF cookie/header pair and exact-origin validation. Login, registration, recovery, support and payment endpoints are rate limited and use generic responses where account disclosure would create risk.

Registration is invitation-only. A valid invitation creates only a pending, unverified account; compute access still requires verified email and explicit approval.

### Authorization

Every customer resource is resolved against the authenticated owner on the server. Instances, files, logs, metrics, support tickets, usage, balances, payment orders and invoices return not-found for another account where appropriate. Roles are enforced independently for customer and administrator routes.

Browser tools use one-time grants and short-lived deployment- or tool-scoped cookies. Routing comes only from the authoritative deployment record. Grants are revoked on logout, suspension, Stop, Restart, Terminate, failed deployment state and expiry.

### Input and output handling

Servers enforce bounded request bodies, query limits, timeouts and concurrency. Scheduler and lifecycle inputs are typed and validated. Customer text is rendered as text rather than executable HTML. The documentation renderer uses a constrained React parser and does not inject arbitrary HTML. Error responses expose a safe request identifier without stack traces or infrastructure details.

Jupyter uses a separate browser origin and path-scoped authentication. Its reusable service secret stays inside the container. Customer notebooks cannot read the dashboard cookies or address another customer's Jupyter session through an identifier.

## Payment security

Coresome never collects or stores card numbers or CVV values. Card authentication takes place on Revolut Hosted Checkout.

Payment controls include:

- server-side account, billing-profile, tax-policy and price derivation;
- HMAC-signed immutable checkout quotes with expiry;
- exact integer monetary arithmetic;
- a unique provider-creation claim that prevents concurrent duplicate orders;
- raw-body webhook signature verification and bounded timestamp validation;
- a durable unique fingerprint for every webhook event;
- authoritative provider lookup for amount, currency, merchant reference, ownership and state;
- one idempotent paid-credit ledger entry per order;
- append-only ledger and invoice records with database triggers;
- separate paid and promotional credit sources;
- refund and dispute identity, cumulative-bound and duplicate checks;
- one SmartBill `CORE` invoice per eligible payment;
- exact invoice ownership checks before PDF download or resend;
- automated reconciliation of orders, webhooks, credits, invoices and collections.

A browser success URL, interactive response, bank notification or unverified webhook payload cannot grant credit. SmartBill responses are constructed with exact Decimal values. Ambiguous invoice responses stop for reconciliation rather than issuing a replacement.

## Software supply-chain security

Qualified customer images are built from pinned base images and immutable dependency versions.

Publication and promotion require:

- dependency and container vulnerability scanning;
- HIGH or CRITICAL findings blocking publication, except a narrowly documented and content-verified policy classification;
- SPDX SBOM generation;
- signing of the registry manifest digest rather than a mutable tag;
- SBOM attestation and signature verification;
- authenticated private registry access;
- immutable digest pinning in the catalog;
- exact verification of both signed manifest identity and each host's resolved local image ID;
- measured workload and security qualification before catalog activation;
- controlled requalification after an image, driver, toolkit or kernel change.

Production hosts use local image identities and never request a mutable remote tag during container start. Customer environment variables cannot override the instruction that prevents Transformers from downloading unreviewed hub kernel packages.

Supplemental SPDX scans help identify embedded dependencies and distribution-owned package copies. Review these findings against the distro's advisory and the final files before promotion. Preserve the full image scan, supplemental inventory and disposition evidence for the exact digest. [Phase 20 image review](docs/evidence/phase20/runtime-image-review.json)

## Data protection and recovery

### Customer workspace

Each instance receives a separate encrypted local volume with a hard filesystem quota. A unique key is kept outside the customer container and removed during permanent termination.

- Files persist across supported Stop/Start and Restart operations.
- Stop retains the reserved SSD. New instances under the included-resource policy have zero current charges while stopped. Historical contracts keep their recorded terms.
- Terminate destroys the selected instance's encrypted workspace and cannot be reversed.
- Automatic deletion for non-payment is not advertised as active. Legal and retention terms govern exceptional retention.
- A local disk or host failure can make or destroy the workspace; Coresome does not provide automated customer-workspace backup or cross-host recovery.
- Reviewed shared model caches contain only approved public artifacts with pinned revisions and file checksums. The scheduler reserves storage before a host writes to the cache. Customer containers receive read-only mounts, and active or stopped workspaces protect their references from eviction. [Model cache operations](docs/MODEL_CACHE_OPERATIONS.md)

### Infrastructure backups

Encrypted backups include the control, commercial and gateway databases plus required non-secret configuration. They exclude customer workspaces and decrypted encryption keys.

Backup verification includes checksum validation, isolated PostgreSQL restore, a restored-controller health and ledger check, and verification of a second ciphertext replica. Encryption keys remain outside the primary service host and Git. A failed backup does not replace the last known-good snapshot.

Restore procedures are tested for the service plane. They do not turn the current single-service-host deployment into high availability, and they cannot reconstruct a customer instance that used only local storage.

## Production acceptance and assurance status

The 2026-12-25 internal acceptance tested the production path with:

- four hosts and 20 GPUs;
- 20 simultaneous independent single-GPU instances for 1,834.2 seconds;
- 20 unique allocations and zero duplicate claims;
- exact CDI UUID exposure, non-privileged runtime and the complete container profile on all 20 instances;
- eight simultaneous SSH sessions and successful CUDA/PyTorch checks on all 20 instances;
- File Manager, SCP, SFTP, browser terminal and JupyterLab CUDA workflows;
- cross-account not-found/denied checks;
- independent lifecycle, peers, file persistence, billing and mining restoration;
- verified encrypted backup restore and second-replica comparison;
- zero Xid events during the final mining-restoration observation.

Assurance categories remain distinct:

- **Functional validation:** live end-to-end behavior on the production path.
- **Security regression testing:** automated and live assertions for authorization, isolation, profiles and lifecycle invariants.
- **Vulnerability scanning:** dependency, repository, secret and image findings checked against the publication policy.
- **Independent assurance:** external review and certification. This has not been completed.

The current architecture has specific residual risks:

- shared Linux kernel, rootful container daemon and NVIDIA driver;
- absence of verified hardware GPU memory sanitization;
- no independent security review or certification;
- no high availability for the single service host and PostgreSQL deployment;
- no independent pager or secondary on-call rotation;
- public bulk-transfer capacity still traverses the service host rather than a dedicated data plane.

These limits are recorded and tracked rather than concealed behind general security claims.

## Reporting a vulnerability

Report suspected vulnerabilities privately to `support@coresome.eu`. Do not access another account, disrupt workloads, exfiltrate data or include live credentials in the first message. A redacted description, affected URL, UTC time and reproducible steps are sufficient.

Coresome does not claim SOC 2, ISO 27001, PCI DSS, an uptime SLA or another independent certification.

## Related documents

- [Public security model](https://coresome.eu/docs/security-model)
- [Architecture](ARCHITECTURE.md)
- [Detailed security architecture](docs/SECURITY_ARCHITECTURE.md)
- [Threat model](docs/THREAT_MODEL.md)
- [Security risk register](docs/SECURITY_RISK_REGISTER.md)
- [Independent review package](docs/SECURITY_AUDIT_PACKAGE.md)
- [Production acceptance](docs/PRODUCTION_ACCEPTANCE.md)
- [Production readiness](docs/PRODUCTION_READINESS.md)


## Managed inference release candidate

API keys are deployment-scoped, generated with 256 random bits, and stored as hashes. The gateway checks current ownership, approval, funding, key state and deployment readiness. It builds an allowlisted request for the scoped, host-key-verified SSH application bridge. The engine is bound to workload loopback and uses a separate workload-only token. The gateway limits request bodies, response bytes, stream lifetime, idle time and concurrent requests. Usage records contain outcome, counters and timing. Infrastructure APIs, tenant routes, and existing registration and MFA policies keep their separate authorization boundaries. [Inference API contract](docs/INSTANCE_INFERENCE_API.md) · [Release acceptance](docs/PHASE_23_2_FINAL_INFERENCE_AND_TRAINING_CLOSURE.md)
