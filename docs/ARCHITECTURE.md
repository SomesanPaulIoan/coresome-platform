# Coresome.ai Phase 1 Architecture

## Phase 5 production update

Coresome's production control, commercial and gateway services now use the
dedicated `coresome-postgres` PostgreSQL 17 container on the existing VPS,
bound to `127.0.0.3:55432` with least-privilege roles, bounded resources and
encrypted off-host backups. The SQLite descriptions in historical Phase 1/2
sections below record the state at those phases; Phase 5 supersedes them. The
database and Coresome still share the VPS failure domain, so this is not high
availability or automatic failover. See `POSTGRESQL_PRODUCTION_CUTOVER.md`.

## Phase 3B Coresome Apps update

Coresome Apps extends the existing commercial platform without adding a
second scheduler or infrastructure provider. An application catalog entry is
still a commercial template backed by an exact per-host qualification record,
signed private-registry image, scheduler reservation and immutable pricing
snapshot.

The customer-facing application-first wizard chooses an application, model or
workflow, compatible GPU configuration, encrypted SSD capacity and exact
simulated quote before submitting the same `POST /api/v1/instances` contract
used by the GPU-first wizard. Recommendations come from live qualified
capacity in the scheduler snapshot. The advanced GPU-first workflow remains
available.

Guided applications run loopback-only services inside the existing hardened
workload container:

- ComfyUI listens on `127.0.0.1:8188`; the image and video templates mount
  different allowlisted model profiles and expose only reviewed workflows;
- Ollama listens on `127.0.0.1:11434`; the guided catalog permits only the
  qualified Qwen 2.5 0.5B model while the isolated terminal can still use the
  normal Ollama CLI;
- a fixed loopback application API on `127.0.0.1:8899` controls allowlisted
  model downloads, bounded uploads, workflow submission, output serving and
  inference. It does not accept arbitrary URLs, host paths or shell commands;
- the existing `application_bridge.py` forced-command bridge reaches only that
  fixed loopback API. The gateway reuses the isolated Jupyter hostname and
  path-scoped cookies for application workspaces and never exposes a rig port.

The existing supervisor starts the application process and loopback API under
the same container restrictions. The host agent does not mark a deployment
`READY` until the application-level upstream health check passes. Opening or
reconnecting the browser application only creates/reuses a workspace grant;
it never creates another reservation, storage claim or price record.

Models and generated files remain under the encrypted per-instance
`/workspace` quota. Nothing is copied to the VPS or shared between customers.
Application images use the existing signed-digest, signed SPDX SBOM and
vulnerability-policy publication path. The physical fleet model remains two
Romanian locations with four individual hosts; the application feature does
not add third-party providers, commissions, NAS, persistent shared storage or
real payments.

Implementation, compatibility matrices, measured benchmarks and deployment
evidence are recorded in [`PHASE_3B_REPORT.md`](PHASE_3B_REPORT.md).

## Phase 2C.1 public website update

The owner-authorized public entry point is
`https://31.97.46.227:8443`. Existing `zle-prod` Caddy terminates public TLS
using a Let's Encrypt short-lived IP certificate and an appended isolated site
block. Fixed systemd relays connect it only to the commercial service and
loopback workspace gateway.

JupyterLab uses the distinct public origin
`https://srv1988733.hstgr.cloud:9445`, over both IPv4 and IPv6, so customer
notebooks do not share browser cookies or an origin with the account dashboard.
The existing private Tailscale Serve routes remain for infrastructure
administration and rollback.

Public administration and internal URLs return 404. Invitation-only
registration, explicit account approval, simulated billing, exact host/GPU
qualification, encrypted local storage and per-GPU mining independence remain.
The public website release does not approve hostile public multi-tenancy or
real payments.

## Phase 2C browser workspace update

Browser access is provided by an independent `coresome-gateway` systemd
service on the VPS. It binds three loopback listeners; Phase 2C first published
them through Tailscale Serve ports `9444` (Terminal/File Manager) and `9445`
(isolated JupyterLab), which remain as private rollback routes. The mTLS agent
API remains private on port `9443`.

The gateway owns authorization-session state and never becomes a scheduler.
The commercial service authorizes account/deployment/tool scope; a narrow
control-plane broker installs a fresh ephemeral SSH key only on the READY
deployment; the gateway verifies the deployment host key and reaches the
existing workload container over Tailscale. The browser supplies no network
destination or command.

Terminal sessions use a real PTY. Files use an fd-relative container bridge
rooted at encrypted `/workspace`. Jupyter remains loopback-only inside the
container and is authenticated by a per-deployment bridge secret that never
reaches the browser. See [`ACCESS_GATEWAY.md`](ACCESS_GATEWAY.md) and
[`BROWSER_WORKSPACE.md`](BROWSER_WORKSPACE.md).

The public website interface is authorized; independent security review,
stronger isolation, sanitization, public-scale data transfer, external paging
and independent HA remain general commercial/hostile-tenant launch blockers.
The single-VPS PostgreSQL cutover is complete.

## Phase 2B.1 commercial update

At Phase 2B.1 the customer-facing platform was a separate
`coresome-commercial` systemd service and SQLite database on the VPS (now the
PostgreSQL database `coresome_commercial`). It binds only to `127.0.0.3`, is
published only through the private Tailscale Serve mapping on port 8443, and
uses a narrow bearer token for scheduler inventory and compute lifecycle. It
does not expose the control-plane admin API to the browser.

The control plane remains the only GPU/resource scheduler. Customer requests
use a versioned standard package of 8 vCPU, RAM equal to nominal GPU VRAM, and
20 GiB encrypted local SSD per GPU, plus scheduler-bounded additional SSD.
CPU and RAM are derived rather than customer-supplied. One backend pricing
engine produces immutable deployment quotes; policy changes require explicit
re-confirmation and never rewrite an existing rental.

New containers use runtime profile `v3`, which preserves the hardened
native-Docker baseline while adding a checksum-pinned SSH audit compatibility
shim, disabled SSH forwarding, and authenticated PTY readiness validation.
Public access, real billing, hostile-tenant isolation, and GPU sanitization
remain outside the current trust boundary.

## Phase 2A production update

Phase 2A supersedes the Phase 1 deployment addresses and trust boundary. The
single authoritative scheduler now runs on the Hostinger VPS as an isolated
systemd service. Rig 2's former controller is stopped.

```text
four host agents
  -> outbound mTLS + replay nonce
  -> Tailscale VPS 100.119.169.43:9443
  -> userspace Tailscale Serve
  -> 127.0.0.2:29443
  -> Coresome controller + SQLite WAL

operator -> VPS SSH -> 127.0.0.2:29444 bearer admin API
```

The VPS also hosts production `zecelaexamene.ro`, completely isolated in its
own Compose project. Coresome has a dedicated user, directories, systemd
unit, PKI, token, database, backups, logs, network, and CPU/RAM limits. It
does not use the VPS Docker daemon.

At Phase 2A, SQLite remained authoritative because the VPS did not yet have a
qualified bounded PostgreSQL deployment. Phase 5 later deployed PostgreSQL
within enforced resource limits on the same VPS; high availability remains a
separate open architecture decision.

Agents are authenticated by per-host certificates and send a unique nonce plus
timestamp. Certificate rotation uses a bounded overlap and administrative
revocation fences the host. Live userspace Tailscale behavior requires
`127.0.0.2` loopback listeners; only agent port 9443 is mapped by Serve.

Native customer containers retain local encrypted storage and per-GPU mining
independence. A scoped pair of iptables chains limits Internet egress and
blocks host/private/Tailscale/cross-instance destinations without replacing
global firewall rules.

Native Docker remains trusted-internal-only. gVisor/nvproxy failed the exact
GPU-UUID isolation canary and is not schedulable. The owner selected Docker as
the exclusive commercial runtime for Phase 4; VM-backed migration is no
longer part of the implementation plan. The decision and its residual risk
are recorded in
[`PHASE_4_ARCHITECTURE_DECISION.md`](PHASE_4_ARCHITECTURE_DECISION.md) and
[`TENANT_ISOLATION.md`](TENANT_ISOLATION.md).

Phase 2A.1 hardened the native path with explicit native CDI UUID devices,
local SHA-256 image IDs, read-only cache-bounded containers, explicit
seccomp/AppArmor/capability policy, and post-create drift checks. It did not
remove the public blocker: the host kernel, rootful daemon, and NVIDIA driver
remain in the container trust boundary, and a supported GPU sanitization flow
is not yet qualified. The runtime comparison and recommendation are in
[`CONTAINER_SECURITY.md`](CONTAINER_SECURITY.md) and
[`PHASE_2A_1_REPORT.md`](PHASE_2A_1_REPORT.md).

The detailed current topology, deployment, backup, security, and measured
validation are in `CONTROL_PLANE.md`, `VPS_DEPLOYMENT.md`,
`NETWORK_ARCHITECTURE.md`, `BACKUP_AND_RECOVERY.md`,
`RUNTIME_BENCHMARKS.md`, and `PHASE_2A_REPORT.md`. The sections below preserve
the Phase 1 component rationale and remain accurate where not superseded by
this section.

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

## Phase 3A customer application layer

The commercial service remains the application authority above the existing
scheduler. It owns customers, support tickets, account activity, simulated
billing, pricing snapshots, and presentation of infrastructure locations.

Physical placement is separated from host identity by
`infrastructure_locations` and `host_locations`. The current mapping is:

- `loc_bistrita` → Rigs 1, 2, and 3;
- `loc_nasaud` → Rig 4.

Offers and customer deployments expose location IDs and city/country labels.
The scheduler continues to use private host IDs and exact GPU UUIDs. Location
metadata never replaces scheduler placement, qualification, or fencing.

The authenticated React application consumes the same commercial API as the
public site. Support tickets and messages are account-scoped rows in the
commercial database; unread counters drive in-app notifications. No support
data is stored in the control-plane scheduler database and no second scheduler
is introduced.

See `PHASE_3A_REPORT.md`, `SUPPORT_SYSTEM.md`, and
`CUSTOMER_EXPERIENCE.md`.
