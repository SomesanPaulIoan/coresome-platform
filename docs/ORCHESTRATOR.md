# Central Orchestrator

## Current deployment

The authoritative orchestrator is an isolated systemd service on the shared production service host. PostgreSQL 17 stores its durable state. The earlier single-host development deployment is retired and is not an allocation authority.

Exactly one scheduler accepts writes for the fleet. Service-host addresses, release credentials and administrative commands remain outside repository documentation. See [CONTROL_PLANE.md](CONTROL_PLANE.md) and [VPS_DEPLOYMENT.md](VPS_DEPLOYMENT.md).

## Responsibilities

The scheduler is the authority for:

- one-time host enrollment and certificate binding;
- host heartbeat, inventory and pressure observations;
- GPU qualification, health and state;
- atomic GPU, CPU, RAM, storage and port reservations;
- idempotent command delivery and result processing;
- lifecycle reconciliation and compensation;
- usage intervals and infrastructure audit events;
- host maintenance and GPU quarantine.

The commercial service uses a narrow scheduler credential. It owns customer accounts, pricing, payments and invoices but cannot bypass scheduler invariants.

## Enrollment and authentication

An operator creates one short-lived enrollment token for a host identity. Only a hash is stored. The agent creates its key and certificate request locally and submits it with that token. The scheduler binds the resulting certificate fingerprint to exactly one host.

Agents connect outbound over mutually authenticated TLS. Requests include a fresh nonce and bounded UTC timestamp. The scheduler persists replay state and rejects reused nonces. Rotation uses limited overlap; compromise revokes current and overlap certificates.

## Reservation transaction

One PostgreSQL transaction:

1. checks the request idempotency key and returns the existing result when present;
2. validates ownership, accepted price/configuration, image identity and resource contract;
3. selects one compatible host and exact GPU UUID set;
4. verifies GPU qualification, CPU, RAM, storage, topology, ports and infrastructure margins;
5. inserts the allocation, instance, GPU association, unique GPU claims and unique allocation port;
6. records the accepted pricing, package and template snapshot;
7. sets desired mining off only for selected UUIDs;
8. advances selected GPUs to reserved and appends audit events;
9. enqueues a fenced preparation command.

Failure rolls back the transaction. No concurrent transaction can create a second active claim for the same GPU or port.

## Commands and fences

Every mutating command includes an idempotency key, allocation identity and monotonic fence token. Agents persist results and local allocation evidence.

An expired in-flight command may be retried, but the agent either replays a completed result or proves that local resources match the current fence. A stale command cannot alter a newer allocation.

Command classes cover preparation, provisioning, Stop, Start, Restart, termination, cleanup, logs, bounded maintenance configuration and staged agent release. The protocol exposes typed actions, not arbitrary shell commands.

## Failure handling

- **Preparation failure:** record a non-billable failure, clean partial resources and restore mining.
- **Provisioning failure:** close no running interval, retain claims until acknowledged cleanup and restore mining.
- **Duplicate request:** return the recorded idempotent result.
- **Retry:** replay cached result or repeat the idempotent operation under the same fence.
- **Heartbeat loss:** mark host and unclaimed GPUs offline; do not release claims that may still host a workload.
- **Reservation expiry:** an untouched request may roll back directly; after host interaction, cleanup must be acknowledged.
- **Provisioning timeout:** zero billable running time, but retain claims and ports until cleanup completes.
- **Unknown local claim:** quarantine the GPU and reconcile before any reuse.
- **Termination interruption:** re-enqueue the same logical cleanup until the host acknowledges.
- **Controller outage:** agents retain local reservations and do not restart mining on possibly claimed UUIDs.

## Usage boundaries

A usage interval opens only after READY is verified through exact device, security-profile and authenticated session checks. Stop closes the running interval after confirmed shutdown. Start opens a new interval. Termination and interruption close intervals with an explicit reason.

The commercial service applies each deployment's immutable pricing and stop policy to these intervals. It cannot create or release infrastructure reservations.

## Maintenance loop

The scheduler periodically:

- marks stale hosts offline;
- classifies unclaimed or unavailable GPUs;
- retries eligible in-flight commands;
- expires untouched reservations;
- retains timed-out prepared allocations until cleanup acknowledgement;
- re-enqueues missing cleanup;
- quarantines unknown local claims;
- reconciles telemetry, state and audit history.

State survives controller and database process restart. PostgreSQL is authoritative; agents maintain bounded local claims to prevent unsafe recovery after a controller outage.

## Related documents

- [ARCHITECTURE.md](ARCHITECTURE.md)
- [CONTROL_PLANE.md](CONTROL_PLANE.md)
- [GPU_SCHEDULER.md](GPU_SCHEDULER.md)
- [HOST_AGENT.md](HOST_AGENT.md)
- [INSTANCE_LIFECYCLE.md](INSTANCE_LIFECYCLE.md)
