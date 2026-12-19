# Coresome Browser Access Gateway

Status: public website + approved-account browser workspace (Phase 2C.1,
2026-12-18 UTC); private Tailscale route retained

Phase 3D adds a separate public conventional SSH ingress
(`31.97.46.227:2222`) that reuses the gateway's server-side authorization
broker and ephemeral workload leases. It has its own unprivileged binary,
systemd sandbox and firewall chain; see
[`PUBLIC_SSH_ARCHITECTURE.md`](PUBLIC_SSH_ARCHITECTURE.md) and
[`PUBLIC_SSH_SECURITY.md`](PUBLIC_SSH_SECURITY.md). The browser gateway's
origin, cookie and revocation controls are unchanged.

The browser access gateway is the only browser-facing Coresome service in
Phase 2C. It is deployed on the Hostinger VPS as the independent
`coresome-gateway.service`, with its own user, immutable release directory,
SQLite database, TLS certificate and loopback listeners. It is not a scheduler
and has no Docker socket, host device, mining credential or administrative
control-plane credential.

The owner-authorized public entry point is:

```text
https://31.97.46.227:8443                  website + Terminal/File Manager
https://srv1988733.hstgr.cloud:9445        separate JupyterLab origin
```

The public edge terminates trusted TLS in the existing `zle-prod` Caddy
process using an additive configuration block. Fixed systemd relays connect
that Coresome block to the commercial service and loopback gateway listeners.
The private Tailscale Serve mappings remain available for infrastructure
administration and rollback. No Funnel was enabled.

## Traffic path

```text
customer browser
  |
  | HTTPS + deployment/tool-scoped cookie
  v
Internet HTTPS/WSS
  |
  | trusted public TLS at zle-prod Caddy
  | fixed public/IP relay -> fixed Docker-bridge relay
  v
coresome-gateway
  |- commercial service: account, deployment, tool and lifecycle authorization
  |- narrow control-plane broker: one ephemeral SSH key for one deployment/tool
  |- Tailscale userspace SOCKS5: non-exported workload SSH endpoint
  `- exact per-deployment SSH host-key verification
          |
          v
customer workload OpenSSH inside the hardened container
  |- /workspace bridge for File Manager
  |- real PTY for Web Terminal
  `- loopback JupyterLab bridge on port 8888
```

The gateway never accepts an IP address, hostname, SSH port, container ID or
remote command from the browser as routing input. Given an opaque deployment
identifier and fixed tool name, it asks the authoritative services for the
existing deployment and asks the narrowly scoped control-plane broker for the
workload endpoint. The host agent installs the matching public key only into
that READY deployment's runtime `authorized_keys`.

The gateway does not use a universal private key. Each access request creates
a fresh ED25519 key pair in the gateway. The private half is written mode 0600
to a mode-0700 lease directory and is deleted when the lease ends. The public
half is installed with:

- `from=` restricted to the configured gateway source address;
- `expiry-time=` bounded by the control plane;
- `no-agent-forwarding`, `no-port-forwarding`, `no-X11-forwarding`,
  `no-user-rc`;
- `no-pty` plus a fixed forced command for files and Jupyter;
- a per-access comment tag for deterministic revocation.

Terminal sessions use a PTY only for the fixed workload login. Customer SSH
forwarding remains disabled by the existing hardened OpenSSH policy.

## Deployment topology

The current VPS private layout is:

| Listener | Purpose |
|---|---|
| `127.0.0.7:29481` | TLS workspace origin: terminal and File Manager |
| `127.0.0.8:29482` | TLS isolated JupyterLab origin |
| `127.0.0.11:29483` | service-only internal API; never exposed through Tailscale |
| Tailscale `:9444` | Serve TCP mapping to `127.0.0.7:29481` |
| Tailscale `:9445` | Serve TCP mapping to `127.0.0.8:29482` |

The gateway presents a publicly trusted Tailscale-issued certificate for the
VPS MagicDNS name. Browsers validate that certificate normally. There is no
self-signed certificate bypass or instruction to disable TLS validation.

The existing mappings remain unchanged:

```text
tailnet :8443 -> 127.0.0.3:29480  commercial/private product UI
tailnet :9443 -> 127.0.0.2:29443  mTLS host-agent API
```

`configure-gateway-tailscale-serve.sh` verifies those baseline mappings before
adding the two browser mappings and refuses to proceed if public Serve/Funnel
configuration exists.

The Phase 2C.1 public topology adds:

| Listener | Purpose |
|---|---|
| `31.97.46.227:8443` | public website, login, dashboard, Terminal and File Manager |
| `31.97.46.227:9445` | public Jupyter hostname over IPv4 |
| `[2a02:4780:41:78d::1]:9445` | same Jupyter hostname over IPv6 |
| `172.18.0.1:29484` | fixed bridge relay to commercial `127.0.0.3:29480` |
| `172.18.0.1:29485` | fixed bridge relay to workspace TLS `127.0.0.7:29481` |
| `172.18.0.1:29486` | fixed bridge relay to Jupyter TLS `127.0.0.8:29482` |

Caddy upstream connections to `29485`/`29486` validate the gateway's
Tailscale-issued certificate using the expected `*.ts.net` name and system
trust roots. Public Caddy returns 404 for `/admin*`, `/api/v1/admin*` and
`/internal*`; loopback control/admin listeners are never bound publicly.

## Authorization flow

1. The approved, verified customer signs in to the public or private product UI and
   requests a tool from a deployment they own.
2. The commercial service verifies account approval, login session, deployment
   ownership, exact deployment status `READY`, live scheduler status and the
   template capability.
3. The commercial service creates an account/deployment/tool-scoped
   `workspace_sessions` row and asks the gateway for a one-time grant.
4. The browser receives a launch URL whose random code is in the URL fragment.
   The fragment is removed with `history.replaceState` before the gateway is
   called and is not sent in HTTP requests, referrers or access logs.
5. The gateway consumes the grant once, checks the exact browser Origin,
   creates an instance/tool-scoped HttpOnly `SameSite=Strict` cookie with a
   bound CSRF cookie, and redirects to a fixed path.
6. Every protected request rechecks that the cookie scope matches the
   deployment, tool and origin. The gateway polls the commercial authorization
   record at most every two seconds and caches an active decision for no more
   than one second.

Replayed, expired, wrong-origin and wrong-tool grants are rejected. A
single-use code cannot be exchanged for a second browser session.

The commercial authorization record contains the owning account, login
session hash, deployment, infrastructure instance, workspace path ID and tool.
It is valid only while all of the following remain true:

- the account is `APPROVED` (or an explicitly authorized administrator);
- the login session has not expired or been revoked;
- the deployment belongs to the same account and is still `READY`;
- the authoritative scheduler still reports the workload `READY`;
- the template still exposes that tool;
- the browser session has not expired or been revoked.

## Revocation and lifecycle

The commercial service writes revocation to its SQLite transaction before or
while requesting gateway disconnect. The gateway also polls authorization, so
a failed push cannot leave an indefinitely authorized session.

Revocation is triggered by:

- customer logout or login-session expiry;
- account suspension or rejection;
- Stop, Restart or Terminate request;
- administrator stop or termination;
- deployment failure, termination or any non-READY lifecycle transition;
- workspace-session expiry;
- grant replay or scope mismatch.

Gateway disconnect closes active HTTP transfers, Jupyter requests and
WebSockets, terminates PTY/SSH child processes and asks the control plane to
remove ephemeral SSH keys. The workload's existing personal SSH key, if any, is
preserved. Opening a browser tool never creates another GPU allocation, claim
or pricing record.

## Transport and resource controls

The deployed defaults are intentionally bounded:

| Control | Value |
|---|---:|
| One-time connect grant | 60 s maximum in configuration, hard-capped at 120 s |
| Browser session | up to 8 h, also capped by the login session |
| Ephemeral SSH key lease | 1 h, requested through the fixed broker API |
| Authorization cache | 1 s |
| WebSocket quota | 24 per account and 8 per deployment |
| Request rate | 180 requests per 10 s per session/bucket |
| Terminal message/frame | 64 KiB, with server PTY backpressure |
| Client terminal render budget | 4 MiB before pausing the stream |
| Upload chunk | 8 MiB maximum through the gateway |
| Global concurrent uploads | bounded by a non-blocking semaphore |
| Jupyter HTTP concurrency | bounded semaphore; excess requests fail closed |
| Gateway process limits | 25% CPU, 320 MiB high, 512 MiB hard, 256 tasks |

WebSocket upgrades require version 13, a valid 16-byte key, masked client
frames and an exact configured Origin. Compression extensions are not echoed.
The server rejects reserved frame bits, oversized frames and invalid
continuation sequences.

The gateway does not record terminal input/output or Jupyter kernel data.
Audit rows contain authorization and connection metadata such as account ID,
deployment ID, tool, result and privacy-hashed source address. Files and
Jupyter responses are streamed rather than copied into a gateway staging
directory.

## Jupyter isolation

Jupyter uses the separate listener and port described above. Its cookies are
path-scoped to one `/workspace/<random-path-id>/` value. The gateway strips
browser Coresome headers and upstream `token=` values, rewrites upstream
redirects back to the isolated origin and requires exact Origin on writes and
WebSockets.

The dashboard remains on its distinct private product origin. Customer
notebooks therefore do not run in the privileged account/dashboard origin and
cannot read its cookies. A per-instance Jupyter secret remains inside the
container; only the container bridge inserts it into loopback requests. See
[`JUPYTER_ACCESS.md`](JUPYTER_ACCESS.md).

## Data-path evaluation for large files

The Phase 2C private gateway streams data in bounded chunks and does not stage
customer content on the VPS filesystem, but bulk transfer still traverses the
VPS network and one-vCPU service process. This is acceptable for the current
approved-account phase and was measured live; it is not the target public data
plane.

A future large-transfer design should keep the existing short-lived
authorization exchange on the control gateway while moving bulk bytes to a
separate regional data gateway or a per-rig mutually authenticated ingress.
The authorization service would issue a deployment-scoped, time-bounded
endpoint grant that the separate data plane validates without accepting an
arbitrary destination. Candidate designs must preserve:

- exact deployment ownership and lifecycle checks;
- workload host-key verification;
- no central VPS filesystem staging;
- no Docker, host filesystem or administrative-network reachability;
- per-customer accounting of bandwidth, connections and storage;
- immediate revocation and audit correlation.

No direct rig ingress or public data plane was enabled in Phase 2C.

## Deployment and rollback

The reviewed scripts are:

```text
scripts/phase2c/install-vps-gateway.sh
scripts/phase2c/configure-vps-workspace-access.sh
scripts/phase2c/configure-gateway-tailscale-serve.sh
scripts/phase2c/enable-vps-tailscale-certificates.sh
scripts/phase2c1/install-public-relay.sh
scripts/phase2c1/configure-vps-public-access.sh
scripts/phase2c1/configure-public-caddy.sh
scripts/phase2c1/install-public-monitor.sh
scripts/phase2c1/rollback-public-ingress.sh
```

Build the frontend with `npm --prefix web run build`, assemble an immutable
source directory containing `gateway/`, `coresome/`, `docs/`, `web/dist/` and
`web/workspace-dist/`,
then run `install-vps-gateway.sh <source-dir> <release-id>` as root on the
VPS. The installer creates a new release, obtains/reuses the trusted Tailscale
certificate, writes only the isolated gateway config, switches
`/opt/coresome-gateway/current`, restarts only `coresome-gateway.service` and
checks both TLS listener health endpoints.

The integration and Serve scripts are separate so bearer-token and routing
changes are explicit. They snapshot the two SQLite services and restore their
pre-change config/database on failure. They never restart Docker, Tailscale,
`zle-prod`, the scheduler or the commercial service as a side effect of a
gateway code release.

Before a gateway update:

1. Record all VPS `zle-prod` container IDs and user-visible
   `zecelaexamene.ro` health.
2. Record the current `/opt/coresome-gateway/current` target and take a
   consistent `gateway.db` backup.
3. Confirm the existing Serve mappings are still `8443`, `9443`, `9444` and
   `9445`, with no Web/Funnel listener.
4. Install the immutable release and verify authenticated and unauthenticated
   `/healthz` behavior, TLS hostname validation and service state.

Rollback starts by stopping only `coresome-gateway.service`, preserving the
failed release and gateway database for analysis, then atomically pointing
`/opt/coresome-gateway/current` at the recorded previous release and starting
the service. If the failed release applied an incompatible gateway migration,
restore the pre-deployment `gateway.db` snapshot before start. Verify both TLS
health checks, the four Serve mappings, unchanged `zle-prod` IDs and
`zecelaexamene.ro` HTTP 200. Do not restart Docker or Tailscale to recover a
gateway code release.

For withdrawal of the public surface, run
`scripts/phase2c1/rollback-public-ingress.sh`. It disables only the public
relay sockets, restores the original pre-Coresome Caddy backup in place,
reloads Caddy gracefully and preserves the private Tailscale gateway route.

## Automated coverage

`tests/test_gateway_workspace.py` covers grant replay/expiry, Origin and CSRF
checks, cookie scope, account/deployment/tool mismatch, WebSocket validation,
backpressure limits, lifecycle revocation, file operations, upload range and
checksum behavior, Jupyter header/token isolation, HTTP streaming and
WebSocket forwarding.

## Application workspace routes

Phase 3B adds a fixed application client at
`/workspace/<path-id>/` and a proxy prefix for the container-side application
API. The commercial service stores application grants with the existing
isolated workspace origin, a `jupyter` transport role and an explicit
`application_kind` (`comfyui` or `ollama`). Gateway authorization must match
the deployment template's expected kind; an unrecognized kind is rejected.

The proxy removes gateway cookies, authorization headers, referer/origin
metadata and `token` query values, replaces the upstream host/origin with the
fixed loopback service, and rejects dot-segment paths. It supports bounded
HTTP uploads, ranged downloads and WebSocket upgrades for streaming services.
The upstream is always `127.0.0.1:8899`; browser input cannot choose a host,
port, URL or command. Opening this route uses the existing authorization
polling and revocation path, so logout, suspension, Stop, Restart, failure and
Termination revoke application access without creating a new allocation.
