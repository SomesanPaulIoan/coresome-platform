# Storage Lifecycle

## Contract

Each instance has one encrypted local storage reservation on the same physical host as its GPUs. A storage record owns:

- byte capacity;
- encrypted volume identity;
- host and instance ownership;
- lifecycle state;
- key location and cleanup evidence;
- retained or released status;
- accepted billing policy and lifecycle boundaries.

PostgreSQL is the production authority. Transactions and unique constraints prevent the same volume or instance from being owned by two active records.

## Admission

The host agent samples the filesystem containing the encrypted backing
files. The controller subtracts 20% of total filesystem capacity and the
configured infrastructure margin from allocatable physical free bytes.
Preallocated workspaces already reduce physical free space. Only the portion
of a PostgreSQL reservation that lacks matching physical backing blocks
reduces the budget again. Reservations remain in the calculation while their
workspaces are retained or pending verified cleanup.

The scheduler divides the available bytes by the number of eligible free
GPUs on the host. It rounds the per-GPU entitlement down to whole GiB and
multiplies by the requested count. Encryption and filesystem overhead fit
inside the preallocated backing file and reduce the usable file capacity.
The agent checks the physical reserve again before allocating that file.
Admission fails closed when storage telemetry or capacity is unavailable.

## Creation

1. The scheduler reserves GPU, CPU, RAM, storage and port in one transaction.
2. The host calculates the exact bytes and verifies storage headroom and infrastructure margin.
3. A per-instance 64-byte ASCII hexadecimal key is generated.
4. A preallocated backing file is formatted as LUKS2 with PBKDF2 and an explicit 64-byte key-file length.
5. The encrypted device is opened and formatted with ext4 for the reserved capacity.
6. The volume is mounted only inside the instance at `/workspace`.
7. The key remains controlled by the host storage backend, not the customer container.

Provisioning is not billable until the instance reaches READY.

## Quota

The ext4 filesystem is the hard quota. Partial uploads, application caches, model artifacts, checkpoints and outputs consume the same reserved capacity.

File Manager, forced commands and transfer helpers:

- operate relative to the workspace root;
- reject traversal and symlink escapes;
- reserve internal transfer paths;
- stream bounded chunks;
- verify offsets before resuming;
- remove temporary transfer metadata on completion, cancellation or revocation.

Shared model caches are read-only and excluded from customer quota. They are never written using a customer key.

## Stop

Stop separates compute from retained storage:

1. The commercial service authorizes the owner and verifies lifecycle state.
2. The scheduler fences the instance as stopping and queues one idempotent command.
3. The host confirms application shutdown and removes the selected container and per-instance network policy.
4. The encrypted volume is unmounted and closed while its backing file and key remain on the original host.
5. Only the selected GPU claims and compute port are released.
6. Released GPUs return to mining according to persisted per-GPU intent, while sibling containers retain identity.
7. The storage record moves to retained under the accepted pricing snapshot.

A failed or unacknowledged shutdown does not release compute or start a contradictory billing interval.

## Stopped state

While stopped:

- GPU, CPU, RAM and compute-port reservations are released;
- the encrypted volume remains on its original host;
- the instance cannot Start unless a compatible GPU set is available on that host;
- supported File Manager access uses the GPU-less storage path;
- newly included workspaces accrue zero ongoing charge. Earlier snapshots retain their accepted billing terms;
- customer files persist across permitted Stop/Start operations.

Start revalidates pricing snapshot, account credit, storage state, host capacity and template qualification. It never moves the volume to another host.

## Restart

Restart preserves storage and does not create a new volume. The container is recreated or restarted using the accepted immutable image and runtime profile. The existing storage mapping and file set remain attached after identity checks.

## Termination

Termination requires explicit data-loss acknowledgement.

1. The scheduler fences the instance and revokes browser, gateway and SSH access.
2. The host confirms the container is absent and removes only its network policy and volume mapping.
3. The encrypted backing file and key are securely removed according to the validated local backend.
4. The storage record moves to released.
5. Remaining compute claims and ports are removed.
6. Each released GPU returns to independent mining.

Cleanup of one instance must not remove a sibling volume, another customer's network table or an unrelated miner.

## Failure and recovery

Uncertain storage state remains fenced. A host must acknowledge cleanup before the scheduler makes the path or capacity available.

Platform backups contain database and configuration records, not customer workspace bytes. A host or disk failure can make a workspace unavailable. No cross-host file recovery or automated customer snapshot is claimed.

## Billing boundaries

- Provisioning before READY is not charged.
- New included-resources quotes bill only GPU compute.
- Stop ends GPU rental at confirmed shutdown and preserves the awarded local SSD quota.
- Termination ends instance billing after the confirmed cleanup boundary.
- Balances and charges use exact integer units and append-only ledger entries.

The accepted deployment stores the applicable pricing and stop policy. Legacy snapshots retain their original terms and are not silently converted.

## Current limits

- Storage is local to one GPU host.
- Encryption protects data at rest; it is not a backup.
- Automatic deletion for non-payment is not activated.
- Independent verification of physical SSD remanence after destruction is not part of the product claim.
- High availability and cross-host replication are not implemented.

See [INSTANCE_LIFECYCLE.md](INSTANCE_LIFECYCLE.md), [PAYMENT_ARCHITECTURE.md](PAYMENT_ARCHITECTURE.md) and [PHASE_14_FINAL_PRODUCTION_ACCEPTANCE.md](PHASE_14_FINAL_PRODUCTION_ACCEPTANCE.md).
