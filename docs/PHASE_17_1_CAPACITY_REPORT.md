# Phase 17.1 adaptive CPU capacity

## Before the change

Live NVIDIA inventory and the production controller were checked before the
policy changes. All 20 GPUs were qualified for an appropriate generic
configuration and mining. There were no active GPU claims.

| Host | Verified GPU inventory | Threads | CPU available to Phase 17 at capture | Physical RAM MiB | RAM available to Phase 17 MiB | Phase 17 constraint |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| Rig 1 | 1 RTX 4080 and 3 RTX 4080 SUPER | 36 | 31 | 128,485 | 115,583 | Four GPUs require 32 vCPU. Four SUPER cards are absent. The generic Ubuntu scope qualifies the four mixed devices. |
| Rig 2 | 5 RTX 4090 | 48 | 42 | 128,658 | 112,482 | Five GPUs require 122,880 MiB RAM. Even before live memory pressure, only 120,466 MiB is available after the 8,192 MiB host reserve. Physical shortfall is 2,414 MiB. |
| Rig 3 | 6 RTX 5080 | 48 | 43 | 128,762 | 113,380 | Six GPUs require 48 vCPU plus host headroom. The six-device generic CUDA scope already exists. The PyTorch NCCL scope is a separate, same-NUMA qualification. |
| Rig 4 | 5 RTX 5080 | 48 | 43 | 128,762 | 113,248 | Five GPUs already fit the generic scope. PyTorch distributed placement keeps its measured same-NUMA count. |

The CPU reserve was four vCPU on every rig. The RAM reserve was 8,192 MiB.
Observed load and the CPU reserve together left a five-thread total margin on
Rigs 1, 3, and 4, and a six-thread margin on Rig 2. SSD retained a 20% mandatory filesystem reserve and a
50 GiB infrastructure margin on each host. Eleven pre-existing failed
storage reservations remained fenced.

## Allocation

The scheduler divides the host thread count, after the infrastructure CPU
reserve and one additional CPU for ordinary host activity, by the number of
healthy commercially qualified GPUs on the host. It rounds down to whole vCPU
and caps the entitlement at eight per GPU. GPU claims do not change the
denominator. They do reduce the remaining host CPU budget, along with existing
customer allocations. Live CPU pressure can temporarily restrict new admission
and never changes an existing allocation. A previously awarded quota can
temporarily leave less room for new rentals. The quote and scheduler validate
the same host share.

System RAM continues to match each GPU's nominal VRAM. A host may advertise
more physical GPUs than it can rent concurrently when available RAM is too
low. Encrypted SSD is assigned using the existing filesystem telemetry,
materialized commitments, and 20% reserve. The workspace survives Stop/Start.
Compute charges accrue only during confirmed running intervals, starting at READY.

Deployment quotes under the adaptive policy carry an expiring HMAC over the
quoted resources, offer, model selection and qualification. Before reserving
anything, the service recomputes the quote and verifies the signature. The
scheduler separately revalidates the live CPU/RAM/SSD budget, exact GPU claims,
and qualification in its PostgreSQL transaction.

## Production activation

The adaptive allocation policy took effect at **2026-12-25 21:55:12 UTC**.
The control-plane and commercial releases are
`phase171-adaptive-cpu-20261225`. Production agents stayed at `0.4.15`.
An encrypted backup captured at 21:48:11 UTC passed integrity and restore
checks and was verified on the second offsite replica before activation.

The release verified public routes, unchanged protected container IDs,
financial and invitation totals, and four historical legal acceptances.
Three affected bilingual policies received a new immutable version. The
older versions are still accessible. The new signed quote passed a live
comparison against the resource package from its offer.

[Activation evidence](evidence/phase17-1/activation.json) ·
[Automated checks](evidence/phase17-1/tests.json) ·
[Browser acceptance](evidence/phase17-1/browser.json)

The final commercial release completed at **22:10:42 UTC** after a second
verified encrypted backup, `control-plane-20261225T220949Z.tar.gz.gpg`.
The served HTML, JS and CSS matched the production build. Hardware cards now
use the backend rate for the exact count. The live four-GPU mixed RTX 4080
preview was **$0.78/hour**, equal to the signed deployment quote. The
five-RTX-4090 request returned HTTP 409. Runtime version identifiers are
available in administration and removed from the customer cards and instance
displays.

[Final release evidence](evidence/phase17-1/commercial-final.json) ·
[Bundle hashes](evidence/phase17-1/frontend.json) ·
[Signed quote checks](evidence/phase17-1/signed-pricing.json)

## Production capacity policy

The CPU policy can budget all 20 healthy GPUs at the measured topology. The
full eligible RAM package caps the currently offerable fleet at 19 GPUs.

| Rig | Threads | Base CPU reserve | CPU budget | Included vCPU/GPU | CPU at tested maximum | RAM at tested maximum | Included SSD in the canary | Generic GPU count |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 1 | 36 | 5 | 31 | 7 | 28 | 64 GiB | 1,044 GiB | 4 mixed RTX 4080-series cards |
| 2 | 48 | 5 | 43 | 8 | 32 | 96 GiB | 600 GiB | 4 RTX 4090 |
| 3 | 48 | 5 | 43 | 7 | 42 | 96 GiB | 1,140 GiB | 6 RTX 5080 |
| 4 | 48 | 5 | 43 | 8 | 40 | 80 GiB | 1,180 GiB | 5 RTX 5080 |

These are generic hardware capacities. Application image, dedicated
runtime, minimum resource and PCIe/NUMA evidence remain separate checks.
One-GPU environments with a measured minimum of 8 vCPU are unavailable
on a 7-vCPU host package at that count. Multiple GPUs continue to have
separate VRAM. The [live catalog audit](evidence/phase17-1/catalog.json)
lists the available model profiles by exact GPU count and host and verifies
a signed quote for each offer.

## Live acceptance

The signed Ubuntu CUDA environment completed READY, Stop, Start and Terminate
on each rig at the counts in the matrix. Each canary checked the exact
visible NVIDIA UUIDs, created a CUDA context and wrote/read device memory on
every selected GPU, checked the cgroup CPU and RAM limits, and measured the
mounted workspace filesystem. A marker survived Stop/Start with its quota.
Rig 2's unallocated fifth miner kept its container ID during the four-GPU
run. The first Rig 2 Start was safely rejected because a disposable
PostgreSQL test container stopped during provisioning. Start was retried
successfully with the same workspace and entitlement.

Eight independent instances then reached READY simultaneously with 19 GPUs.
Each host ran one measured PyTorch/NCCL group and a separate Ubuntu CUDA
group. The NCCL all-reduce passed at 3/2/3/2 ranks on rigs 1–4, within the
existing topology contracts. The generic six-GPU RTX 5080 test exercised
every CUDA device individually. The same-NUMA restriction still governs the
distributed PyTorch scopes.

The controller recorded 16 closed compute usage intervals and zero open
intervals. Test owners were isolated from commercial wallets. The signed
quote tests confirmed the GPU-only compute rate and zero stopped charge.
Every test workspace was released after its cleanup acknowledgement.
Post-test state was 20/20 GPUs mining, zero active GPU claims and zero
orphan local claims. Configured GPU power limits remained unchanged and
kernel journals recorded zero new NVIDIA Xid errors during acceptance.

By 22:15 UTC every GPU had a confirmed accepted share logged after its
current miner started. The recovery check compared each monitor's
`last_accepted_at` with that exact container's start timestamp.
See [fresh mining shares](evidence/phase17-1/mining-recovery.json).

[GPU and NCCL measurements](evidence/phase17-1/live-acceptance.json) ·
[Cleanup and metering evidence](evidence/phase17-1/cleanup.json)
