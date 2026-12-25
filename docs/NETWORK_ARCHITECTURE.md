# Network Architecture

## Design goals

Coresome separates public customer traffic, private service-to-host control and host-local container networking. Every listener has one owner, exposure class and authentication model. Host addresses and management ports are intentionally omitted from this repository document.

## Zones

| Zone | Components | Exposure |
| --- | --- | --- |
| Public edge | Website, public API, public SSH and separate Jupyter origin | Internet with TLS or hardened SSH |
| Private application | Commercial, workspace gateway and scheduler services | Private/loopback application transport |
| Host control | Outbound agent mTLS and certificate management | Private authenticated transport |
| Data | PostgreSQL and encrypted backups | Private listeners; ciphertext backup copies |
| GPU host | Customer bridges, container egress policy and miner units | Local host network only |

~~~mermaid
flowchart LR
    client["Public client"] -->|"HTTPS"| edge["Public HTTPS edge"]
    client -->|"SSH"| ssh["Public SSH ingress"]
    edge --> commercial["Commercial service"]
    edge --> gateway["Workspace gateway"]
    ssh --> gateway
    commercial --> scheduler["Scheduler"]
    gateway --> scheduler
    scheduler --> database[("Private PostgreSQL")]
    scheduler -->|"outbound mTLS"| agent["Host agent"]
    agent --> customer["Customer container network"]
    agent --> mining["Per-GPU mining network"]
~~~

## Public edge

The public `coresome.eu` web endpoint serves the website, customer application, read-only catalog API, documentation and the role/MFA-protected commercial administration UI/API. Infrastructure-administration and `/internal*` route namespaces return not-found. The Jupyter and legacy IP origins still deny commercial administration paths.

The Jupyter service uses a separate public origin so notebook cookies, scripts and redirects do not share a browser security context with the account dashboard. The web edge forwards only fixed, local service endpoints; it does not accept a destination from the request.

Public SSH terminates at a dedicated ingress. It authenticates an approved account key, resolves the authoritative deployment, creates a short-lived workload credential and denies forwarding channels. The client cannot choose a host or private destination.

## Management and agent plane

The service host and GPU hosts use private authenticated networking for management. GPU agents initiate outbound connections to the scheduler; no public inbound agent listener is required.

Each agent presents a per-host certificate. Requests include a unique nonce and bounded UTC timestamp, and the scheduler retains replay state. Rotation uses a limited overlap and compromise revokes both current and overlap credentials.

The shared service host also runs unrelated production software. Coresome services use isolated users, routes, database roles, backup paths and resource quotas. A Coresome change must not replace global firewall tables, restart the shared network daemon or alter unrelated DNS/TLS.

## Customer network

Customer containers use a dedicated Docker bridge with inter-container communication disabled. The bridge is IPv4-only because the deployed rule set has no equivalent IPv6 policy.

A host-local forward chain:

1. permits established and related replies;
2. drops loopback, private networks, private overlay/CGNAT, link-local metadata, multicast and reserved destinations;
3. allows only the reviewed TCP/UDP web ports for customer Internet access;
4. drops new traffic to host services and sibling instances.

A host-input chain drops new customer-to-host traffic. Per-instance nftables tables add bounded rate enforcement and are removed with the instance. The container has no host-network mode, Docker socket or management route.

## Database and provider traffic

PostgreSQL binds to a private address and is reachable only by authorized service roles on the service host. It is not exposed to the public edge, customer containers or GPU hosts.

Outbound provider connections occur only from the commercial application using server-side credentials. Payment callbacks terminate at one fixed signed-webhook route. The webhook validates raw-body HMAC, timestamp and replay fingerprint before reconciliation.

## DNS, TLS and certificates

Public web and Jupyter origins use publicly trusted certificates with automated renewal. Monitoring checks certificate validity and endpoint health. Internal agent and gateway communication uses independent authentication; public TLS is not treated as sufficient for management access.

Public web content is served at `coresome.eu` and documentation at `coresome.eu/docs`. Future origin changes are configuration-driven and require reviewed DNS, TLS and rollback plans.

## Current limits and future work

- Public bulk file transfer still traverses the shared service host.
- Public DDoS/WAF and aggregate bandwidth fairness are not complete scale controls.
- The management and application services share one service-host failure domain.
- A dedicated authenticated data plane is required before a substantially larger public transfer workload.
- Larger scale requires independent replication, paging and failure-domain separation without exposing raw host listeners.
