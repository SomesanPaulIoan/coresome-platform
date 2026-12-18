# Coresome Web Terminal

The Web Terminal is a real interactive PTY attached to the customer's running
workload container. It is not a command-submission form and does not run on
the VPS or rig host.

## Customer experience

The instance page shows **Open Terminal** only when the deployment is
`READY` and the selected template exposes a shell/Python capability. Selecting
it opens a protected gateway tab containing:

- an xterm.js terminal with Unicode, true-color ANSI, six thousand lines of
  scrollback and a blinking block cursor;
- multiple independent terminal tabs;
- fullscreen mode;
- Copy and Paste toolbar controls plus `Ctrl+Shift+C` and `Ctrl+Shift+V`;
- connection states for starting, connected, disconnected and failed;
- a Reconnect action that creates a new short-lived session to the same
  deployment;
- automatic dimension synchronization through the terminal fit add-on,
  ResizeObserver and PTY `TIOCSWINSZ`.

The shell starts at `/workspace`. Normal terminal input is sent as binary
WebSocket frames, so multiline pastes, bracketed paste, control characters,
`Ctrl+C`, `Ctrl+D` and `Ctrl+Z` reach the PTY without line-oriented parsing.
The image provides bash history and readline completion, and terminal
applications such as `vim`, `nano`, `tmux` and `htop` work subject to the
hardened container capability, namespace, seccomp and AppArmor profile.

Closing a tab, closing the browser or losing the network affects only that
browser connection. It does not stop the workload, alter its GPU reservation
or create another billing charge.

## Transport and PTY

```text
xterm.js
  |
  | WSS, exact Origin, instance/tool cookie
  v
gateway TLS listener
  |
  | fixed deployment lookup + ephemeral SSH key
  v
OpenSSH -tt in the workload container
  |
  v
forced customer session wrapper -> interactive shell in /workspace
```

The browser cannot choose an IP address, port, container, SSH destination or
command. The gateway derives the endpoint from the authoritative deployment
record and verifies the deployment's unique Ed25519 SSH host key before
connecting. The existing hardened OpenSSH server continues to use the pinned
runtime profile, forced session wrapper, minimal capability set and
`DisableForwarding=yes`.

Each terminal tab is another WebSocket and PTY connection to the same
deployment. The gateway applies its per-account and per-deployment WebSocket
quotas. Multiple tabs do not create additional scheduler allocations, GPU
claims, encrypted volumes or price records.

Resize control messages are clamped to 20-400 columns and 5-200 rows. Terminal
output is read from the PTY in 64 KiB chunks. Server output naturally
backpressures through the PTY, WebSocket and SSH channels. The browser keeps a
4 MiB rendering budget; if the renderer cannot keep up, it pauses the stream
and requires an explicit reconnect rather than growing memory without bound.
Terminal frames are capped at 64 KiB.

## Browser-only deployment without a personal SSH key

The deployment wizard offers **Browser workspace only (no personal SSH key)**.
The commercial service creates a syntactically valid ED25519 placeholder only
to satisfy the existing deployment contract. Its private half is overwritten
with zeros before the temporary directory is removed, so the placeholder
cannot be used for conventional SSH.

When the customer opens a browser tool, the gateway generates a separate
ephemeral ED25519 key pair. The public half is installed only for that exact
deployment and tool, restricted to the gateway source address and expiry, and
removed when the lease is released. The private half exists only in a
mode-0600 gateway lease file. There is no fleet-wide private key.

Advanced customers who want conventional SSH, SCP or SFTP can still attach a
personal public key. The gateway never receives that private key.

## Authorization, audit and limits

The terminal uses the shared gateway checks documented in
[`ACCESS_GATEWAY.md`](ACCESS_GATEWAY.md):

- authenticated approved account and live login session;
- deployment ownership and `READY` state;
- exact tool-scoped browser cookie and Origin;
- one-use launch grant in a URL fragment;
- short-lived workload SSH credential;
- account, deployment and Origin revalidation while connected;
- immediate close on Stop, Restart, Terminate, logout or suspension.

The gateway audits connection and authorization metadata. It deliberately does
not record terminal input, output, pasted data or screen contents because
those may contain customer code, credentials or private model output.

The default limits are 8 concurrent WebSockets per deployment, 24 per account,
180 requests per ten seconds per session/bucket, a 64 KiB WebSocket frame cap
and a maximum browser render backlog of 4 MiB.

## Failure behavior

- During `REQUESTING`, `PROVISIONING` or `STARTING`, the action is hidden or
  disabled and the backend refuses a grant.
- A network interruption changes the pane to disconnected and offers
  Reconnect.
- Stop and Terminate close the PTY WebSocket and revoke the session.
- Start and Restart require a new browser grant; the same persistent
  deployment and `/workspace` are used again.
- Revoking the login session or suspending the account disconnects an active
  terminal within the authorization polling bound.
- Failed authentication or a revoked cookie requires returning to the
  instance page and opening the terminal again.

The terminal does not provide SSH port, agent, X11 or stream forwarding.
Interactive applications remain subject to the workload container's existing
security profile and resource limits.
