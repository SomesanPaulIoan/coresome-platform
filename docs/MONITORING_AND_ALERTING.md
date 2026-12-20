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
- `zecelaexamene.ro` HTTP status and served TLS certificate age;
- presence, age, checksum and successful restore drill of the latest encrypted
  backup.

The Rig 4 encrypted backup replica provides an additional survivable copy.
The external monitor does not rely on the VPS monitor being healthy.

## Alert routing and lifecycle

`scripts/phase2a2/external-monitor.py` supports a backward-compatible single
webhook and a multi-channel `channels` configuration (`webhook` or
`telegram`). Channel credentials are read from root-only files at runtime and
never appear in logs, state, reports, or Git.

Implemented behavior:

- a firing event is sent once per incident, not every minute;
- a failed delivery/channel is retried without marking the incident notified;
- an unresolved incident gets a reminder after six hours;
- a recovery event is sent when the check returns healthy;
- events include severity, source, timestamp and fingerprint, are appended to
  `/var/lib/coresome-alerts/alerts.jsonl` mode `0600`, and are pruned from the
  active state only after successful delivery;
- missing/invalid routing configuration is reported as `notification.ready=false`
  rather than silently claiming paging works.

Configuration template: `config/alerting.example.json`. Install the chosen
file at `/etc/coresome-alerting/webhook.json` mode `0600` and put referenced
tokens in mode `0600` root-only files. The owner must provide the actual
webhook/Telegram destination; no synthetic recipient was contacted.

## Current alert coverage

| Required category | Source/check |
|---|---|
| Host offline | Control overview host status; VPS monitor `host_offline` |
| GPU unhealthy / temperature / Xid / driver error | Agent telemetry and controlled health status; `gpu_unhealthy` |
| Mining failure | Per-GPU miner telemetry/state and maintenance reconciliation |
| Customer instance failure | Instance status/events and reconciler error paths |
| Scheduler inconsistency / orphaned claim | Heartbeat reconciliation, local-claim quarantine and system events |
| Storage capacity exhaustion | Host storage accounting, VPS disk/memory thresholds |
| Database failure | VPS integrity/availability checks and controller 5xx audit |
| Backup failure | External checksum/age check and monitor backup age |
| Public website outage | External and VPS HTTP/TLS checks |
| SSH gateway outage | Public SSH health/systemd checks and external controller/site checks |
| Certificate expiry | Served TLS certificate check with 14-day threshold |
| Suspicious authentication | Login rate limits/audit events; public SSH auth failure limits |
| Resource saturation | Host/GPU CPU, RAM, storage, power, network and connection limits |

## Known gaps

- No external notification destination is configured, so owner paging is not
  complete.
- The lightweight collectors do not provide long-term time-series storage or
  graph dashboards. Add an external Prometheus/Alertmanager or equivalent
  service on monitoring infrastructure independent of the VPS before a large
  commercial launch.
- Rig 2 is the sole active external watcher; a second independent watcher and
  external heartbeat/dead-man alert should be added with the HA deployment.
