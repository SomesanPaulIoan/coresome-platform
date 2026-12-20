# Hostinger VPS Deployment

## Protected production baseline

The VPS continues to host `zecelaexamene.ro` through the independent Docker
Compose project `zle-prod`:

- `zle-prod-app-1`: Next.js application;
- `zle-prod-postgres-1`: private PostgreSQL service;
- `zle-prod-caddy-1`: public HTTP/HTTPS and certificate termination;
- `zle-prod_default` network;
- separate application uploads, Caddy, and PostgreSQL volumes.

Caddy routes `zecelaexamene.ro` and `www.zecelaexamene.ro` to the application.
The Coresome deployment does not share its network, volumes, database,
credentials, environment files, service names, or listener ports.

At the Phase 2A baseline the VPS had one EPYC vCPU, 3.8 GiB RAM, no swap, a
48 GiB root filesystem, and approximately 29.3 GiB available. `zecelaexamene`
returned HTTP 200 with roughly 0.1-0.4 second response time. Its three
containers retained multi-month uptime throughout migration and validation.

Before deployment, an encrypted backup was made on Rig 2 containing the
production application/configuration tree, custom systemd units, Docker
metadata, SSH configuration, and legacy CloudGaming configuration. The
archive is encrypted and is not stored only on the VPS.

## Phase 2C.1 public Coresome ingress

The owner-authorized public website is:

```text
https://31.97.46.227:8443
https://srv1988733.hstgr.cloud:9445   separate JupyterLab origin
```

The existing protected `zle-prod-caddy-1` process was preserved without a
restart. A marker-delimited Coresome block was appended to its bind-mounted
Caddyfile, validated, backed up and applied through Caddy's graceful reload.
The original `zecelaexamene.ro` routes remain before the marker byte-for-byte.

Fixed systemd relays expose only public 8443 and 9445 and connect to fixed
loopback Coresome services. Caddy returns 404 for public admin/internal paths.
Caddy issues and renews short-lived Let's Encrypt IP/hostname certificates;
`coresome-public-monitor.timer` checks certificate expiry and health every
five minutes.

Original Caddy backup:

```text
/var/backups/coresome-public-ingress/20261218T192912Z/Caddyfile
```

Rollback:

```bash
scripts/phase2c1/rollback-public-ingress.sh \
  /var/backups/coresome-public-ingress/20261218T192912Z
```

The private loopback and Tailscale mappings remain in place for rollback and
infrastructure administration.

## Phase 3D public SSH ingress

The approved-customer public SSH endpoint is `31.97.46.227:2222`. It is served
by the dedicated unprivileged `coresome-public-ssh.service`, which binds only
the configured port, has no administrative token or private-network route,
and asks the existing gateway broker over a peer-UID-checked Unix socket.

The gateway resolves the opaque deployment route through the commercial
service and a short-lived control-plane access lease, then reaches only the
owned workload through the VPS userspace Tailscale SOCKS5 endpoint. The
public ingress rejects password/keyboard-interactive authentication,
forwarding, arbitrary destinations and non-session channels. It has a
port-scoped firewall chain and application-level connection/rate limits.

The stable ingress host-key fingerprint is:

```text
SHA256:Vbg88RcVOIZkrmitYPiandl5J81QOfz4J90aIQZdtUs
```

Installation and controlled withdrawal use:

```text
scripts/phase3d/build-public-ssh.sh
scripts/phase3d/install-public-ssh.sh
scripts/phase3d/disable-public-ssh.sh
scripts/phase3d/enable-public-ssh.sh
scripts/phase3d/configure-public-ssh-firewall.sh
```

These operations never restart Docker, Tailscale, `zle-prod`, the control
plane or a rig. The external reserved `50000-52999` rig ranges remain unused;
`2222` is the separate gateway ingress port.

## Isolated Coresome layout

```text
/opt/coresome/current -> releases/<release-id>   immutable code
/etc/coresome/config.json                        non-secret deployment config
/etc/coresome/admin.token                        root/coresome only
/etc/coresome/pki/                               CA and server PKI
/var/lib/coresome/control.db                     SQLite WAL authority
/var/lib/coresome/releases/                      approved agent archives
/var/lib/coresome/monitoring/                    monitor state
/var/log/journal                                 systemd journal
```

Coresome runs directly under systemd, so it does not depend on or alter the
VPS Docker daemon. Its service has:

- dedicated user/group `coresome`;
- a read-only host view except state, logs, and PKI signing files;
- no capabilities and `NoNewPrivileges`;
- 45% CPU quota and 768 MiB hard memory limit;
- loopback-only agent and admin listeners;
- outbound network access only for normal service operation and production
  site health checks.

## Tailscale userspace behavior

The pre-existing `cloudgaming-hostinger-tailscaled.service` runs Tailscale
with `--tun=userspace-networking`, a private socket and state file, and a
loopback SOCKS endpoint. There is no kernel `tailscale0` interface.

This mode exposes services bound to `127.0.0.1` to tailnet peers on matching
ports. Phase 2A therefore binds Coresome to `127.0.0.2`. Tailscale Serve maps
only:

```text
tailnet 100.119.169.43:9443 -> 127.0.0.2:29443 (mTLS agent API)
```

Direct tailnet access to 29443 and 29444 is closed. The public VPS address has
no listener on either port. Admin is available only from the VPS itself:

```bash
PYTHONPATH=/opt/coresome/current \
  python3 -m coresome.cli --config /etc/coresome/config.json hosts
```

No global Tailscale ACL, firewall table, reverse proxy route, DNS record, or
public certificate was changed.

## Configuration and future domain

`config/vps-control-plane.env.example` is the non-secret installation input
template. It keeps these values external to code:

- agent/admin bind addresses and ports;
- tailnet ingress port;
- external and future-domain URLs;
- heartbeat, command, reservation, provisioning, replay, and certificate
  overlap windows;
- state/configuration roots.

The owner has purchased `coresome.eu`. DNS has not yet been pointed at this
VPS, so the verified IP origins remain active while the domain block is staged.
Moving to `https://coresome.eu` changes the rendered URLs and ingress layer;
scheduler, agent protocol, database, and lifecycle code do not change.

## Deployment and removal

The versioned installation helpers are under `scripts/phase2a/`:

- `install-vps-control-plane.sh` creates the isolated systemd deployment from
  an immutable release and stopped SQLite/PKI bundle;
- `configure-tailscale-serve.sh` accepts only an empty Serve configuration or
  the exact Coresome mapping;
- `install-vps-monitor.sh` installs the minute-level read-only monitor.

The deployment intentionally does not offer a blind uninstall. Removing or
changing an active controller requires stopping it first, verifying operators
and agents are fenced, preserving a final encrypted backup, and using the
documented rollback procedure.

## Safety blockers discovered and resolved

- Tailscale userspace would have exposed a `127.0.0.1` admin port. The
  listeners were moved to `127.0.0.2`, and the server certificate SAN was
  corrected.
- The initial systemd sandbox prevented PKI CSR signing. Write access was
  limited to `/etc/coresome/pki`; no broader filesystem permission was added.
- Customer egress initially blocked established replies to published SSH.
  The host-input chain now returns `ESTABLISHED,RELATED` before dropping new
  container-to-host traffic.

## Phase 3C production release procedure

The Phase 3C control plane, commercial service and host agents are separate
immutable releases:

1. take a consistent control/commercial SQLite backup and record protected
   `zle-prod` container IDs and `zecelaexamene.ro` HTTP status;
2. stage a new agent archive under `/var/lib/coresome/releases/` only when the
   code is commit-derived and checksum-pinned, then roll out one host at a
   time with `rollout-agent-update.py` and confirm ONLINE plus the expected
   version;
3. install the control release with `install-vps-release.sh ... control`; it
   stops one Coresome unit, snapshots its database, switches the symlink,
   verifies health and rolls back on failure;
4. install the commercial release with `... commercial`; migrations apply on
   startup and the same database backup/rollback contract applies;
5. verify zero unintended active instances, four online agents, expected
   qualified capacity, complete mining fallback, unchanged protected Docker
   IDs and public HTTPS;
6. run controlled live qualification before enabling a model/runtime row.

Never deploy two controllers, restart the VPS Docker daemon, prune containers,
or place an agent-release private key, database credential, model-cache token
or decrypted backup into a release or report. Roll back only the affected
component and retain the failed release/database evidence for diagnosis.

## Phase 3D production release record

The final Phase 3D rollout used commit `07e7171` and immutable releases:

| Component | Release / state |
|---|---|
| Commercial | `phase3d-07e7171-commercial` |
| Browser gateway | `phase3d-07e7171-gateway` |
| Control plane | existing `phase3d-b33b005-control` retained |
| Public SSH ingress | existing `phase3d-10b8f39-public-ssh` retained |
| Host agents | `0.4.13` on all four rigs |

Before either release was activated, the encrypted control-plane backup and
live restore drill passed (4 hosts, 20 GPUs, integrity `ok`, zero active
claims). Consistent commercial and gateway SQLite snapshots were written with
mode `0600` under `/var/backups/coresome-phase3d/20261219T230329Z/` and checked
with `PRAGMA integrity_check`. The installer additionally captured its own
commercial pre-release database snapshot and Docker identity baseline, and
would have restored the previous commercial release on failed health or
changed Docker IDs.

After activation the services reported active, the public catalog reported
26 model rows (20 deployable) in 10 applications across five categories, and
the browser run passed with zero CSP violations. A post-deploy external SSH
run created two fresh approved accounts, deployed/restarted/stopped terminal
instances, verified strict host keys, CUDA, SCP/SFTP, forwarding denials,
isolation and termination, and finished with zero active grants or leases.
All four rigs returned to agent `0.4.13`, zero active instances and 20/20
independent mining containers. The protected `zle-prod` container IDs and
`zecelaexamene.ro` HTTP 200 were unchanged.

Evidence: [`evidence/phase3d-production-rollout.json`](evidence/phase3d-production-rollout.json).

## Phase 3D.1 production hotfix

The GPU Cloud and Administration regression hotfix was deployed from commit
`270c662` as `phase3d1-270c662-commercial` and
`phase3d1-270c662-gateway`. The control plane and public SSH ingress were not
redeployed; all host agents remained `0.4.13`. Consistent control, commercial
and gateway snapshots were taken first under
`/var/backups/coresome-phase3d1/20261220T074358Z/` and reported SQLite
integrity `ok`.

The public Caddy policy remains unchanged: `/admin*` and `/api/v1/admin*`
return 404 on the public origin. The administrator UI now opens the private
Tailscale operations origin for authorized administrators. Post-deploy API
and browser checks passed, the full public SSH regression passed, all 20 GPUs
returned to mining with zero active instances, and the protected `zle-prod`
container identities remained unchanged. See
[`PHASE_3D_1_REPORT.md`](PHASE_3D_1_REPORT.md) and
[`evidence/phase3d1-production-rollout.json`](evidence/phase3d1-production-rollout.json).

## Administration navigation fix

The same-tab administration routing and Support Queue fix was deployed from
commit `def6c50` as `phase3d1-admin-nav-def6c50-commercial`. Consistent
control and commercial snapshots were written under
`/var/backups/coresome-phase3d1-admin-navigation/20261220T093328Z/` before
deployment; both reported SQLite integrity `ok`.

The commercial release now uses `/admin` for Operations and
`/admin?tab=support` for the Support Queue. The public customer workspace
navigates to the private Tailscale origin in the current tab, and the private
login returns safely to the requested route. Public Caddy continues returning
404 for `/admin*` and `/api/v1/admin*`. The control plane, gateway, public SSH
ingress, agents, mining containers and protected `zle-prod` services were not
redeployed. See
[`PHASE_3D_1_ADMIN_NAVIGATION_REPORT.md`](PHASE_3D_1_ADMIN_NAVIGATION_REPORT.md).
