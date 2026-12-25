# Network Security

## Scope

This document records the network trust boundaries and implemented controls. It intentionally omits private addresses, management commands and credentials. The current acceptance baseline is [PHASE_14_FINAL_PRODUCTION_ACCEPTANCE.md](PHASE_14_FINAL_PRODUCTION_ACCEPTANCE.md).

## Zones and listeners

| Zone | Exposure | Authentication |
| --- | --- | --- |
| Public website and API | Internet over trusted HTTPS | Public reads; account session for customer actions; CSRF for mutations |
| Commercial administration | `coresome.eu` over trusted HTTPS | Immutable administrator identity, role, MFA, fresh step-up for writes, CSRF and origin |
| Separate Jupyter origin | Internet over trusted HTTPS | One-time tool grant plus scoped gateway session |
| Public SSH | Internet on `coresome.eu:2222` | Approved customer public key plus deployment route |
| Commercial application | Private/loopback only | Customer session or scoped internal service credential |
| Scheduler agent API | Private management path | Per-host mTLS, nonce and timestamp |
| Scheduler administration | Private administration only | Infrastructure role and private transport |
| PostgreSQL | Private listener | Separate least-privilege database roles |
| Workspace gateway | Private/loopback | Commercial authorization and scoped grants |
| Private registry | Private authenticated network | TLS plus registry identity |

No Docker TCP API, mining management API, database, scheduler, host-agent or infrastructure-administrator listener is public. Commercial administration uses the authenticated commercial HTTPS service and cannot proxy to those private listeners.

## Edge controls

The public HTTPS edge exposes only fixed routes for the website, public catalog, authenticated commercial API, documentation and separate Jupyter origin.

- `/internal*`, infrastructure administration, and admin paths on the Jupyter and legacy IP origins return not-found.
- Origin and CSRF checks protect authenticated mutations.
- Request body, concurrency and timeout limits bound server resources.
- Cookies are HttpOnly, SameSite=Strict and transport-protected.
- TLS certificates are publicly trusted and monitored for renewal.
- Caddy changes, when required, are additive, backed up, validated and gracefully reloaded rather than followed by a daemon restart.

## Agent authentication

GPU agents use outbound mutual TLS. A request carries a fresh 128-bit nonce and UTC timestamp. The scheduler rejects stale requests and duplicate nonces using durable replay state. Host certificates are bound to one enrolled host, rotated with bounded overlap and revoked on compromise.

Command responses are idempotent and fenced. A disconnect does not release GPU ownership or restart mining.

## Customer container isolation

Each container uses a dedicated IPv4-only bridge with inter-container communication disabled. The host policy:

- drops loopback, private address space, private overlay/CGNAT, link-local metadata, multicast and reserved destinations;
- denies new customer-to-host traffic;
- rejects unsupported TCP/UDP ports;
- permits the reviewed Internet web path;
- applies per-instance egress rate limits that are removed on cleanup.

The agent verifies bridge properties and container network mode at creation and before readiness. The container receives no host network, Docker socket, host device or private management route.

## Public SSH

The customer SSH ingress supports only session, command, PTY and SFTP channels. It denies TCP, remote, dynamic SOCKS, agent, X11, stream-local and tunnel forwarding.

Connections require:

- an approved and verified account;
- an active registered public key;
- an exact READY deployment owned by that account;
- a fresh short-lived workload credential;
- a source address within the configured IPv4 or IPv6 `/64` limit.

Revocation follows key removal, account suspension and lifecycle transitions. The stable ingress and unique deployment host keys are verifiable against the owning account's dashboard.

## Workspace network

Browser workspace routes are fixed server adapters. The browser supplies a deployment or tool selector, never an IP, hostname, port, container ID or upstream URL.

Jupyter listens on loopback inside the customer container. A fixed bridge connects to it only after account, deployment, state and tool authorization. The separate public origin prevents shared dashboard cookies and cross-origin notebook access.

File and terminal streams are bounded. No customer terminal content or file content is recorded for analytics.

## Database and backup path

PostgreSQL listens only on a private service address with SCRAM authentication and separate application roles. Backups stream from the primary service into an encrypted archive on a separate host; a second host retains only ciphertext. Encryption keys never enter the network backup destination or Git.

## Monitoring and protected services

An external monitor checks public routes, agent/controller health, backup evidence and protected co-hosted services from outside the service failure domain. Alert delivery is email. An independent pager and secondary monitoring domain are not configured.

Coresome deployments must preserve unrelated co-hosted DNS, TLS, routes, containers and data. The service is not allowed to run global container cleanup, firewall replacement or broad network reconfiguration.

## Residual risks

- The public SSH ingress remains Internet-exposed and requires edge capacity and abuse controls at larger scale.
- The shared service host is a bandwidth and failure-domain bottleneck.
- Per-container network rules detect abuse but are not a full malware or botnet response product.
- Native containers share host networking infrastructure and remain inside the documented host trust boundary.
- Independent review of the full ingress, gateway and egress interaction is not complete.
