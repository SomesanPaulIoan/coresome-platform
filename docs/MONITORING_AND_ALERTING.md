# Monitoring and Alerting

## Architecture

Coresome uses lightweight standard-library collectors on the service host and GPU hosts, plus an external monitor on a separate GPU host. The monitoring plane is intentionally small because the primary service host has one vCPU and also runs unrelated production software.

The model records intervals, detects bounded conditions and alerts from outside the primary failure domain. It does not store business records; PostgreSQL remains authoritative for scheduling, usage, payments and invoices.

~~~mermaid
flowchart LR
    gpu["GPU host telemetry"] --> scheduler["Scheduler telemetry store"]
    platform["Service-host collector"] --> scheduler
    providers["Payment, invoice, email and DB health"] --> scheduler
    monitor["External monitor"] -->|"checks"| edge["Public endpoints"]
    monitor -->|"mTLS"| scheduler
    monitor --> mail["Operational email"]
    scheduler --> mail
~~~

## GPU telemetry

GPU hosts report:

- stable UUID, model, driver and agent version;
- temperature, power draw/limit, VRAM, clocks, utilization and quality status;
- PCIe generation/width, NUMA and IOMMU context;
- Xid events and GPU health diagnostics;
- miner unit/container state, accepted work and hashrate;
- allocation state and local claims;
- encrypted workspace and storage use.

Heartbeat loss marks a host offline. Missing GPU inventory or uncertain local claims quarantines affected UUIDs instead of advertising them. GPU utilization is presented as live only when independent evidence is consistent; otherwise it is marked unavailable.

## Platform telemetry

The collectors record:

- CPU, memory, filesystem and network pressure;
- scheduler latency and host/agent status;
- installed, qualified, mining, reserved, rented and unhealthy GPUs;
- active and stopped instances;
- physical, reserved, actual and uncommitted storage;
- PostgreSQL health, connections and capacity;
- backup age, checksum and restore verification;
- webhook, payment-order, ledger, invoice and email queue state;
- public website, documentation, public SSH and protected-service health;
- TLS certificate lifetime.

Measurements are bounded and sanitized. Credentials and customer content are excluded.

## External monitoring

The external monitor runs outside the primary service-host failure domain. It verifies:

- public HTTPS and API availability;
- the public documentation routes and sitemap;
- public SSH protocol and stable host-key identity;
- authenticated scheduler/agent health where configured;
- backup presence, age and checksum;
- time remaining on public certificates;
- protected co-hosted service health without changing it.

Its state is cached locally so an outage of the primary host does not eliminate the ability to detect and report that outage.

## Alert lifecycle

Operational alerts use a server-side email engine.

- Incidents are deduplicated by condition and subject.
- Minimum duration avoids one-sample noise.
- Retries use bounded backoff and surface exhausted delivery.
- Unresolved incidents receive reminders.
- Recovery emits a resolved event.
- Maintenance windows can suppress expected events.
- Missing credentials report an unready state rather than false delivery success.
- Every message identifies severity, category, affected resource, UTC time, measured evidence and operator action.

Email delivery to the configured operational recipient has been live-tested. The Purelymail credential used for alerting is separate from customer billing/contact identities and remains outside Git.

## Founder business notifications

Founder notifications use a separate durable business-event ledger in the
commercial PostgreSQL database. Events are generated from authoritative
application transactions and the verified Revolut webhook path. Successful
payment notifications are never generated from a browser return.

Messages use `alerts@coresome.eu` and default to
`paul.somesan02@gmail.com`. Because the alert credential stays on Rig 2, the
commercial service renders the bounded message and submits it over its narrow
authenticated control-plane channel. The existing Rig 2 external monitor claims
it, sends it through the local Purelymail identity, and returns the acceptance
outcome. Delivery failures are retried or classified without rolling back the
payment, credit or lifecycle transaction that produced the event.

The digest reports cash receipts, purchased credits, consumed credits,
promotional credit and administrative adjustments as separate categories.
Promotional credit is never counted as cash revenue. Configuration, delivery
history, template previews, labelled tests and audited manual retries are under
**Administration → Security & alerts → Founder notifications**.

## Administration

The private Security & Alerts view exposes:

- notification channel and test delivery;
- alert categories, severity and thresholds;
- deduplication, grouping and reminders;
- maintenance windows;
- recent incidents and delivery outcomes;
- independent founder notification settings, history, template previews and the Founding Beta summary;
- administrator MFA enrollment and recovery handling.

Actions require an administrator role and are audited. Customer sessions cannot read or modify operational alert settings.

## Coverage

| Condition | Detection |
| --- | --- |
| Host or agent unavailable | Heartbeat and external controller check |
| GPU failure, temperature, power or Xid | GPU telemetry and exact-UUID history |
| Mining failure | Per-GPU unit/container state and accepted-work checks |
| Scheduler inconsistency | Local claims, fences, claims and reconciliation state |
| Storage exhaustion | Physical, reserved and actual capacity |
| PostgreSQL failure or pressure | Health, connection and capacity checks |
| Backup failure | Archive/checksum, age and restore-drill result |
| Payment or invoice failure | Provider callback, order, ledger, invoice and queue health |
| Public service or certificate failure | External HTTPS, SSH and TLS checks |
| Suspicious authentication or application failure | Rate-limit and audit signals |

## Current limitations

- The collector does not provide long-term time-series storage, query language or rich dashboards.
- The external monitor is the only independent watcher.
- Email delivery is verified, but there is no independent pager, dead-man service or secondary on-call rotation.
- A loss of the external monitor host can create a monitoring blind spot.
- Monitoring does not replace independent security review or automatic failover.

Before broader scale, a second monitoring failure domain and a maintained time-series/alert platform outside the primary service host should be qualified.

## Evidence

- [PHASE_14_FINAL_PRODUCTION_ACCEPTANCE.md](PHASE_14_FINAL_PRODUCTION_ACCEPTANCE.md)
- [FOUNDER_NOTIFICATIONS_REPORT.md](FOUNDER_NOTIFICATIONS_REPORT.md)
- [EMAIL_ALERTING.md](EMAIL_ALERTING.md)
- [EXTERNAL_MONITORING.md](EXTERNAL_MONITORING.md)
- [INCIDENT_RESPONSE_RUNBOOK.md](INCIDENT_RESPONSE_RUNBOOK.md)
- [evidence/phase14](evidence/phase14/)
