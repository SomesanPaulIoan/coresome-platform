---
document_id: COR-STOR
package_version: commercial-2026-12-25-phase17-2
version: commercial-2026-12-25-phase17-2
language: en
status: ACTIVE
publication_date: 2026-12-25
effective_date: 2026-12-25
public_route: /legal/en/storage-retention-deletion-policy
---

# Coresome Storage, Retention and Data Deletion Policy

## Included resources for new deployments

The included-resources policy applies to new deployments quoted from the effective UTC timestamp shown with the applicable pricing policy. Each rented GPU includes up to 8 vCPU, based on the host’s reserved and usable CPU capacity, and system RAM equal to its nominal VRAM unless the quote specifies a different package for that location. The current RTX 4090 location includes 8 vCPU and 20 GiB system RAM per GPU, with 24 GB of VRAM on each GPU. The accepted quote shows the exact allocation, and current workloads keep their allocated resources. Coresome assigns encrypted local SSD from the host’s measured capacity after reservations, infrastructure requirements and a minimum 20% filesystem reserve. The accepted quota is preserved for the instance through Stop and Start. Filesystem and encryption metadata reduce usable file space within the quota. Only GPU compute is charged after readiness and until confirmed shutdown. A stopped workspace under this policy incurs no ongoing charge and remains subject to the disclosed retention and deletion rules. Earlier accepted quotes and recorded charges retain their original terms.


## 1. Scope and core rule

Compute and persistent storage have separate lifecycles. This Policy explains
what happens to the encrypted Workspace, temporary files, infrastructure
backups, account records and security evidence through provisioning, running,
Stop, Start, Restart, Terminate, account closure, non-payment and legal holds.

The core rule is: **Stop releases compute but retains storage; Terminate ends
the Instance and deletes its Workspace.** Retained-storage billing follows the accepted quote. Customer files are not automatically deleted merely
because compute has stopped or a credit balance reaches zero.

## 2. Active compute storage

The customer-writable persistent area is the encrypted local Workspace mounted
at `/workspace`. A configurable hard quota applies to files and permitted
temporary transfers. Application and operating-system paths outside the
Workspace, including `/root`, `/etc` and base-image files, are read-only for
the customer. Bounded framework cache tmpfs mounts can be used where required;
their contents are temporary and do not provide durable model or customer
storage.

The scheduler reserves CPU, memory, GPU and storage together so one customer
cannot consume capacity needed to preserve the advertised safe package for
other qualified GPUs. The quote shows the reserved storage capacity. The
instance keeps its awarded quota throughout its lifecycle.

Durable model and framework caches selected by the customer belong in
`/workspace` and count against its quota. A shared model cache is an internal
read-only, manifest-controlled infrastructure asset; it is not a general
cache for private customer models and never counts as customer SSD or accepts
customer credentials.

## 3. Normal Stop and stopped file access

When a storage-only Stop is confirmed, Coresome:

1. stops the customer application and removes that Instance's compute
   container and network enforcement path;
2. closes the compute billing interval;
3. releases only that Instance's GPUs, CPU, memory and compute port;
4. detaches the encrypted Workspace without deleting its image or key; and
5. retains the SSD under the pricing and retention terms of the accepted quote.

The Workspace remains on its original host. It does not move to another rig
and does not become available to another customer. File Manager, downloads
and approved GPU-less storage access may be used through a bounded access
container created only for that grant. That container has no GPU, no general
Internet route, no shell and no arbitrary command interface.

Stop is reflected in the dashboard and billing history. Closing a browser tab,
logging out or losing the browser connection does not replace Stop. A customer
should verify that compute has reached `STOPPED` if it no longer wants GPU
billing.

## 4. Start and Restart

Start from `STOPPED` requires compatible qualified GPUs and sufficient retained
CPU and memory on the original storage host. Coresome revalidates the exact
template, image, driver, topology, resource and template qualification. If the
start fails, no compute interval opens and the Workspace remains retained
under the accepted quote.

Once Start reaches `READY`, a new compute interval starts. Earlier quotes
continue to use their accepted storage treatment.

Restart of a running Instance closes compute at confirmed shutdown and starts a
new interval only after the environment returns to `READY`. The Workspace is
preserved throughout a successful restart. A restart does not silently apply a
new pricing snapshot or move the Workspace to another host.

Grandfathered stop behavior is not silently converted to this model. Its
accepted snapshot continues to govern until its own permanent termination.

## 5. Temporary files and browser downloads

Files in ordinary temporary locations can disappear during a restart, failure
or container replacement. The customer must not rely on `/tmp`, unbounded
framework caches or application memory as durable storage.

Browser downloads, ZIP archives created by File Manager, transfer chunks and
upload-resume records are temporary. ZIP and connection grants are bounded and
expire. Uploaded chunks and completed files consume the Workspace quota while
present. The customer should keep important files under the permitted
persistent Workspace and retain an independent backup.

## 6. Permanent termination

Permanent Terminate requires explicit acknowledgement that the selected
Instance's data will be lost. After confirmation, Coresome stops access and
compute for that Instance, removes only its container and network elements,
closes the encrypted volume, destroys its 64-byte key, removes the exact
encrypted backing image and instance directory, releases storage ownership and
restores mining only for GPUs that remain fenced to that Instance.

The action applies only to the selected Instance. It must not stop or delete an
unrelated customer environment, an unallocated mining container or a GPU owned
by another customer. Termination cannot ordinarily be reversed, and later
Start cannot recover the destroyed Workspace.

The customer must download or export required data before confirming
termination. If the storage host is offline or deletion confirmation is
uncertain, the control plane keeps the resource fenced until agent
reconciliation or an approved recovery procedure confirms cleanup; it does not
reuse uncertain storage.

## 7. Account closure and inactive accounts

Individual Instances can be stopped or terminated from the Account. A customer
who wants to close the whole Account should contact `support@coresome.eu` using
the registered email. The current product implementation has Account approval
and suspension states but does not yet expose an automated self-service
Account-closure workflow. Coresome must implement and review the documented
closure procedure before presenting this Policy as an effective public
contract for consumer Accounts.

Before Account closure, the customer must terminate every Instance whose data
it no longer requires, download needed records and resolve outstanding orders.
Coresome will not treat a support request alone as verified confirmation to
destroy an active Workspace. Once closure is completed, selected customer
Workspaces are removed using the permanent-termination path and Account access
is disabled. Invoices, payment and accounting records, credit-ledger
corrections, security evidence and necessary legal-claim records remain for the
applicable retention period. Unused paid credit is handled under the Refund,
Payment and Termination Policies, not automatically confiscated.

No automatic Account-closure rule based solely on inactivity is currently
claimed. Any future inactivity deletion must be disclosed, lawfully notified
and preceded by a practical recovery path.

## 8. Insufficient or exhausted service credit

When spendable credit cannot sustain running compute, Coresome may request the
configured controlled Stop and notify the customer. A confirmed Stop preserves
the Workspace and converts the billing state to stopped storage. Earlier quotes may continue to incur storage charges.

Automatic destructive deletion for non-payment is **not currently active**.
The implementation has configurable warning concepts, but no approved
automatic destructive grace-period workflow has been activated. Coresome
therefore does not claim in this draft that a stopped Workspace will
automatically be destroyed after seven days. A future non-payment process must
use an owner-approved period, clear warnings to the Account email and
dashboard, a GPU-less download window, mandatory consumer protection and an
audited operator procedure before it can be published as effective.

## 9. Platform backups and customer backup duties

Coresome maintains encrypted infrastructure backups for specified platform
databases, configuration and recovery evidence. A backup process may contain
account, billing, lifecycle and security records, but it is not designed as an
arbitrary backup of customer Workspace contents. It does not guarantee recovery
of deleted customer files, a model checkpoint, a dataset or a generated
artifact.

Customers must keep their own versioned backups outside Coresome and test that
those backups can be restored. Coresome will not promise individual-file
recovery from infrastructure backups. A customer-selected backup inside the
same rig is not independent and is also removed when the Workspace is
terminated unless the customer exported it.

Backup retention and restore windows must be documented from measured
production behavior before this Policy is published. A failed backup must not
overwrite the last known-good copy. Encryption keys and decrypted backup
artifacts stay outside Git and the public VPS.

## 10. Legal retention and holds

Coresome may retain records for the statutory accounting and tax period,
security incident investigation, fraud prevention, provider dispute, court or
regulator order, exercise or defence of legal claims, or another mandatory
legal obligation. The normal accounting retention expectation is at least 10
years from the end of the relevant financial year, subject to final accountant
and counsel confirmation.

A legal hold applies only to the identified records and period and is reviewed.
It does not justify indefinite retention of unrelated personal data or a whole
Workspace. When the hold ends, the records are deleted or anonymised unless
another lawful period applies.

## 11. Security and incident logs

Coresome stores bounded authentication, authorization, lifecycle, infra-agent,
payment, support and administrative audit evidence. It excludes passwords,
private keys, full payment-card data, session secrets and customer file
contents. Logs help prove resource ownership, close billing intervals safely,
detect abuse and investigate incidents.

Operational logs are retained only for the documented safety, security, legal
and dispute purpose. The current implementation does not yet define final
automatic deletion periods for every log class. Before publication, Coresome
must approve a retention schedule with fixed periods or documented criteria,
enforce deletion or anonymisation, and preserve only legally required holds.

## 12. Storage deletion and hardware sanitization limits

Destroying the per-Instance LUKS2 encryption key makes the encrypted backing
image unusable through the supported storage path, after which the exact image
and directory are removed. This is logical storage deletion for the selected
Instance. It is not proof that every underlying SSD block has been physically
overwritten.

GPU memory, cache and device state are not treated as hardware sanitized merely
because a process ended, a container was removed or a memory-marker recovery
scan succeeded. Workloads requiring verified hardware erase or sanitization
remain prohibited until an NVIDIA-supported procedure has been validated and
independently evaluated on suitable canary hardware. Production mining rigs
must not be reset or used for reset experiments.

## 13. Customer action checklist

Before Terminate or Account closure, the customer should:

1. export code, datasets, models, checkpoints, outputs and logs it needs;
2. verify an independent backup by restoring it;
3. stop or terminate Instances that are no longer required;
4. check the retained-storage terms in the accepted quote;
5. review open usage, orders and invoices; and
6. keep the registered email secure so it can receive billing and deletion
   notices.
