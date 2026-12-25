# Compute Instance Lifecycle

## Current runtime profile

New instances use `CONTAINER_SECURITY_PROFILE=v3`. The host resolves the accepted image to its local `sha256:` identity, injects exact native CDI UUIDs, verifies the inspected container and opens an authenticated customer session before reporting READY.

Provisioning and every restart recheck runtime, image, privileges, read-only root, namespaces, capabilities, seccomp, AppArmor, no-new-privileges, mounts, resource limits, network, SSH policy and exact GPU exposure. Drift fails closed.

Durable caches belong under encrypted `/workspace`. Small fallback framework caches may use bounded tmpfs. The container root, `/etc`, `/root` and platform runtime files remain read-only.

## States

An instance progresses through explicit states:

| State | Meaning |
| --- | --- |
| RESERVED | Resources are fenced for one request before host preparation may be active |
| PROVISIONING | The selected host is preparing storage, network, image and container |
| READY | Runtime, devices, security profile and customer session passed |
| STOPPING | Shutdown is requested and awaiting acknowledgement |
| STOPPED | Compute is released; encrypted storage remains on the same host |
| STARTING | The host is restoring verified compute on compatible GPUs |
| RESTARTING | Existing workspace is kept while the runtime is recreated |
| TERMINATING | The selected container and workspace cleanup are in progress |
| TERMINATED | Resources are released and workspace data is gone |
| FAILED | Lifecycle did not complete; the failure is recorded |
| INTERRUPTED | Connectivity or acknowledgement was uncertain; resources remain fenced |

GPU state is independent: available or mining, reserved/provisioning/rented, cleaning, offline, unhealthy or maintenance.

## Provisioning

1. Commercial authorization verifies account, approval, credit and quote.
2. The scheduler reserves exact GPU UUIDs, CPU, RAM, storage and one port on one host, stores the pricing/qualification snapshot and queues a fenced prepare command.
3. The host disables and runtime-masks only the selected per-GPU miner units, stops only their containers and verifies no corresponding miner remains.
4. The host prepares the encrypted volume, network and container and verifies the v3 profile.
5. The host verifies CUDA-visible UUIDs equal the reservation and runs an authenticated PTY readiness probe.
6. The scheduler records READY and only then may billable running usage accrue.
7. Unrelated containers, miners and power limits are compared before and after.

A request that never reached a host may expire before provisioning. Once interaction may have occurred, the reservation remains fenced until an acknowledged, idempotent cleanup completes.

## Stop and Start

Stop confirms workload shutdown before releasing GPU, CPU, RAM and compute port. It preserves the encrypted workspace on the original host and begins storage-only billing.

Start revalidates account credit, accepted pricing policy, template qualification and available compatible capacity. It may select a different free GPU on the same host; it does not move the workspace.

## Restart

Restart uses an idempotent job to restore the accepted runtime while preserving storage and compatible allocation. A restart is blocked if the selected GPU or runtime profile cannot be verified.

## Terminate

Terminate requires `acknowledge_data_loss: true` and explicit confirmation. It revokes access, confirms container removal, destroys only the selected encrypted volume and key, releases claims and port, records the billing boundary and restores mining independently on released GPUs.

## Failure and reconciliation

- A browser disconnect does not prove that a command failed.
- A repeated request cannot create a second allocation because commands and transitions are idempotent and fenced.
- Unknown local claims are quarantined.
- A timeout does not release capacity that a host may have claimed.
- Cleanup is accepted only after host acknowledgement and consistency checks.
- Restart or termination decisions use scheduler state, not a client countdown.

## Billing association

Usage is derived from confirmed state intervals and the immutable deployment snapshot.

- Provisioning before READY is not billed.
- Running GPU usage begins only after readiness.
- Stop ends compute billing and begins retained-storage billing.
- Restart uses the confirmed running boundary.
- Terminate ends all instance billing.
- A failed or unready transition is never invented as a running interval.

## Evidence

The 2026-12-25 acceptance completed Stop/Start, Restart, file persistence, sibling-instance independence, termination, exact financial reconciliation and mining restoration. See [PHASE_14_FINAL_PRODUCTION_ACCEPTANCE.md](PHASE_14_FINAL_PRODUCTION_ACCEPTANCE.md), [lifecycle acceptance evidence](evidence/phase14/lifecycle-acceptance.json) and [STORAGE_LIFECYCLE.md](STORAGE_LIFECYCLE.md).
