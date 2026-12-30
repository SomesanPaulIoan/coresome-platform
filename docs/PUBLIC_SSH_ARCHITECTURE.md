# Coresome Public SSH Architecture

Status: implemented, signed, deployed and externally qualified on 2026-12-19.

Customers approved through the invitation workflow can connect to their own
running workloads with conventional SSH, SCP and SFTP from macOS, Linux or
Windows. They do not install Tailscale, a VPN client or a Coresome agent.
Browser Terminal, File Manager and JupyterLab access remain independent of
personal SSH keys.

The deployed customer endpoint is:

```text
coresome.eu:2222
host key algorithm: ssh-ed25519
host key fingerprint: SHA256:Vbg88RcVOIZkrmitYPiandl5J81QOfz4J90aIQZdtUs
```

Each deployment receives an opaque route username of the form
`cs-<20 lowercase hex characters>`. The route is created by the commercial
service and is never selected or supplied by a browser or SSH client. Client
input cannot select an IP address, hostname, port, container, tenant or private
network destination.

## Component boundary

Public SSH is split across four processes with separate identities:

| Component | Responsibility | Explicitly absent |
|---|---|---|
| `coresome-public-ssh` | Internet-facing SSH protocol ingress, host key, connection limits, session and channel filtering | Docker socket, database credentials, admin token, private-network route |
| `coresome-gateway` | One-time authorization broker, route-to-deployment resolution, short-lived access lease, loopback Tailscale SOCKS5 | Scheduler authority, Docker control, arbitrary upstream URLs |
| `coresome-commercial` | Account, SSH key, ownership, approval, deployment status and pending-access authority | Infrastructure credentials or ability to choose arbitrary hosts |
| `coresome-control-plane` | Installs and revokes the fresh per-session workload credential through the existing host-agent protocol | Public listener, direct customer access or arbitrary command API |

The public ingress has no private-network route of its own. It connects to the
gateway's loopback SOCKS5 listener, which uses the VPS userspace Tailscale node
to reach only the workload endpoint returned by the gateway. The gateway
obtains that endpoint from a control-plane access lease whose TTL is bounded by
the public SSH policy.

The public ingress, gateway, commercial service and control plane use separate
system users, configuration files and bearer or service credentials. The
public ingress accepts only Unix-socket broker messages from the configured
gateway UID, checked with `SO_PEERCRED`.

## Authorization flow

```text
SSH client
  |  public-key authentication to the Coresome ingress host key
  v
coresome-public-ssh (coresome.eu:2222)
  |  peer-UID-checked Unix socket: opaque route + offered public key
  v
coresome-gateway broker
  |  service-only commercial API: route, key fingerprint, ownership
  v
coresome-commercial
  |- account is APPROVED and email is verified
  |- key belongs to that account and is not revoked
  |- deployment is owned by the account and currently READY
  |- authoritative scheduler still reports READY
  `- template capability includes ssh
          |
          v
control-plane short-lived access lease
  |- fresh Ed25519 session key
  |- workload host key fingerprint
  `- workload endpoint reachable through userspace SOCKS5
          |
          v
workload OpenSSH inside the isolated container
  |- public-key only
  |- read-only root and reviewed session wrapper
  |- forwarding disabled
  `- encrypted /workspace and exact allocated GPU UUIDs only
```

The customer's private key never leaves the client. During authentication the
ingress computes and validates the key fingerprint, then asks the broker
whether that key may use the requested route. The broker consumes the
authorization only once. After it succeeds, the gateway asks the control plane
for a fresh deployment-scoped Ed25519 credential for that SSH connection; it
does not reuse the customer's key as a workload-management key.

The ingress verifies the workload's per-deployment host key before opening a
backend SSH connection. The customer client verifies the separate, stable
public-ingress host key. The dashboard displays both fingerprints without
exposing backend credentials.

Public SSH authorization and browser sessions are separate credentials. A
browser logout does not revoke a registered personal SSH key, and deleting an
SSH key does not log out a browser. Both credentials are nevertheless revoked
when the deployment ceases to be `READY`, when the account is suspended, or
when the deployment is terminated.

## Protocol handling

The ingress implements SSH-2 through the pinned
`golang.org/x/crypto v0.47.0` module. It accepts only public-key
authentication; password and keyboard-interactive methods are not registered.
Connection channels and requests are filtered before reaching the workload:

- only SSH `session` channels are accepted;
- shell, exec, PTY allocation and SFTP subsystem requests are forwarded;
- client environment variables are rejected;
- `direct-tcpip`, `forwarded-tcpip`, stream-local forwarding, agent forwarding,
  X11 and arbitrary channel types are rejected;
- SSH global requests are rejected;
- only PTY resize and signal requests are forwarded after a session starts;
- terminal and channel payloads are bounded, and the backend session returns
  its real exit status to the client.

This supports ordinary interactive shells, command execution, SCP, SFTP and
VS Code Remote SSH's workspace-backed shell transport. It deliberately does
not provide an SSH tunnel, SOCKS proxy, port forward, agent forwarding or
private-network pivot.

## Routing and lease model

Three independent records must agree before a connection opens:

1. The commercial deployment row maps the opaque route to its owning account
   and infrastructure instance.
2. The gateway grant binds the route, exact public key fingerprint, source-IP
   privacy hash and deployment for a single authorization attempt.
3. The control-plane access lease creates the fresh session credential and
   expires when the connection closes or its bounded TTL elapses.

The gateway does not trust a client-supplied route-to-host mapping. It
resolves routing only from an authoritative deployment record and the existing
control-plane access endpoint. A wrong key, wrong account, reused grant,
expired lease, stopped deployment, failed deployment, suspended account or
unknown route fails closed.

The public route is stable across Stop/Start and Restart so a customer does not
recreate a deployment to reconnect after authorized compute is restored. It
is permanently associated with that one deployment; it is never reassigned to
another deployment. A terminated deployment remains unrouteable because the
commercial and scheduler status checks require live `READY` state, while all
gateway leases and grants for the deployment are revoked. The immutable route
value in the terminated row is audit metadata, not a live route record.

## Lifecycle

| Event | Public SSH behavior | Browser behavior |
|---|---|---|
| Provisioning | Authorization denied until the scheduler reports `READY` | Existing provisioning view remains available |
| Running and READY | Authorized connections use the current account key and a fresh backend lease | Terminal, Files, Jupyter and Applications remain independent |
| SSH key added later | Becomes usable on the next connection without recreating the deployment | No logout or session reset |
| SSH key replaced or revoked | New attempts denied; active leases for that key are revoked and sessions close | Browser sessions remain valid unless separately revoked |
| Stop | Workspace sessions and public SSH leases revoked; active sessions close and compute is released | Storage-only File Manager remains available when the policy supports it |
| Start | Ownership, account state, exact qualification and current key are revalidated; routing becomes usable again only at `READY` | Normal browser access resumes |
| Restart | Active sessions are closed and old leases revoked; new connection uses fresh host-agent access state | Browser tool sessions reconnect after readiness |
| Account suspension | All account-scoped public SSH grants and leases are revoked; authentication denied | Account-scoped browser sessions are revoked |
| Terminate | Every grant and lease is revoked; sessions close; no deployment, instance, port or route can reach another workload | Retained workspace is removed under the termination flow |
| Agent or controller restart | Unacknowledged or stale leases fail closed; reconnects require new authorization | Gateway polls authorization and recovers only for live READY deployments |

Active public SSH connections poll the broker at most every second. A lost
authorization, failed commercial lookup, missing gateway record or failed
control-plane check closes the backend connection. Push revocation is used for
fast closure, but correctness does not depend on push delivery.

## Connection identity and host-key verification

Every deployment has its own persisted Ed25519 workload host key, created on
first provisioning and retained across Stop/Start and Restart. It is never
shared between deployments and is destroyed during permanent termination. The
public ingress verifies this key before bridging any session.

The public ingress has a separate stable Ed25519 host key. The commercial API
returns its SHA-256 fingerprint to the owning account so a customer can verify
it before accepting a new host key. The generated command omits
`StrictHostKeyChecking=no` and does not tell customers to delete host-key
warnings blindly.

Recommended client workflow:

```bash
ssh-keygen -t ed25519 -f ~/.ssh/coresome_customer
ssh -p 2222 -i ~/.ssh/coresome_customer cs-0123456789abcdef0123@coresome.eu
```

On first connection, compare the `SHA256:...` value shown by OpenSSH with the
**SSH host key fingerprint** on the deployment page. If it differs, stop before
entering a password-free shell or sending data.

## Deployment and operations

The reviewed automation is:

```text
scripts/phase3d/build-public-ssh.sh
scripts/phase3d/install-public-ssh.sh
scripts/phase3d/configure-public-ssh-firewall.sh
scripts/phase3d/enable-public-ssh.sh
scripts/phase3d/disable-public-ssh.sh
```

Installation creates immutable releases, preserves the ingress host key across
updates and adds only the port-specific `CORESOME-PUBLIC-SSH` firewall chain.
It records existing Docker container identities and the gateway/commercial
configuration snapshots first; failure removes the public listener and
firewall rule and restores the previous Coresome configuration without
restarting Docker, Tailscale, `zle-prod`, the scheduler or any rig.

`disable-public-ssh.sh` is the fail-closed withdrawal procedure. It stops and
disables only `coresome-public-ssh.service`, disables the public-SSH feature
flags and restarts only the gateway and commercial services. The host key,
installed release and customer key records are preserved for a controlled
re-enable.

The customer SSH listener requires the matching
`coresome-public-ssh-firewall@<port>.service` to succeed before it starts.
This short-lived unit restores the IPv4 and IPv6 limits after boot. The SSH
process keeps its empty capability set. Install the matching unit and
root-owned helper before using `enable-public-ssh.sh` on an older release.
Re-enabling now persists across boots, while explicit disable still wins.

## Qualified compatibility

The external acceptance run from Rig 2 verified the direct public IPv4 route
through `31.97.46.227` with no Tailscale or VPN route. It covered an approved
invitation-created account, public-key registration, real GPU deployment,
strict host-key verification, interactive PTY, exact one-GPU visibility,
PyTorch CUDA, 64 MiB SCP upload/download with SHA-256, recursive SCP, legacy
SCP, SFTP, forwarding denial, key revocation and restoration, Stop/Start,
Restart, account suspension, two-account isolation, termination and final
zero active grants or leases.

VS Code Remote SSH was exercised through its complete headless transport: SSH
configuration expansion, strict host-key checking, workspace-backed remote
server bootstrap, file edit persistence across reconnect, Python/CUDA command
execution and forwarding disabled. The desktop Electron user interface was
not automated; this is a test limitation rather than a claimed GUI result.

Details are in [`evidence/phase3d-public-ssh.json`](evidence/phase3d-public-ssh.json)
and
[`evidence/phase3d-public-ssh-mining-preservation.json`](evidence/phase3d-public-ssh-mining-preservation.json).
Security controls and remaining risks are in
[`PUBLIC_SSH_SECURITY.md`](PUBLIC_SSH_SECURITY.md).
