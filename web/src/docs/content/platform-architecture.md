# Platform architecture

Coresome separates the public product, commercial control plane, resource scheduler and GPU hosts so no browser request can choose its own hardware, price or security profile.

:::architecture-diagram

:::platform-status

## Activity and ownership

The browser reads lifecycle transitions from the instance event stream and reconciles state after a reconnect. Managed applications reload persistent jobs from the workspace. A moving bar without a numeric value means that an operation is pending. Step counts, transferred bytes and completed scenes come from observed work. Customer GPU readings require current allocation ownership and recent running samples.

## Request path

The browser talks only to the Coresome web application and its authenticated API. The account layer establishes who you are, checks approval and session state, and enforces authorization for every instance, file, log, metric, invoice and support resource.

When you open a deployment request, the commercial service reads the accepted pricing and configuration. It asks the scheduler for fresh capacity rather than trusting values supplied by the browser. The scheduler checks the exact physical host, GPU UUIDs, qualified template, same-NUMA rule, CPU, RAM, storage, port and existing reservations in one database transaction.

Only after that transaction commits can the selected host receive a preparation command. The host uses the reservation's immutable resource record to create the container, expose only the reserved NVIDIA devices through CDI, establish an isolated network and prepare the encrypted local volume. The instance is marked ready only after the host verifies the runtime, security profile and authenticated customer session path.

## Compute plane

Each GPU is identified by its stable NVIDIA UUID. PCI bus positions are useful for topology diagnostics but are not the durable identity used for an allocation. A request for two GPUs reserves two exact UUIDs on one host; it does not pick two arbitrary devices at container start.

Native Linux Docker is the commercial runtime. The container receives explicit CDI device names for its GPUs, a read-only root filesystem, bounded tmpfs paths, CPU and memory limits, a PID limit, the built-in seccomp profile, the `docker-default` AppArmor profile, no-new-privileges and an explicit capability allowlist. `/workspace` is the only durable customer-writable filesystem and is backed by a per-instance encrypted local volume.

Unallocated GPUs run independent Pearl mining containers. Those containers are not shared with customer workloads. When a GPU is reserved, only that GPU's mining unit is disabled; when the reservation ends, the released GPU returns to automatic mining. Other GPUs, other customer containers and the host daemon remain running.

## Data plane

Customer files stay on the same physical host as the GPUs. A dedicated encrypted file system is quotas-enforced at the storage boundary and mounted inside the instance at `/workspace`. This avoids copying customer data through the web server and avoids exposing a shared central file service to every tenant. It also means a stopped workspace can be served for file access only through a GPU-less control path, depending on the approved lifecycle state.

Revolut payment confirmation and SmartBill invoice issuance are handled by the commercial service and its background workers. The browser receives a payment-return page, but credit is posted only after server-side provider verification and an idempotent ledger transaction. Provider callbacks, stored events and reconciliation jobs coexist so a delayed notification does not lose a payment and a repeated notification cannot credit twice.

## Trust boundaries

| Boundary | What it protects | What it does not change |
| --- | --- | --- |
| Browser to commercial API | Account sessions, CSRF, authorization and customer-scoped responses | Other customers sharing the physical host |
| Commercial service to scheduler | Trusted prices, eligible hosts and atomic reservations | Host kernel isolation |
| Host to customer container | Device, filesystem, capability, network and resource limits | Shared NVIDIA driver and host kernel trust boundary |
| Customer workspace | Encryption at rest and per-instance quota | Backup, disaster recovery or hardware sanitization |

The [security model](/docs/security-model) explains those limits without describing the runtime as a virtual machine. This architecture describes service relationships without publishing management addresses, host identifiers, credentials, internal ports or private operational procedures.

## Why the scheduler is authoritative

Availability shown in the catalog is a snapshot. Two customers may submit for the last GPU at the same time. The scheduler resolves that race with database constraints and an atomic claim; one request receives the resources and the other receives a capacity or compatibility error. The frontend is never the source of truth for ownership, price, availability, image qualification or billing state.
