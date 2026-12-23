# Coresome Commercial Platform

## Scope

Phase 2B adds the first complete customer-facing product on the existing
Hostinger VPS. Phase 2C.1 publishes the website and approved-customer browser
workspace at `https://coresome.eu`; registration and compute access
remain invitation-only and administrator-approved.

The commercial application is deliberately separate from the infrastructure
authority:

```text
browser
  |
  | public HTTPS :8443 via zle-prod Caddy + fixed relay
  v
coresome-commercial (127.0.0.3:29480)
  |-- commercial PostgreSQL database
  |-- sessions, approvals, SSH keys, pricing, paid and promotional credit
  |-- same-host offer catalog and scoped telemetry
  |
  | scoped loopback HTTPS bearer
  v
coresome control plane (127.0.0.2:29444)
  |-- sole authoritative scheduler
  |-- GPU claims, ports, fences, commands, usage intervals
  |-- 127.0.0.2:29443 mTLS agents
  v
four host agents -> Docker, NVIDIA CDI, LUKS2, mining units
```

There is no second scheduler. A customer action is authorized and normalized by
the commercial service, then executed by the existing control plane.

## Isolation

The commercial service runs as `coresome-commercial` under
`coresome-commercial.service`:

- code under `/opt/coresome-commercial`;
- non-secret configuration under `/etc/coresome-commercial/config.json`;
- dedicated SQLite database at
  `/var/lib/coresome-commercial/commercial.db`;
- scoped control-plane token readable only by the service account;
- listener bound to `127.0.0.3:29480`;
- no Docker socket, host devices, host shell, private CA key, or full admin
  token;
- systemd sandbox with no capabilities, strict filesystem protection, private
  temporary/device namespaces, 20% CPU quota, and 256 MiB memory maximum.

The existing `coresome` controller remains the only scheduler authority. The
production site `zecelaexamene.ro` and its Docker project remain outside the
Coresome deployment.

## Internal API boundary

The control-plane admin listener remains on `127.0.0.2:29444` and is not
published through Tailscale Serve. The controller accepts a second,
commercial-scoped bearer token from the commercial service:

Allowed:

- read scheduler overview;
- read instance detail, scoped metrics and bounded logs;
- read usage intervals and operations status;
- create a customer-owned compute allocation;
- request start, stop, or termination.

Forbidden:

- enrollment tokens and agent enrollment;
- host configuration and agent updates;
- certificate revocation or rotation administration;
- arbitrary admin routes and database inspection routes.

Commercial-created allocations must carry an owner matching
`customer:<account-id>`. Browser input never controls that owner.

## Customer permissions

The commercial database owns:

- users, roles, account status, and email-verification state;
- password hashes, sessions, CSRF hashes, rate limits, and account tokens;
- invitation hashes and one-time use;
- customer SSH public keys and fingerprints;
- public offer identifiers mapped to private physical host/model pairs;
- GPU pricing, standard-package policy, versioned pricing audit events;
- deployment ownership and customer-facing lifecycle metadata;
- paid and promotional append-only credit ledgers and real usage snapshots;
- immutable archive metadata for retired historical funding records;
- commercial security and administrative audit events.

Every instance, metric, log, lifecycle action, and billing view is authorized
against the signed-in account. Cross-account lookups return `404`.

## GPU offer model

Customers see offers grouped by one physical host. A single-model offer covers
one concrete GPU model. A series offer uses `pricing_mode=mixed_rates` and a
`gpu_models_json` allowlist to present related physical models as one catalog
row; the production example is Rig 1's **RTX 4080 Series**, covering its one
RTX 4080 and three RTX 4080 SUPER GPUs.

A series offer never erases the concrete model identity. Offer counting uses
the unique physical GPU UUIDs, pricing snapshots retain one component per
selected UUID, and template qualification is evaluated against each exact GPU
model. Only an explicit `__MIXED__` rule may combine concrete models in one
workload. The backend derives:

- available count from eligible unclaimed scheduler GPUs;
- hardware-qualified, reserved/rented, and internal-only counts separately;
- aggregate VRAM as a sum of physically separate memory, never a memory pool;
- PCIe generation/width strings from current GPU heartbeats;
- validated benchmark summaries by model;
- hardware-qualified count and standard-package rentable count separately;
- CPU, memory, and uncommitted storage from the current host snapshot;
- the versioned standard package included per GPU;
- configurable GPU rates and additional-SSD GiB-month pricing.

Private host IDs and GPU UUIDs are retained by the backend. Customers receive
opaque offer IDs and, only for their own instance, SSH connection details.
The configuration quote returns the exact selected model breakdown, and the
instance API persists the allocated UUID/model set so model counts, prices and
details remain accurate while running or stopped.

Every rented GPU includes 8 vCPU, system RAM equal to nominal GPU VRAM, and
20 GiB encrypted local SSD. The package scales linearly with GPU quantity and
is included in the GPU price. CPU and RAM are not customer-selectable or
separately priced. Customers may configure total local SSD above the included
amount within scheduler limits.

The backend qualifies a host's concurrent standard-package capacity before
advertising or scheduling GPUs. If the host cannot guarantee the package for
every hardware-qualified GPU while preserving infrastructure reserves, the
rentable capacity is reduced and the mismatch is exposed to administrators.

Template qualification is also exact-scope. It evaluates the physical host,
GPU family, GPU count, topology, driver range, CUDA/template version, image
identity and current package capacity. The public catalog cannot enable a
template from a model-level match learned on another host.

## Scheduling and resource configuration

At deploy time the backend:

1. requires an approved, verified account;
2. evaluates the exact template qualification and stores its accepted
   version/contract in the deployment transaction;
3. loads the current pricing and standard-package versions and derives vCPU,
   RAM, included SSD, additional SSD, and an itemized quote;
4. compares them with the pricing/policy versions and hourly total accepted
   by the customer, returning `PRICE_CHANGED` with a refreshed quote if they
   differ;
5. reads a fresh scheduler snapshot and computes the total-SSD fair-share
   upper bound;
6. checks available paid plus active promotional service credit;
7. sends exact eligible GPU UUIDs for the selected same-host offer;
8. uses a server-derived idempotency key;
9. lets the scheduler atomically revalidate the standard package and claim
   GPU, CPU, RAM, storage, and SSH port.

If capacity changes after the page was loaded, the scheduler conflict is
returned as an explicit refresh error. The frontend never allocates hardware.
The backend never accepts customer-supplied CPU, RAM, GPU UUIDs, host IDs,
prices, account status, or ownership as authority.

## Lifecycle and events

The UI displays real backend statuses:

- `REQUESTING`;
- `PROVISIONING`;
- `READY`;
- `STOPPING`;
- `STOPPED`;
- `STARTING`;
- `TERMINATING`;
- `TERMINATED`;
- `FAILED`.

Provisioning progress is grouped only where the backend exposes evidence:
reservation, GPU release, combined storage/image/workload/GPU/SSH provisioning,
and ready. It uses controller confirmations such as `gpu_release_confirmed` and
`instance_ready`; there are no timer-driven fake completion states.

An instance cannot become `READY` merely because its SSH TCP port accepts a
connection. The agent authenticates with a temporary probe key, allocates a
PTY, executes a bounded marker command, and restores the exact customer key
list before readiness is confirmed.

For Phase 3C `storage_only` rentals, Stop confirms workload shutdown, releases
the GPU, CPU, RAM and compute port, and keeps the encrypted local SSD on its
original host. GPU rental stops and the entire reserved SSD is billed at the
storage-only rate. Files remain downloadable without a GPU. Engine-v3 rentals
retain their original stop terms, and permanent termination still requires
explicit data-loss acknowledgement and the exact instance name in the browser
dialog.

## Customer SSH runtime

The current container profile is `v3`. Ubuntu OpenSSH in the pinned image
links Linux audit support, and without `CAP_AUDIT_WRITE` its session-open path
terminates a shell after successful authentication and PTY allocation.
Adding that capability to tenants would permit forged host-global audit
records, so profile `v3` instead mounts a checksum-pinned compatibility shim
that makes only `audit_open()` report an unsupported kernel audit interface.

The original eight-capability allowlist, seccomp, AppArmor,
no-new-privileges, read-only root, namespaces, mounts, and resource limits are
unchanged. The forced session wrapper removes loader variables before
customer commands. `DisableForwarding=yes` and explicit denial directives
block TCP, stream-local, agent, X11, and tunnel forwarding while preserving
normal shell, remote command, SCP, and SFTP channels.

## Telemetry privacy

Container telemetry comes from the existing per-instance metrics endpoint. GPU
utilization, used VRAM, temperature, power, and state are joined only for GPU
UUIDs stored against the authenticated customer deployment.

The customer response omits GPU UUIDs, private host IDs, unrelated GPUs,
host-wide mining data, and other customers' containers. CPU utilization is
relative to the deployment's vCPU entitlement. Sample time, RAM/SSD limits and
network units are explicit. GPU utilization is cross-checked against compute
process count, VRAM, power and performance state; an idle-inconsistent driver
reading is retained as a diagnostic but reported as unavailable. Logs use the
existing redaction/limit path.

## Tailscale exposure

The VPS uses userspace Tailscale. The commercial service binds `127.0.0.3` so
it is not implicitly exposed through a `127.0.0.1` listener. Tailscale Serve
adds only:

```text
100.119.169.43:8443 -> 127.0.0.3:29480
```

The existing agent mapping remains:

```text
100.119.169.43:9443 -> 127.0.0.2:29443
```

The public IPv4 listener is the additive Coresome Caddy site on port 8443. The
commercial service still binds only loopback, and the existing private
Tailscale mapping remains for infrastructure administration/rollback.

## Current limits

- public website with invitation-only, approval-gated compute; real payments
  and hostile public multi-tenancy remain disabled;
- 20/20 commercial-qualified physical GPUs; capacity-balanced CPU/RAM packages
  keep every safe same-host count 1–4/5/6/5 available while preserving host
  reserves and standard-package guarantees;
- native containers remain trusted-internal, not a public hostile-tenant
  boundary;
- Ubuntu, PyTorch, JupyterLab and vLLM use signed registry manifests and
  enforced SPDX attestations, but remain trusted-internal images rather than
  independently reviewed public commercial supply-chain releases;
- PyTorch, JupyterLab and tensor/pipeline vLLM on Rigs 3 and 4 require
  measured same-NUMA GPU sets. Independent vLLM replicas are offered only for
  the exact cross-NUMA counts that passed qualification;
- paid and promotional credits are separate append-only ledgers, and retired
  historical funding rows are archived outside the commercial application's
  accessible schema;
- PostgreSQL remains the single-authority production database;
- public SSH is enabled at `coresome.eu:2222` only for approved accounts and
  owned READY instances, with public-key-only authentication, server-side
  routing, session revocation and forwarding disabled; see
  [`PUBLIC_SSH_SECURITY.md`](PUBLIC_SSH_SECURITY.md).
