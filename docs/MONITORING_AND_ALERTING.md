# Monitoring and Alerting

## Why lightweight collectors

The production control VPS has one vCPU and is deliberately kept within a
small CPU/memory quota so `zecelaexamene.ro` retains headroom. A full
Prometheus/Grafana/Alertmanager stack on that same VPS would consume capacity
and still share its failure domain. Phase 4 therefore uses the maintained
Python/standard-library monitors already operated on the VPS and an independent
Rig 2 external monitor. The architecture and output formats are suitable for
later forwarding to Prometheus or an external time-series service without
turning the VPS into the monitoring authority.

## Metric collection

### GPU and rig telemetry

Each rig runs `coresome-gpu-monitor.timer` every 15 seconds and includes
nvidia-smi and kernel-Xid observations in agent heartbeats:

- NVIDIA UUID, model, driver version, temperature, power draw/limit, VRAM
  total/used, validated/reported utilization quality, performance state, SM
  and memory clocks;
- PCIe current/max generation and width, topology/NUMA/IOMMU ancestry;
- Xid events, Remapped Rows health, mining unit state, accepted/rejected
  shares and hashrate;
- allocation state, exact tenant ownership, encrypted workspace and LUKS
  usage where applicable.

The control plane stores telemetry/history and renders GPU state events and
health history in Operations. Agent heartbeat loss marks the host OFFLINE;
missing GPUs are quarantined rather than advertised.

### VPS and platform telemetry

`coresome-monitor.timer` runs every minute and writes
`/var/lib/coresome/monitoring/latest.json` (atomic, mode `0600`) with:

- VPS load, memory total/available, filesystem total/available and network
  receive/transmit rates;
- controller latency, host online/total, GPU total/mining/unhealthy and recent
  warning events;
- active instances, stopped workspaces, reserved and remaining allocatable
  storage, model-cache occupancy, total GPU power and hashrate;
- SQLite integrity and file sizes;
- encrypted backup age, integrity and restore-drill result;
- `zecelaexamene.ro` HTTP status, latency, response bytes and served TLS
  certificate days remaining;
- failure list for host offline, empty GPU inventory, unhealthy GPU,
  controller/database/backup failure, disk/memory pressure, site outage or
  certificate expiry (<14 days).

The live run on 2026-12-20 reported 4/4 hosts online, 20 GPUs, HTTP 200 and
56.43 days of certificate validity with no failures in the final snapshot.

### External monitoring

Rig 2 is outside the VPS failure domain and runs
`coresome-external-monitor.timer` every minute. It checks:

- VPS agent mTLS ping with the host certificate and replay headers;
- Coresome public HTTPS page content and certificate validity;
- the public commercial API contract;
- the public SSH protocol and exact Ed25519 host-key fingerprint;
- `zecelaexamene.ro` HTTP status and served TLS certificate validity;
- presence, age and streaming SHA-256 verification of the latest encrypted
  backup.

The Rig 4 encrypted backup replica provides an additional survivable copy.
The external monitor does not rely on the VPS monitor being healthy. It also
exchanges bounded fleet context and test-message requests with the control
plane over its existing mTLS agent identity and caches the last validated
settings locally for complete-VPS-outage notification.

## Alert routing and lifecycle

`scripts/phase2a2/external-monitor.py` uses the shared Coresome email engine
from `coresome/alerting.py`. Email to `paul.somesan02@gmail.com` is the primary
notification channel; Telegram is not a production dependency. Phase 5.1
installed the dedicated `alerts@coresome.eu` Purelymail credential in
root-only `/etc/coresome-alerting` files outside Git. SMTP authentication is
verified, but Purelymail currently rejects outbound sends with its documented
`503 5.3.2` domain-not-saved error; the monitor reports `configured=true` and
`ready=false` until the owner clicks Save in the Purelymail domain console.
Credentials never appear in logs, state, API output, reports or email bodies.

Implemented behavior:

- 35 categories cover hardware/fleet, customer workloads, platform operations
  and backup/security events;
- minimum durations prevent one-sample transient email;
- incidents are deduplicated by category/subject/condition and grouped inside
  the configured window;
- firing and reminder retries use bounded backoff and remain visible in
  delivery health when exhausted;
- unresolved incidents receive configurable reminders (default six hours);
- healthy recovery emits a separate `RESOLVED` notification;
- discrete provisioning failures notify once without a false recovery;
- maintenance windows suppress expected events;
- missing SMTP credentials are reported as `credentials_pending`, never as
  successful delivery;
- every message includes severity, category, affected host/service/GPU,
  Europe/Bucharest and UTC timestamps, duration, measurements, explanation,
  operator action, incident reference and the private administration link.

The administration **Security & alerts** tab exposes the recipient, category
enablement/severity/minimum duration, thresholds, grouping, reminders,
maintenance windows, delivery health, test requests, recent alerts and local
QR-code TOTP enrollment. A server-side versioned settings record is mirrored
to the control plane; customer sessions cannot read or modify it.

Detailed configuration, Phase 5 credential handoff and validation evidence
are in [`EMAIL_ALERTING.md`](EMAIL_ALERTING.md) and
[`EXTERNAL_MONITORING.md`](EXTERNAL_MONITORING.md).

## Current alert coverage

| Required category | Source/check |
|---|---|
| Host offline | Authoritative host status plus independent mTLS controller check |
| GPU unhealthy / temperature / Xid / quarantine | Agent telemetry and exact-UUID observations |
| Mining failure | Per-GPU miner state and maintenance reconciliation |
| Customer instance failure | Recent failed provisioning (one-shot) and interrupted state |
| Scheduler inconsistency / orphaned claim | Local-claim quarantine, reconciliation and host state |
| Storage capacity exhaustion | Host physical bytes and configured critical threshold |
| Database failure | Controller/database integrity checks and service failures |
| Backup failure | Streaming SHA-256, archive age and restore-drill status |
| Public website outage | External Coresome HTML and `zecelaexamene.ro` checks |
| SSH gateway outage | Exact public SSH key/protocol check |
| Certificate expiry | Lifetime-aware TLS threshold (14 days or 20% for short-lived IP certs) |
| Suspicious authentication | Login rate limits/audit events; public SSH auth failure limits |
| Resource saturation | Host/GPU CPU, RAM, storage, power, network and connection limits |

## Known gaps

- Email integration, templates, deduplication, retry, recovery and admin
  settings are complete and deployed. Credentials are installed and SMTP/IMAP
  authentication succeeds, but real owner delivery remains blocked by the
  Purelymail domain-not-saved 503 error until the owner completes the portal
  **Save** step and a controlled message is confirmed.
- The lightweight collectors do not provide long-term time-series storage or
  graph dashboards. Add an external Prometheus/Alertmanager or equivalent
  service on monitoring infrastructure independent of the VPS before a large
  commercial launch.
- Rig 2 is the sole active external watcher; a second independent watcher and
  external heartbeat/dead-man alert should be added with the HA deployment.
