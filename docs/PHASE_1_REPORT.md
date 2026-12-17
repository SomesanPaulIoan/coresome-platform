# Coresome.ai — Phase 1 Report

Date: 2026-12-17 UTC

## Executive result

Phase 1's internal GPU orchestration foundation is deployed on all four rigs
and has passed the automated and live validation matrix.

- 4/4 hosts are online and enrolled with authenticated mTLS agents.
- 20/20 GPUs are enumerated by stable NVIDIA UUID and mining in independent
  containers.
- 19/20 GPUs are commercially qualified. Rig 2 GPU 81 remains quarantined for
  the historical row-remapping counter but continues mining.
- 0 active test instances, 0 customer LUKS mappings, 0 instance directories,
  and 0 CloudGaming units remain at the final snapshot.
- Final fleet mining rate: **4,888.66 T/s** (4,888.66 P/s), within 0.18% of the
  Phase 0 result of 4,897.41 T/s.
- 2,328 accepted shares and 10 rejected shares were recorded in the final
  cumulative snapshot; every GPU has accepted shares.
- All 44 automated tests pass, including the 1,000-request concurrency stress
  test.

One controller maintenance action remains before the kernel baseline is fully
closed: Rig 2 still runs `6.8.0-147-generic`. The verified
`6.8.0-155-generic` image, headers, GRUB entry, and NVIDIA 580.178.04 DKMS
module are installed and ready; the controller has intentionally not been
rebooted while the orchestration session is local to it.

Public customer exposure remains disabled. Ordinary Docker remains suitable
only for trusted internal testing, not unrestricted public multi-tenancy.

## Architecture delivered

### Control plane

- `coresome/control_plane.py`: mTLS host API plus loopback-only bearer admin API.
- `coresome/core.py`: enrollment, inventory, lifecycle, recovery, usage, audit
  events, and maintenance reconciliation.
- `coresome/scheduler.py`: atomic placement, resource fairness, fragmentation
  scoring, exact UUID handling, and durable port reservations.
- `coresome/state_machine.py`: explicit GPU states and audited transitions.
- `coresome/workloads.py`: UUID-scoped mining, Docker, SSH, and local storage
  lifecycle.
- `coresome/storage.py`: replaceable storage-backend interface with the local
  LUKS2/ext4 implementation.
- `coresome/agent.py`: outbound polling, heartbeat, local reconciliation, and
  controlled release updates.

The authoritative state is SQLite in WAL mode with `synchronous=FULL`,
`busy_timeout`, `BEGIN IMMEDIATE` writes, foreign keys, and unique constraints.
The one-control-plane deployment is appropriate for four hosts; it is not
presented as a highly available production database.

### Authentication and exposure

- Agent ingress listens on Rig 2's Tailscale address (`100.106.202.56:9443`)
  and requires a registered client certificate.
- Enrollment tokens are one-time, expiring, and stored only as SHA-256 hashes.
- Admin ingress listens only on `127.0.0.1:9444`.
- `/` and `/healthz` returned HTTP 200 during the loopback check;
  unauthenticated `/api/v1/overview` returned HTTP 401.
- Docker listens on its Unix socket only; no TCP Docker API was found.

## Atomic allocation and concurrency

### Database invariants

- `gpu_claims.gpu_uuid` is a primary key: one GPU cannot have two active claims.
- The allocation, instance, `instance_gpus`, GPU claims, desired-mining update,
  preparation command, and `allocation_ports` row commit in one transaction.
- `allocation_ports(host_id, port)` is unique and is removed only when the
  allocation is actually released. Failed or timed-out allocations keep their
  port fenced while cleanup is pending.
- `allocations.idempotency_key` is unique. Retries return the original
  allocation.
- Every command carries an allocation ID and fence token. Agent preparation,
  provisioning, start, stop, and cleanup reject stale fences.
- `gpu_claims.previous_desired_mining` preserves whether an allocation should
  restore mining or leave a deliberately stopped GPU stopped.

### Availability

Mining GPUs are schedulable when healthy, commercially qualified, unclaimed,
and free of unknown local claims. `RESERVED`, `PROVISIONING`, `RENTED`,
`CLEANING`, `MAINTENANCE`, `UNHEALTHY`, and `OFFLINE` GPUs are excluded.
Queries run inside the reservation transaction, so stale frontend state cannot
cause oversubscription.

### Resource fairness

The configurable policy applies the same proportionality to CPU, RAM, and
uncommitted storage:

```text
cap = remaining_free
      * requested_gpus / remaining_qualified_gpus
      * max_share_fraction
```

The host reports actual `MemAvailable` and one-minute CPU load. Usable RAM is
the lower of total-minus-reserve and available-minus-reserve; usable CPU also
subtracts observed load pressure. Existing reservations reduce the remaining
pool before admitting the next request.

### Deadlines, fencing, and reconciliation

- An untouched RESERVED allocation may expire without touching the host only
  when its preparation command was never claimed. Its GPU and port rows are
  rolled back in one transaction.
- If an agent may have touched a reservation, expiry marks it failed and keeps
  all claims/ports until the agent acknowledges cleanup.
- Provisioning has a separate durable deadline. Timeout opens no billable
  interval and cannot release resources on a timer alone.
- Late preparation or provisioning results cannot resurrect a failed or
  terminating allocation.
- Conditional updates accept a new retry key after a callback failure while
  suppressing duplicates during pending, in-flight, or completed attempts.
- Agents report local allocation claims on every heartbeat. Unknown or
  mismatched local claims quarantine the affected GPUs, block scheduling, and
  receive an idempotent cleanup command after a configurable grace period.
- A heartbeat or lease timeout never releases a claimed GPU merely because the
  control plane cannot currently observe it.

## Local ephemeral storage

Each allocation reserves byte-accurate local capacity with its GPU, CPU, RAM,
and SSH port. The backend creates a preallocated LUKS2 file, opens it through
`/dev/mapper/coresome-*`, formats ext4, and mounts it as the only writable
customer path (`/workspace`).

- The container root is read-only; `/tmp` and `/run` are small tmpfs mounts.
- The ext4 filesystem is a hard capacity limit and cannot fill the host
  filesystem beyond its reservation.
- Keys are 64 ASCII hexadecimal bytes, with explicit `--keyfile-size 64` and
  the pinned PBKDF2 KDF.
- Stop/start preserves the container, mapper, files, and SSH key.
- Permanent termination unmounts the filesystem, closes the mapper, destroys
  the key, removes the encrypted backing file and exact instance directory,
  releases all reservations, and restores mining.

Storage reporting distinguishes:

- physical total and available bytes;
- root and infrastructure use;
- Docker images/containers/volumes/build cache/backing usage;
- customer reserved bytes;
- materialized backing bytes;
- actual filesystem bytes used;
- unused reserved bytes;
- unmaterialized reservations;
- remaining uncommitted commercial bytes.

## Mining independence

The validated Phase 0 miner remains one independent container per GPU. Phase 1
does not create a shared miner.

For a reservation, the agent:

1. persists the local claim before changing mining;
2. stops only the selected UUIDs;
3. runtime-masks each selected `coresome-miner@<UUID>` unit;
4. waits for its container and compute processes to disappear and VRAM to
   release;
5. snapshots and revalidates all unrelated container IDs and power limits.

The heartbeat loop reasserts the stop and mask. A live attempt to run
`coresome-gpu-miner start` on a rented GPU failed with exit code 1
(`masked-runtime`) and created no miner container.

Cleanup unmaskes released units and starts only the GPUs whose previous mining
intent was enabled. A manual mining start, agent crash, control-plane outage,
or host reboot cannot resurrect mining on a claimed GPU.

## Automated validation

Command:

```bash
python3 -m unittest -v tests.test_phase1_core tests.test_phase1_concurrency
```

Result: **44 tests passed** in 3.7 seconds. Coverage includes:

- two simultaneous customers requesting the same GPU;
- 100 concurrent requests for a host with five GPUs;
- 1,000 simulated concurrent requests: exactly 5 commit, 995 reject, and no
  resource is double-allocated;
- concurrent multi-GPU requests exceeding capacity;
- placement across multiple hosts with a same-host requirement;
- concurrent CPU, RAM, and SSD reservation without overcommit;
- requests exceeding physical or fair-share storage;
- concurrent duplicate idempotency keys returning one instance;
- provisioning failure after a successful reservation;
- customer termination while preparation/provisioning is in flight;
- control-plane restart with active ownership;
- agent restart and local reconciliation;
- control-plane/network-partition behavior;
- mining restart attempts on rented GPUs;
- stale fence tokens and stale command results;
- concurrent allocation and termination;
- unclaimed reservation expiry;
- in-flight expired reservation retained until cleanup acknowledgement;
- provisioning timeout retained until cleanup acknowledgement;
- unknown agent-local claim quarantine and cleanup;
- preservation of previous mining intent;
- generated customer container arguments with exact GPU UUIDs, no host Docker
  socket, no host root mount, and read-only root filesystem;
- storage accounting with materialized and unmaterialized reservations.

Every concurrency test rechecks claims, active instance GPU counts, per-host
CPU/RAM/storage totals, duplicate UUIDs, and active SSH ports.

## Live validation

### Rig 2: fair share, quotas, and three-plus-one customers

- One-GPU request for 420 GiB was rejected before any agent interaction;
  instance count and GPU 81's mining container remained unchanged.
- Customer A received exactly three of four qualified RTX 4090 UUIDs and
  18 GiB encrypted storage.
- Customer B received the remaining qualified RTX 4090 and 10 GiB storage.
- No qualified GPU was assigned twice; GPU 81 was never allocated.
- `nvidia-smi` inside each container matched its API UUID set exactly.
- Customer A could not see B's workspace file, could not connect directly to
  B's bridge IP, and A's private key could not authenticate to B.
- Customer B's 10 GiB ext4 volume reported 10,447,245,312 bytes.
  `fallocate -l 12G` failed, confirming the hard quota.
- An additional one-GPU request with all four qualified GPUs allocated was
  rejected.
- Stopping and starting B preserved its full container ID, its data file, A's
  running container, and GPU 81's container ID/start timestamp.
- Terminating A removed its container, LUKS mapper, key, image, and directory.
  B and GPU 81 remained uninterrupted.
- A's three released miners restarted independently and reported 286–307 T/s
  after recovery.
- A four-GPU request with only three qualified GPUs free was rejected.
- After terminating B, a four-GPU instance received exactly the four
  qualified UUIDs. GPU 81 retained the exact same container ID and start time
  before, during, and after the allocation.
- All test instances were removed, and all five Rig 2 miners were restored.

Measured billable usage for the successful continuity run:

| Instance | GPUs | Billable GPU-seconds |
|---|---:|---:|
| Customer A | 3 | 42.331 |
| Customer B | 1 | 49.834 |
| Final four-GPU canary | 4 | 19.298 |

Provisioning failures in automated and earlier live tests recorded zero
billable GPU-seconds because no READY interval was opened.

### Rig 3: shared bifurcation, concurrency, and recovery

- All six RTX 5080 GPUs passed individual qualification.
- GPUs 42 and 43 share IOMMU group 32 and remain commercially qualified.
- Two independent one-GPU customer containers ran simultaneously on 42 and 43
  with exact UUID visibility and no cross-instance access.
- CUDA D2D measured ~823 GB/s per shared-slot GPU; H2D/D2H measured
  ~7.04/7.13 GB/s over Gen3 x8.
- CUDA P2P is unsupported (`peer_access=false`, status 217), but native Docker
  workloads work through host/SHM transport.
- NCCL 2.27.5 all-reduce measured 3.84 GB/s for the shared pair.
- DDP training measured 101,742 aggregate samples/s.
- The other four mining containers retained their IDs and stayed at
  222.98–226.71 T/s while the pair was under load.
- An explicit miner start on an active allocation failed because the unit was
  `masked-runtime`.
- With the control plane stopped, customer SSH/data stayed available. A killed
  customer container restarted locally with the same ID and data; mining did
  not return to the claimed GPU.
- Restarting the control plane returned the instance to READY without loss.
- Restarting the host agent preserved the running container, files, and all
  unrelated miners.
- A controlled host reboot with an active exact-UUID instance preserved its
  container ID, files, and exact GPU allocation. After the CDI fix described
  below, a second controlled reboot passed the same check with zero mapping
  mismatches.

### Rig 1 and Rig 4

- Rig 1's four GPUs passed final CUDA qualification on kernel 155; every run
  preserved the three unrelated mining containers.
- Rig 4's five GPUs passed individual CUDA qualification; every run preserved
  the four unrelated mining containers.
- Rig 4's intentionally Gen2 RTX 5080 (`42`) remains Gen2 with no qualification
  disqualification.

### Storage lifecycle

- The 18 GiB and 10 GiB concurrent encrypted workspaces were distinct, mounted
  ext4 filesystems.
- No instance could exceed its ext4 hard quota.
- Temporary stop/start preserved files and the exact Docker container ID.
- Permanent termination removed the test directory and every `coresome-*`
  mapper.
- Final audit found zero instance directories and zero customer LUKS mappings.

### Internal admin and images

- The loopback dashboard and health endpoint returned 200; protected API
  returned 401 without its bearer token.
- The internal dashboard exposes hosts, all GPUs, available groups, running
  instances, SSH details, controls, and system events.
- Final image validation:
  - Ubuntu + CUDA runtime: available on all four rigs;
  - PyTorch 2.9.1 + CUDA 12.8 + NCCL 2.27.5: validated on RTX 4090 and RTX 5080;
  - JupyterLab 4.3.4: started and reported version 4.3.4 with PyTorch CUDA
    visible on the assigned GPU;
  - custom images: cached and uncached pull failure paths validated, including
    zero billable usage after pull failure.

## Hardware qualification summary

Detailed per-GPU numbers are in `GPU_INVENTORY.md`.

- All 19 commercially qualified GPUs report native CUDA and completed the
  synchronized memory-copy probe.
- Rig 1 RTX 4080/4080 SUPER: D2D copy ~610–635 GB/s; Gen3 x16 or x8 H2D/D2H.
- Rig 2 RTX 4090: D2D copy ~927–928 GB/s; H2D 12.7–15.4 GB/s and D2H
  ~10.2–10.5 GB/s.
- Rig 3/4 RTX 5080: D2D copy ~821–823 GB/s; H2D/D2H tracks negotiated Gen2,
  Gen3 x8, or Gen3 x16 links.
- Four-GPU RTX 4090 PyTorch inference: 420,168 aggregate samples/s.
- Four-GPU RTX 4090 NCCL: 2.92 GB/s; DDP: 101,220 aggregate samples/s.
- Shared-pair RTX 5080 simultaneous independent inference completed on both
  GPUs; exact checks measured 554,966 and 545,095 samples/s.
- Host benchmarks are recorded in `GPU_INVENTORY.md`; measured NVMe sequential
  throughput ranged from 2.03 to 4.36 GB/s, and four-thread AES-256-GCM from
  14.34 to 17.02 GB/s.

## Final fleet snapshot

The final snapshot was taken with zero active customer instances and 20/20
miners restored.

### Rig 1

- Hardware: Intel i9-10980XE, 125 GiB RAM, Kingston 2 TB NVMe.
- Kernel: `6.8.0-155-generic`; NVIDIA driver 580.178.04.
- GPUs detected/qualified/mining: 4/4/4.
- Hashrates: `17` 209.1 T/s, `65` 217.0 T/s, `b3` 221.3 T/s,
  `b4` 219.2 T/s; **total 867 T/s**.
- GPU power: 1,277 W; temperatures 70–78 °C.
- Accepted/rejected cumulative: 283 / 1.
- Storage: 1,715.9 GiB physically free, 1,665.9 GiB uncommitted after 50 GiB
  reserve; 3.86 GiB CUDA image, 0 build cache.
- Active instances: 0. Customer LUKS mappings: 0. CloudGaming units: 0.

### Rig 2

- Hardware: AMD EPYC 7402P, 125 GiB RAM, WD_BLACK SN850X 2 TB.
- Kernel: `6.8.0-147-generic` active; verified 155 packages and NVIDIA DKMS
  module installed for the next planned controller reboot.
- GPUs detected/qualified/mining: 5/4/5. GPU 81 remains quarantined.
- Hashrates: `01` 291.9 T/s, `81` 302.7 T/s, `82` 280.0 T/s,
  `c1` 304.3 T/s, `c2` 311.0 T/s; **total 1,490 T/s**.
- GPU power: 1,546 W; temperatures 61–75 °C.
- Accepted/rejected cumulative: 647 / 4.
- Storage: 1,673.9 GiB physically free, 1,623.9 GiB uncommitted; 14.53 GiB
  built-in images, 0 build cache.
- Active instances: 0. Customer LUKS mappings: 0. CloudGaming units: 0.
- Remaining warning: GPU 81 historical Remapped Rows counter `2`.

### Rig 3

- Hardware: AMD EPYC 7402, 125 GiB RAM, Lexar 2 TB NVMe.
- Kernel: `6.8.0-155-generic`; NVIDIA driver 580.178.04.
- GPUs detected/qualified/mining: 6/6/6.
- Hashrates: `01` 227.0 T/s, `41` 226.0 T/s, `42` 236.7 T/s,
  `43` 230.0 T/s, `81` 225.1 T/s, `c1` 223.7 T/s;
  **total 1,369 T/s**.
- GPU power: 1,783 W; temperatures 68–80 °C.
- Accepted/rejected cumulative: 715 / 4.
- Storage: 1,712.3 GiB physically free, 1,662.3 GiB uncommitted; 20.15 GiB
  built-in images, 0 build cache.
- Active instances: 0. Customer LUKS mappings: 0. CloudGaming units: 0.

### Rig 4

- Hardware: AMD EPYC 7402, 125 GiB RAM, Lexar 2 TB NVMe.
- Kernel: `6.8.0-155-generic`; NVIDIA driver 580.196.07.
- GPUs detected/qualified/mining: 5/5/5.
- Hashrates: `01` 230.0 T/s, `41` 238.2 T/s, `42` 230.4 T/s,
  `81` 235.1 T/s, `c1` 230.0 T/s; **total 1,164 T/s**.
- GPU power: 1,594 W; temperatures 69–75 °C.
- Accepted/rejected cumulative: 683 / 1.
- Storage: 1,757.8 GiB physically free, 1,707.8 GiB uncommitted; 2.35 GiB
  CUDA image, 0 build cache.
- Active instances: 0. Customer LUKS mappings: 0. CloudGaming units: 0.

### Fleet total

| Metric | Value |
|---|---:|
| Hosts online | 4 / 4 |
| GPUs detected / qualified / mining | 20 / 19 / 20 |
| Mining rate | 4,888.66 T/s |
| Phase 0 comparison | 4,897.41 T/s (−0.18%) |
| GPU power | 6,199.76 W |
| Temperature range | 61–80 °C |
| Accepted / rejected cumulative | 2,328 / 10 |
| Active test instances | 0 |
| Physical storage free | 6,859.94 GiB |
| Uncommitted commercial storage | 6,659.94 GiB |
| Docker build cache | 0 B |

The acceptance readback immediately after documentation publication measured
4,878.02 T/s and 6,218.09 W, normal mining-rate variation around the primary
snapshot above. It still reported 4/4 hosts online, 20/20 miners, 19 qualified
GPUs, zero active instances, zero CDI mapping mismatches, zero instance
directories, and zero customer LUKS mappings.

## Incidents found and resolved

### Rig 1 kernel/storage incident

During high-frequency storage qualification, Rig 1 kernel
`6.8.0-147-generic` emitted repeated `do_shared_fault` NULL-pointer Oopses.
A graceful reboot then blocked in shutdown because storage I/O was
uninterruptible. The host remained reachable at layer 2 but stopped SSH and
Tailscale and eventually powered off; it required a physical restart.

Remediation:

- installed `6.8.0-155-generic` and matching headers on Rig 1;
- rebuilt and signed the existing NVIDIA 580.178.04 DKMS modules;
- verified the GRUB default and rebooted one rig only;
- confirmed kernel 155, all four GPUs, CDI mappings, mining, and no fresh
  kernel Oops/Xid after boot.

Rig 2 uses the same hardware/software baseline. Kernel 155 and its NVIDIA DKMS
module are installed and selected for its next reboot, but the running
controller kernel remains 147 until that planned maintenance window.

### LUKS multi-GiB formatting

On a clean kernel 155 boot, the default Argon2id path intermittently formatted
a 5 GiB preallocated image that the same key could not open afterward
(reproduced on attempt 3). Explicit PBKDF2 completed 8/8 identical 5 GiB
trials, followed by successful live qualifications across Rig 1.

Resolution: LUKS2 formatting now pins PBKDF2 and uses a 64-byte ASCII hex key
with explicit `--keyfile-size 64`.

### Stale CDI mapping after reboot

The original persisted `/etc/cdi/nvidia.yaml` mapped UUIDs to
`/dev/nvidiaN`, whose numbering changed during the Rig 1/Rig 3 reboot. On the
first Rig 3 reboot this swapped four mining mappings and a customer container
observed the wrong physical GPU.

Resolution:

- added `nvidia-cdi-refresh.service` with `Before=docker.service`;
- generates `/var/run/cdi/nvidia.yaml` before container engines use GPUs;
- backs up and removes persistent `/etc/cdi/nvidia.yaml`;
- deployed to all four reachable rigs and verified exact UUID mapping;
- repeated a controlled Rig 3 reboot with a live exact-UUID customer and
  passed with zero mapping mismatches.

### Agent lifecycle race

Heartbeat-thread mining enforcement could race with command-thread cleanup,
leaving a unit masked while a miner container still existed. Lifecycle and
mining operations are now serialized with a re-entrant lock, and stop
operations explicitly unmask before stopping.

## Security and production limitations

The Phase 1 platform is an internal trusted-test system. Before public
customer access:

- replace ordinary Docker isolation with VM/microVM GPU-passthrough or an
  equivalent reviewed isolation boundary for untrusted tenants;
- add public identity, authorization, rate limiting, quotas, and billing
  accounts;
- provide controlled public ingress using the reserved port ranges:
  Rig 1 `50000–50999`, Rig 2 `51000–51999`, Rig 3 `52000–52999`,
  Rig 4 `50000–50999` on its separate public network;
- add a private registry, immutable image digests, signing, scanning, and
  admission policy;
- run the control plane behind HA, encrypted backups, restore tests, and
  managed secret storage;
- implement per-tenant network policy and public SSH gateway hardening;
- add production monitoring/alerting and incident runbooks.

Other current limitations:

- no persistent, network, or object storage backend;
- single SQLite control plane, not highly available;
- no GPU P2P/NVLink; multi-GPU collectives use host/SHM transport;
- Rig 2 controller kernel 155 activation pending one maintenance reboot;
- Rig 2 GPU 81 remains quarantined;
- no public payment, commissions, credits, or refunds integration.

## Published commits

Key Phase 1 commits:

| Commit | Change |
|---|---|
| `326f716` | transactional GPU orchestration core |
| `1e6c0b7` | secure control plane and host agent |
| `ffe87df` | fair local storage and PCIe topology scheduling |
| `8c5ad69` | controlled enrolled-agent release deployment |
| `e487710` | bifurcation slot groups and control-plane restart fix |
| `db562a2` | SSH environment exposure |
| `5582a19` | literal percent preservation in SSH environment |
| `d83afe5` | materialized/unmaterialized storage accounting |
| `c387672` | synchronized CUDA copy benchmarks |
| `fa10536` | per-GPU qualification runner |
| `f83a6f7` | hardened local storage key handling |
| `bf58c77` | explicit CLI GPU UUID selection |
| `0224c94` | atomic allocation recovery and concurrency suite |
| `7240e7f` | initial Blackwell-compatible PyTorch image |
| `325f9f4` | reproducible host benchmarks |
| `f9e7dd3` | restored heartbeat inventory payload |
| `66e8e87` | runtime mining-unit mask for claimed GPUs |
| `926ddb6` | serialized agent mining lifecycle operations |
| `49e6b1d` | deterministic PBKDF2 local LUKS format |
| `65e3f58` | pre-Docker NVIDIA CDI refresh |
| `bbf2977` | PyTorch 2.9.1 / NCCL 2.27.5 and bounded distributed benchmarks |
| `a07c968` | fail-fast qualification provisioning checks |
| `82e4601` | remove temporary host benchmark reports |

Documentation and this report are published on `main`; the table lists the
validated implementation commits preceding the final documentation publication.
