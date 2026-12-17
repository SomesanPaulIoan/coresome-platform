# Coresome Commercial Platform

## Scope

Phase 2B adds the first complete customer-facing product on the existing
Hostinger VPS. It is private internal testing, not public availability.

The commercial application is deliberately separate from the infrastructure
authority:

```text
browser
  |
  | private Tailscale TCP forward :8443
  v
coresome-commercial (127.0.0.3:29480)
  |-- customer SQLite database
  |-- sessions, approvals, SSH keys, pricing, simulated credit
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
- pricing and pricing audit events;
- deployment ownership and customer-facing lifecycle metadata;
- simulated credit accounts, usage snapshots, and transaction entries;
- commercial security and administrative audit events.

Every instance, metric, log, lifecycle action, and billing view is authorized
against the signed-in account. Cross-account lookups return `404`.

## GPU offer model

Customers see offers grouped by one physical host and one GPU model. The
backend derives:

- available count from eligible unclaimed scheduler GPUs;
- hardware-qualified, reserved/rented, and internal-only counts separately;
- aggregate VRAM as a sum of physically separate memory, never a memory pool;
- PCIe generation/width strings from current GPU heartbeats;
- validated benchmark summaries by model;
- CPU, memory, and uncommitted storage from the current host snapshot;
- configurable GPU, vCPU, RAM, and storage prices.

Private host IDs and GPU UUIDs are retained by the backend. Customers receive
opaque offer IDs and, only for their own instance, SSH connection details.

## Scheduling and resource configuration

At deploy time the backend:

1. requires an approved, verified account;
2. validates the selected template and its measured host qualification;
3. reads a fresh scheduler snapshot;
4. computes the same GPU-proportional fair-share upper bounds exposed by the
   configuration API;
5. checks the simulated test balance;
6. sends exact eligible GPU UUIDs for the selected same-host offer;
7. uses a server-derived idempotency key;
8. lets the scheduler atomically revalidate and claim GPU, CPU, RAM, storage,
   and SSH port.

If capacity changes after the page was loaded, the scheduler conflict is
returned as an explicit refresh error. The frontend never allocates hardware.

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

Stop preserves resources and data. Permanent termination requires explicit
data-loss acknowledgement and the exact instance name in the browser dialog.

## Telemetry privacy

Container telemetry comes from the existing per-instance metrics endpoint. GPU
utilization, used VRAM, temperature, power, and state are joined only for GPU
UUIDs stored against the authenticated customer deployment.

The customer response omits GPU UUIDs, private host IDs, unrelated GPUs,
host-wide mining data, and other customers' containers. Logs use the existing
redaction/limit path.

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

The 8443 port is closed on the VPS public address. Tailscale WireGuard protects
the private path; no public DNS, Caddy rule, firewall replacement, or public
TLS listener is created.

## Current limits

- private internal testing only;
- native containers remain trusted-internal, not a public hostile-tenant
  boundary;
- image templates are `internal-qualified`, not commercially supply-chain
  qualified with enforced registry signatures/SBOM;
- simulated credit is not a payment or financial ledger;
- SQLite remains the single-authority phase database;
- public SSH ingress remains disabled.
