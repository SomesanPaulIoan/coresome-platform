# Dynamic CPU capacity on the production GPU fleet

On 30 December 2026 the public catalog returned 20 installed, 20 hardware-qualified and 20 available GPUs. Bistrița offered 15 and Năsăud offered five. No instance or GPU claim remained after qualification. Availability is a point-in-time measurement, subject to reservations, telemetry, temperature and host resources.

## Allocation matrix

The scheduler sample at 13:49:49 UTC fell inside the independent signed-quote check from 13:49:40 to 13:50:27 UTC. All rigs had zero reserved vCPUs. The CPU range is the total for one Ubuntu + CUDA GPU while retaining capacity for the other available GPUs. RAM and encrypted local SSD are per GPU. Balancing recalculates at the next allocation. Prices are unchanged.

| Rig | GPU | Available | Threads | CPU busy | Free vCPUs | Balanced per GPU | One-GPU range | RAM GiB | SSD GiB | All GPUs per hour |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | RTX 4080 series | 4/4 | 36 | 1.15% | 31 | 7 | 2–25 | 16 | 245 | $0.78 |
| 2 | RTX 4090 | 5/5 | 48 | 3.05% | 42 | 8 | 2–34 | 20 | 116 | $1.75 |
| 3 | RTX 5080 | 6/6 | 48 | 1.11% | 43 | 7 | 2–33 | 16 | 176 | $1.62 |
| 4 | RTX 5080 | 5/5 | 48 | 0.87% | 43 | 8 | 2–35 | 16 | 221 | $1.35 |

[Allocation CSV](evidence/dynamic-cpu/allocation-matrix.csv) · [Per-count CPU ranges and pressure](evidence/dynamic-cpu/host-capacity.json) · [Live quote results](evidence/dynamic-cpu/live-catalog.json)

## Why the count fell to 18

Rig 1 had 36 online threads. The prior scheduler subtracted four infrastructure threads and the ceiling of a 17.80 one-minute load average, leaving 14. It then divided by a fixed seven, leaving only two of four GPUs available to rent. At 4.42% busy, the CPU time actually consumed was about 1.6 threads on average. Load includes runnable tasks and uninterruptible waits. It does not measure CPU time.

Rig 1 sysstat at 13:00 UTC recorded a one-minute load of 11.96, 95.43% idle and 0.00% I/O wait. At 13:20 it recorded 2.75, 95.32% idle and 0.00% I/O wait. The agent changed at 13:20:15. At 13:30 the readings were 0.12, 99.00% idle and 0.00% I/O wait. This is consistent with bursty monitoring work contributing to the load. The historical data cannot assign every runnable task to one cause. The expensive Docker image, layer, volume and build-cache breakdown now runs at most once per 300 seconds per agent process. Filesystem availability, physical backing, reservations, materialization and pressure stay live.

During the Rig 2 canary, CPU PSI some reached 28.68% with roughly 5.17% actual host CPU usage. A cgroup capped at 0.25 CPU showed high local stall time. The initial controller treated this as host saturation and the canary's post-release check timed out, despite released storage and restored mining. Recovery was confirmed independently. The final controller evaluates raw samples and requires corroborating host utilization for CPU stalls.

## Admission and commitments

- Each host reports its online affinity, CPU time from Linux counters, separate I/O wait, CPU PSI some and full-stall PSI for I/O and memory. The rolling window targets one minute, requires 20 seconds to warm up and resets after a gap above 30 seconds. Missing or invalid window data pauses admission. The load-based fallback applies only to legacy agents without these counters.
- The controller withholds four infrastructure threads and at least one thread for activity. Its live bound subtracts the rounded-up measured busy thread count from the post-infrastructure budget. The static bound always deducts all committed vCPUs. New and pending reservations count immediately. To avoid charging measured work twice, the live bound credits at most the lowest whole-thread usage sustained by the same READY allocation over at least a minute, capped at its reservation. Existing commitments never shrink.
- The controller pauses new admissions at 90% busy, at 75% busy with at least 25% CPU stalls, at 25% I/O wait, at 10% full I/O stalls or at 5% full memory stalls. Recovery requires 30 seconds below the lower thresholds. Host utilization must fall below 80%, with CPU stalls below 15% or utilization below 60%, I/O wait below 15%, full I/O stalls below 5% and full memory stalls below 2%.
- The balanced choice divides free vCPUs by the feasible GPU count, rounded down, and applies the selected workload minimum. A larger allocation preserves the qualified general-purpose floor of two vCPUs for each remaining feasible GPU. For 17 vCPUs and four GPUs the default is four each. A request for one GPU can use up to 11 in that case. No independent CPU surcharge was introduced.
- Exact host, model, count, VRAM, topology, signed image, cache and workload requirements still apply. Configuration minimums can raise a runtime floor. For example, the four-GPU Rig 2 video runtime needs 32 vCPUs and 80 GiB RAM. Smaller CUDA rentals do not relax that contract. Same-NUMA rules on Rigs 3 and 4 remain in force. Multi-GPU commercial capacity is scoped to one host and the chosen workload.
- GPU Cloud presents total CPU, RAM, local SSD and price before submission. The quote signature binds the allocation. Capacity is rechecked at acceptance and inside the scheduler transaction. Operations distinguishes installed, healthy, qualified, available and rented GPUs, reservations, measured pressure and ranges by GPU count.
- Storage stays fail-closed while the agent holds the lifecycle lock and cannot sample the workspace consistently. A first Rig 1 attempt hit this protection, released two pending reservations without opening usage and retried with fresh telemetry. The UI now explains that capacity is refreshing. No stale filesystem value is used to admit a rental.

## Release and verification

Agents 0.4.67-cpu-rig1 through rig4 were rolled out one at a time from aea5480. Each installation preserved the recorded miner identities and power limits. The controller and commercial service first received 982d8d8 and then ca5b08d3f888. Both final overlays were verified against the installed file hashes. The controller applies the final pressure policy to the raw counters from all four installed agents. It does not rely on the agent's provisional pressure flag alone. A restore-tested, replicated backup was verified at 13:44 UTC. Each service rollout checked idle state, protected services, financial record invariants and recovery. No database migration or pricing change was required.

The isolated test suite passed 812 tests, including PostgreSQL concurrency, admission under a simulated 17-vCPU budget, rejection of competing oversized requests, exhaustion, signed-quote tampering and billing. Production web builds, public documentation validation, deployment review and Operations desktop/mobile browser tests passed. Browser tests used fixtures for authenticated actions. Physical tests used separate internal scheduler owners and authenticated SSH, with ephemeral keys and pinned host fingerprints. No production customer balance or promotional credit funded the tests.

The final static release 0b8cbd54f865 fixed a clipped mobile VRAM label. The browser test now checks all resource values against their container at seven widths from 320 to 1440 pixels. All 21 publication checks passed without restarting a service. The public status endpoint again returned 20 commercially rentable, 20 available and zero reserved or rented at 13:52:03 UTC.

### Physical qualification

- Rig 1 ran four simultaneous single-GPU Ubuntu + CUDA deployments with independent owners and sessions at 4, 6, 8 and 12 vCPUs. The scheduler reserved 30 and left one free. All four passed the CUDA probe with 16 GiB RAM each. Stop closed the first interval on the 4-vCPU instance. Start reopened usage only after READY, retained its 245 GiB workspace and passed the probe again.
- Rig 2 ran four RTX 4090s with 16 total vCPUs and 80 GiB RAM, first with Ubuntu + CUDA and then with the signed PyTorch environment on the final controller. In both tests the fifth miner retained its container while four GPUs were assigned. The second test passed on all four devices and all five GPUs returned to the catalog. A small two-layer network trained on 4,096 generated examples per GPU classified 2,048 unseen examples per GPU with 97.46% to 98.05% accuracy. This measures a synthetic test and does not qualify unrelated production models at lower minimums.
- Rigs 3 and 4 each ran one RTX 5080 with four vCPUs and 16 GiB RAM. Their five and four unrelated miners respectively retained their original container IDs. Both hosts regained full capacity.
- Every run checked actual cgroup CPU and memory limits and compared CUDA visibility to the exact reserved UUID set. Each tested GPU produced 65,536 correct outputs on a small deterministic ReLU kernel. The independent audit counted ten released allocations including the two pre-READY reservations, nine closed usage intervals and none open. All 20 miners reported positive hashrate and accepted shares. No thermal, isolation, power or pricing policy was relaxed. The existing governor adjusted individual power limits automatically during qualification.
- The first post-test catalog check coincided with a Rig 4 agent heartbeat timeout at 13:48:41 UTC. The controller held that host under the thermal telemetry gate, and the public count briefly read 15. It recovered automatically by 13:48:54. The full catalog test was rerun from a fresh snapshot. This is separate from CPU admission. Continued heartbeat failures would warrant investigating agent-to-controller latency.

### Independent catalog checks

Chrome rendered the public GPU Cloud and Status pages with 20 available. A separate HTTPS client read public status, offers and model configurations. It requested 28 unexpired signed responses across the four hosts, covering the full CUDA count, a single GPU, all four individual CPU choices of 4, 6, 8 and 12 and a scoped application per host. The quotes matched available counts and included RAM, CPU and SSD. CPU changes did not change hourly GPU prices. The production read-only check inspects signature presence and expiry. The isolated commercial tests submit valid signatures and reject altered allocations.

[Physical canaries and usage](evidence/dynamic-cpu/physical-qa.json) · [Release and regression checks](evidence/dynamic-cpu/checks.json) · [Pre-canary telemetry](evidence/dynamic-cpu/fleet-before.json) · [Post-canary telemetry](evidence/dynamic-cpu/fleet-after.json)

To repeat the read-only public check while the fleet is idle, run `python3 scripts/cpu_capacity/catalog.py --expect-gpus 20`. The separate `qualify.py` tool creates real internal reservations and must only be used during authorized live qualification. It checks signed production scopes, verifies placement and terminates only its own instances.
