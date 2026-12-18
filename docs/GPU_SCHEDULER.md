# GPU Scheduler

## Request model

An internal or legacy scheduler request specifies:

- name, owner, image, and optional preferred host/location;
- GPU count from 1 through 6;
- optional exact GPU UUID list;
- vCPU and memory;
- local ephemeral storage in GiB;
- SSH public key and optional environment map;
- optional `same_model_only`.

Customer-originated commercial requests are narrower. The commercial backend
does not accept customer vCPU, RAM, GPU UUIDs, host IDs, prices, or ownership
as authority. It derives GPU model/count, total SSD, template, SSH key,
environment, and standard-package resources from the immutable offer, current
policy, and authenticated account. Because the owner starts with `customer:`,
the scheduler rejects a request whose vCPU, RAM, or included storage does not
exactly match the versioned standard package.

The scheduler converts storage to integer bytes and returns the idempotent
allocation. All GPUs in a request must reside on one physical host.
One SSH port and one `allocation_ports` row are reserved in the same
transaction. The unique `(host_id, port)` key prevents concurrent workers or
an old failed allocation from reusing a networking resource prematurely.

## Eligibility

A GPU is eligible only when:

- its host is `ONLINE` and has a fresh heartbeat;
- the GPU is commercially qualified;
- health is `ok`, `warning`, or `unknown`;
- state is `AVAILABLE` or `MINING`;
- no row exists in `gpu_claims`;
- no unknown agent-local claim exists for the UUID.

An unsuitable GPU is quarantined with a reason in the database; native Docker
GPUs are not excluded merely for sharing an IOMMU group or bifurcated PCIe
slot.

## Placement strategy

1. Group eligible GPUs by host and model.
2. Reject a host if it lacks CPU, memory, storage, or enough remaining
   qualified GPUs.
3. Prefer same-model groups when the request does not force mixed models.
4. Score candidates by:
   - fewest leftover GPUs in the chosen model group (avoid fragmenting a
     larger group);
   - lowest existing instance load;
   - largest available host CPU and memory;
   - stable host/model tie-break.
5. Within a group, order by NUMA node, PCIe root port, parent, and UUID so
   placement is deterministic.
6. Fall back to a mixed-model group on one host only when permitted.

Aggregate VRAM shown to an operator is the sum of physically distributed GPU
memory, not a shared memory pool.

## Fair-share policy

`resource_fairness` in the control-plane configuration currently enables
GPU-proportional limits:

```text
cap = remaining_free_resource
      * requested_gpus / remaining_qualified_gpus
      * max_share_fraction
```

The same calculation applies to CPU, RAM, and uncommitted storage. With three
remaining GPUs and 450 GiB of uncommitted storage, the policy caps a request
at 150 GiB for one GPU, 300 GiB for two, and 450 GiB for three. Existing
reservations reduce the remaining pool before the next request is evaluated.

The policy is configuration, not a physical partition. A GPU can use more than
its initial share only after other GPUs are no longer available and the new
request still passes the policy.

For customer capacity, the scheduler first computes the number of complete
standard packages a host can guarantee concurrently. It orders qualified GPUs,
then reserves 8 vCPU, nominal-VRAM-matched RAM, and 20 GiB uncommitted SSD per
rentable GPU until another package would violate usable host capacity. This
guaranteed count replaces the raw qualified count as the customer denominator.
It is why the live fleet advertises 17 standard-package rentable GPUs from 19
hardware-qualified GPUs: Rig 1 can guarantee 3 of 4 and Rig 3 can guarantee 5
of 6 while keeping host safety reserves.

Customer vCPU and RAM cannot be reduced or overridden in the UI. Additional
SSD above the included 20 GiB per GPU remains bounded by the
GPU-proportional storage limit and current uncommitted storage.

Usable CPU starts from total threads minus the host reserve and one-minute load
pressure. Usable RAM is the lower of total RAM minus reserve and agent-reported
`MemAvailable` minus reserve. Reservations therefore stay below actual host
pressure instead of relying only on static total capacity.

## Storage fairness and accounting

The host reports:

- physical total/available bytes;
- host and Docker infrastructure use;
- customer reserved bytes;
- materialized encrypted-backing bytes;
- actual filesystem use;
- unused reserved bytes;
- unmaterialized reservation bytes;
- remaining uncommitted commercial capacity.

The scheduler subtracts unmaterialized reservations before admitting new
requests. A reservation and its GPU claim are committed in the same database
transaction.

Allocation deadlines are persisted. An untouched, never-claimed reservation is
rolled back after `reservation_timeout_s`. After preparation, a separate
`provisioning_timeout_s` triggers cleanup without opening billable usage. Once
an agent may have touched a resource, the scheduler never frees it from a
timer alone; the claim and port remain blocked until cleanup acknowledgement.

## Topology

The agent exposes each GPU's sysfs PCIe path, parent, root port/root complex,
IOMMU group, NUMA node, local CPU list, sharing flags, and derived
`physical_slot_group`. This information is informational for native Docker
scheduling and remains available for future VM isolation decisions.

Rig 3 GPUs `42` and `43` are the known bifurcation pair:

- `GPU-281bcb28-66ac-20fa-7a28-ac0a064b755f`
- `GPU-8473b220-75da-33f4-79f5-a1c442d95226`

Both share IOMMU group `32` under `pci0000:40` and remain commercially
qualified. Their individual and simultaneous measurements are recorded in
`GPU_INVENTORY.md`.

## Quarantine

Rig 2 GPU `81` (`GPU-4d894d9b-859c-f833-0513-6f42e8c491be`) is excluded from
commercial placement because of historical `Remapped Rows` uncorrectable
count `2`. It continues mining under monitoring. Removing the quarantine
requires explicit operator review through `coresome-ctl quarantine --clear`.
