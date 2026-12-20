# Network Security

## Zones and listeners

| Zone | Listener / path | Exposure | Purpose |
|---|---|---|---|
| Public HTTPS | `31.97.46.227:8443` | Public | Coresome website/API; public admin routes return 404 |
| Public Jupyter | `srv1988733.hstgr.cloud:9445` | Public, authenticated | Separate-origin Jupyter workload access |
| Public SSH | `31.97.46.227:2222` | Public | Approved-customer SSH/SCP/SFTP gateway; no forwarding |
| Coresome commercial | `127.0.0.3:29480` | Loopback only | Commercial API/static assets behind private/public relays |
| Coresome control agent | `127.0.0.2:29443` | Private mTLS; Tailscale Serve maps `100.119.169.43:9443` | Agent heartbeat/commands |
| Coresome control admin | `127.0.0.2:29444` | Loopback only | Private administration; never exposed to Tailnet/public |
| Coresome gateway | `127.0.0.7/8:29481/29482` | Loopback/private | Browser terminal/files/Jupyter broker |
| Private registry | Tailscale/loopback only | Private TLS + auth | Immutable images |

`zecelaexamene.ro`, its PostgreSQL database, Caddy configuration/volumes and
the VPS Docker daemon are outside the Coresome network blast radius. Coresome
must not replace global firewall tables or reconfigure unrelated DNS/TLS.

## Customer container isolation

Every customer container uses a dedicated Docker bridge (`coresome-instances`).
The bridge is created IPv4-only and the agent rejects the policy if Docker
reports `EnableIPv6=true`. This is deliberate: an IPv6 listener without an
equivalent tested policy would bypass IPv4 deny rules.

The independent `CORESOME-EGRESS` chain in `DOCKER-USER`:

1. returns established/related replies;
2. drops destination ranges `0.0.0.0/8`, `10.0.0.0/8`, `100.64.0.0/10`
   (including Tailscale CGNAT), `127.0.0.0/8`, `169.254.0.0/16` (metadata),
   `172.16.0.0/12`, `192.168.0.0/16`, multicast and reserved space;
3. rejects new TCP/UDP traffic to ports other than 80/443;
4. returns remaining allowed Internet traffic.

`CORESOME-HOST-INPUT` allows established replies and drops new
container-to-host traffic. This prevents access to host Docker, control,
mining, database, gateway and administrative services even if a service binds
the Docker gateway address.

Each running allocation gets a per-allocation nftables table
`coresome_rate_<hash>` enforcing upload/download Mbps with bounded bursts.
The table is removed on stop/termination. Abuse telemetry is auditable and
never silently releases GPU, CPU/RAM, storage or port ownership.

## Public SSH gateway security

- Ed25519 host key is stable and exposed as a SHA-256 fingerprint to the
  owning account; deployment/workload SSH host keys are per-deployment.
- Authentication requires an account-owned public key and a valid opaque
  deployment route. The broker checks ownership, approval, account status,
  active/READY state, route and key revocation.
- The gateway issues a bounded one-time lease/auth token; authorization is
  polled and sessions close when the lease is revoked/expired.
- Forwarding channels, agent forwarding, X11, stream-local, TCP and non-session
  channels are rejected. Only shell/exec/sandboxed SFTP are allowed on READY
  workload sessions.
- IPv4 clients are keyed by address; IPv6 clients are grouped by `/64` so
  rotating addresses in one customer prefix cannot bypass connection or
  authentication-failure limits. Global and per-source connection limits and
  authentication timeouts apply.
- No active lease is intentionally disrupted during deployment without a
  controlled drain; the IPv6 limiter rollout verified zero active leases
  before restarting the dedicated ingress unit.

## Browser-to-workload path

The browser never provides an arbitrary hostname, IP, port, container ID or
upstream URL. The gateway resolves only the authoritative deployment/tool
record and use a fixed server-owned adapter. One-time connect codes are in the
URL fragment and are consumed once; cookies are HttpOnly, Secure when
transport permits, SameSite=Strict and origin-scoped. Jupyter has a separate
origin and authentication; customer code cannot read the dashboard session.

## DNS, egress and legitimate AI workflows

Customers may reach Internet HTTP/HTTPS and Docker-provided DNS at the
container level. Direct public DNS outside Docker is blocked. This preserves
Git, package installs, Hugging Face and model downloads while blocking
private-network discovery and tunneling. Per-instance/aggregate accounting is
collected from host counters and exposed to Operations.

## Transport and secrets

- Public browser traffic uses HTTPS through the existing Caddy/relay; public
  http is redirected/denied as configured.
- Agent traffic uses outbound mTLS with per-host certificate validation,
  nonce/timestamp replay protection and bounded certificate rotation overlap.
- Service-to-service control calls use distinct loopback bearer tokens; they
  are not placed in Git, logs, browser code or reports.
- Tailscale userspace maps only the explicitly approved agent relay; admin
  and database listeners stay loopback-only.
- Registry traffic requires TLS and authentication; deletion is disabled.

## Validation evidence

- `tests/test_phase1_core.py` includes network-policy rule fingerprint and
  host-input chain checks.
- Phase 2A live tests verified denial of Tailscale, RFC1918, metadata, Docker
  gateway, host services, other instances and unsupported ports, and allowed
  Internet HTTPS/DNS.
- Public SSH Go tests and Python broker tests cover rate limits, IPv6 `/64`
  grouping, route ownership, revocation, forwarding denial and session
  lifecycle; `go test` and `go vet` passed after the Phase 4 build.
- The 25-page production browser regression and workspace test check the
  active public/private origins and CSP/network failures.

## Remaining network risks

- The one-vCPU VPS is not a public-scale bulk data gateway. Public launch
  should use an approved authenticated per-rig/data-gateway path, never raw
  public rig endpoints.
- No provider-level DDoS scrubbing or full application abuse classifier is
  enabled; rate limits and audit events are local controls.
- No IPv6 customer egress is enabled. Supporting it requires a tested v6
  policy and exact parity tests before enabling.
- External alert delivery is not configured, so network outages may not page
  the owner until a destination is added.
