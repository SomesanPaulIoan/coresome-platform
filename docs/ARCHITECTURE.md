# Coresome.ai Phase 1 Architecture

## Deployment shape

Phase 1 runs one central control plane and four host agents.

```text
                       loopback only
                admin CLI / dashboard
                         |
                         v
  +------------------ control plane ------------------+
  | SQLite WAL (authoritative allocation state)      |
  | scheduler + lifecycle + metering + audit events  |
  +--------------------------------------------------+
             ^                  ^                  ^
             | mTLS             | mTLS             | mTLS
             | outbound         | outbound         | outbound
         +-------+          +-------+          +-------+
         | host  |          | host  |   ...    | host  |
         | agent |          | agent |          | agent |
         +-------+          +-------+          +-------+
           local state, UUID claims, Docker, mining CLI
```

The control plane listens on Rig 2's Tailscale address for authenticated host
traffic and on loopback for the administration API. It is not a public
internet service.

## Technology decisions

### SQLite in WAL mode

SQLite is the authoritative Phase 1 database because the fleet has one control
plane and low write volume. `BEGIN IMMEDIATE`, foreign keys, a primary key on
`gpu_claims.gpu_uuid`, and a unique allocation idempotency key provide the
transactional guarantees needed to prevent double allocation. WAL mode permits
heartbeat and admin reads while lifecycle transactions commit.

The database abstraction is isolated behind `coresome/database.py`. Moving to
PostgreSQL is appropriate when more than one active control-plane instance is
required; it should not be introduced before that operational need.

### Python standard library services

The control plane, agent, CLI, HTTP handlers, TLS primitives, and tests use the
Python standard library. This keeps deployment reproducible and avoids a
runtime dependency tree on every rig. Docker is invoked through its local Unix
socket; NVIDIA access uses the existing validated runtime.

### Outbound agent communication

Agents are not required to listen for control-plane connections. They poll and
post to the control plane over mutually authenticated TLS. A host can sit
behind a provider firewall without an incoming management rule. The same agent
model can be installed on external providers later.

### Local encrypted storage

`LocalEncryptedStorage` implements the `StorageBackend` protocol. Each instance
gets a preallocated LUKS2 backing file on the host SSD, mounted as ext4 through
`/dev/mapper/coresome-*`. The ext4 filesystem itself is the hard quota: writes
cannot exceed the encrypted volume. A 64-byte ASCII key is formatted and opened
with an explicit 64-byte key-file length, using the supported PBKDF2 KDF.

The interface separates storage preparation, usage, capacity, and removal from
the scheduler and instance state machine. A network, NAS, or object backend can
be added later without changing GPU reservation rules.

## Control-plane components

- `coresome/core.py`: host registration/heartbeats, command results, lifecycle
  transitions, usage intervals, maintenance, and overview queries.
- `coresome/scheduler.py`: request validation, atomic placement, fair resource
  limits, GPU selection, and command enqueueing in the reservation transaction.
- `coresome/state_machine.py`: explicit GPU states and audited transitions.
- `coresome/workloads.py`: exact-UUID mining and Docker operations.
- `coresome/storage.py`: local storage backend.
- `coresome/control_plane.py`: mTLS host API and loopback admin HTTP server.
- `coresome/agent.py`: heartbeat, command execution, local reconciliation, and
  controlled updates.

## Data ownership

The control plane owns:

- enrolled hosts and certificate fingerprints;
- GPU inventory, qualification, health, and lifecycle state;
- allocations, GPU claims, fence tokens, instance records, and commands;
- usage intervals and billing-relevant GPU seconds;
- audit events and lifecycle metrics.

Each agent owns:

- its local allocation records, desired state, and UUID claims;
- Docker container and storage lifecycle for local allocations;
- per-UUID mining enablement through the validated Phase 0 CLI;
- reconciliation when the control plane is temporarily unreachable.

The two state stores are reconciled through idempotent commands and
monotonic fence tokens. A replicated distributed transaction is avoided.
Agents report their local allocation claims on every heartbeat. The control
plane records those claims and blocks matching GPUs whenever the database
cannot prove ownership. Unknown local claims are quarantined rather than
returned to the scheduler. After a configurable grace period the control plane
issues an idempotent cleanup command and waits for agent acknowledgement.

## Allocation invariant

One GPU UUID can appear in at most one row of `gpu_claims` because
`gpu_uuid` is that table's primary key. The same `BEGIN IMMEDIATE` transaction
that creates the allocation also creates every `instance_gpus` row, claim,
desired-mining update, preparation command, and `allocation_ports` row.
`allocation_ports` has a unique `(host_id, port)` key and remains present until
cleanup is acknowledged, so SSH ports cannot be reused while a workload may
still exist. Concurrent scheduler workers therefore cannot reserve the same
GPU, CPU, RAM, storage, or port.

SQLite WAL connections use a busy timeout, immediate write transactions, full
synchrony, and short critical sections. The 1,000-request stress test confirms
that only physically possible allocations commit and failed requests leave no
partial rows.

## Explicit non-goals in Phase 1

- Kubernetes, a message broker, or a service mesh;
- persistent customer storage;
- cross-host volumes or automatic data migration;
- public tenant access;
- control-plane high availability;
- payment processing;
- unauthenticated Docker access.
