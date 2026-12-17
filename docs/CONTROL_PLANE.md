# Coresome Control Plane

## Current authority

The single authoritative scheduler runs on the existing Hostinger VPS under
`coresome-control-plane.service`. Rig 2's former controller remains installed
only as a tested rollback artifact and is stopped.

```text
agents -> Tailscale -> VPS 100.119.169.43:9443
                         -> Tailscale Serve
                         -> 127.0.0.2:29443 (mTLS host API)

operator -> VPS SSH -> 127.0.0.2:29444 (bearer admin API, loopback only)
                           |
                           +-- /var/lib/coresome/control.db
```

The control plane runs as the unprivileged `coresome` user with:

- `ProtectSystem=strict`, `NoNewPrivileges`, private `/tmp` and devices,
  restricted address families, no capabilities, and a writable state directory
  only;
- `CPUQuota=45%`, `MemoryHigh=512 MiB`, and `MemoryMax=768 MiB`;
- agent and admin listeners bound to `127.0.0.2`, not `127.0.0.1`;
- no Docker socket, host filesystem, or database TCP listener.

`127.0.0.2` is required because the existing VPS Tailscale daemon uses
userspace networking. In that mode, a process bound to `127.0.0.1` can become
reachable by tailnet peers on the same port. Binding to another loopback
address avoids that implicit forwarding. Only `9443 -> 127.0.0.2:29443` is
published with Tailscale Serve.

## Database decision

SQLite WAL remains the Phase 2A authoritative database. The VPS has one vCPU,
3.8 GiB RAM, and one active controller. Adding PostgreSQL now would reduce
headroom for `zecelaexamene.ro` without adding availability: the scheduler,
host API, and database would still share one failure domain.

The existing invariants are retained:

- `gpu_claims.gpu_uuid` is a primary key;
- `allocation_ports(host_id, port)` is unique until cleanup acknowledgement;
- allocation idempotency keys are unique;
- GPU, CPU, RAM, storage, port, command, and state changes commit in one
  `BEGIN IMMEDIATE` transaction;
- fences and agent-local claims prevent stale commands and uncertain releases.

PostgreSQL is a launch gate before commercial billing or any deployment with
multiple concurrent controller instances. That migration must preserve all
claim, fencing, transaction, metering, and reconciliation semantics and must
be paired with a tested reverse migration or cutover rollback. A connection
swap alone is not sufficient because the current implementation uses SQLite
row types, placeholders, and immediate transaction semantics.

## Agent authentication and replay protection

Agents use outbound mTLS to the Coresome private CA. A certificate fingerprint
is mapped to exactly one `host_id`. Enrollment tokens are one-time, expiring,
and stored only as hashes.

Every authenticated POST includes:

- `X-Coresome-Nonce`: at least 128 random bits encoded as lowercase hex;
- `X-Coresome-Timestamp`: current Unix seconds.

The server enforces a 300-second default window and inserts
`(host_id, nonce)` into `request_nonces` inside a transaction. A repeated
nonce or timestamp outside the window is rejected. TLS is still required;
nonce validation supplements rather than replaces transport authentication.

Certificate rotation is agent-initiated through
`POST /api/v1/agent/certificate/rotate`. The old certificate remains accepted
only for the bounded overlap (`3600` seconds by default). The rig script
stages a new key and CSR, verifies the new certificate against an authenticated
ping, and restores the old pair if verification fails. `coresome-ctl
revoke-host-certificate --host-id <id>` removes both fingerprints, moves the
host to `MAINTENANCE`, and leaves its claimed resources fenced.

## Administration

The admin API and dashboard bind only to `127.0.0.2:29444` and require a
root-only, 256-bit bearer token. They are not mapped by Tailscale Serve.
Operators use SSH to the VPS and the local `coresome-ctl` entrypoint.

The migrated control plane preserves:

- GPU/UUID inventory and health;
- atomic reservations and fair-share CPU, RAM, and local storage;
- persistent instance lifecycle, logs, SSH details, and metering;
- mining unit isolation and automatic per-GPU recovery;
- command idempotency, leases, fence tokens, and orphan reconciliation;
- audit events and usage intervals.

## Cutover and rollback

The live cutover performed these steps:

1. verified four online hosts, 20 GPUs, zero claims, zero active instances,
   and zero pending commands;
2. stopped the Rig 2 controller so no scheduler was accepting writes;
3. made a new consistent SQLite snapshot after the stop;
4. copied the snapshot and existing CA into the isolated VPS deployment;
5. generated a new VPS server certificate from the existing CA and a new admin
   token;
6. started exactly one VPS controller and validated loopback health plus mTLS
   through Tailscale;
7. changed agents sequentially, backing up each original `control_url`.

Rollback is:

1. stop `coresome-control-plane.service` on the VPS;
2. restore one of the encrypted Rig 2 snapshots and restart the original
   controller;
3. change agents to `https://100.106.202.56:9443` using
   `migrate-agent-control-plane.sh --restore`;
4. verify only the Rig 2 controller is active before accepting allocations.

Never start the Rig 2 and VPS schedulers together.

## Verified migration results

- 4/4 hosts online and `0.2.2`;
- 20 GPUs represented, 20 mining, 19 commercially qualified;
- 0 active claims/instances after validation;
- single-GPU SSH/CUDA/stop/start/termination passed;
- 4-GPU PyTorch passed while Rig 2 GPU 81 retained the same Pearl container;
- two independent two-GPU customers ran concurrently on Rig 3;
- a duplicate request for a reserved UUID failed HTTP 409;
- controller outage left the running customer container and SSH intact and
  recovered automatically;
- 47 automated tests pass, including the 1,000-request stress suite inherited
  from Phase 1.
