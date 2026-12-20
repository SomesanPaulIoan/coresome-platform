# High Availability Architecture

## Current state

Production currently has one Hostinger VPS running the control plane,
commercial service, browser gateway, public SSH broker, and monitors. The
control, commercial and gateway services use the bounded `coresome-postgres`
container on that VPS. Agents are outbound and retain local claims while
disconnected, which prevents mining
from being restarted on claimed GPUs during an outage. That is crash
containment, not high availability.

This is an explicit single point of failure:

- loss of the VPS stops new scheduling, account login, support and browser
  entry;
- a single PostgreSQL instance and scheduler authority are intentionally used
  to prevent split brain;
- Rig 2 monitors the VPS externally and stores the encrypted backup, and Rig 4
  now stores a second ciphertext copy, so backup loss is reduced but service
  continuity is unchanged;
- a customer's local encrypted workspace remains on its original rig; a rig
  SSD failure still loses that local filesystem.

No HA claim is made.

## Recommended production architecture

### Data plane

Run PostgreSQL as a dedicated service in a separate failure domain from the
stateless Coresome application processes:

1. primary PostgreSQL 17 with TLS and encrypted disk;
2. synchronous standby in a second independent failure domain;
3. asynchronous PITR/WAL archive to encrypted off-site storage;
4. Patroni + three-member etcd quorum (or a provider-managed HA PostgreSQL
   endpoint) for leader election and fencing;
5. one logical database per service (`coresome_control`,
   `coresome_commercial`, `coresome_gateway`) with separate owner/application
   roles and no cross-service superuser credentials.

The scheduler retains a database advisory lock/leader lease plus command
fencing epochs. Two controllers must never accept scheduling writes for the
same fleet. The transport may use a private Tailscale/overlay or dedicated
private network; PostgreSQL must not be exposed on a public interface.

### Application plane

- At least two stateless control-plane, commercial, gateway, and monitor
  instances in different failure domains;
- a private load balancer or equivalent health-checked service discovery;
- shared PostgreSQL and replicated encrypted session/state storage;
- a dedicated authenticated data gateway for large models/datasets instead
  of making the one-vCPU control VPS the public bulk-transfer bottleneck;
- external notification and dead-man monitoring outside both application
  failure domains.

The VPS remains a control-management node until replacement capacity is
purchased. Coresome's public website and API must continue to work without
touching `zle-prod`.

## Minimum resources and estimated cost

The current deployment is 1 vCPU / ~4 GiB RAM. A practical first HA footprint
needs roughly:

| Role | Minimum per node | Nodes | Notes |
|---|---:|---:|---|
| PostgreSQL/Patroni + etcd | 2 vCPU, 8 GiB RAM, 100 GiB NVMe | 3 | Quorum, synchronous replica and independent failure domains |
| Stateless Coresome API/gateway | 2 vCPU, 8 GiB RAM, 80 GiB NVMe | 2 | Health-checked private ingress; can start with the existing VPS plus one new node |
| External monitoring/alerting | 1 vCPU, 2-4 GiB RAM, 40 GiB NVMe | 1 | Must be outside the application VPS |
| Encrypted backup/PITR target | Object/block storage | — | Separate credentials and retention |

Using Hostinger's public KVM tiers as a planning reference (KVM 2: 2 vCPU,
8 GiB RAM, 100 GiB NVMe, list price referenced around $13.99/month in the
March 2026 European comparison; KVM 4 around $25.99/month), three database
quorum nodes plus one additional 2-vCPU application node and one monitor node
would be approximately **$70-$100 per month**, before storage/bandwidth overage
and before the status of the existing VPS. Managed HA PostgreSQL or a provider
with true independent regions may cost more. These are estimates only; no
infrastructure was purchased.

Source: [Hostinger European VPS pricing comparison](https://www.hostinger.com/tutorials/best-european-vps-hosting-providers/).

## Failure scenarios

| Failure | Current behavior | Proposed HA behavior |
|---|---|---|
| Control process crash | systemd restart; agents retry; local claims remain fenced | One of two stateless instances takes traffic; leader lock prevents duplicate scheduling |
| VPS loss | API unavailable; external monitor detects; callback after restore | Load balancer removes failed instance; Postgres leader/standby and second app node continue |
| PostgreSQL/VPS loss | Coresome API and database unavailable; local claims remain fenced | Patroni promotes a synchronized replica; agents continue with fenced commands |
| Agent/rig loss | Host goes OFFLINE; its local claims stop being advertised | Same; no automatic release of uncertain GPU claims |
| Rig SSD loss | Local workspace lost | No full recovery for local-only workspace; disclosed product limitation |
| Backup host loss | Rig 4 still has ciphertext; restore requires verified key path | Off-site PITR/WAL and periodic restore drills |
| Tailscale/network control outage | Outbound agents reconnect when transport returns; public ingress may fail | Separate private ingress and independent monitoring; still an external dependency |

## Cutover and rollback

1. Complete the PostgreSQL migration rehearsal and run the application
   adapter/regression suite against a staging cluster.
2. Quiesce the old controller, take a final SQLite snapshot, record release,
   claims, quotas, balances and billing checkpoints, and verify no second
   scheduler accepts writes.
3. Load the final snapshot under a transaction; validate row counts, foreign
   keys, pricing snapshots, balances, allocations and active state.
4. Start PostgreSQL-backed controller with agents still disconnected; verify
   health and read-only API parity.
5. Move agents sequentially, confirming heartbeat, local claims and miner
   preservation after each host.
6. Keep the SQLite snapshot and previous immutable release available. Rollback
   stops the new controller first, restores the snapshot, starts the previous
   release, and moves agents back only after an explicit fence check.

Current status: the single-VPS PostgreSQL 17 cutover, bounded resource limits,
encrypted backup/restore drill and fleet regression are complete and live
verified. PostgreSQL shares the VPS failure domain with Coresome and
`zecelaexamene.ro`. The owner has explicitly deferred a separate HA VPS at this
stage. Real replication, WAL/PITR, automatic failover and independent
failure-domain testing are still required before claiming HA.
