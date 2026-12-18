# Coresome.ai Phase 2B Report

Date: 2026-12-17 UTC

> **Phase 2B.1 supersession:** This report records the initial Phase 2B
> baseline. Phase 2B.1 later repaired interactive SSH with runtime profile
> `v3`, replaced customer CPU/RAM selection and per-resource pricing with the
> standard GPU package and additional-SSD model, changed stopped-instance
> billing, and reduced advertised capacity to guaranteed standard-package
> capacity. Where this historical report differs, see
> [`PHASE_2B_1_REPORT.md`](PHASE_2B_1_REPORT.md).

## Executive result

Phase 2B delivered and deployed the first complete customer-facing Coresome
platform against the existing production scheduler and four GPU rigs.

The deployed product is available only through the private Tailscale path:

```text
Website:     http://100.119.169.43:8443
Dashboard:   http://100.119.169.43:8443/dashboard
Admin:       http://100.119.169.43:8443/admin
```

The VPS public address does not expose port 8443 or either original Coresome
loopback port. No `coresome.ai` DNS, public certificate, public reverse proxy,
or Caddy configuration was changed.

Delivered:

- premium dark-first marketing website with optional light mode;
- live scheduler-backed GPU marketplace and configurable pricing;
- invitation-only accounts, approval/suspension, secure sessions, CSRF, login
  rate limiting, security events, and SSH public-key management;
- real scheduler-backed instance wizard with same-host GPU quantities,
  template qualification, CPU/RAM/SSD fair-share limits, and server-owned
  prices;
- real deploy, SSH/SCP/SFTP details, monitoring, stop, start, restart, and
  permanent termination;
- live GPU utilization/used-VRAM telemetry rolled out to all four agents
  without changing Pearl container IDs;
- local encrypted workspace lifecycle, hard quotas, data preservation across
  stop/restart, and key/file destruction on termination;
- simulated credit, test top-ups, usage history, cost estimates, transaction
  history, and balance-exhaustion stop;
- separate protected administration interface;
- isolated commercial service, SQLite database, user, token, release,
  systemd sandbox, listener, and Tailscale mapping;
- repeatable live browser end-to-end suite;
- 61 passing automated backend tests and successful TypeScript/Vite build.

Public availability remains disabled. The existing commercial launch blockers
remain active.

## Architecture delivered

### Infrastructure authority

The existing controller remains the only scheduler:

- `/opt/coresome/current`;
- `/etc/coresome/config.json`;
- `/var/lib/coresome/control.db`;
- `127.0.0.2:29444` loopback-only internal API;
- `127.0.0.2:29443` mTLS agent API.

Migration `006_gpu_telemetry` adds nullable used-VRAM and GPU utilization
columns. Existing scheduling, claims, ports, fences, idempotency, lifecycle,
mining isolation, and storage code were not replaced.

### Commercial service

`coresome-commercial.service` runs as user `coresome-commercial`:

- `/opt/coresome-commercial/current`;
- `/etc/coresome-commercial/config.json`;
- `/var/lib/coresome-commercial/commercial.db`;
- listener `127.0.0.3:29480`;
- 20% CPU quota and 256 MiB hard memory limit;
- no capabilities, Docker socket, device access, host filesystem, private CA
  key, or full admin token.

The service reads a distinct commercial-scoped controller token. The controller
limits that token to:

- overview and operations status;
- instance detail/metrics/logs/usage;
- create customer-owned compute allocation;
- stop/start/terminate.

Enrollment, host configuration, agent updates, certificate revocation, and
unrestricted admin routes reject the scoped token.

### Tailscale exposure

Userspace Tailscale Serve contains exactly:

```text
TCP 9443 -> 127.0.0.2:29443  existing mTLS agent API
TCP 8443 -> 127.0.0.3:29480  commercial web application
```

No Web or Funnel configuration exists. The public VPS address check returned
port closed for 8443. The customer origin is HTTP inside encrypted private
Tailscale transport; future public TLS changes configuration only.

## Customer workflow delivered

### Marketing and discovery

Public pages:

- landing;
- GPU marketplace;
- pricing;
- documentation;
- about;
- FAQ;
- contact/support;
- service status;
- privacy placeholder;
- terms placeholder.

Legal pages are visibly marked draft/pending review. No fake testimonials,
customer counts, uptime, or unsupported security claims are present.

The marketplace distinguishes:

- hardware-qualified;
- currently available;
- reserved/rented;
- internal-only capacity.

Rig 2 GPU 81 is counted as internal-only and never appears as deployable.

### Accounts and authorization

- invitation-only registration;
- `PENDING`, `APPROVED`, `SUSPENDED`, `REJECTED`;
- separate `customer`/`admin` roles;
- scrypt password hashing;
- hashed, expiring, single-use invitation/reset/verification tokens;
- hashed HttpOnly session tokens;
- double-submit CSRF bound to session;
- five-attempt/15-minute login rate limit and lockout;
- session revocation on logout/reset/suspension;
- per-account SSH public keys and ownership checks;
- `404` for unowned instance/detail/action/telemetry/log requests.

### Deployment

The commercial service selects only fresh scheduler-eligible GPUs for one
host/model offer, passes explicit UUIDs, and lets the existing scheduler claim
GPU, CPU, RAM, storage, and SSH port in one transaction.

Configuration limits are computed from the current scheduler snapshot with the
GPU-proportional fair-share policy. Stale or physically invalid requests fail
before any claim.

Only `internal-qualified` templates are enabled:

- Ubuntu + CUDA;
- PyTorch + CUDA;
- JupyterLab;
- vLLM.

ComfyUI and custom images remain disabled. All current templates explicitly
state that commercial registry digest/signature/SBOM enforcement is still a
launch blocker.

### Lifecycle and monitoring

The interface synchronizes real backend states and controller confirmations.
It does not use synthetic progress timers.

Monitoring shows:

- allocated GPU utilization, used VRAM, temperature, power, and state;
- container CPU, memory, SSD, and network rates;
- bounded logs on demand;
- runtime, estimated cost, events, and lifecycle progress.

GPU data is joined only for UUIDs stored against the authenticated deployment.
No host-wide GPU or mining telemetry is returned to a customer.

## Automated validation

### Backend suite

Command:

```bash
python3 -m unittest -q \
  tests.test_phase1_core \
  tests.test_phase1_concurrency \
  tests.test_commercial_platform
```

Result: **61 tests passed**.

Coverage includes:

- original scheduler concurrency, fencing, recovery, storage, mining, and
  security tests;
- invitation gating and pending-account denial;
- server-side template, resource, and balance validation;
- idempotent duplicate deployments;
- cross-account detail/action/telemetry 404s;
- admin-only actions and confirmation;
- password hashing and login lockout;
- session-token hashing and expiry;
- provision failure behavior;
- authoritative usage and simulated charges;
- stop/restart/terminate transitions;
- balance exhaustion behavior.

### Frontend build

```bash
cd web
npm ci
npm run build
```

Result: TypeScript strict build passed; production bundle includes a 45.43 kB
CSS asset and 270.46 kB JavaScript asset before gzip.

## Mandatory live browser validation

Runner:

```bash
cd web
CORESOME_E2E_URL=http://100.119.169.43:8443 npm run test:live
```

Passwords are supplied through environment variables and never printed. The
runner uses Chrome against the deployed Tailscale URL.

Final result: **all live scenarios passed**.

### Scenario A — single GPU

- customer login through the browser;
- UI simulated test top-up and SSH public-key upload;
- UI selection of one live Rig 2 RTX 4090 offer;
- UI template/resource configuration and deployment;
- real provisioning measured at **27.07 seconds** from accepted request to
  `READY`;
- exact selected Pearl miner stopped; every unrelated Rig 2 mining container
  retained its exact ID;
- SSH connected to the workload container on the private path;
- CUDA and PyTorch matmul succeeded on exactly one device;
- a 50-second GPU workload drove utilization to **100%**, observed
  temperature **59°C**, used VRAM and power in live monitoring;
- authoritative usage opened after `READY`;
- UI usage history showed billable seconds and simulated cost;
- stop closed the compute interval while preserving resources; Phase 2B.1
  standard-package rentals continue GPU and additional-SSD reservation charges
  while stopped (see the supersession report);
- start restored the workload;
- restart performed stop then start and returned to `READY`;
- a file in `/workspace` survived stop/start and restart;
- termination required acknowledgement and exact name;
- usage transaction finalized;
- mining restored on the released GPU.

### Scenario B — four GPUs

- real four-GPU Rig 2 RTX 4090 deployment;
- exact four qualified GPU UUIDs verified inside the container with
  `nvidia-smi` and matched to the control-plane allocation;
- PyTorch executed a matrix computation on all four CUDA devices;
- UI displayed **96.0 GB aggregate VRAM** and the physically-distributed note;
- 16 vCPU, 64 GiB RAM, and 120 GiB encrypted local SSD applied;
- quarantined GPU 81 remained mining with the **same Pearl container ID**
  throughout provisioning, use, and termination;
- first validated run provisioning time: **60.16 seconds**;
- final visual-regression replay provisioning time: **33.05 seconds**;
- permanent termination released all four GPUs and restored 20/20 mining.

### Scenario C — two customers and capacity conflict

- two independently authenticated customer sessions;
- simultaneous requests for overlapping Rig 2 capacity were submitted;
- one received `202` and one received `409`;
- losing account received `404` for:
  - instance detail;
  - metrics;
  - logs;
  - stop;
- browser navigation to the other account's deployment showed no instance
  existence details;
- winning allocation was terminated and resources restored.

### Scenario D — encrypted storage

- single- and four-GPU instances used local LUKS2/ext4 workspaces;
- data written through SSH survived stop/start;
- data survived restart;
- permanent termination removed workload/storage and restored capacity;
- no instance LUKS mapping or backing key remains after cleanup.

### Scenario E — failure and misuse paths

Live-verified:

- zero simulated balance returned `402`;
- invalid `vcpus` returned `400`;
- unavailable template returned `409 TEMPLATE_UNAVAILABLE`;
- excessive fair-share memory returned `409 RESOURCE_LIMIT_CHANGED`;
- two simultaneous duplicate submissions returned the same deployment ID and
  created one deployment;
- cross-account access returned `404`;
- no public 8443 listener existed.

Automated verification additionally covers expired sessions, login lockout,
privilege escalation, provisioning failure, stale fencing, and concurrency.

## Live rollout evidence

### Backup

Before mutation, a fresh encrypted control-plane backup and isolated restore
drill passed:

```json
{
  "active_claims": 0,
  "admin_api": "healthy",
  "backup_integrity": "ok",
  "restored_gpus": 20,
  "restored_hosts": 4,
  "sqlite_integrity": "ok"
}
```

### Agent telemetry rollout

Agent `0.2.6` was deployed sequentially. Pearl container IDs before/after:

| Rig | Before | After | IDs identical |
|---|---:|---:|---|
| Rig 1 | 4 | 4 | yes |
| Rig 2 | 5 | 5 | yes |
| Rig 3 | 6 | 6 | yes |
| Rig 4 | 5 | 5 | yes |

All 20 GPUs subsequently reported GPU utilization and used VRAM.

### Production VPS

Throughout deployment:

- `zecelaexamene.ro` returned HTTP 200;
- `zle-prod-app-1`, `zle-prod-postgres-1`, and `zle-prod-caddy-1` retained
  their multi-month uptime;
- no Docker prune, daemon restart, VPS reboot, Caddy edit, public proxy change,
  global firewall replacement, or DNS/TLS change was performed.

### Final clean state

The final verified state after all live tests:

- 4/4 hosts online at agent `0.2.6`;
- 20/20 GPUs mining;
- 19 commercially qualified GPUs available;
- Rig 2 GPU 81 excluded;
- zero active instances;
- zero rented GPUs;
- zero GPU claims;
- commercial service active on `127.0.0.3:29480`;
- controller active with backup/monitor healthy;
- private port 8443 reachable through Tailscale and closed publicly.

## Screenshots

Screenshots were captured from the live deployment and reviewed at desktop and
390-pixel mobile widths. They are retained outside Git under `screenshots/`:

- `landing-desktop.png`;
- `landing-mobile.png`;
- `gpu-marketplace.png`;
- `gpu-marketplace-mobile.png`;
- `pricing.png`;
- `documentation.png`;
- `about.png`;
- `faq.png`;
- `service-status.png`;
- `privacy-placeholder.png`;
- `terms-placeholder.png`;
- `login.png`;
- `admin-overview.png`;
- `customer-dashboard-empty.png`;
- `billing-simulated.png`;
- `cross-account-denied.png`;
- `scenario-c-concurrent-winner.png`;
- `scenario-a-provisioning.png`;
- `scenario-a-ready.png`;
- `scenario-a-monitoring.png`;
- `billing-usage.png`;
- `scenario-b-four-gpu.png`.

Visual review found and corrected an oversized direct-card heading on instance
and administration details. The corrected frontend was rebuilt, redeployed,
and re-captured.

## Phase 2B.1 follow-up

The deployed Phase 2B.1 release supersedes the initial resource and SSH
behavior:

- runtime profile `v3` restores usable interactive SSH, remote commands, SCP,
  and SFTP without restoring `CAP_AUDIT_WRITE`, and disables all SSH
  forwarding;
- instance readiness requires an authenticated PTY probe rather than a TCP
  listener check;
- every GPU includes 8 vCPU, RAM equal to nominal VRAM, and 20 GiB local SSD;
- additional storage is `$0.03/GiB/720-hour month`, prorated and charged while
  reserved, including stopped;
- one backend pricing engine produces all quotes, snapshots, instance rates,
  and simulated charges;
- live standard-package qualification is 17 rentable GPUs from 19
  hardware-qualified GPUs, with Rig 1 at 3/4 and Rig 3 at 5/6;
- 72 backend tests and the live browser scenarios passed on agent `0.2.7`.

The detailed root cause, measured provisioning, live validation, screenshots,
and current final state are in
[`PHASE_2B_1_REPORT.md`](PHASE_2B_1_REPORT.md).

## Internal accounts

The deployed environment contains:

- one approved owner/admin account;
- two approved test-customer accounts;
- one zero-balance approved account for negative billing tests.

The addresses use the reserved `.test` suffix and are not real mailboxes.
Random passwords are stored only in root-owned mode-`0600` files under:

```text
/root/coresome-phase2b-credentials
```

Access instructions are in `ADMIN_GUIDE.md`. Credentials are not present in
Git, documentation, screenshots, browser storage, or logs.

## Remaining limitations and launch blockers

1. Independent security review and explicit owner approval for any
   shared-kernel native-Docker commercial tier.
2. Supported per-GPU reset/sanitization qualification before sequential
   sensitive reuse; memory scans are not sanitization.
3. Production VM/microVM isolation canary and hardware design.
4. Commercial image catalog must publish immutable digests to the authenticated
   private registry, enforce signature/SBOM verification, complete fine-grained
   reader/publisher ACLs, and pass vulnerability policy.
5. Public egress proxy/allowlists, aggregate bandwidth fairness, malware and
   abuse response remain production controls.
6. PostgreSQL migration and controller HA must precede real billing or multiple
   controllers.
7. Real payments, invoices, tax, refunds, and financial reconciliation remain
   Phase 2C.
8. A second off-site encrypted backup copy and key-rotation procedure remain
   open.
9. External paging destination and on-call ownership are not represented as
   completed.
10. Public SSH/browser ingress architecture is not enabled.
11. Rig 2’s prepared kernel-155 maintenance reboot still requires a reviewed
    window.
12. Public registration, DNS, TLS, and Coresome public listeners remain
    disabled.

Phase 2B is complete as a private internal-testing product. It is not
authorized as a public commercial launch.
