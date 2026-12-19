# GPU Scheduler

## Request model

An internal or legacy scheduler request specifies:

- name, owner, image, and optional preferred host/location;
- GPU count from 1 through the configured dynamic maximum (64 by default);
- optional exact GPU UUID list;
- vCPU and memory;
- local ephemeral storage in GiB;
- SSH public key and optional environment map;
- optional `same_model_only`.

Customer-originated commercial requests are narrower. The commercial backend
does not accept customer GPU UUIDs, host IDs, prices, or ownership as
authority. It derives the GPU model, host, exact UUID set, template, cache
mount, SSH key, and price from the authenticated account and fresh scheduler
snapshot. GPU-first customers may choose CPU and RAM inside the live safe
range; model-first requests use the recommended capacity-balanced values.
Because the owner starts with `customer:`, the scheduler rejects any request
whose vCPU, RAM, included storage, selected GPU VRAM or template contract
differs from its committed commercial quote.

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

Internal and legacy non-customer requests retain this proportional bound.

For commercial capacity, the scheduler reserves the documented safe minimum
(2 vCPU and 8 GiB RAM per GPU by default) for every remaining qualified GPU
instead of using a rigid 8 vCPU / nominal-VRAM bundle as a hard ceiling. It
advertises all physically qualified GPUs that can receive that minimum while
separately reporting how many can receive the full standard package.
Capacity-balanced CPU and RAM packages are selected from current host usage,
the actual selected GPUs, and configured limits. The exact selected CPU, RAM,
GPU UUIDs and price are stored in the quote and deployment snapshot.

For the current 20-GPU fleet this exposes every count on every host: Rig 1
1–4 including mixed RTX 4080 / RTX 4080 SUPER, Rig 2 1–5 RTX 4090, Rig 3 1–6
RTX 5080 and Rig 4 1–5 RTX 5080. Additional SSD above the included 20 GiB per
GPU remains bounded by the storage fair-share limit and current uncommitted
storage.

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

Rig 2 GPU `81` (`GPU-4d894d9b-859c-f833-0513-6f42e8c491be`) reported
historical `Remapped Rows` uncorrectable count `2` and was held out until a
measured exact-UUID canary passed CUDA correctness, two 18 GiB VRAM
fill/readback passes, a ten-minute sustained kernel run, unchanged counters,
no Xid events, stable power/temperature, isolation and mining recovery. It is
commercially qualified with the historical counter retained as diagnostic
history. Re-quarantine or new qualification requires a fresh transition audit
and evidence; deleting the reason flag alone is insufficient.
