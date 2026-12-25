# Coresome Control Plane

## Authority

Exactly one active scheduler accepts allocation writes for the fleet. The production scheduler, commercial service, workspace gateway and public SSH broker are separate systemd services with independent users, releases, credentials and database roles.

PostgreSQL 17 is the production authority for scheduler state, commercial state and workspace authorization. SQLite remains supported for isolated development and historical migration tests but is not the production authority.

## Responsibilities

The scheduler owns:

- host enrollment and inventory;
- GPU, CPU, RAM, storage and port availability;
- atomic reservations and unique claims;
- lifecycle state and commands;
- fence epochs and idempotency;
- usage intervals and infrastructure audit events;
- host and GPU telemetry;
- reconciliation of uncertain host state.

It does not process card payments, display customer pages or trust browser-supplied ownership, host, GPU, price or availability.

## Database

PostgreSQL provides transactional claims, constraints, row locks and advisory serialization. GPU claims and allocation ports have unique ownership. An active-resource record cannot move between owners without a fenced lifecycle transition.

Application roles are separated by service. None receives a superuser credential. Database listeners remain on private addresses and are not exposed to public traffic or customer containers.

The database container is bounded because it shares a service host with unrelated production software. It is not highly available.

## Agent authentication

Host agents connect outbound to the scheduler and do not require a public management listener.

Each agent authenticates with a per-host certificate. Every request includes:

- a unique 128-bit nonce;
- a bounded UTC timestamp;
- a body covered by the authenticated transport.

The scheduler persists replay state and rejects a reused nonce or stale timestamp. Certificate enrollment is one-time and hash-bound. Rotation permits a bounded overlap; compromise revokes current and overlap credentials.

## Command safety

A reservation transaction stores the exact resource claims, desired mining state, preparation command and idempotency key. The host acknowledges commands using the same key and fence epoch.

- Commands are safe to retry.
- Stale fence epochs are rejected.
- A timeout does not release a resource after the host may have received it.
- Local claims reported by a host quarantine unknown or uncertain allocations.
- Cleanup is accepted only after acknowledgement and consistency checks.

## Administration

Control-plane administration is separate from the customer commercial API. It is reachable only through the private administration path and uses a high-entropy bearer credential stored with restrictive permissions.

The commercial service receives a narrower credential limited to bounded catalog and compute lifecycle operations. It cannot enroll hosts, change agent configuration, request arbitrary updates, revoke certificates or administer infrastructure.

## Change and rollback

Before a scheduler release:

1. verify a current encrypted backup;
2. record active instances, GPU claims, fences, ports and storage reservations;
3. confirm no second write-capable scheduler is running;
4. review migrations and rollback compatibility;
5. start the new immutable release with agents initially disconnected where the change warrants it;
6. verify health and read-only state;
7. reconnect agents sequentially only after checks pass.

Rollback stops the new scheduler before restoring the prior release or compatible state. Two controllers must never accept scheduling writes together.

## Current limits

- One scheduler authority and one PostgreSQL service share a failure domain.
- Agents retain local fences during a controller outage; scheduling pauses.
- Recovery is tested, but rapid automatic failover is not implemented.
- The scheduler cannot substitute for customer-workspace backup or GPU hardware sanitization.

See [ARCHITECTURE.md](ARCHITECTURE.md), [HIGH_AVAILABILITY_ARCHITECTURE.md](HIGH_AVAILABILITY_ARCHITECTURE.md), [GPU_SCHEDULER.md](GPU_SCHEDULER.md) and [HOST_AGENT.md](HOST_AGENT.md).
