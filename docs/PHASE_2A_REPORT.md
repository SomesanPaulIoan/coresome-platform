# Coresome.ai Phase 2A Report

Date: 2026-12-17 UTC

## Executive result

The control plane was migrated from Rig 2 to the existing Hostinger VPS while
`zecelaexamene.ro` remained online and untouched. Coresome runs as an
independent, resource-limited systemd service with loopback listeners, mTLS
agent ingress through Tailscale, encrypted offsite backups, monitoring, and
replay-protected/rotatable authentication.

The live functional migration passed:

- 4/4 rigs online and enrolled with agent `0.2.2`;
- 20/20 GPUs represented and mining in independent containers;
- 19/20 GPUs commercially qualified; Rig 2 GPU 81 remains quarantined;
- 0 active instances, claims, customer containers, or LUKS mappings at the
  final snapshot;
- single-GPU, four-GPU, and two concurrent two-customer lifecycles passed;
- controller outage recovery preserved the running workload;
- 47 automated tests passed, including the 1,000-request concurrency suite.

Phase 2A is **not approved for public customer access**. Production-grade
GPU security isolation was not achieved. The gVisor/nvproxy canary exposed all
four host GPUs to a container requesting one exact UUID. Public launch remains
blocked until exact per-GPU isolation and the remaining security gates are
implemented and independently tested.

## Production VPS protection

The VPS hosts the independent `zle-prod` Compose project:

- `zle-prod-app-1`;
- `zle-prod-postgres-1`;
- `zle-prod-caddy-1`.

All three containers retained approximately two months of uninterrupted
uptime. No production database, application file, environment file,
certificate, Docker volume/network, reverse-proxy route, DNS record, global
firewall rule, or CloudGaming legacy service was modified or removed.

Baseline and final observations:

| Metric | Phase 2A baseline | Final |
| --- | ---: | ---: |
| `zecelaexamene.ro` HTTP | 200 | 200 |
| observed response time | ~0.10-0.52 s | ~0.09-0.13 s in final samples |
| certificate validity | through Feb. 2027 | unchanged |
| VPS CPU | 1 EPYC vCPU | unchanged |
| RAM available | ~2.35 GiB | ~2.40 GiB |
| root filesystem available | 31.392 GB | 31.385 GB |
| production containers | 3, up 2 months | same 3, up 2 months |

The VPS remained at about 0.1-0.2 one-minute load during final observations.
Coresome is limited to 45% CPU and 768 MiB hard RAM. Monitoring itself is
limited to 10% CPU and 128 MiB.

An encrypted 349 MiB baseline archive was made before mutation. It contains
the production configuration and VPS metadata, is stored on Rig 2, and passed
an integrity test.

## Control-plane migration

### Technology decision

SQLite WAL remains the authoritative Phase 2A database. The VPS has one vCPU,
3.8 GiB RAM, and one scheduler. PostgreSQL would reduce production headroom
without creating high availability. Migration to PostgreSQL remains mandatory
before commercial billing or a second concurrent controller.

The transaction semantics, exact GPU claims, unique allocation ports,
idempotency keys, fence tokens, usage intervals, and agent reconciliation
remain unchanged.

### Deployment

| Item | Result |
| --- | --- |
| service | `coresome-control-plane.service` on VPS |
| user | unprivileged `coresome` |
| agent loopback | `127.0.0.2:29443` |
| admin loopback | `127.0.0.2:29444` |
| tailnet ingress | `100.119.169.43:9443` via Tailscale Serve |
| database | `/var/lib/coresome/control.db` |
| code | immutable releases under `/opt/coresome/releases` |
| service limits | 45% CPU, 768 MiB hard, 128 tasks |

Exactly one scheduler was maintained. Rig 2 was stopped before the final
snapshot was taken, the VPS controller was started, and agents were moved
sequentially. Rig 2's controller is stopped.

The existing agents and CA chain were preserved. A new VPS server certificate
was issued from the existing CA and a new 256-bit admin token was generated.

### Tailscale discovery

The VPS Tailscale daemon uses userspace networking. Testing discovered that a
service bound to `127.0.0.1` was reachable from tailnet peers on the same
port. Binding Coresome to `127.0.0.2` eliminated that implicit exposure.

Verified final state:

- direct tailnet access to 29443 and 29444: closed;
- public access to 29443/29444/9443: closed;
- unauthenticated mTLS agent endpoint: HTTP 401;
- authenticated agent endpoint: HTTP 204;
- admin API through tailnet: unreachable;
- admin API through local loopback: healthy.

No Tailscale ACL, new VPN, DNS name, public certificate, or reverse-proxy
change was introduced.

## Authentication, replay, and rotation

Migration 005 adds per-host request nonces and bounded certificate overlap.
Every agent POST now carries a unique 128-bit hex nonce and Unix timestamp.
Replay enforcement was enabled only after all four agents reached version
`0.2.0`; a request without replay headers returns HTTP 400.

All four agents completed a live certificate rotation:

- old credentials remain valid only until their overlap deadline;
- the new certificate must pass an authenticated ping;
- failure restores the previous key/certificate;
- Docker and mining are not restarted by rotation;
- quarterly rotation timers are installed;
- `revoke-host-certificate` removes current and overlap credentials and fences
  the host in `MAINTENANCE`.

Replay tests, rotation overlap, and final revocation are covered by automated
tests.

## GPU and mining continuity

Final live inventory:

| Rig | GPUs | Mining | Qualified | Hashrate (T/s) | Power (W) | Max temp |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Rig 1 | 4 | 4 | 4 | 867.96 | 1,275.31 | 77 C |
| Rig 2 | 5 | 5 | 4 | 1,488.00 | 1,536.45 | 70 C |
| Rig 3 | 6 | 6 | 6 | 1,362.32 | 1,798.97 | 81 C |
| Rig 4 | 5 | 5 | 5 | 1,161.04 | 1,600.02 | 75 C |
| **Total** | **20** | **20** | **19** | **4,879.32** | **6,210.75** | **81 C** |

The cumulative accepted-share counter was 2,897, with no GPU lacking accepted
shares. Total hashrate is within 0.19% of the Phase 1 final 4,888.66 T/s.

Rig 2 GPU 81 remains excluded from commercial assignment. During the 4-GPU
allocation its Pearl container ID `7339f8fef70c` and start time were
unchanged, while the four qualified GPUs were stopped and later restarted
independently.

## Distributed storage and workload validation

No NAS, shared storage, or fixed per-GPU partition was introduced. Instance
storage remains local LUKS2/ext4 with a hard filesystem quota. CPU, RAM, and
storage are reserved atomically with the GPU UUIDs and SSH port.

Final cleanup verified:

- 0 customer containers;
- 0 `coresome-*` device-mapper mappings;
- 0 active GPU claims;
- 20 Pearl containers restored.

The single-GPU test wrote `/workspace/phase2a-restart-marker`, survived an API
stop/start, and was removed on permanent termination.

## Tenant network isolation

The workload manager now enforces two scoped iptables chains:

- `CORESOME-EGRESS` for forwarded traffic;
- `CORESOME-HOST-INPUT` for container-to-host traffic.

New Internet traffic is limited to TCP/UDP 53, 80, and 443. Private,
loopback, CGNAT/Tailscale, link-local, multicast, and host-local destinations
are denied. Established replies to published SSH are explicitly allowed.

Adversarial results from CPU-only and provisioned containers:

| Test | Result |
| --- | --- |
| Internet HTTPS/DNS | allowed |
| Rig Tailscale address | blocked |
| Rig LAN address | blocked |
| Docker gateway | blocked |
| VPS public address | blocked |
| metadata endpoint | blocked |
| another customer container | blocked |
| TCP 22/23/25 to Internet | rejected |
| Docker socket/host data | absent |
| cross-workspace file | absent |

The rules match only `coresome-inst0` and do not replace global firewall
rules. Pre-change rules were saved on each rig.

## Live lifecycle measurements

| Test | Result |
| --- | --- |
| single GPU provisioning | `READY`; exact one UUID; SSH/CUDA passed |
| single stop/start | `/workspace` preserved |
| single termination | mining restored automatically |
| single GPU mining stop | 16.87 s |
| single cached provision | 8.17 s |
| single mining recovery | 15.72 s |
| 4-GPU preparation | 20.74 s |
| 4-GPU cached provision | 9.00 s |
| two concurrent 2-GPU customers | both `READY` on Rig 3 |
| exact reserved-UUID retry | HTTP 409, existing instance unchanged |
| concurrent termination | both cleaned/storage released |
| controller outage | container and SSH stayed available |
| recovery | 4 hosts and instance returned without manual repair |

The first provisioning attempt failed without billing because customer-to-host
responses were blocked. The host-input chain now permits established replies.
The heartbeat threshold was raised from 30 to 120 seconds so LUKS formatting
could not falsely mark a provisioning host offline.

## gVisor/nvproxy decision

gVisor `release-20261214.0` was checksum-verified. It supports the installed
NVIDIA driver versions and ran a CUDA PyTorch matmul on an RTX 4090.

The required isolation canary failed on RTX 4080 SUPER: requesting one exact
UUID still exposed all four Rig 1 GPUs to CUDA (`NVIDIA_VISIBLE_DEVICES=void`).
The test was stopped and never repeated on RTX 5080. The experimental runtime
registration and binaries were removed without restarting Docker; `runc`
remained default and mining stayed active.

This is a production launch blocker. Details and the VM-based public runtime
design are in `TENANT_ISOLATION.md` and `RUNTIME_BENCHMARKS.md`.

## Monitoring and backup

The VPS monitor checks every minute:

- CPU load, available RAM, disk, and network rate;
- controller/admin health and latency;
- four hosts, 20 GPUs, mining and health state;
- SQLite `quick_check`, nonce table, size, and WAL;
- security/warning event count;
- backup age, integrity, and restore-drill result;
- `zecelaexamene.ro` HTTP availability and latency.

The offsite backup timer runs daily. Every run decrypts and live-starts the
restored database/config in an isolated temporary directory before success.
The final drill passed with four hosts, 20 GPUs, zero claims, healthy admin
API, and SQLite integrity `ok`.

## Repository changes

Implementation commits pushed from baseline `72cdea9`:

- `6fd9c79`: isolated VPS deployment scripts/systemd unit;
- `566d7ad`: reversible agent endpoint migration;
- `d00805c`: Tailscale userspace loopback isolation;
- `b7d9f96`: replay protection and certificate rotation;
- `c545530`: `0.2.0` release;
- `1021e52`: PKI signing sandbox exception;
- `f12d72d`: encrypted offsite backup and restore drill;
- `1c1c615`: VPS/fleet monitor;
- `6e2b5e9`: database health through loopback admin API;
- `4263a20`: customer egress policy;
- `d48aaa6`: repeatable rig policy configuration;
- `c088bb7`: established ingress replies;
- `09b55e0`: backup status publication.

The final documentation commit follows these implementation commits.

## Remaining issues and launch gates

1. Public workload isolation is not qualified. Ordinary Docker remains for
   trusted internal tests; nvproxy is disabled for scheduling. A VM/microVM
   runtime with exact GPU and management-network isolation is required before
   public access.
2. A dedicated non-mining test host is required to validate RTX 4080 SUPER,
   RTX 4090, RTX 5080 compatibility without exposing active mining GPUs.
3. PostgreSQL migration and transaction equivalence are required before
   billing, multiple controllers, or high availability.
4. Public abuse protection needs a controlled egress proxy with destination,
   DNS, bandwidth, connection, malware, and rate policies.
5. Public SSH/browser ingress, gateway authentication, and per-rig transfer
   paths are designed but not enabled.
6. Uncached image provisioning latency, registry authentication, image
   signing, vulnerability scanning, and admission policy remain pending.
7. The backup encryption key has no second offline escrow copy; both backup
   data and key reside on Rig 2.
8. The VPS is a single small failure domain with no scheduler HA. Monitoring
   alerts are currently journal/timer based and should be forwarded to an
   external alert channel.
9. Legacy CloudGaming files/services on the VPS were inventoried but preserved
   because the task prioritizes production safety and proof of ownership is
   still required before removal.
10. Rig 2's planned kernel `6.8.0-155-generic` boot remains controlled by the
    Phase 1 recovery procedure and was not rebooted during Phase 2A.

No DNS, public TLS, payment integration, commercial frontend, or public
customer onboarding was implemented.
