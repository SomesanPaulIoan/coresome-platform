# Coresome

**Owned GPU cloud infrastructure for AI, machine learning and high-performance Linux workloads.**

Coresome is a production-oriented GPU compute platform operated directly by its engineering team. The platform combines exact NVIDIA GPU allocation, encrypted local storage, isolated customer workspaces, qualified AI environments, deterministic scheduling and integrated billing on infrastructure owned and operated by Coresome.

[Website](https://coresome.eu) · [Documentation](https://coresome.eu/docs) · [Architecture](ARCHITECTURE.md) · [Security](SECURITY.md) · [Contributing](CONTRIBUTING.md)

## Founding Beta qualification

[Release and limitations](docs/PHASE_24_3_FINAL_COMMERCIAL_ACTIVATION_REPORT.md) · [Hardware packages and rates](docs/CORESOME_FINAL_COMMERCIAL_CAPABILITIES.md) · [Requirement ledger](docs/CORESOME_MASTER_REQUIREMENTS_CLOSURE.md) · [Authenticated acceptance](docs/CORESOME_SECURITY_AND_PRODUCTION_ACCEPTANCE.md)

The [instance Inference API](docs/INSTANCE_INFERENCE_API.md) and [Creator project transfers](docs/PRODUCT_QUALIFICATION.md#portability-boundaries) are live for the explicitly enrolled Founding Beta cohort on eligible new instances. Check the controls in your instance. A retained workspace can have an older runtime. Use **Continuous shot** on 832×480 with four RTX 4090s for 49, 81 or 121 frames. The native 720p option supports 49 frames.

## Product experience

Start with [Apps](https://coresome.eu/apps) to compare qualified setups for a model, or [GPU Cloud](https://coresome.eu/gpus) to choose hardware first. Review the exact resources and signed price before launch. The console brings together instance access, persistent files, balances and usage. Creator Studio, Playground and Training Studio use the tools supported by each deployment.

See the [current model and rate matrix](docs/CURRENT_MODEL_CAPABILITIES.md) for exact GPU choices, native frame counts, export limits and pricing. The [Creator Studio guide](web/src/docs/content/creator-studio-projects.md) explains continuous shots, project planning, audio and delivery. The [qualification index](docs/PRODUCT_QUALIFICATION.md) links measurements, prior reviews and acceptance still requiring an operator.

For component development, run the web development server and open `/design-system`. Keep the gateway palette synchronized with `python3 scripts/phase24/sync_tokens.py --check`.

## Mission and vision

Coresome exists to make dedicated GPU compute affordable and accessible without adding unnecessary infrastructure intermediaries. Customers should be able to reserve the physical GPUs they need, start productive work quickly and understand exactly what they are paying for.

The product is built around direct operation, transparent pricing and automation that is safe enough for production infrastructure. The long-term vision is a distributed fleet of qualified GPU hosts spanning multiple locations, all managed through the same scheduler, security model, customer lifecycle and financial controls.

## Current platform

Coresome currently operates **four self-managed Linux GPU hosts with 20 physical NVIDIA GPUs**. The production platform includes:

- exact single-GPU and same-host multi-GPU allocations;
- RTX 4080, RTX 4080 SUPER, RTX 4090 and RTX 5080 capacity;
- NVIDIA CDI device exposure and digest-pinned container runtimes;
- encrypted local SSD workspaces with hard quotas;
- browser terminal, File Manager and JupyterLab access;
- public SSH, SCP and SFTP with per-deployment host keys;
- qualified CUDA, PyTorch, vLLM, Ollama, ComfyUI, Whisper and fine-tuning environments;
- independent per-GPU mining for idle capacity;
- Revolut Hosted Checkout, SmartBill invoicing and an exact append-only ledger;
- fleet, GPU, database, backup and external health monitoring;
- PostgreSQL-backed scheduling, commercial and workspace services;
- atomic reservations protected by database constraints and fencing.

The public website and documentation are available at [coresome.eu](https://coresome.eu). Customer compute remains invitation-only and requires account approval. Coresome has completed an internal production-acceptance program, while an independent security assessment and explicit acceptance of the documented residual risks remain outstanding before unrestricted multi-tenant availability.

From Apps, customers choose a model, compare every commercially qualified setup by location and capacity, and request a signed quote for a selected offer. GPU Cloud provides the separate hardware-first workflow. Reviews record the actual included CPU, RAM and workspace and the measured workloads for each qualifying scope. [Live model catalog](https://coresome.eu/docs/model-catalog) · [Advanced AI catalog](docs/ADVANCED_MODEL_CATALOG.md) · [Cross-architecture compatibility](docs/CROSS_ARCHITECTURE_MODEL_COMPATIBILITY.md)

## Why Coresome

Coresome is built to remove avoidable layers between a customer workload and the GPU that runs it.

- **Directly operated infrastructure.** Coresome owns and operates the GPU hosts and the software that schedules them.
- **No unnecessary intermediaries.** Customers reserve capacity directly from the platform that operates the hardware and owns the scheduler.
- **Automation over manual operations.** Provisioning, recovery, monitoring, accounting and lifecycle changes use fenced, repeatable automation.
- **Dedicated physical GPUs.** Every reservation assigns exact NVIDIA UUIDs to one customer instance for its lifetime.
- **Predictable pricing.** GPU-hour, included CPU/RAM/storage and additional storage are calculated by one backend pricing engine and captured in immutable deployment snapshots.
- **Atomic capacity.** GPU, CPU, RAM, storage and port ownership are reserved together in one database transaction.
- **Efficient utilization.** Healthy GPUs that are not rented run an independent background miner until they are needed.
- **Independent lifecycle.** Starting, stopping or terminating one instance never restarts unrelated containers, miners, the GPU driver, Docker or the physical host.
- **Automated recovery.** Commands are idempotent and fenced; uncertain resources remain held until acknowledged cleanup completes.
- **Long-term scale.** Capacity is data-driven, so qualified hosts can be added without changing customer lifecycle semantics.
- **Sustainable economics.** Direct ownership, measured utilization and simple service boundaries keep operations understandable and cost-effective.
- **Customer control.** Customers control the code, models, environments, data and service configuration inside their isolated instance.
- **Developer-first delivery.** Customers can work through a browser, OpenSSH, SCP, SFTP or VS Code Remote SSH without building their own host platform.
- **Documented boundaries.** Public documentation describes what the platform does, what it guarantees and where shared infrastructure creates residual risk.

## Product overview

| Product area | Current capability |
| --- | --- |
| GPU compute | One to six same-host GPUs in a supported configuration, scheduled against exact physical devices and measured capacity. |
| Workspace | Read-only container runtime with durable writes under encrypted `/workspace`, enforced quota and standard package resources. |
| Connections | Web Terminal, File Manager, JupyterLab, guided application workspaces, public SSH, SCP and SFTP. |
| AI environments | Ubuntu + CUDA, PyTorch, JupyterLab, vLLM, Ollama, ComfyUI image/video, Whisper, LoRA and QLoRA fine-tuning. |
| Models | A live qualified catalog with exact revisions, precision, VRAM, topology and cache status. Unsupported combinations fail closed. |
| Storage | Local LUKS2-encrypted SSD on the same host as the GPUs; Stop preserves files, Terminate destroys them permanently. |
| Billing | Prepaid USD credits, separate promotional credit, Revolut Hosted Checkout and automatic SmartBill invoices with original PDF delivery. |
| Operations | Owner administration through the public HTTPS application with role, MFA and fresh step-up; support, lifecycle events, telemetry, GPU health, backups and external checks. |
| Public API | Read-only catalog, availability, pricing, template and model endpoints. |

The guided FLUX.2 Klein 4B FP8 and Wan 2.2 TI2V 5B profiles use verified weights already on the host. Choose the exact single-GPU profile in the [live model catalog](https://coresome.eu/docs/model-catalog). The [Compute Benchmarks](https://coresome.eu/docs/compute-benchmarks) page records the tested image and video settings, execution times and memory use.

Wan T2V-A14B offers four RTX 4090, five RTX 5080 or six RTX 5080 GPUs in the qualified layouts. All five qualified Creator Studio video configurations share project timelines, the included CPU storyboard planner, five hosted narration languages, timed captions and advanced MP4 export. Each configuration displays its measured native combinations, including up to 321 frames at 16 fps on the four-RTX 4090 vertical profile. Wan TI2V and I2V profiles support final-frame continuation. Qwen3 0.6B offers guided LoRA and QLoRA. The terminal catalog adds Qwen3 4B LoRA and Qwen2.5 7B QLoRA. In Continuous shot, the four-4090 landscape canvas offers 49, 81 and 121 frames at 832 × 480. Native 1280 × 720 offers 49 frames. The selected take determines playback duration. Five or six RTX 5080s offer 49 and 81 frames at 832 × 480. New TI2V workspaces can add about 5, 10 or 15 seconds through a series of conditioned clips. The dialog shows the real clip count and duration before joins.

Approved shared weights are prepared by the platform and mounted read-only. Browsing the catalog or downloading shared weights does not start a billable deployment. Model loading is measured separately from downloads. [Model cache operations](docs/MODEL_CACHE_OPERATIONS.md)

### A GPU allocation is not a virtual machine

A customer instance is a hardened native Linux container with exact GPU devices, controlled capabilities, resource limits and isolated networking. Another instance may run on the same physical host using other GPUs. The host Linux kernel, rootful container daemon and NVIDIA driver remain shared trust anchors. See [Security](SECURITY.md) for the complete boundary.

The platform does not claim hardware-level GPU memory sanitization. Workloads requiring verified hardware erasure remain outside the supported security claim until a supported reset and sanitization procedure is qualified.

## Architectural principles

1. **The scheduler is the only allocation authority.** The browser never chooses a host or GPU UUID, trusts a client price or bypasses capacity checks.
2. **Stable identity replaces hardware position.** GPUs are identified by NVIDIA UUID; PCI bus addresses are topology data only.
3. **Transactions protect capacity.** GPU claims, ports and active resources have unique constraints in addition to scheduler checks.
4. **Preparation is fenced.** A timeout cannot silently release a resource that a host may have claimed.
5. **Mining yields per GPU.** Only the selected UUID's independent mining unit is stopped; all other GPUs keep their original containers and power settings.
6. **Customer data stays local.** Workspaces remain on the encrypted storage of the host that owns the GPU allocation.
7. **Security controls fail closed.** Runtime, image, device, network, ownership or qualification drift blocks readiness.
8. **The commercial service owns commerce, not infrastructure.** It calls a narrow scheduler interface and never receives the administrative token or host control plane.
9. **Operations are observable.** Lifecycle state, usage, payments, backups and host health are measured and audited.
10. **Scale by qualification.** New hosts and GPUs enter the fleet only after inventory, topology, image, isolation and recovery tests pass.

## Infrastructure architecture

```mermaid
flowchart LR
    browser["Customer browser"] -->|"HTTPS"| web["Coresome web application"]
    ssh["SSH / SCP / SFTP client"] -->|"SSH 2222"| ingress["Public SSH ingress"]
    web --> commercial["Commercial service"]
    web --> gateway["Workspace gateway"]
    ingress --> gateway
    commercial --> scheduler["Authoritative scheduler API"]
    gateway --> scheduler
    commercial --> database[("PostgreSQL 17")]
    scheduler --> database
    commercial --> checkout["Revolut Hosted Checkout"]
    checkout -->|"signed webhook"| commercial
    commercial --> invoicing["SmartBill invoicing"]
    scheduler -->|"outbound mTLS commands"| agent["GPU host agent"]
    agent --> containers["Independent customer containers"]
    agent --> storage["Encrypted local SSD"]
    agent --> miners["Independent per-GPU miners"]
```

The control plane, commercial application, workspace gateway, public SSH broker and PostgreSQL are separate services with narrow credentials. Customer requests can reach only explicitly exposed HTTPS and SSH endpoints. Host agents initiate outbound mutually authenticated connections, so no physical host needs an inbound management listener on the public Internet.

On each GPU host:

- the NVIDIA driver and Container Toolkit bind physical devices to exact CDI names;
- one container runs each customer instance and receives only its allocated GPU UUIDs;
- one encrypted LUKS2-backed workspace is mounted at `/workspace` with a filesystem-enforced quota;
- each unallocated GPU runs its own independent Pearl mining container;
- the control-plane agent verifies runtime, image, device, security-profile and session readiness before reporting the instance as ready.

## Technology stack

| Layer | Technology |
| --- | --- |
| GPU hosts | Ubuntu Linux, NVIDIA driver, NVIDIA Container Toolkit, NVIDIA CDI, Docker Engine |
| Storage | LUKS2 PBKDF2 encrypted local volumes, ext4 quotas and a replaceable storage-backend interface |
| Control plane | Python services, PostgreSQL 17 with exact-unit financial storage, systemd isolation |
| Host agents | Python agents with outbound mTLS, replay protection, command idempotency and local fencing |
| Frontend | React 18, TypeScript and Vite |
| Public SSH | Go broker with hardened OpenSSH session handling |
| Networking | Public HTTPS edge, tightly scoped workspace routes, private agent transport and host-local network policy |
| Payments | Revolut Hosted Checkout and signed webhooks; SmartBill; official BNR exchange-rate snapshots |
| Monitoring | GPU telemetry, service and backup health, independent external checks and email alert delivery |
| Qualification | Exact-scope host/image/model records, signed OCI digests, SPDX SBOM attestations and vulnerability policy |

## GPU provisioning and orchestration

A deployment is handled as one authority chain:

1. The customer chooses a public offer, qualified template or model configuration, GPU count and storage.
2. The commercial backend derives account, price, tax, resource package, image identity and eligibility.
3. The scheduler revalidates live capacity and reserves exact GPU UUIDs, CPU, RAM, storage and a compute port in one transaction.
4. Only that selected host receives a preparation command, authenticated with its enrolled certificate.
5. The agent verifies the immutable image ID, exposes only the requested CDI devices, prepares encrypted local storage and enforces the container profile.
6. Readiness requires CUDA device verification, security-profile drift checks and an authenticated session probe through the real customer path.
7. Provisioning is not charged. Billing begins only after readiness is confirmed.
8. The recorded lifecycle controls future Stop, Start, Restart and Terminate operations.

The scheduler enforces host capacity, template qualification, GPU topology, exact model/image identity and proportional resource allocations. Concurrency is resolved by database row locking, unique constraints and fencing. A failed or ambiguous request never creates a second claim or releases capacity while a host operation may still exist.

### Stop, Start, Restart and Terminate

- **Stop** confirms workload shutdown, releases GPU, CPU, RAM and compute resources, preserves encrypted storage and begins the documented storage-only rate.
- **Start** revalidates the accepted configuration, account credit and same-host capacity, then allocates a qualified GPU set on the storage host.
- **Restart** preserves the encrypted workspace and restores a verified ready state while minimizing the change to existing allocations.
- **Terminate** destroys only the selected instance's workspace and resources, then restores mining independently on each released GPU UUID.

## Customer workspace capabilities

Approved customers can work entirely in the browser or use conventional developer tools:

- **Web Terminal:** a real PTY inside the READY container.
- **File Manager:** quota-aware browsing, resumable uploads, streamed downloads and ZIP creation rooted at `/workspace`.
- **JupyterLab:** a loopback notebook server reached through an isolated authenticated gateway origin.
- **Guided applications:** reviewed Ollama, ComfyUI, audio, fine-tuning and inference workflows with bounded inputs.
- **Public SSH:** ordinary shell, command and SFTP channels at `coresome.eu:2222`.
- **SCP and SFTP:** file transfer through the public SSH gateway.
- **VS Code Remote SSH:** supported for shell-based development where only standard session channels are required.

SSH forwarding, arbitrary tunnels and generic browser proxies are disabled. Workspace grants expire and are revoked on logout, suspension and lifecycle transitions.

See the [qualification records](docs/PRODUCT_QUALIFICATION.md) for encrypted projects, the video extension pipeline, streaming inference and single-GPU training. The [inference API guide](docs/INSTANCE_INFERENCE_API.md) identifies the steps required for customer activation.

## GPU allocation and resource isolation

Coresome treats each physical GPU as an independently schedulable resource.

- A GPU is identified by stable UUID and bound to the host NVIDIA driver.
- Multi-GPU instances receive an explicit same-host set and one container.
- A unique database constraint prevents one UUID from appearing in two claims.
- The host receives exact native CDI device names rather than a broad "all GPUs" selector.
- CPU, RAM, storage, PID count, swap, OOM priority and compute ports are bounded.
- Same-NUMA rules remain mandatory for the measured PyTorch, JupyterLab and vLLM configurations on RTX 5080 hosts.
- GPU temperature, power, utilization, VRAM, PCIe state and Xid events are monitored.
- Normal instance lifecycle operations never change unrelated mining containers or GPU power limits.

Exact allocation prevents one container from being authorized to use another customer's GPU. It does not create a VM boundary or prove that residual GPU memory has been erased after container termination.

## Security architecture

Coresome applies defense in depth across five boundaries:

- **Public application boundary:** HttpOnly, SameSite session cookies, CSRF protection, exact-origin checks, account authorization, rate limits, administrator TOTP MFA and account-scoped responses.
- **Administration boundary:** the public commercial application serves administrator functions only to the immutable administrator account with completed MFA; sensitive changes require a recent MFA confirmation within the same session, while scheduler and infrastructure administration remains private.
- **Runtime boundary:** read-only roots, minimal capabilities, built-in seccomp, `docker-default` AppArmor, no-new-privileges, private namespaces, bounded tmpfs and resource controls.
- **GPU boundary:** exact UUID allocations, CDI verification, scheduler uniqueness checks and post-creation inspection.
- **Network boundary:** a scoped HTTP/HTTPS egress policy blocks host, peer, private-network, metadata and management destinations; no Docker, database or scheduler listener is public.
- **Data boundary:** per-instance encrypted local storage, hard quotas, fd-relative file operations, traversal rejection, isolated Jupyter origin and no customer file staging on the control plane.

Payments occur on Revolut's Hosted Checkout page, so Coresome does not collect card credentials. Raw-body webhook signatures, timestamp windows, replay fingerprints, provider verification, exact monetary arithmetic, immutable ledger entries and idempotency keys protect credits and invoices. See [Security](SECURITY.md) for the threat model, supply-chain process, backup controls and explicit limitations.

## Billing and payment infrastructure

Coresome uses prepaid USD service credits.

- **Paid credit** is posted only after authoritative server-side payment verification.
- **Promotional credit** is separate, expiring, single-use and governed by campaign database constraints.
- **Pending usage** is shown separately from finalized ledger entries.
- **GPU-hour pricing** includes the configured CPU, RAM and SSD package; additional SSD follows the published 720-hour rate.
- **Exact arithmetic** is stored as integer units, with append-only ledger records and unique idempotency keys.
- **Invoices** use the SmartBill `CORE` series, with original PDF retrieval and delivery status recorded independently.
- **Currency rules** use RON and an official BNR snapshot for Romanian profiles, and direct USD for international profiles.
- **Global checkout** applies shared tax treatments to all ISO countries for approved accounts.
- **Reconciliation** compares provider events, payment orders, ledger entries, usage meters, invoices and collections.

A successful browser redirect never grants credit. Duplicate checkout submissions, webhook replays, delayed callbacks, refunds and disputes resolve through idempotent server-side state transitions. SmartBill ambiguity is handled without blindly creating a second invoice.

## API capabilities

The public catalog exposes read-only APIs for status, offers, pricing, applications, models, templates, configuration and quotes. These endpoints never return private host identities, GPU UUIDs or customer data.

Authenticated browser sessions support accounts, SSH keys, deployments, lifecycle actions, telemetry, workspace grants, support, billing, payments, invoices, invitations and administration. The backend enforces ownership and role checks on every resource lookup.

The four [managed vLLM configurations](docs/INSTANCE_INFERENCE_API.md) support instance-scoped keys for model discovery and streaming text chat. These keys cannot manage a deployment or access another instance. A general account API, OAuth applications, CLI and webhooks remain unavailable.

## Supported AI and ML environments

Qualified images are pinned by immutable digest and evaluated against exact host, GPU family, count, topology and driver scope.

| Environment | Typical use |
| --- | --- |
| Ubuntu + CUDA | Custom CUDA development, compiled workloads and framework installation |
| PyTorch | Training, evaluation, data-parallel and qualified multi-GPU jobs |
| JupyterLab | Interactive notebooks and project environments under `/workspace` |
| vLLM | Qualified AWQ/FP8 inference configurations with tensor or pipeline parallelism where measured |
| Ollama | Reviewed local language models through a guided or loopback interface |
| ComfyUI | Guided Stable Diffusion image workflows on eligible GPU configurations |
| Video generation | Guided Wan workflows with live availability in the model catalog |
| Audio transcription | Whisper transcription with portable output formats |
| Fine-tuning | LoRA and QLoRA adapter training, checkpoint resume and export |

Use the [live model catalog](https://coresome.eu/docs/model-catalog) for deployable combinations and current capacity. The [Compute Benchmarks](https://coresome.eu/docs/compute-benchmarks) give measured settings, GPU counts, timings and cost estimates for specific workloads.

## Monitoring and observability

Coresome monitors both customer-visible state and the infrastructure that makes it true:

- host-agent heartbeat and certificate health;
- GPU temperature, power, utilization, VRAM, PCIe link state and Xid events;
- exact reserved, rented, available and mining state by GPU;
- container profile, readiness and image identity;
- PostgreSQL capacity, health and financial reconciliation;
- payment webhook, invoice, email and queue state;
- encrypted backup completion and restore verification;
- public website, documentation, public SSH and API availability from outside the primary service host.

Telemetry is bounded and scoped to the owning account. Host-driver GPU utilization is marked unreliable when independent evidence is inconsistent; Coresome does not replace an unreliable reading with a fabricated zero.

## Reliability and operational philosophy

Coresome prefers explicit state and reversible recovery over optimistic assumptions.

- One scheduler authority governs allocation writes.
- Database constraints, transactional claims and per-resource fences protect capacity.
- Host-local claims survive control-plane interruptions and prevent unsafe mining restart.
- Commands are idempotent; unknown state remains quarantined until cleanup is acknowledged.
- Deployments use immutable releases and preserve unrelated services, containers and network paths.
- Backups are encrypted off-host, checksum-verified, copied to a second failure domain as ciphertext and tested through restarting a restored controller.
- Database and configuration recovery is distinct from customer-workspace recovery; local customer disks are not an automated backup product.
- PostgreSQL, the scheduler and the main application share a single service-host failure domain. Coresome does not claim high availability or automatic failover.

## Production acceptance

The latest verified internal acceptance, dated **2026-12-25 UTC**, exercised the real commercial and scheduler path. The measured results include:

- four online compute hosts and 20 physical GPUs;
- 20 simultaneous independent single-GPU instances;
- 20 unique allocated GPU UUIDs with no duplicate claim;
- 1,834.2 seconds of sustained concurrent operation;
- eight simultaneous successful public SSH sessions;
- exact single-UUID CDI exposure and successful CUDA/PyTorch execution on all 20 instances;
- enforced CPU, memory, PID, capability, seccomp, AppArmor and read-only-root controls;
- File Manager, SCP, SFTP, browser terminal and JupyterLab CUDA-kernel workflows;
- cross-account not-found and denied-response checks;
- independent Stop/Start, Restart and Terminate behavior with peer-container preservation;
- encrypted-workspace persistence across supported lifecycle operations;
- exact reconciliation of usage snapshots, ledger entries, balances and invoices;
- encrypted backup restoration with controller health and ledger verification;
- automatic return of released GPUs to independent mining with all 20 GPUs reporting accepted shares and zero Xid events during final observation.

These results demonstrate functional and operational validation of the tested release. They are distinct from security regression testing, vulnerability scanning and independent assurance. The release also passed the automated Python and PostgreSQL suites, frontend production builds, repository secret scanning and image vulnerability policy checks; the recorded scan found zero HIGH/CRITICAL repository findings and zero repository secrets. An independent security assessment has not been completed, and automated or live testing is not represented as certification.

Authoritative evidence: [production acceptance](docs/PRODUCTION_ACCEPTANCE.md) and [operational readiness and residual prerequisites](docs/PRODUCTION_READINESS.md).

## Engineering and documentation standards

Coresome treats code, infrastructure state and documentation as one deliverable.

- Behavior changes include matching public and internal documentation.
- Prices, availability and model qualification come from live backend data rather than duplicated constants.
- Public documentation is built from version-controlled Markdown and validated for links, syntax, routes, generated search data and sitemap coverage.
- Internal engineering procedures, security findings, operations runbooks and historical release records are separated from the public documentation bundle.
- Security and reliability claims require measured evidence. Benchmarks identify the tested hardware, model, precision and settings.
- Credentials, private keys, session values, customer files and decrypted backups never enter Git, logs, screenshots or reports.
- Production changes preserve unrelated services and use the narrowest validated restart set.

See [Contributing](CONTRIBUTING.md), the [documentation index](docs/DOCUMENTATION_INDEX.md) and the [engineering handbook](docs/internal/ENGINEERING_HANDBOOK.md).

## Scalability and long-term direction

The present architecture separates scheduling, commercial state, workspace access, storage and host control so the fleet can grow without changing customer semantics. Capacity is discovered from host inventory and qualification records; no customer API depends on a four-host or twenty-GPU constant.

Growth from the current fleet follows a controlled path:

1. Qualify additional GPU hosts for image identity, CUDA, stability, power, temperature, topology and mining preservation.
2. Add capacity through the existing inventory, reservation and monitoring model.
3. Move bulk transfer traffic to an authenticated data-plane service when measured demand requires it.
4. Add redundant service, database and monitoring failure domains before making availability claims.
5. Introduce locations and provider participation only through the same authoritative scheduler and fencing rules.
6. Add customer automation APIs, persistent network storage and higher-level services after their security, lifecycle and accounting contracts are defined.

Future capabilities are described as direction rather than current availability. Coresome does not advertise an unimplemented product as operational.

## Repository map

| Path | Contents |
| --- | --- |
| `coresome/` | scheduler, control plane, host agent, storage, networking, runtime and administration |
| `commercial/` | accounts, catalog, pricing, billing, payments, invoices, support and public API |
| `gateway/` | authenticated browser workspace, terminal, files and Jupyter bridge |
| `public_ssh/` | public SSH/SCP/SFTP ingress broker |
| `web/` | commercial frontend, public documentation portal and browser workspace |
| `containers/` | reproducible qualified AI and developer images |
| `migrations/` and `commercial/migrations/` | PostgreSQL schemas and controlled migrations |
| `scripts/` | deployment, qualification, backup, security and maintenance automation |
| `tests/` | scheduler, lifecycle, financial, security, gateway and release regression tests |
| `docs/` | public sources, architecture, security, operations, evidence and historical records |

## Documentation and links

- [Public website](https://coresome.eu)
- [Public documentation](https://coresome.eu/docs)
- [Quickstart](https://coresome.eu/docs/quickstart)
- [Platform architecture](https://coresome.eu/docs/platform-architecture)
- [Security model](https://coresome.eu/docs/security-model)
- [Public API reference](https://coresome.eu/docs/public-api)
- [Repository architecture](ARCHITECTURE.md)
- [Security architecture](SECURITY.md)
- [Documentation index](docs/DOCUMENTATION_INDEX.md)
- [Contributing](CONTRIBUTING.md)

Coresome should only be described with the precision of its evidence. This repository is the source of technical truth; the public website is the customer-facing presentation of that truth.
