# Internal Control-Plane API

This document summarizes the private agent and infrastructure API. It is not the customer API or commercial administration API documented in [CUSTOMER_API.md](CUSTOMER_API.md). Exact addresses, credentials and infrastructure administration commands are operational inventory outside this document.

## Exposure

The agent API uses mutually authenticated TLS over a private management path. Public Internet clients and customer containers cannot reach it.

The infrastructure administration API is private, bearer-authenticated and separate from the agent listener. It is never published by the public web edge. The commercial service calls scheduler lifecycle endpoints with a narrow service credential that excludes enrollment, certificate and agent administration.

The commercial browser administration API is a different surface. `https://coresome.eu/admin` and `/api/v1/admin/*` are served by the commercial application, require the authenticated administrator role and completed MFA on every request, and require fresh MFA for sensitive writes. They do not proxy to the infrastructure administration API.

## Agent routes

### Enrollment

A one-time, short-lived enrollment token creates one host identity and certificate. The token is stored only as a hash and invalidated after use.

### Heartbeat and telemetry

The agent reports:

- host and agent version;
- CPU, memory, storage and pressure;
- exact GPU inventory and health;
- local claims and allocation state;
- mining and power state;
- bounded GPU and system telemetry.

The scheduler associates the body with the certificate-bound host. A report cannot select another host ID.

### Command claim and result

Agents claim pending typed commands using the host identity. A command includes an idempotency key, allocation fence and allowlisted action. Results are stored before acknowledgement and may be replayed safely.

### Certificate rotation and revocation

Rotation installs a bounded-overlap certificate and retires the old one after confirmation. Compromise revokes current and overlap credentials and fences the host.

### Authenticated ping and staged release

The agent can verify connectivity and download only a scheduler-staged, typed release artifact. The route cannot execute an arbitrary shell command.

### External-monitor observation

A restricted agent identity reports bounded sanitized external health and backup observations to the scheduler for operational alerting.

## Administrative capabilities

The infrastructure administration API supports typed operations for:

- overview and database health;
- host inventory, enrollment and maintenance state;
- GPU quarantine and requalification;
- exact-ID instance lifecycle intervention;
- pricing and policy configuration with confirmation;
- support, cache, monitor and backup state;
- scheduler observation records;
- bounded command results.

Admin mutations carry an audit actor, reason and idempotency key where applicable. Infrastructure-interrupting actions require exact resource confirmation. There is no arbitrary shell endpoint.

## Commercial service boundary

The commercial token can:

- read bounded public/capacity state;
- submit typed deploy, Stop, Start, Restart and Terminate requests;
- read deployment and usage state needed for commercial presentation;
- submit sanitized commercial observations for monitoring.

It cannot enroll hosts, change agent configuration, rotate/revoke host certificates, read administrative secrets or administer the scheduler database.

## Data and error contract

Requests are JSON with bounded bodies. Responses use stable status codes and error identifiers. Sensitive credentials, private keys, host paths and SQL errors are removed from returned and logged messages.

Machine-readable timestamps are UTC. Usage and financial values that cross service boundaries use exact integer units. Unknown or stale fence state fails closed.

## Routine and emergency controls

Use the operations index before an administrative action. Routine customer lifecycle uses the scheduler's normal fenced path. An emergency intervention must state the reason, preserve uncertain resources, avoid restarting unrelated services and record the resulting state.

See [CONTROL_PLANE.md](CONTROL_PLANE.md), [CUSTOMER_API.md](CUSTOMER_API.md) and [SECURITY_ARCHITECTURE.md](SECURITY_ARCHITECTURE.md).
