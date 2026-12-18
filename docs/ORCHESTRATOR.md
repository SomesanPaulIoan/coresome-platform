# Central Orchestrator

## Phase 2A deployment

The authoritative service now runs on the Hostinger VPS at
`/opt/coresome/current`, with `/etc/coresome/config.json` and
`/var/lib/coresome/control.db`. The Phase 1 Rig 2 paths and
`100.106.202.56:9443` address below describe the retained rollback
deployment, not the active production controller.

The active API is `100.119.169.43:9443` through Tailscale Serve, forwarded to
`127.0.0.2:29443`. Admin is loopback-only at `127.0.0.2:29444`. Exactly one
scheduler may run; see [`CONTROL_PLANE.md`](CONTROL_PLANE.md).

## Responsibilities

The control plane is the authoritative coordinator for:

- one-time host enrollment and certificate fingerprint lookup;
- host heartbeat and inventory ingestion;
- GPU qualification, health, and state transitions;
- atomic GPU/CPU/RAM/storage reservation;
- idempotent command delivery and result processing;
- instance lifecycle and compensation paths;
- usage intervals and billable GPU seconds;
- audit events, failure detection, and maintenance reconciliation.

The service is started by `coresome-control-plane.service`. Its live code is
under `/opt/coresome-control`, non-secret configuration under
`/etc/coresome-control-plane/config.json`, and authoritative state in
`/var/lib/coresome-control-plane/control.db`.

## Enrollment and authentication

An operator creates a short-lived, one-time enrollment token for a host ID.
Only the SHA-256 hash of the token is stored in the database. The agent creates
a private key and CSR locally, submits the CSR with the token, and receives a
client certificate signed by the Coresome private CA. The control plane maps
the SHA-256 certificate fingerprint to exactly one host before accepting
heartbeats or commands.

The host listener uses TLS 1.2 or newer and requests client certificates. Hosts
authenticate by verified client certificate. The administration listener is
bound to `127.0.0.1` and requires a bearer token stored in a root-only file.

## Reservation transaction

`Scheduler.create_instance` performs all of the following inside one immediate
SQLite transaction:

1. check the idempotency key and return the existing instance if present;
2. validate request fields, storage bytes, image reference, SSH public key, and
   environment values;
3. select a single host and exact GPU UUID list;
4. verify host CPU, RAM, storage, health, qualification, and fair-share caps;
5. insert the allocation, instance, instance-GPU rows, `gpu_claims`, and a
   unique host/port row in `allocation_ports`;
6. set desired mining off only for selected UUIDs;
7. transition those GPUs to `RESERVED` and append events;
8. enqueue `prepare_gpus` with an allocation-specific fence token.

If any step fails, the transaction rolls back. There is no state in which one
GPU UUID is claimed by two active allocations.

## Commands and fencing

Every mutating command has a unique idempotency key, allocation ID, and fence
token. Agents persist processed command results and local allocation records.
Claiming an expired in-flight command can retry it, but the agent must replay a
cached result or prove that its local allocation matches the fence token.

Command kinds:

- `prepare_gpus`: stop only selected miners and verify process/VRAM release;
- `provision_instance`: prepare storage, create runtime files, launch Docker;
- `stop_instance` / `start_instance`: preserve the allocation and storage;
- `terminate_instance` / `cleanup_allocation`: remove workload/storage and
  restore mining independently;
- `instance_logs`: fetch redacted container logs;
- `update_agent_config`: alter heartbeat/poll intervals;
- `stage_agent_update`: verify a signed/hash-checked release archive and stage
  an atomic symlink switch.

## Failure handling

- **Preparation failure**: mark the instance failed, transition GPUs through
  cleaning, enqueue cleanup, and restore mining.
- **Provisioning failure**: record the error, create no billable usage interval,
  clean partial resources, and restore mining.
- **Duplicate request**: return the original idempotent allocation.
- **Command retry**: replay a cached agent result or deterministically repeat
  the idempotent operation.
- **Host heartbeat timeout**: mark the host and unclaimed GPUs offline; claimed
  GPUs remain protected while customer state may still exist.
- **Reservation deadline**: a never-claimed preparation can be cancelled and
  rolled back directly. If an agent may have acted, the control plane fences
  the GPUs and enqueues acknowledged cleanup instead.
- **Provisioning deadline**: the allocation becomes failed with zero billable
  usage, but CPU/RAM/storage/ports and GPU claims remain held until the agent
  confirms cleanup. A late provisioning result cannot resurrect it.
- **Unknown agent-local claim**: the affected GPU becomes maintenance and
  unavailable until the agent proves it matches an active allocation or
  completes cleanup.
- **Termination interruption**: maintenance re-enqueues termination until the
  local cleanup succeeds. Failed cleanup commands get a new idempotency suffix
  while pending, in-flight, or completed attempts still suppress duplicates.
- **Control-plane outage**: agents keep running, keep local reservations, and
  reconcile customer containers locally without restarting mining on claimed
  UUIDs.

## Usage metering

An interval opens when an instance becomes `READY`, not when the request is
created. `READY` requires the agent's authenticated SSH PTY probe and GPU/security
confirmations. Stop closes the compute interval. Start opens a new interval.
Termination and unexpected interruption close it with a reason. Each interval
records GPU count/models, CPU, RAM, storage reservation, start, stop, and
billable status.

Provisioning failures have no open interval and therefore zero billable GPU
seconds.

The isolated commercial service maps these intervals to each deployment's
immutable pricing snapshot. Under new standard-package snapshots, stopped time
still produces a GPU-reservation charge and continuous additional-SSD charge
until permanent termination, even though the compute interval is closed. The
control plane remains the usage authority; the commercial layer does not
create a second scheduler or release reservations.

## Maintenance loop

Every five seconds the control plane:

- marks hosts whose heartbeat exceeded the timeout as offline;
- transitions their unclaimed GPUs offline;
- makes expired in-flight commands eligible for retry;
- expires untouched reservations and times out provisioning;
- re-enqueues failed or missing cleanups;
- quarantines unknown agent-local claims and requests cleanup after a grace
  period.

The stored state and audit trail remain on disk across control-plane restarts
and across database/process restarts.
