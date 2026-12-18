# Coresome.ai Phase 2C.1 Public Website Release Report

Date: 2026-12-18 UTC

## Executive result

Coresome.ai is now publicly reachable from ordinary Internet connections
without Tailscale, VPN, client software, IP allowlisting or an additional
access gate:

```text
Website and customer dashboard:
https://31.97.46.227:8443

Separate JupyterLab origin:
https://srv1988733.hstgr.cloud:9445
```

The homepage, GPU marketplace, simulated pricing, documentation, registration
and login pages are public. Registration remains invitation-only, and an
account must be explicitly approved and email-verified before it can deploy or
access GPU instances. Real payments and public commercial billing remain
disabled.

Approved customers can deploy and use Web Terminal, File Manager and
JupyterLab through the public HTTPS interface without client-side Tailscale.
The internal controller, admin API, agent API, Docker services and private
Tailscale routes remain unexposed.

This report records the public website release authorized by the owner. It
does not approve a general hostile-multi-tenant commercial launch or replace
the independent security review.

## Public entry points

| Entry point | URL | Scope |
|---|---|---|
| Marketing, login and dashboard | `https://31.97.46.227:8443/` | Public pages + approved-account product |
| GPU marketplace | `https://31.97.46.227:8443/gpus` | Public |
| Simulated pricing | `https://31.97.46.227:8443/pricing` | Public; no real payment |
| Documentation | `https://31.97.46.227:8443/docs` | Public |
| Registration/login | `https://31.97.46.227:8443/register`, `/login` | Public forms; invite/approval enforced |
| Web Terminal / File Manager | `https://31.97.46.227:8443/w/...` | Approved owner of an existing READY deployment |
| JupyterLab | `https://srv1988733.hstgr.cloud:9445/workspace/...` | Approved owner; separate browser origin |

The VPS public IPv4 is `31.97.46.227`; its existing public IPv6 address is
`2a02:4780:41:78d::1`. External probes confirmed that only TCP 8443 and 9445
were added. Ports 29443, 29444, 29480, 29481, 29482, 29483 and Caddy admin
2019 remain closed from the Internet.

## Browser-origin and cookie isolation

The website, Web Terminal and File Manager use the IPv4 public origin. All
pages on that origin are Coresome-owned bundles; customer file contents are
never rendered inline.

JupyterLab runs on the VPS's existing, publicly resolvable Hostinger canonical
hostname `srv1988733.hstgr.cloud:9445`. This is a different hostname and
origin from the IPv4 dashboard; a different port on the same host would not
have provided cookie isolation. The public hostname resolves to this VPS over
both IPv4 and IPv6, and the Jupyter public listener is bound on both families.

Verified browser properties:

- the dashboard session cookie is HttpOnly, Secure and SameSite=Strict;
- Jupyter's browser context does not contain the dashboard
  `coresome_session` or `coresome_csrf` cookies;
- Jupyter JavaScript cannot read the dashboard session endpoint;
- Jupyter kernel and terminal WebSockets require the exact Jupyter Origin and
  an instance-scoped session;
- unauthenticated Jupyter API requests are denied;
- notebook and terminal traffic never exposes the reusable per-instance
  Jupyter secret.

## Isolated ingress architecture

The existing `zle-prod-caddy-1` process remains responsible for public TLS.
Its configuration received only an appended, marker-delimited Caddy block for
the two Coresome sites. The original `zecelaexamene.ro` and
`www.zecelaexamene.ro` site block remains byte-for-byte before the marker.

```text
Internet
  |
  +-- 31.97.46.227:8443 -----------+
  +-- 31.97.46.227:9445 -----------+
  `-- [IPv6]:9445 -----------------+
                                   v
                    systemd fixed-target TCP relays
                                   |
                                   v
                       existing Caddy container
             TLS termination / Let's Encrypt IP+hostname certs
                |                         |
                |                         `-- Jupyter public host
                |                              |
                |                              v
                |                     fixed TLS relay -> 127.0.0.8:29482
                |
                +-- fixed relay -> 127.0.0.3:29480 commercial
                `-- fixed TLS relay -> 127.0.0.7:29481 workspace gateway
                                              |
                                              v
                           existing private Tailscale workload path
```

`systemd-socket-proxyd` provides only fixed source/destination relays:

- `31.97.46.227:8443` and public Jupyter sockets to fixed Caddy container
  ports;
- Docker bridge `172.18.0.1:29484` to commercial `127.0.0.3:29480`;
- bridge `29485` to workspace TLS `127.0.0.7:29481`;
- bridge `29486` to Jupyter TLS `127.0.0.8:29482`.

No relay accepts a destination from the browser. The Caddy upstream TLS
connections verify the existing Tailscale-issued gateway certificate using the
expected Tailscale DNS name and system trust roots.

Caddy denies the public paths `/admin*`, `/api/v1/admin*` and `/internal*` with
404. The commercial and control-plane internal APIs are also not present on
the host public ports.

The private Tailscale Serve mappings on 8443, 9443, 9444 and 9445 remain
configured for infrastructure administration and rollback.

## Trusted TLS and renewal

Caddy v2.11.4 uses the Let's Encrypt `shortlived` ACME profile for both public
identities:

| Identity | Certificate SAN | Issuer | Expires |
|---|---|---|---|
| `31.97.46.227:8443` | `IP Address:31.97.46.227` | Let's Encrypt YE1 | 2026-12-25 10:30:44 UTC |
| `srv1988733.hstgr.cloud:9445` | `DNS:srv1988733.hstgr.cloud` | Let's Encrypt YE2 | 2026-12-25 10:30:47 UTC |

Let's Encrypt IP certificates require the short-lived profile and are valid
for 160 hours. Caddy automatically renews them through ARI/ACME HTTP-01 using
the existing public ports 80/443; no production route was removed or replaced.

`coresome-public-monitor.timer` runs every five minutes and verifies:

- both public TLS chains, IP/hostname identity and expiration;
- a 24-hour minimum certificate lifetime threshold;
- the IPv4 and IPv6 Jupyter listeners;
- Coresome `/healthz`;
- `zecelaexamene.ro` HTTP 200.

The first final state was `ok: true`, with certificates expiring on
2026-12-25 and all health checks at HTTP 200.

## Deployment and commit record

Implementation and rollout commits:

- `5868ebf` — dual-origin support, public workspace bundle, fixed relays,
  Caddy/reload/rollback automation and TLS monitoring;
- `d60621d` — rollout hardening for IPv6 preflight, service readiness,
  hairpin-free verification, original-only rollback backup and monitor
  permissions;
- `eb98d49` — repeatable external Internet acceptance harness;
- `545bdc0` — remove private/Tailscale-only wording from the public UI;
- the documentation/evidence commit is the commit containing this report.

Deployed application releases:

| Component | Release |
|---|---|
| Control plane | `phase2c-e1164a0` |
| Commercial service | `phase2c1-545bdc0` |
| Access gateway | `phase2c1-545bdc0` |
| Public monitor | `phase2c1-5868ebf` |
| Caddy public block | additive marker in `/root/zecelaexamene-app/Caddyfile` |

The original Caddyfile backup is:

```text
/var/backups/coresome-public-ingress/20261218T192912Z/Caddyfile
```

The commercial/gateway configuration backup before adding public origins is:

```text
/var/backups/coresome-public-access/20261218T192905Z
```

## External live acceptance

All browser tests used the public HTTPS URLs from Rig 2's regular WAN route
through its default gateway, with Tailscale bypassed. The client host route to
`31.97.46.227` was the public default route, not a Tailnet route.

### Complete browser regression

The full Phase 2C suite ran through
`https://31.97.46.227:8443` from 19:32:55 to 19:39:10 UTC:

- public login and approved-account deployment;
- real PTY Web Terminal and CUDA workload;
- File Manager upload/download/checksum, interrupted resume, cancellation,
  navigation, copy/rename/delete, traversal/symlink/internal-path denial and
  quota enforcement;
- Stop disconnects; Start and Restart preserve workspace;
- logout revokes active WebSockets;
- JupyterLab on the separate public hostname;
- Jupyter kernel and terminal WebSockets;
- Jupyter examples, unauth denial and Restart persistence;
- concurrent customers and cross-account denial;
- single-use Origin-bound grant enforcement;
- all deployments terminated.

### Required two-RTX-5080 journey

A second public-browser suite deployed two RTX 5080 GPUs with the PyTorch
template using browser-only deployment, from 19:58:34 to 20:04:18 UTC:

- public homepage/marketplace/pricing/docs/login/register checks;
- admin and internal endpoints return 404;
- dashboard session cookie HttpOnly/Secure/SameSite=Strict;
- real two-GPU CUDA matrix multiplication in the PyTorch container;
- multiple Web Terminal tabs, Ctrl+C, fullscreen and resize changes;
- uploaded Python script executed in Web Terminal and downloaded output;
- File Manager round trip and 24 MiB interrupted/resumed transfer;
- cross-account instance/grant denial and forged-origin/replay denial;
- Stop/Start/Restart workspace persistence;
- logout revokes an active public terminal WebSocket;
- JupyterLab deployment, distinct-origin cookie isolation, two-GPU CUDA
  kernel, terminal WebSocket and Restart persistence;
- both deploys permanently terminated.

A separate public suspension probe suspended the active account at
`2026-12-18T20:13:36.974Z`; the connected public terminal WebSocket was
disconnected without browser cooperation.

## Measured public transfer performance

Measurements are end-to-end browser transfers through the public Internet
path, Caddy, fixed relay, workspace gateway, TLS, SSH and the encrypted
workload filesystem.

| Workload | Direction | Time | Effective rate |
|---|---|---:|---:|
| 64 MiB uninterrupted | Upload | 9,382 ms | 6.82 MiB/s |
| 64 MiB uninterrupted | Download | 4,006 ms | 15.97 MiB/s |
| 24 MiB interrupted + resumed | Upload end-to-end | 6,817 ms | 3.52 MiB/s |
| 24 MiB completed file | Download | 2,210 ms | 10.86 MiB/s |
| 24 MiB on two-RTX-5080 run | Upload end-to-end | 8,019 ms | 2.99 MiB/s |
| Same completed file | Download | 2,677 ms | 8.97 MiB/s |

Checksums matched for each completed file. A 21 GiB allocation failed in the
20 GiB encrypted workspace with exit code 1 and only four KiB of filesystem
accounting difference.

These results are within the restricted beta capacity, but the VPS remains in
the bulk-data path. A separate authenticated data gateway/per-rig ingress is
still required for public commercial scale and aggregate bandwidth fairness.

## Security and production protection

Before and after the rollout:

- `zecelaexamene.ro` returned HTTP 200;
- the `zle-prod` container identities remained unchanged:
  - `27f3c9f251b1 zle-prod-app-1`;
  - `66e392389e1f zle-prod-caddy-1`;
  - `d9ae6154d8f2 zle-prod-postgres-1`;
- Caddy container ID remained
  `66e392389e1f...` and `StartedAt` remained
  `2026-10-17T18:11:30.113931565Z`;
- Caddy was changed only with syntax validation, backup, `caddy reload` and
  health checks; no container restart occurred;
- controller/admin/agent/Docker/RDS/internal gateway listeners were not
  exposed publicly;
- all four GPU hosts remained online;
- all 20 GPUs returned to their individual mining containers;
- on Rig 2, the two exercised RTX 4090 miners (`06177836` and `1ec8e934`)
  were recreated on termination while the three unrelated container IDs
  (`62e3112c729d`, `7339f8fef70c`, `cfade67dea43`) stayed unchanged;
- on Rig 4, the two exercised RTX 5080 miners (`56ecb253` and `14adb696`)
  were recreated while the three unrelated IDs (`5ddc3a617588`,
  `bae1a8c32664`, `ef6ade8fc0cf`) stayed unchanged;
- zero active instances, GPU claims, reservations or access sessions remained;
- test accounts were suspended;
- no host reboot, driver update, GPU reset, Docker daemon restart, global
  prune or global firewall replacement was performed.

## Rollback

The Caddy change has an automated rollback procedure:

```bash
scripts/phase2c1/rollback-public-ingress.sh \
  /var/backups/coresome-public-ingress/20261218T192912Z
```

It disables the three public relay sockets, restores the exact pre-Caddy
backup in place, validates and gracefully reloads Caddy, and verifies
`zecelaexamene.ro` HTTP 200. It does not restart the Caddy container.

For a full application rollback, stop the public relay sockets first, restore
`/etc/coresome-commercial/config.json` and
`/etc/coresome-gateway/config.json` from
`/var/backups/coresome-public-access/20261218T192905Z`, switch the two
`current` symlinks back to their recorded previous releases, restart only
those Coresome systemd services and verify private Tailscale health.

The original private Tailscale routes were not removed.

## Visual evidence

Sanitized public-browser captures are stored under
`screenshots/phase2c1-live/`:

- `public-workspace-actions.png`;
- `web-terminal.png`;
- `file-manager-uploaded.png`;
- `jupyterlab.png`.

They contain test data only and no reusable tokens, passwords or private keys.

## Remaining limitations and launch blockers

The following remain unresolved and are not cleared by this public website
release:

- independent review and owner risk acceptance of the shared-kernel/rootful
  Docker/NVIDIA trust boundary for untrusted public workloads;
- NVIDIA-supported per-GPU reset and hardware sanitization;
- production VM/microVM isolation;
- independent security review of the Caddy change, public relay topology,
  browser gateway, file bridge and Jupyter identity integration;
- conventional public customer SSH/SCP/SFTP gateway. Conventional SSH remains
  on the private infrastructure path; approved customers use the public Web
  Terminal for shell access;
- public-scale bulk transfer/data plane outside the one-vCPU VPS;
- production WAF/DDoS, aggregate bandwidth fairness and automated abuse
  enforcement;
- registry publisher/reader separation, HSM/KMS key custody and rotation;
- central monitoring, external paging and named on-call ownership;
- second off-Rig-2 encrypted backup copy and restore drill;
- PostgreSQL migration and HA;
- real payments, invoices, taxes, refunds and accounting reconciliation;
- public registration and final legal/privacy review.

The public hostname for Jupyter is the existing canonical
`srv1988733.hstgr.cloud` name. It provides real origin separation without a
new domain purchase, but a future approved domain should replace it with
owner-controlled DNS under a Coresome domain before commercial launch.
