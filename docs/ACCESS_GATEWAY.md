# Browser Access Gateway

## Purpose

The browser access gateway gives approved customers Terminal, File Manager, JupyterLab and guided application access to an existing READY instance. It does not reserve GPUs, change storage, create pricing records or operate the scheduler.

The public entry points are:

~~~text
https://coresome.eu              website, API, Terminal and File Manager
https://jupyter.coresome.eu      separate JupyterLab origin
~~~

## Component boundary

The gateway is an independent sandboxed service with its own user, release directory, database, credentials and private listeners.

It must not receive:

- Docker socket or host devices;
- host filesystem or mining credentials;
- the infrastructure administrator token;
- unrestricted scheduler or control-plane access;
- a generic network route that accepts an upstream from the browser.

The commercial service authenticates the account and deployment. The scheduler remains the lifecycle authority. The gateway resolves only the authoritative deployment record and an allowlisted tool.

~~~mermaid
sequenceDiagram
    participant Browser
    participant Commercial
    participant Gateway
    participant Scheduler
    participant Workload

    Browser->>Commercial: Open terminal/files/Jupyter/application
    Commercial->>Scheduler: Verify owner, READY state and capability
    Scheduler-->>Commercial: Authoritative deployment
    Commercial->>Gateway: Store one-time deployment/tool grant
    Gateway-->>Browser: Connect URL with one-time fragment code
    Browser->>Gateway: Exchange fragment for scoped cookie
    Gateway->>Commercial: Revalidate ownership and state
    Gateway->>Workload: Open fixed, bounded connection
~~~

The routing code is in the fragment and is consumed once. The rest of the route carries only an opaque deployment/tool selector.

## Session security

- Session cookies are HttpOnly, Secure, SameSite=Strict and scoped to the tool path/origin.
- Mutations require a bound CSRF pair and exact-origin validation.
- HTTP and WebSocket requests have connection, message, upload and terminal-buffer limits.
- Each gateway workload credential is freshly generated, deployment/tool-scoped, source-constrained and short-lived.
- The gateway verifies the deployment's unique SSH host key before connecting.
- Destination IP, hostname, port, container ID, remote command or arbitrary URL from the browser is never trusted.
- Credentials and connection codes do not appear in access logs.
- Terminal input/output, file contents and Jupyter traffic are not recorded.

Session authorization is rechecked while active. Grants are revoked on logout, account suspension, Stop, Restart, Terminate, deployment readiness loss, session expiry or gateway failure. Authorization polling fails closed when push revocation is unavailable.

## Terminal

Web Terminal opens a real PTY in the existing customer container.

- It uses the hardened OpenSSH profile and normal workload login.
- It is not a shell on the physical host.
- Multiple tabs share the same workload and do not reserve separate resources.
- Closing tabs does not stop or rebill the instance.
- Terminal content is not recorded.

## File Manager

File Manager is rooted at the encrypted `/workspace`.

- Operations use fd-relative, no-follow handling.
- Traversal, symlink escapes and the reserved transfer path are rejected.
- Uploads are bounded, resumable chunks and consume the same quota as files.
- Downloads and ZIP generation stream in bounded chunks.
- Customer files are never mounted or staged on the service host.
- Cancel, revoke and termination close subprocesses and remove temporary transfer state.

## JupyterLab

JupyterLab runs inside the workload container on container loopback with per-instance authentication.

The reusable Jupyter secret is injected only by the fixed bridge. It does not enter browser JavaScript, query strings, logs or screenshots. The gateway strips dashboard credentials and forwards only approved path prefixes on the separate Jupyter origin. Token query values and unsafe cookies or redirects are blocked.

A notebook cannot use the dashboard cookies or request another deployment by changing an ID. Jupyter starts only after the workload and application-level health checks pass.

## Guided applications

ComfyUI, Ollama, audio-generation and similar workflows expose fixed application APIs on container loopback.

The bridge accepts only:

- reviewed model IDs;
- bounded prompts and parameters;
- bounded file uploads under approved paths;
- fixed workflow operations.

It does not accept arbitrary URLs, host paths, shell commands or generic proxy targets. Third-party and external ComfyUI API nodes remain disabled. Models, inputs, partial downloads and outputs remain under the encrypted workspace quota.

## Service and lifecycle integration

Opening or reconnecting a browser tool:

- does not create a GPU reservation;
- does not add storage;
- does not create a price or billing record;
- does not interrupt another tab or transfer;
- does not stop or restart a workload.

A READY deployment may expose terminal/files and, when qualified, Jupyter or a guided application. Stop removes compute access; File Manager may remain available through the GPU-less storage path. Restart and Terminate revoke active browser sessions.

## Deployment isolation

The gateway is an immutable, systemd-sandboxed release. It does not receive host devices, Docker, administrative credentials or unrestricted private networking. The public edge forwards only its fixed Terminal/File Manager path and its separate Jupyter origin.

The current service host remains in the interactive data path. Large-scale bulk transfer requires a dedicated authenticated data gateway; browser and SSH clients must never receive raw GPU-host management access.

## Verification and residual risk

Live acceptance on 2026-12-25 verified browser terminal, File Manager upload/download/ZIP, a real Jupyter CUDA kernel, lifecycle revocation and cross-account denial. Automated tests cover one-time grant consumption, cookie/origin separation, CSRF, traversal, symlink rejection, cross-account access, WebSocket quotas and process-group cleanup.

The gateway remains Internet-reachable and requires independent security review and public-scale edge/abuse controls. Passing browser and live tests is functional evidence, not an independent audit.
