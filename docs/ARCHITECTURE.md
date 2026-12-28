# Coresome Platform Architecture

This is the engineering reference for the production Coresome platform. It supersedes the historical phase-by-phase architecture descriptions retained in release reports. The concise repository overview is [ARCHITECTURE.md](../ARCHITECTURE.md).

## Creator Studio generation and transfer

The exact model and GPU scope select an instance-local renderer. The native canvas selects a list of qualified frame counts. The browser derives its choices and selected duration from that list. Backend validation independently checks the same pair before queuing work. The native worker writes one result, then the delivery encoder handles aspect crop, upscaling or supported frame conversion. Final-frame continuation is available only on conditioned renderers. Only the new TI2V service advertises target durations. It appends whole qualified clips, with a dependency on each preceding native frame. The existing I2V service supports one additional clip per request. The [model matrix](CURRENT_MODEL_CAPABILITIES.md) separates native production from delivery formats.

Persistent queue and project records remain inside the encrypted workspace. After a temporary connection loss Studio reports unknown status until it receives a fresh queue snapshot. New eligible deployments receive an account-specific transfer grant. The gateway signs an owner receipt, and the receiving Studio validates the sealed archive and local storage before importing. Both services must allow the account. The same-account T2V-A14B to I2V-A14B workflow is enabled for the reviewed Founding Beta cohort. See the [transfer design and limits](PRODUCT_QUALIFICATION.md#portability-boundaries).

## Application capabilities and access

The [commercial catalog](CORESOME_FINAL_COMMERCIAL_CAPABILITIES.md) records qualified choices. The scheduler rechecks capacity at reservation. A public configuration can temporarily lack an available CPU, RAM or storage package. The browser displays the resources in the signed review before charging. A saved workspace keeps its own installed application contract.

The workspace proxy authorizes a fixed chat route and requires CSRF protection for changes. A named history belongs to a model in the deployment’s local workspace. The helper reads older histories as the main conversation. Version checks prevent stale edits or a late stream from overwriting a newer conversation. A client seeing an older manifest must continue to use its original controls. Guided training reports stages from actual worker events and checkpoints. Only measured steps have a numeric total.

Inference API admission requires the commercial profile, account authorization, a READY deployment and a valid deployment-scoped credential. The [release candidate](INSTANCE_INFERENCE_API.md) remains gated. The [production acceptance record](CORESOME_SECURITY_AND_PRODUCTION_ACCEPTANCE.md) covers the trust boundary and outstanding checks.

## Production topology

Coresome uses one authoritative scheduler, a separate commercial service, a workspace gateway, a public SSH broker, PostgreSQL 17 and host agents on GPU nodes.

~~~mermaid
flowchart LR
    public["Public HTTPS application"] --> commercial["Commercial service"]
    public --> gateway["Workspace gateway"]
    ssh["Public SSH ingress"] --> gateway
    commercial --> control["Scheduler and control plane"]
    gateway --> control
    commercial --> pg[("PostgreSQL 17")]
    control --> agents["GPU host agents"]
    agents --> workloads["One customer container per allocation"]
    agents --> storage["Local LUKS2 workspaces"]
    agents --> miners["One independent miner per unallocated GPU"]
    commercial --> providers["Payment, invoice and email providers"]
~~~

The public edge handles the customer website, authenticated API and approved workspace paths. Infrastructure management connections are separate, authenticated and unavailable from the public listeners.

The shared service host also runs unrelated production services. Coresome therefore owns isolated users, systemd units, release directories, databases, credentials, backups, logs and resource limits. A Coresome deployment must not restart the shared container daemon, Caddy, database container, private network daemon or unrelated application containers.

## Authority and service boundaries

| Service | Authority | Isolation |
| --- | --- | --- |
| Commercial service | Accounts, roles, sessions, approvals, support, catalog presentation, pricing, billing, payments, invoices and customer API | Dedicated systemd user and sandbox, narrow scheduler credential, no host devices or container socket |
| Scheduler/control plane | Inventory, scheduler admission, allocation claims, lifecycle, fences, host commands, usage intervals and telemetry | Dedicated service and database authority; administration is not public |
| Host agent | Local container, GPU, storage, network, telemetry and mining operations for one host | Outbound mTLS only; local claims retained while disconnected |
| Workspace gateway | Authorized terminal, File Manager, Jupyter and guided application connections | Dedicated user and database; accepts only deployment/tool selectors |
| Public SSH broker | Authenticated public SSH/SCP/SFTP sessions for READY deployments | No forwarding, no host administration, short-lived workload credentials |
| PostgreSQL 17 | Durable control, commercial and gateway state under separate databases and roles | Bound to a private listener with least-privilege application roles |

The browser and public API cannot select a host or GPU. The commercial backend resolves ownership and accepted price, then calls the scheduler. The scheduler revalidates every resource in the same transaction that creates claims and commands.

The browser administration UI/API is part of the commercial service at the same `https://coresome.eu` origin. It authorizes the immutable user identity and stored role, requires a TOTP-verified session, applies fresh MFA to sensitive writes and never proxies to the private scheduler or infrastructure-administration listener. The private recovery path remains available for infrastructure maintenance.

## Scheduler and resource model

A deployment transaction reserves:

- exact qualified NVIDIA UUIDs;
- one compatible physical host;
- GPU-proportional CPU, system RAM, swap and local storage;
- one compute port;
- the accepted template, image identity, topology and pricing snapshot;
- the desired per-GPU mining transition and a preparation command.

The schema enforces unique GPU claims, unique ports and active-resource ownership. Transaction serialization prevents two concurrent writes from committing the same resource. Every command carries an idempotency key and a fence epoch. A resource that may have reached a host is not released merely because a timeout or heartbeat expires; cleanup must be acknowledged.

Host enrollment uses per-host certificates. Requests carry a nonce and timestamp, replay state is persisted, and rotation uses a bounded overlap. A revoked host certificate fences further commands.

## Container runtime

Customer workloads use the v3 native Docker profile.

Required properties are:

- explicit native CDI device names for each reserved GPU UUID;
- immutable local image ID with remote pull disabled;
- non-privileged runtime;
- read-only container root, `/etc`, `/root` and runtime files;
- Linux PID, IPC, mount and network namespaces;
- the eight-capability allowlist;
- Docker built-in seccomp and `docker-default` AppArmor;
- `no-new-privileges`;
- CPU, RAM, swap, PID, tmpfs, log, OOM and storage limits;
- no Docker socket, host device, management mount or private infrastructure network;
- the checksum-pinned SSH audit compatibility shim and forced session wrapper.

The host inspects the resulting container before readiness. Drift in any required property blocks the instance and starts no billable usage.

Self-hosted alternative runtimes that failed exact-device qualification are not schedulable. Rootless Docker is not the fleet baseline. gVisor/nvproxy is not enabled because its measured CDI behavior exposed unrequested GPUs.

## GPU, NUMA and mining

NVIDIA UUIDs are the durable resource identity. PCI bus position, NUMA node, PCIe ancestry, negotiated link and IOMMU group are recorded as placement and security context.

Each unallocated healthy GPU has one independent Pearl systemd unit and container. Reservation runtime-masks only the selected units, verifies no corresponding mining container remains and stops the exact containers. Cleanup unmasks and restores only released UUIDs. Unrelated mining container IDs and 320 W power limits are compared before and after lifecycle actions.

Rigs with RTX 5080 GPUs require same-NUMA placement for PyTorch, JupyterLab and vLLM because qualified distributed configurations use that topology. Rigs 1 and 2 support their separately measured same-host counts. Template qualification records the exact host, model, count, driver, image and topology; matching only a GPU family is insufficient.

## Storage backend

The `StorageBackend` interface separates preparation, metering, capacity and removal from the scheduler. The production implementation uses local host storage:

1. generate a 64-byte ASCII hexadecimal key;
2. create a preallocated volume;
3. format LUKS2 with the explicit PBKDF2 KDF and explicit key length;
4. open the encrypted device and format ext4 for the instance quota;
5. mount it into `/workspace`;
6. close and remove only that instance during permanent termination.

The filesystem itself limits actual usage, so partial uploads and application writes consume the same quota. Stop confirms shutdown before releasing compute, preserves the volume and bills the reserved SSD. Start reacquires GPU and compute capacity on the same storage host.

Reviewed model caches are separate read-only mounts with explicit artifact budgets. They contain only public, explicitly redistributable models with immutable revisions and measured SHA-256 manifests.

## Workspace and public SSH

The gateway is a policy enforcement point, not a scheduler or generic proxy. The commercial service authorizes an account, deployment and tool. The gateway exchanges a one-time fragment code for a scoped cookie, verifies deployment identity and rechecks authorization throughout the session.

- Terminal uses a real PTY.
- File Manager and forced file commands are rooted at `/workspace`.
- Jupyter listens on container loopback behind a fixed per-deployment bridge.
- Guided applications expose only reviewed model IDs, bounded inputs and fixed loopback services.
- No customer content or terminal stream is recorded for analytics.

Public SSH resolves an authoritative READY deployment and issues a fresh, short-lived credential for that workload. The ingress verifies the deployment's unique host key. Customer sessions cannot ask the broker for a destination and cannot enable TCP, remote, agent, X11 or tunnel forwarding.

## Commercial data and financial authority

The commercial database owns account identity, approval, roles, sessions, SSH public keys, support tickets, billing profiles, quote versions, payment orders, invoice records, promotional grants and commercial audit events.

The scheduler database owns infrastructure inventory, placement, claims, fences, lifecycle commands, usage intervals and infrastructure audit events. There is no second scheduler.

~~~mermaid
sequenceDiagram
    participant Browser
    participant Commercial
    participant Database
    participant Revolut
    participant SmartBill

    Browser->>Commercial: Purchase request
    Commercial->>Database: Persist immutable quote and order
    Commercial->>Revolut: Create Hosted Checkout
    Revolut-->>Browser: Complete payment off-site
    Revolut->>Commercial: Signed webhook
    Commercial->>Revolut: Authoritative order lookup
    Commercial->>Database: Append one idempotent paid-credit entry
    Commercial->>SmartBill: Create one CORE invoice
    SmartBill-->>Commercial: Original invoice identity and PDF
    Commercial->>Commercial: Queue email and collection reconciliation
~~~

Quote, amount, currency, tax, exchange-rate snapshot, merchant reference and account must match before credit is posted. A repeated event, browser refresh or ambiguous response cannot create a duplicate ledger entry or invoice. Corrections are append-only records.

## Monitoring and backup

Monitoring collects host heartbeat, GPU telemetry, allocation/mining consistency, container identity, storage headroom, PostgreSQL health, payment and invoice lag, email delivery and backup state. The external monitor runs outside the primary service host and checks public and private health from its own failure domain.

Backups encrypt all three PostgreSQL dumps and required configuration, verify checksums, run restore and controller-start checks and copy ciphertext to a second host without decryption keys. Keys remain outside Git and the primary service host. Infrastructure restore is not customer-workspace recovery.

## Current limits

- One service host contains the scheduler, commercial services and PostgreSQL; no automatic failover exists.
- The current control path also carries interactive file traffic; large-scale bulk transfer requires a separate data service.
- Email alerting is live, but an independent pager and secondary on-call rotation remain unconfigured.
- Native containers share the host kernel and NVIDIA driver.
- GPUs remain classified without verified hardware memory sanitization.
- Customer workspaces have no automated backup or cross-host recovery.
- The independent security assessment has not been completed.

## Historical architecture

Reports named `PHASE_*_REPORT.md` preserve the decisions, failures and evidence for earlier releases. They are useful for understanding why controls exist but are not authoritative where the current architecture, [Phase 14 acceptance](PHASE_14_FINAL_PRODUCTION_ACCEPTANCE.md) or [Phase 15 readiness](PHASE_15_CLOSED_BETA_READINESS.md) supersedes them. See [DOCUMENTATION_INDEX.md](DOCUMENTATION_INDEX.md).
