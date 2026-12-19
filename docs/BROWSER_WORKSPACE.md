# Coresome Browser Workspace

The Phase 2C browser workspace lets an approved customer use the existing
rented GPU instance without local installation, SSH expertise or a personal
SSH key. All tools connect to the deployment already reserved and billed by
the scheduler.

Phase 2C.1 publishes it over trusted HTTPS at
`https://31.97.46.227:8443`; no client Tailscale is required. JupyterLab uses
the separate public origin `https://srv1988733.hstgr.cloud:9445`.

This document describes the customer/UI lifecycle contract. Protocol and
security details are in [`ACCESS_GATEWAY.md`](ACCESS_GATEWAY.md),
[`WEB_TERMINAL.md`](WEB_TERMINAL.md), [`FILE_MANAGER.md`](FILE_MANAGER.md) and
[`JUPYTER_ACCESS.md`](JUPYTER_ACCESS.md).

## Instance page

The existing instance detail page now contains a **Browser workspace** card
above the existing Monitoring, Events, Logs and SSH connection areas. It
shows:

- **Open Terminal** for every shell/Python-capable template;
- **File Manager** for every Python-capable template;
- **Open JupyterLab** only for the JupyterLab template;
- **Connect via SSH** only when the deployment has a customer personal SSH
  key;
- the existing monitoring, events, logs, Stop, Start, Restart and Terminate
  controls.

Actions are derived from the persisted deployment capability snapshot and
authoritative live state. The backend revalidates the same data, so a hidden
or forged browser action cannot obtain a grant.

The card retains the existing visual language and responsive layout. Closing
a browser tool tab has no lifecycle or billing effect; the card states this
explicitly.

The launch sequence creates the popup before the authorization request so
current browsers do not block it. The popup has its opener removed, receives
the single-use URL fragment only after authorization succeeds and is replaced
by the tool page after the grant is consumed.

## Capability and lifecycle matrix

| Authoritative deployment state | Terminal | Files | JupyterLab | SSH with personal key |
|---|---|---|---|---|
| `REQUESTING` / `PROVISIONING` | unavailable | unavailable | unavailable | unavailable |
| `READY` against a shell/Python template | available | available | template-dependent | available when a personal key exists |
| `READY` against JupyterLab | available | available | available | available when a personal key exists |
| `STOPPED` (storage-only) | unavailable | **available without GPU** | unavailable | workload stopped; compute port released |
| `STOPPED` (grandfathered retained-compute) | unavailable | unavailable | unavailable | workload stopped |
| `STOPPING` / `STARTING` / Restart transition | unavailable; active sessions close | unavailable; active transfers close | unavailable; active WebSockets close | unavailable |
| `TERMINATED` | revoked; storage destroyed | revoked; storage destroyed | revoked; storage destroyed | removed with deployment |
| Account suspended or login logged out | revoked | revoked | revoked | platform login unavailable |

The same deployment, encrypted volume and price snapshot remain associated
through Stop/Start and Restart. Storage-only Stop releases GPU/CPU/RAM and the
compute port; Start may assign different compatible GPU UUIDs on the same
host. Each new browser opening creates only a short-lived access session and
never reserves or charges another GPU.

## Trusted browser flow

The browser never talks directly to a GPU rig, Docker daemon, control-plane
API, workload SSH port or container port. It talks only to the TLS access
gateway. The gateway:

1. exchanges a single-use, fragment-carried grant for an instance/tool-scoped
   cookie;
2. rechecks account ownership, login session, deployment `READY`, capability
   and tool on every protected request and at least every two seconds during
   a stream;
3. obtains a short-lived deployment-scoped SSH key from the narrow
   control-plane broker;
4. verifies the deployment's unique SSH host key;
5. reaches the existing workload container through the private Tailscale
   infrastructure route after public Caddy/reverse-proxy authorization.

Cookies are HttpOnly, Secure and SameSite=Strict. Mutating file requests have
a matching CSRF cookie/header pair. WebSocket and mutating Jupyter requests
require the exact Origin. The one-time code is removed from URL history before
exchange and never reaches a server access log.

## Focus, polling and responsive behavior

Dashboard polling refreshes the instance data and metrics in the dashboard
tab. Browser tools open in separate protected tabs, so dashboard polling does
not re-render the terminal, reset file navigation or interrupt file transfers.

Inside the workspace:

- xterm fit/resize is synchronized only when the active tab changes or its
  container changes size;
- the File Manager keeps `path`, selection, sort and transfer tasks in local
  component state;
- the Jupyter page is served directly from the isolated Jupyter origin and is
  not controlled by dashboard polling;
- desktop and tablet layouts remain usable; the terminal supports browser
  fullscreen and the File Manager collapses secondary columns through the
  responsive stylesheet.

## Storage and cost contract

All durable files and notebooks live under the deployment's encrypted,
quota-controlled `/workspace`. Stop/Start and Restart preserve it. Terminate
destroys it. Local workspace storage is not a backup service.

Opening, closing or reconnecting browser tools never changes lifecycle or
billing. While running, GPU rental and additional SSD are charged. While
stopped, GPU rental stops and the entire reserved SSD is charged at the
storage-only rate. File access without a GPU has no separate charge.

## Guided Coresome Apps workspaces

Application templates use the same authenticated browser architecture as the
Terminal, File Manager and JupyterLab. The instance page shows the
template-specific action (for example **Open ComfyUI** or **Open Ollama**).
That action requests a one-time `application` grant; it creates only a
path-scoped browser session and never calls the scheduler.

The application page runs on the isolated workspace origin at
`/workspace/<path-id>/`. Its fixed client calls a loopback-only application
API through the gateway. Model cards show actual transferred bytes from the
container, never synthetic percentages. Browser downloads and uploaded source
images remain inside the encrypted workspace until the customer explicitly
downloads them. Stop/Start and Restart preserve installed models and outputs;
Terminate destroys them with the encrypted volume.

The server performs application-level readiness checks before exposing an
action. ComfyUI and Ollama remain on container loopback; no application port
is published through Docker or Tailscale. Third-party ComfyUI plugins and
external API nodes are disabled, and the guided Ollama endpoint accepts only
the reviewed model listed in the catalog even if a customer manually pulls a
different model from the terminal.

Creative applications also expose dedicated **Inputs** and **Outputs** views
inside the authenticated workspace. Both views use the same hardened
`workspace_bridge.py` file operations as File Manager:

- drag-and-drop and a standard multi-file picker submit bounded 4 MiB chunks;
  up to three files upload simultaneously in the browser;
- each transfer shows confirmed bytes, actual transfer speed, progress,
  cancel, retry and resume state; retries ask the container for the confirmed
  offset instead of restarting the whole file;
- the storage meter reports encrypted workspace capacity, use and free space,
  while quota enforcement remains in the container filesystem and bridge;
- Inputs render image thumbnails and can hand a selected image directly to a
  ComfyUI workflow; Outputs render image thumbnails and playable video
  previews, with one-click streamed downloads;
- multiple selected files download as a server-streamed ZIP. The gateway
  validates each selected path, issues a short-lived single-use token bound to
  the browser session, and streams bounded chunks without buffering the files
  in gateway or browser memory;
- generated files remain under `/workspace/ComfyUI/output`, so the normal
  File Manager shows the same files under `/workspace`. No files are staged on
  the control-plane VPS.

Application file routes are allowlisted to `/ComfyUI/input` and
`/ComfyUI/output`. A separate transport lease is keyed under the application
session suffix so file operations cannot interrupt application API polling,
while logout, suspension, Stop, Restart and Termination still revoke and close
both leases and any active stream.

## Visual evidence

The repository includes sanitized real-browser captures from the final
acceptance run:

- [Web Terminal](../screenshots/phase2c-live/web-terminal.png)
- [File Manager](../screenshots/phase2c-live/file-manager-uploaded.png)
- [JupyterLab](../screenshots/phase2c-live/jupyterlab.png)
- [PyTorch workspace actions](../screenshots/phase2c-live/workspace-actions-pytorch.png)
- [JupyterLab workspace actions](../screenshots/phase2c-live/workspace-actions-jupyter.png)

Public Phase 2C.1 captures:

- [Public workspace actions](../screenshots/phase2c1-live/public-workspace-actions.png)
- [Public Web Terminal](../screenshots/phase2c1-live/web-terminal.png)
- [Public File Manager](../screenshots/phase2c1-live/file-manager-uploaded.png)
- [Public JupyterLab](../screenshots/phase2c1-live/jupyterlab.png)

The screenshots contain test data only and no credentials, private keys,
customer email addresses or reusable access tokens.

## Public-release boundary

The owner authorized public website and approved-browser-workspace access in
Phase 2C.1. This does not approve public registration, real payments or
hostile-multi-tenant workloads. The shared-kernel/rootful-Docker/NVIDIA trust
boundary, GPU sanitization, VM isolation, supply-chain identity separation,
public-scale data transfer, abuse/egress controls, external paging,
PostgreSQL/HA and independent security review remain general commercial launch
gates. See
[`PUBLIC_LAUNCH_CHECKLIST.md`](PUBLIC_LAUNCH_CHECKLIST.md).
