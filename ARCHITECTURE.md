# Coresome Architecture

Coresome is a GPU compute platform that assigns physical NVIDIA devices to customer instances through a single authoritative scheduler. This document describes the current production architecture and the constraints that govern change. Customer-facing behavior is documented at [coresome.eu/docs](https://coresome.eu/docs).

## Design goals

The architecture is designed to provide:

- exclusive, exact GPU allocation rather than capacity inferred from a model name;
- one atomic reservation for GPU UUIDs, CPU, RAM, local storage and compute ports;
- independent per-instance lifecycle without disturbing sibling workloads or idle GPUs;
- encrypted local customer storage with a hard quota;
- a narrow boundary between public customer services and infrastructure control;
- reusable, digest-pinned AI and development images;
- exact, reconcilable billing and payment records;
- horizontal growth by qualifying additional hosts, not by adding host-specific customer logic.

## Model selection

The commercial service evaluates persisted model configurations against a single live scheduler snapshot, signed image contracts and verified cache readiness. Available configurations are ordered with the smallest tested GPU count first. A catalog link supplies the selected offer and model configuration to the deployment wizard. The quote and scheduler still validate the exact selection before reserving capacity.

Multi-GPU inference can distribute one model with tensor or pipeline parallelism or serve complete replicas independently. Each mode has its own qualified GPU count, topology and runtime. See the [model catalog architecture](docs/MODEL_CATALOG.md) and [fleet measurements](docs/MULTI_GPU_BENCHMARKS.md).

## System context

~~~mermaid
flowchart TB
    subgraph Public["Public and customer edge"]
        browser["Browser"]
        sshClient["SSH / SCP / SFTP client"]
        web["Web application and public API"]
        sshIngress["Public SSH ingress"]
    end

    subgraph Platform["Coresome service plane"]
        commercial["Commercial service"]
        gateway["Workspace gateway"]
        scheduler["Authoritative scheduler"]
        database[("PostgreSQL 17")]
        checkout["Revolut Hosted Checkout"]
        invoice["SmartBill"]
        mail["Transactional email"]
    end

    subgraph Host["One qualified GPU host"]
        agent["Host agent"]
        customer["Customer container"]
        volume["Encrypted local workspace"]
        miner["Independent per-GPU miners"]
        gpu["NVIDIA GPUs and CDI devices"]
    end

    browser -->|"HTTPS"| web
    sshClient -->|"SSH"| sshIngress
    web --> commercial
    web --> gateway
    sshIngress --> gateway
    commercial --> scheduler
    gateway --> scheduler
    commercial --> database
    scheduler --> database
    commercial --> checkout
    checkout -->|"signed webhook"| commercial
    commercial --> invoice
    commercial --> mail
    scheduler -->|"outbound mTLS"| agent
    agent --> customer
    agent --> volume
    agent --> miner
    customer --> gpu
    miner --> gpu
~~~

The public web edge cannot call the infrastructure administration API. The commercial service holds a deliberately narrow scheduler credential that supports catalog snapshots and compute lifecycle operations. Host agents connect outbound over mutually authenticated TLS; physical hosts do not listen for public management traffic.

The browser-based Coresome administration interface is part of the same public HTTPS commercial application. It reuses the authenticated owner session, requires the immutable administrator role and completed TOTP MFA on the server, and asks for a fresh MFA confirmation only when a sensitive write is performed outside the configured freshness window. The scheduler, database, host-agent and infrastructure administration interfaces remain private and are not proxied through that public route.

## Service responsibilities

| Component | Owns | Must not control |
| --- | --- | --- |
| Web frontend | Rendering, browser state, user actions and documentation | Trusted prices, ownership, host or GPU selection, availability |
| Commercial service | Accounts, approvals, sessions, support, catalog, pricing, billing, invoices, customer API and role/MFA-protected public administration | Docker socket, host devices, mining credentials or infrastructure administration |
| Authoritative scheduler | Resource admission, exact UUID claims, transactions, fencing, lifecycle and host commands | Payment crediting, UI state or unrelated VPS services |
| Host agent | Local container, CDI, encrypted storage, network policy, telemetry and mining transitions | Other hosts, customer browsers or fleet-wide scheduling |
| Workspace gateway | Authenticated terminal, files, Jupyter and application routes | Arbitrary destinations, GPU allocation or billing records |
| Public SSH broker | Public-key authentication, exact deployment lookup, leases and session policy | Host administrative access or forwarding tunnels |
| PostgreSQL | Durable scheduling, accounts, lifecycle, usage, payments, invoices and audit state | Direct public access |

## Provisioning sequence

~~~mermaid
sequenceDiagram
    actor Customer
    participant Web as Commercial service
    participant DB as PostgreSQL
    participant Scheduler as Scheduler
    participant Agent as Host agent
    participant Runtime as Docker / CDI

    Customer->>Web: Request a qualified configuration
    Web->>Scheduler: Revalidate price, ownership and capacity
    Scheduler->>DB: Begin reservation transaction
    Scheduler->>DB: Claim exact GPU UUIDs, CPU, RAM, storage and port
    DB-->>Scheduler: Commit one fenced allocation
    Scheduler->>Agent: Prepare immutable command
    Agent->>Runtime: Verify image and exact CDI devices
    Agent->>Runtime: Start hardened container and encrypted workspace
    Agent->>Runtime: Verify profile and customer session path
    Runtime-->>Agent: Validation result
    Agent-->>Scheduler: Acknowledge ready or fenced failure
    Scheduler-->>Web: Authoritative instance state
    Web-->>Customer: READY and access details
~~~

Provisioning is not billable. A runtime, image, device, security-profile or session mismatch prevents readiness. The customer view is derived from acknowledged scheduler and host state, not from a client timer.

## Allocation and capacity model

### Stable device identity

Each physical GPU is identified by its NVIDIA UUID. PCI bus address, NUMA node, PCIe ancestry, negotiated link and IOMMU group are recorded for placement and security context. They do not replace UUID identity.

The host regenerates CDI configuration before the container runtime starts so device-node numbering after reboot cannot swap UUID mappings. The container receives explicit native CDI names for the reserved UUIDs. A broad device selector is prohibited.

### Atomic resource reservation

A reservation is admitted only when all required resources are available on one compatible host:

- exact qualified GPU UUIDs;
- CPU, system RAM and swap;
- included and additional encrypted local storage;
- one compute port;
- one qualified template, model configuration and image identity;
- sufficient infrastructure and remaining-package margin.

Unique constraints protect GPU claims, allocation ports and active instance resources. Database transaction serialization, idempotency keys and monotonic fence tokens close browser and concurrency races. The UI is never an authority for capacity.

### Resource fairness

CPU, RAM and storage are reserved proportionally to requested GPU count. Capacity qualification distinguishes hardware-qualified GPUs from GPUs that can receive the full configured standard package at the same time. A large allocation cannot consume capacity needed to preserve the documented package for remaining qualified GPUs.

Pricing and resource policy are versioned. Accepted deployments retain an immutable snapshot even when later policies change.

### Topology

Same-NUMA placement remains mandatory for the measured PyTorch, JupyterLab and vLLM configurations on RTX 5080 hosts. Cross-NUMA configurations remain excluded until new hardware/driver qualification supports widening the catalog. A GPU model match on one host is not evidence that another host has the same qualified topology or count.

## Instance lifecycle

The scheduler records explicit, fenced states and separate usage intervals.

- **Preparing and Starting:** resources are held; provisioning is not charged.
- **Ready:** runtime, device, security and session checks passed; billable running use may begin.
- **Stopping and Stopped:** shutdown is confirmed, compute resources are released and encrypted storage remains on the original host.
- **Restarting:** the existing workspace is preserved while the verified runtime is restored.
- **Terminating and Terminated:** only the target container, workspace, key and reservations are removed after acknowledgement.
- **Interrupted or failed:** uncertain resources remain fenced until reconciliation or cleanup is acknowledged.

A stopped workspace is tied to its original storage host. Start can select another free qualified GPU on that host, but it never moves the workspace to a different host.

## Storage architecture

Each instance receives a dedicated preallocated local volume encrypted with LUKS2 using the validated PBKDF2 path. The key is generated as 64 ASCII hexadecimal bytes and supplied with an explicit 64-byte key-file length for format and open. The mounted ext4 filesystem enforces the hard quota.

The storage backend exposes a small interface for preparation, usage, capacity and removal, keeping scheduling and lifecycle logic independent from physical media. Current commercial instances use only local NVMe/SSD on the GPU host.

- Durable writes belong under `/workspace`.
- Container root, `/etc` and `/root` remain read-only.
- Time-limited fallback caches may use bounded tmpfs.
- Reviewed shared model caches are read-only and separated from customer quota.
- Stop preserves the encrypted volume and releases compute once shutdown is confirmed. New instances under the included-resource policy have zero current compute and storage charges while stopped. Historical contracts keep their recorded terms.
- Terminate removes the volume and key.
- Platform backups exclude customer workspaces; local encryption is not a backup service.

The scheduler admits shared model imports and workspace allocations in the same serialized storage transaction. Each import reserves the full artifact size plus staging overhead on the host's workspace filesystem. The agent checks the physical reserve before and during writes. The scheduler releases the import's commitment after a terminal agent result and a fresh sample of the same filesystem. [Model cache operations](docs/MODEL_CACHE_OPERATIONS.md)

## Idle GPU capacity and mining

A healthy unallocated GPU runs one independent Pearl mining container. This preserves a measurable background-use baseline without sharing one miner container across GPUs.

Before a customer allocation, host verification confirms exact CDI exposure and that no miner container remains for the selected UUIDs. Before stopping an idle GPU, the host snapshots container identity and the configured power limit so a failed transition cannot corrupt an unrelated GPU. After confirmed cleanup, only the released GPU's miner is restored.

There is no fleet-wide mining restart during normal instance provisioning, Stop, Start, Restart or Terminate.

## Customer workspace access

Browser access uses the gateway, not a direct host listener.

- The commercial service owns account and deployment authorization.
- The gateway accepts a deployment/tool selector, never an arbitrary target.
- One-time codes are carried in URL fragments and exchanged for scoped cookies.
- Jupyter runs on container loopback behind a fixed bridge and separate browser origin.
- File operations are rooted at `/workspace` and use fd-relative, no-follow handling.
- Terminal input, output and customer files are not recorded for analytics.
- Grants are revoked on logout, suspension, non-ready lifecycle transitions and expiry.

Public SSH terminates at a dedicated ingress. It resolves only an authoritative READY deployment, uses short-lived workload credentials and can authenticate customer commands only on standard session and SFTP channels. Forwarding, agent-forwarding and tunnel channels are denied.

## Commercial and financial architecture

The commercial service is the authority for customer identity, account status, catalogs, pricing, usage presentation, payments, invoices and support. The control-plane token it uses cannot enroll hosts, change agent configuration, revoke PKI or expose infrastructure administration.

The financial path is:

~~~mermaid
flowchart LR
    quote["Immutable checkout quote"] --> order["Payment order"]
    order --> checkout["Revolut Hosted Checkout"]
    checkout --> webhook["Signed webhook"]
    webhook --> verify["Authoritative provider lookup"]
    verify --> credit["Idempotent paid-credit entry"]
    credit --> usage["Exact-unit usage reconciliation"]
    credit --> invoice["One SmartBill CORE invoice"]
    invoice --> pdf["Original PDF retrieval"]
    pdf --> delivery["Billing email and authenticated download"]
~~~

Browser redirects and webhook payload amounts are not financial authority. Provider lookup, exact currency and minor-unit amount, immutable quote, account and merchant reference must agree. Unique event fingerprints and ledger idempotency keys prevent double credit and duplicate invoice effects. Paid and promotional ledgers remain separate.

## Data ownership and recovery

PostgreSQL is the production authority for scheduler, commercial and gateway databases. Each service has its own database and least-privilege role. A bounded PostgreSQL 17 service on the shared service host provides isolation and recovery, but it is not a high-availability deployment.

Host agents also retain local claims. If the control plane is unavailable, a host refuses to release or reallocate uncertain GPUs and does not restart mining on resources that may still be in use.

Backups encrypt database dumps and configuration off-host, verify checksums, restore the databases into an isolated environment and live-start a restored controller. A second host keeps only ciphertext. Encryption keys stay outside the primary host and Git. Recovery objectives for the service plane are separate from the absence of customer-workspace backup.

## Trust boundaries

~~~mermaid
flowchart TB
    untrusted["Untrusted public traffic"] --> edge["Public HTTPS and SSH edge"]
    edge --> app["Account-scoped application services"]
    app --> control["Private scheduler and agent transport"]
    control --> host["Host root, Docker daemon and NVIDIA driver"]
    host --> tenant["Customer container and assigned GPU"]
    host --> miner["Mining containers"]
    host --> storage["Encrypted local volumes"]
~~~

The most important boundary is inside each GPU host. Native Docker containers share the running Linux kernel and NVIDIA driver. Capability dropping, seccomp, AppArmor, read-only roots and private namespaces reduce reachable surface, but a kernel, daemon or driver compromise can cross that boundary. Coresome does not describe native containers as virtual machines.

Exact GPU allocation is not hardware sanitization. Residual GPU memory is not treated as erased because the container stopped or a memory-marker scan failed to match. Sanitization-sensitive workloads remain outside the supported claim until a supported reset procedure has been qualified on isolated canary hardware.

## Deployment model

Apps resolves a model to all of its measured host, GPU family, GPU count and runtime configurations. A structural qualification pass retains eligible configurations through capacity changes. A separate live check validates the scheduler's available GPUs, topology, staged model revision and included resources. The browser groups identical packages while retaining an explicit location choice. A signed quote binds the selected offer to the exact runtime and pricing contract, and the scheduler revalidates that contract at deployment.

The Creator Studio workload persists project versions, references, generation settings and idempotent queue operations on the encrypted instance volume. Clip extensions submit the continuation jobs and their dependent assembly in one transaction. Each continuation consumes the preceding native final frame. The assembly retains the source clips as separate outputs. On TI2V, the estimate can advertise a bounded series for an approximate duration. The queue checks the full request against timeline, quota and storage limits before accepting it. The edited exporter keeps the source clip and records upscaling and interpolation as output properties. Multi-hour exports remux bounded repetitions of an existing MP4 and validate timestamps before publishing the finished file. These operations use the existing instance reservation.

The shared Creator Studio application uses one capability registry for the measured renderer profiles and common project, narration, audio, caption and export tools. Exact host, GPU family and count, signed renderer digest, local image ID, resources and cache pins determine the native settings displayed by the browser. The Qwen3 planner runs on the included CPU with a read-only model cache while the rendering operation is idle.

The agent stages the same narration package for all qualified video scopes using the existing read-only runtime mount. The package comes from a signed and SPDX-attested image digest. The operator verifies it and shares its files through immutable hardlinks on each serving host. Workspace data and rental snapshots remain in their original boundaries. New instances and the next Stop/Start of a retained workspace load the current helper bundle. [Creator Studio parity acceptance](docs/PRODUCT_QUALIFICATION.md)

The managed inference release candidate adds a separate commercial credential store and a versioned gateway route. The route authorizes the account, deployment, key hash, billing and lifecycle against the commercial service before using the existing forced SSH application bridge. The exact qualified vLLM model starts inside the owned container on loopback. Stream authorization refresh and bounded admission limit the effect of disabled credentials and runtime failure. The scheduler and GPU-hour billing remain authoritative. [Inference API contract](docs/INSTANCE_INFERENCE_API.md)

The Ollama Playground streams through the existing deployment and browser-session authorization path. The workload application permits a fixed loopback inference route, validates chat settings and applies bounded concurrency. Dataset validation and adapter training execute inside the encrypted developer workspace. Training uses the read-only pinned model cache and writes only local adapter, metrics and checkpoint artifacts. Release and qualification status are tracked in [production acceptance](docs/PRODUCT_QUALIFICATION.md).

The host agent writes the managed application profile to the read-only runtime configuration after validating the signed image, exact GPU assignment and model cache revisions. Wan T2V-A14B uses component placement on RTX 4090 and direct CUDA layer placement on the measured RTX 5080 configurations. Training Studio fixes the adapter method at the deployment profile and uses the existing gateway and workspace. [Current release and scope evidence](docs/PRODUCT_QUALIFICATION.md)

Production services run from immutable release directories under isolated systemd units. Database migrations and service changes use a verified encrypted backup, a recorded rollback target and the smallest restart set. Static documentation changes replace only the frontend release target and require no service restart.

An exact model configuration can bind a separately qualified runtime to one host, GPU family and count. The commercial service checks the sealed runtime identity, included resource package and the approved cache revision before issuing a signed quote. Allocation retains the accepted contract so that Stop and Start keep the original workload identity. A model-specific qualification does not replace the generic application image or widen any other model's hardware scope.

Automatic placement for same-NUMA contracts ranks GPU groups within each NUMA node before reservation. The scheduler revalidates the exact GPU set in the allocation transaction. This applies to retained Stop/Start when a suitable pair is available on the original host.

Normal Coresome deployment does not restart unrelated websites, containers, the database engine, private networking, the shared edge proxy or global firewall tables. GPU driver, kernel and Container Toolkit changes require a separate maintenance and canary qualification process.

## Availability and scale

The current deployment has one service-host failure domain. PostgreSQL, the scheduler and public services are not automatically highly available. External monitoring checks availability and backup health from outside that failure domain, but independent paging and redundant services remain operational improvements.

Scale is achieved through data-driven host enrollment and exact-scope qualification. A larger fleet requires:

- redundant service and database domains before availability claims;
- a dedicated authenticated bulk-data path before public bandwidth exceeds the measured control-host capacity;
- larger failure-domain coverage for monitoring and paging;
- continued same-host topology qualification for distributed workloads.

No unimplemented scale feature is represented as deployed.

## Related documents

- [Security architecture](SECURITY.md)
- [Detailed security assessment package](docs/SECURITY_AUDIT_PACKAGE.md)
- [Threat model](docs/THREAT_MODEL.md)
- [Security risk register](docs/SECURITY_RISK_REGISTER.md)
- [GPU scheduler](docs/GPU_SCHEDULER.md)
- [Instance lifecycle](docs/INSTANCE_LIFECYCLE.md)
- [Payment architecture](docs/PAYMENT_ARCHITECTURE.md)
- [Operations index](docs/internal/OPERATIONS_INDEX.md)
- [Production acceptance](docs/PRODUCTION_ACCEPTANCE.md)
