# Scheduling and GPU allocation

Coresome's scheduler turns a deployment request into one atomic reservation. The goal is to make capacity, ownership and lifecycle behavior predictable even when many requests arrive at the same time.

## Atomic reservation

A deployment transaction evaluates and reserves all required resources together: exact GPU UUIDs, CPU, RAM, local storage, one compute port, network identity and the deployment record. If any part cannot be satisfied, no partial reservation is committed. Unique constraints protect GPU claims, ports and active resources, while scheduler checks protect capacity and topology rules.

This is why the frontend cannot let two customers claim the same GPU. The browser may show a valid-looking count, but two requests for the final GPU still race in the backend. The first committed claim wins; the other request receives a clear capacity, compatibility or stale-quote response.

## Exact device allocation

Each GPU has a stable NVIDIA UUID. The reservation stores the UUIDs, so a container receives exactly the reserved devices through native NVIDIA CDI names. PCI bus numbers are used for topology analysis but are not the long-term identifier for ownership.

Before preparing a workload, the host verifies the requested UUIDs against the devices it can expose. After container creation, the runtime profile is checked again for device exposure, read-only root filesystem, capabilities, seccomp, AppArmor, no-new-privileges, mounts, limits, network policy and startup health. A mismatch blocks readiness.

The container cannot request `all` GPUs or select an arbitrary host device. The scheduler and host agent use the accepted reservation as the complete set.

## Single-GPU and multi-GPU requests

A single-GPU request reserves one qualified device and the standard per-GPU resource package. A multi-GPU request must fit on one physical host and in one qualified configuration. The supported counts are shown on each live offer.

For an inference or training job, choose the smallest qualified count that meets model memory and performance needs. More GPUs increase aggregate CUDA memory, but software must distribute the model across devices. Tensor parallelism shards weights across GPUs; pipeline parallelism stages layers; data parallelism runs model replicas over different batches or requests. Those patterns have different communication and memory behavior and must be supported by the chosen runtime and model configuration.

Same-NUMA requirements apply wherever the qualified catalog marks them. Do not request a cross-NUMA combination on an RTX 5080 host for PyTorch, JupyterLab or vLLM, and do not infer that an unlisted count or model is qualified simply because the GPUs exist.

## Mining and availability transitions

When GPUs are not allocated, each unallocated GPU runs its own independent mining container. The scheduler disables automatic mining only for the exact UUIDs being reserved and stops only those mining units. Other GPUs keep their running containers and power settings.

When a reservation is released, the scheduler cleans up only that instance's resources and restores mining independently on the released GPU UUIDs. A customer Start, Stop or Terminate does not restart the host, Docker daemon or unrelated containers. If a GPU is already reserved or rented, an explicit mining start attempt cannot claim it back.

A reservation that has never reached the host can expire before provisioning. Once preparation may have reached a host, the resource remains fenced until an acknowledged, idempotent cleanup completes. A timeout does not authorize the scheduler to release uncertain capacity.

## Admission checks and graceful rejection

The scheduler rejects a request when:

- the offer or host is offline;
- the requested GPU count exceeds same-host availability;
- the template or model has not been qualified for that exact host, GPU family, count or topology;
- CPU, RAM, storage or infrastructure margins would be overcommitted;
- the accepted price or qualification version is stale;
- the account is not approved or does not have usable credit;
- the requested resources collide with an existing reservation.

Rejection is preferable to a partial or unsafe deployment. Refresh the catalog or quote after a capacity change, select another qualified configuration, or use [Contacting support](/docs/support) for an account-specific explanation.

## Billing concurrency

Reservation, state changes and usage intervals are recorded in the same authoritative lifecycle records. Duplicate requests and retried host commands are idempotent, so a repeated Stop or Start cannot create a second active instance or duplicate GPU claim. Concurrent usage reconciliation closes each billable interval once. If a request fails, the event history and resource state let support reconcile the outcome without trusting a browser timer.

The state and billing implications of each transition are described in [Instance lifecycle and billing states](/docs/instance-lifecycle).
