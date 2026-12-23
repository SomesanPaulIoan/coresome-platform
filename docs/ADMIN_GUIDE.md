# Coresome Phase 2B Administration Guide

## Surfaces

There are two distinct administrative surfaces:

1. The commercial `/admin` page, protected by a commercial administrator
   session.
2. The infrastructure control-plane admin API on `127.0.0.2:29444`, protected
   by the full root-managed bearer token and used only from the VPS.

The commercial administration UI is reachable only through the private
Tailscale origin, currently `http://100.119.169.43:8443/admin`. Public Caddy
intentionally returns 404 for `/admin*` and `/api/v1/admin*`. An administrator
who signs in on the public website sees an **Administration → Operations**
link that navigates the current tab to the private origin; it never calls the
public administration API. The private origin keeps its own session cookie,
so it may ask the administrator to sign in there before returning directly to
the requested private route.

Within the private administration workspace, `/admin` is the infrastructure
Operations page and `/admin?tab=support` is the customer Support Queue. The
URL query is authoritative, so direct navigation, refresh, and browser
back/forward navigation render the matching page and active sidebar item.
The **Customer Workspace** link returns to `/dashboard` in the same tab.

The browser and commercial service do not possess the full control-plane admin
token. The `/admin` page controls customer accounts, prices, templates,
confirmed compute lifecycle actions and private invitations through the
commercial-scoped application API.

## VPS layout

```text
/opt/coresome/current                         authoritative controller
/etc/coresome/config.json                     controller configuration
/var/lib/coresome/control.db                  scheduler SQLite authority
/etc/coresome/commercial.token                scoped token, controller copy

/opt/coresome-commercial/current              commercial release
/etc/coresome-commercial/config.json          non-secret commercial config
/etc/coresome-commercial/control.token        scoped token, service copy
/var/lib/coresome-commercial/commercial.db    account/commercial database
```

The two service users are `coresome` and `coresome-commercial`. Credentials
are mode `0600` to their respective service users.

## Turn on/off

Commercial service:

```bash
systemctl status coresome-commercial.service
journalctl -u coresome-commercial.service
```

Controller:

```bash
systemctl status coresome-control-plane.service
journalctl -u coresome-control-plane.service
```

Two controllers must never run. The Rig 2 rollback controller must remain
stopped.

## Tailscale mapping

Validate:

```bash
/opt/cloudgaming-tailscale/tailscale \
  --socket=/run/cloudgaming-tailscale/tailscaled.sock \
  serve status --json
```

Required mappings:

```text
TCP 9443 -> 127.0.0.2:29443  (mTLS agent API)
TCP 8443 -> 127.0.0.3:29480  (commercial web application)
```

No `Web` or `AllowFunnel` entry is allowed.

## Account operations

The commercial `/admin` page can:

- approve pending accounts;
- suspend or reject an account with a required reason;
- review paid and promotional credit in MFA-gated Financial and Invitations &
  Promotions panels;
- create a one-time invitation.

Only explicitly approved accounts with verified identity can deploy. Suspension
revokes sessions immediately.

### Operator CLI

Run as the service user, not root, so SQLite WAL files keep correct ownership:

```bash
runuser -u coresome-commercial -- \
  env PYTHONPATH=/opt/coresome-commercial/current \
  python3 -m commercial.cli \
  --config /etc/coresome-commercial/config.json create-user ...
```

Available commands:

- `create-user --email --name --password-file --role --status`;
- `issue-invite --created-by <admin email> [--email] [--ttl-hours]`;
- `issue-token --email --purpose verify_email|reset_password`.

Password-file contents must be supplied through a root-owned temporary file
with mode `0600` and moved only to a service-readable temporary path when
needed. Do not put passwords on command lines or in shell history.

## Pricing

The admin Pricing tab has two versioned controls:

1. the simulated GPU rate per GPU-hour for each model;
2. the standard-package policy: vCPU per GPU, RAM multiplier relative to
   nominal GPU VRAM, included local SSD GiB per GPU, and additional-SSD price
   per GiB per 30-day (720-hour) month.

CPU and RAM are included in the GPU price and are not independently priced or
customer-selectable. The initial standard package is 8 vCPU, RAM equal to
nominal VRAM, and 20 GiB SSD per GPU; additional SSD starts at
`$0.03/GiB/720-hour month`.

Every update:

- validates the configured bounds before committing;
- stores the old and new values;
- audits the actor;
- increments pricing or policy versioning;
- updates scheduler capacity qualification atomically;
- affects only new quotes and deployments, never existing snapshots.

Existing deployments retain their accepted snapshot.

If the price or policy changes between quote and deployment, the customer sees
`PRICE_CHANGED` and must explicitly confirm the updated quote.

## Templates

The admin area can enable/disable an already `internal-qualified` template. It
cannot promote a `pending` template. Changing an image or host qualification
requires code/configuration review and measured evidence.

Current templates do not satisfy the public commercial image-supply-chain gate.
The Phase 2B.2 internal catalog uses signed immutable registry digests and
verified SPDX attestations for Ubuntu, PyTorch, JupyterLab and vLLM. The
remaining public supply-chain gates are independent review, separate
read/publish ACLs and production qualification; do not re-enable the legacy
Phase 1 rows as a shortcut.

Template qualification is exact and includes `require_same_numa` for
distributed software on multi-NUMA RTX 5080 hosts. Rig 3 allows up to 3 and
Rig 4 up to 2 same-NUMA PyTorch/Jupyter GPUs. The generic `vllm-cuda` profile
keeps its same-NUMA restriction. Independent vLLM replicas are represented
only by the hidden `vllm-dp-cuda` profile and the exact measured counts in
migration `019`; they do not claim inter-GPU NCCL. These limits are measured
safety constraints and must not be raised without new live evidence.

## Infrastructure actions

The admin Instances tab can stop, start, or terminate a deployment. Each action
requires typing the exact deployment ID and creates an audit event. The
external scheduler still validates the lifecycle action.

Termination is destructive. Do not use it for diagnostics. Preserve evidence
first.

## Monitoring

The fleet view includes:

- host status, CPU/RAM, and storage;
- guaranteed standard-package capacity per host, hardware-qualified count,
  rentable count, and reduced capacity;
- all GPU UUIDs, state, qualification, health, and telemetry;
- reservations through instance/GPU state;
- customer and instance records;
- backup integrity/time from `backup-status.json`;
- controller SQLite integrity;
- explicit open gate for unconfigured external paging;
- public launch blockers.

The “Available GPUs” statistic is scheduler-backed and reports both guaranteed
capacity-balanced capacity and the number that can receive the full standard
package. At the Phase 3C baseline, all 20 physical GPUs are commercially
qualified and all 20 can be rented. High-occupancy allocations use the
documented safe minimum (2 vCPU and 8 GiB RAM per GPU by default) and may grow
up to the standard package when capacity permits. Do not bypass the scheduler
or lower host reserves to make the counts match.

`READY` now requires a successful authenticated SSH PTY probe in addition to
the exact GPU and container-security checks. A listening TCP port alone is not
evidence that the customer session is usable.

Profile `v3` uses the checksum-pinned audit compatibility shim without adding
`CAP_AUDIT_WRITE`. Customer SSH forwarding is disabled. A pre-v3 container
must be upgraded through an explicit, owner-approved Restart to preserve the
container, workspace, and reservation.

“Configured” in a file is not proof of external delivery. Page/alert success
requires an externally delivered test.

## Backup and rollback

Before controller changes with no active allocations, run:

```bash
sudo scripts/phase2a/backup-control-plane.sh
```

The script performs an encrypted offsite backup and live restore drill.
Never start the VPS and Rig 2 schedulers together.

Rollback is intentionally manual:

1. stop the VPS controller;
2. restore the chosen tested database/config/PKI;
3. start one authority only;
4. verify agents and zero claims;
5. restore commercial configuration only after the active authority is proven.

## Safety checks after any change

- four hosts online and four agents on the expected version;
- 20 GPUs present, 20 commercially qualified, with every same-host count from
  one through each host maximum advertisable;
- Rig 2 GPU 81 retains its historical Remapped Rows warning but remains
  qualified while counters, Xid and sustained-canary evidence stay unchanged;
- zero claims/active instances when expected;
- every unallocated GPU, including stopped-storage releases, is mining;
- model-cache entries report verified revisions, read-only integrity and
  active-use entitlement;
- stopped workspaces remain downloadable without a GPU and have no compute
  port or GPU claim;
- each non-target Pearl container retains its ID;
- `zecelaexamene.ro` returns HTTP 200 with unchanged container IDs;
- public address does not expose ports 8443, 9443, 29443, 29444, or 29480;
- backup and restore drill remain current;
- no credential appears in Git, journal, report, or screenshot.

## Model cache and advanced models

The admin **Model cache** controls use a separate narrow control-plane token.
Use explicit `sync`, `verify` or `cleanup` actions; never copy artifacts by
hand into a customer workspace or bypass checksum publication. The fleet may
contain partial downloads in root-only staging, but only `ready` entries are
mounted or advertised. Eviction refuses an in-use revision.

Phase 3D adds exact model configurations in migration `019` for FLUX.2 Klein
4B, Wan 2.2 TI2V 5B, Whisper Large v3, five Ollama models, Qwen3 14B/32B AWQ,
Qwen 2.5 72B AWQ, Qwen3 Coder 30B FP8, PyTorch LoRA/QLoRA and the JupyterLab
fine-tuning notebook. The hidden `vllm-dp-cuda` and `vllm-multigpu-cuda`
profiles are referenced only by exact model configurations and must not be
added to the Apps catalog. The exact scopes, peak VRAM and throughput are in
`MODEL_QUALIFICATION_MATRIX.md` and `MULTI_GPU_BENCHMARKS.md`.

## Unified workspace and stopped storage

The instance page is authoritative for lifecycle and billing. Its docked
terminal and side File Manager use the gateway's scoped sessions; closing them
revokes only those browser sessions and never creates a GPU reservation or
changes billing. Windowed/application launches inherit the account theme
through the one-time fragment without weakening origin isolation.

Storage-only Stop must release the compute container, GPU claims, CPU/RAM,
and compute SSH port after confirmed shutdown, retain the LUKS2 workspace on
its original host, bill only the entire reserved SSD, and keep files
available through the bounded GPU-less OpenSSH bridge. A Start reserves fresh
compute on the same host and can use a different compatible UUID set or port.
No NAS or cross-host migration is implemented.
