# Coresome Phase 2B Administration Guide

## Surfaces

There are two distinct administrative surfaces:

1. The commercial `/admin` page, protected by a commercial administrator
   session.
2. The infrastructure control-plane admin API on `127.0.0.2:29444`, protected
   by the full root-managed bearer token and used only from the VPS.

The browser and commercial service do not possess the full control-plane admin
token. The `/admin` page controls customer accounts, prices, templates,
simulated credit, and confirmed compute lifecycle actions through the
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
- adjust simulated credit with a required reason;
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

The admin Pricing tab edits GPU, vCPU, RAM, and SSD test rates. Every update:

- validates $0–$100 per unit-hour;
- stores the old and new values;
- audits the actor;
- affects only new deployments and their price snapshots.

Existing deployments retain their accepted snapshot.

## Templates

The admin area can enable/disable an already `internal-qualified` template. It
cannot promote a `pending` template. Changing an image or host qualification
requires code/configuration review and measured evidence.

Current templates do not satisfy the public commercial image-supply-chain gate.

## Infrastructure actions

The admin Instances tab can stop, start, or terminate a deployment. Each action
requires typing the exact deployment ID and creates an audit event. The
external scheduler still validates the lifecycle action.

Termination is destructive. Do not use it for diagnostics. Preserve evidence
first.

## Monitoring

The fleet view includes:

- host status, CPU/RAM, and storage;
- all GPU UUIDs, state, qualification, health, and telemetry;
- reservations through instance/GPU state;
- customer and instance records;
- backup integrity/time from `backup-status.json`;
- controller SQLite integrity;
- explicit open gate for unconfigured external paging;
- public launch blockers.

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
- 20 GPUs present, 19 qualified, GPU 81 still excluded;
- zero claims/active instances when expected;
- each non-target Pearl container retains its ID;
- `zecelaexamene.ro` returns HTTP 200 with unchanged container IDs;
- public address does not expose ports 8443, 9443, 29443, 29444, or 29480;
- backup and restore drill remain current;
- no credential appears in Git, journal, report, or screenshot.
