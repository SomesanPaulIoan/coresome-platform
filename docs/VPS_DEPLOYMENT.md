# Service-Host Deployment

## Role

The production service host runs the Coresome scheduler, commercial application, workspace gateway, public SSH broker, external monitor configuration and PostgreSQL 17. Its release model is isolated because the host also runs unrelated production services that are outside Coresome's scope.

## Protection rules

Coresome operations must not:

- restart, recreate, prune, upgrade or delete unrelated containers;
- restart the shared Docker daemon or configure a public Docker API;
- restart or reconfigure the shared reverse proxy except for an approved additive route change;
- replace global firewall tables;
- alter unrelated DNS, certificates, databases, volumes or service units;
- reboot or upgrade the host as a routine deployment step.

Before a change, record protected container identities. Afterward, verify they are unchanged and the unrelated sites remain healthy.

## Coresome service layout

| Service | Role | Isolation |
| --- | --- | --- |
| Scheduler/control plane | Authoritative scheduling, inventory, lifecycle and usage | Dedicated user, release, systemd limits and database role |
| Commercial application | Customer accounts, catalog, pricing, billing, support and API | Dedicated user and sandbox; narrow scheduler credential |
| Workspace gateway | Terminal, File Manager, Jupyter and guided applications | Dedicated user/database; fixed routing; no scheduler authority |
| Public SSH broker | Customer session ingress | Dedicated unprivileged process; no forwarding or host admin |
| PostgreSQL 17 | Durable control, commercial and gateway databases | Dedicated bounded service, private listener, separate roles |
| External monitor | Outside-in availability, backup and protected-service checks | Independent host/failure domain; email delivery |

Services use immutable release directories and a stable current release pointer. Static documentation deployment replaces only the frontend release target.

## Public ingress

The public entry points are `coresome.eu` for the website, API and documentation, `jupyter.coresome.eu` for the separate notebook origin, and `coresome.eu:2222` for customer SSH.

Public routing is fixed. Requests cannot select an upstream address, port or host. The `coresome.eu` commercial site serves `/admin*` and `/api/v1/admin*` only through the commercial application, where the server enforces administrator identity, role, MFA and fresh-MFA rules. `/internal*` remains denied. The Jupyter origin and legacy IP origin continue to deny administrative paths. TLS uses publicly trusted certificates with automated renewal and monitoring.

The shared reverse proxy may receive only an additive, marker-delimited Coresome route. Such a change requires a backup, syntax validation, graceful reload and verification of the unrelated site. Daemon and container restarts are not part of that procedure.

## Private management

Infrastructure administration and agent communication use private authenticated paths. The scheduler, control-plane administrator and host-agent APIs are not mapped to a public or general workspace route. Agent traffic is mutual TLS, outbound from each GPU host, with nonce and timestamp replay protection. The private recovery route remains available for maintenance and break-glass administration.

Private management routes remain available for infrastructure administration and rollback; the public edge exposes only the authenticated commercial administration surface and continues to deny `/internal*`.

## PostgreSQL

The three production databases use separate owners, roles, migrations and connection limits. PostgreSQL binds only to a private service address and requires SCRAM authentication. Backups include all three databases, use encrypted off-host transfer and are restored in isolation before deployment changes.

The deployment is isolated and recoverable but not highly available.

## Release process

1. Freeze unrelated work and record current service health and protected container identities.
2. Verify source commit, built assets, migrations and configuration diff.
3. Take and verify an encrypted backup for stateful releases.
4. Stage an immutable release.
5. Change the smallest service or static release target.
6. Verify service health, authentication, finance, fleet and protected sites.
7. Preserve the prior release and rollback target.
8. Record sanitized observed evidence.

A failed check restores only the changed release target or service configuration. Additive migrations and financial history are not deleted to simplify rollback.

## Current limits

- One service host contains the primary application plane and PostgreSQL.
- Customer interactive transfer capacity traverses this host.
- External email alerting is configured; independent paging and secondary monitoring are absent.
- Recovery requires operator action rather than automatic failover.

See [CONTROL_PLANE.md](CONTROL_PLANE.md), [BACKUP_AND_DISASTER_RECOVERY.md](BACKUP_AND_DISASTER_RECOVERY.md), [HIGH_AVAILABILITY_ARCHITECTURE.md](HIGH_AVAILABILITY_ARCHITECTURE.md) and [PHASE_14_FINAL_PRODUCTION_ACCEPTANCE.md](PHASE_14_FINAL_PRODUCTION_ACCEPTANCE.md).
