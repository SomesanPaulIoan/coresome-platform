# Technical glossary

Consistent terms make it easier to compare quotas, lifecycle state and billing behavior across the product and this documentation.

## Compute and hardware

**GPU allocation:** The exact physical NVIDIA GPU devices reserved for one instance. Allocation is exclusive to that instance for the active reservation, even if the host also runs other instances on other devices.

**GPU UUID:** The stable NVIDIA identifier for a physical GPU. It is used for device isolation; a PCI bus address is a topology location rather than the durable allocation key.

**VRAM:** Memory attached to a GPU. Aggregate VRAM is the sum across allocated GPUs, not a single shared address space.

**Same-NUMA:** GPUs attached to the same non-uniform memory access node. Some qualified multi-GPU workloads require same-NUMA placement on RTX 5080 hosts.

**Tensor parallelism:** A multi-GPU execution pattern that splits model weights across devices. It normally requires communication between GPU ranks.

**Pipeline parallelism:** A multi-GPU pattern that assigns model stages to different devices.

**Data parallelism:** Independent model replicas, commonly one per GPU, processing different requests or batches. It is not the same as splitting one model across devices.

**Dedicated GPU:** The selected GPUs are exclusive to your instance. A dedicated physical host is a stronger product claim and is not currently offered.

**Provisioning:** Preparing storage, network, container and GPU exposure before the instance is ready. Provisioning itself is not charged.

**READY:** The verified state in which the workload passed its security and session checks and may begin billable use.

## Storage and workspace

**Workspace:** The customer-writable, encrypted local filesystem mounted at `/workspace`. It is quota-controlled and persists across normal Stop/Start and Restart.

**LUKS2:** A Linux disk-encryption format used for the local workspace volume. The exact implementation is an infrastructure detail; the customer-visible guarantee is encryption at rest and deletion on termination.

**Included SSD:** The encrypted local storage included with each rented GPU, currently 20 GiB per GPU unless an accepted deployment quote says otherwise.

**Additional SSD:** Reserved encrypted storage above the included amount, billed by GiB over a documented 720-hour month and retained while stopped.

**Quota:** The hard upper bound on files and temporary transfers under `/workspace`. It is enforced by the storage boundary, not solely by the UI.

**Stop:** A lifecycle action that shuts down customer compute, releases the GPU/CPU/RAM and keeps the workspace on the original host for a storage-only charge.

**Terminate:** A permanent deletion action. The instance's encrypted workspace is destroyed and no later Start can recover it.

## Identity and connectivity

**SSH public key:** The public half of a key pair registered for customer authentication. The private half stays on the customer's computer.

**Host key:** The key a server presents to prove its identity during SSH. Compare the displayed fingerprint before accepting a new host.

**CSRF token:** A request token paired with an authenticated browser cookie to prevent another site from making an unwanted mutation on your behalf.

**Session cookie:** An HttpOnly cookie that keeps a browser signed in. It is not a public API key and cannot be safely shared.

**Browser workspace:** The authenticated in-browser terminal, File Manager, JupyterLab and approved application tools attached to an existing instance.

**One-time grant:** A short-lived authorization exchanged once for a scoped browser connection. It is never a reusable password or URL credential.

## Billing and payments

**Service credit:** USD-denominated capacity to use Coresome compute. Paid credit and promotional credit are recorded separately.

**Promotional credit:** An expiring entitlement granted through an eligible invitation or campaign. It is not cash, withdrawable, transferable or convertible to paid credit.

**Pending usage:** Metered consumption that has not yet been posted as a final ledger entry. It is shown separately from finalized charges.

**Available credit:** Spendable balance after accounting for credit-source rules, promotional expiry and pending usage.

**Quote:** An authoritative, versioned calculation for a proposed deployment or checkout. A quote captures prices, resources or payment totals before acceptance.

**Reconciliation:** Comparing provider, invoice, ledger and resource records so a missing or duplicate effect is detected and corrected without double posting.

**Official BNR rate:** The Romanian National Bank USD/RON reference rate used to snapshot a RON checkout and RON invoice for a Romanian billing profile.

**Idempotency:** The property that retrying the same operation or event produces the same result once. It prevents duplicate credits, invoices and lifecycle claims.
