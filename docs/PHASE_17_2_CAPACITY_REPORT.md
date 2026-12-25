# Phase 17.2 — RTX 4090 system RAM and fleet capacity

Rig 2 includes **8 vCPU and 20 GiB system RAM per RTX 4090** for new deployments. Each GPU still has 24 GB of nominal VRAM. A five-GPU instance receives **40 vCPU and 100 GiB system RAM**, with **120 GB nominal VRAM distributed across five devices**. Existing allocations and accepted pricing snapshots retain their original limits and terms.

Rig 2 has 128,658 MiB of physical RAM. The previous five-GPU allocation needed 122,880 MiB, which exceeded the 120,466 MiB available after the 8,192 MiB host reserve, even before accounting for current host usage. The new allocation needs 102,400 MiB. In the baseline heartbeat, 112,046 MiB was usable after current pressure and the host reserve, leaving 9,646 MiB of admission headroom for the new package. The same heartbeat had 40 usable vCPU.

The scheduler calculates included system RAM for the exact GPUs in the PostgreSQL reservation transaction. The commercial backend uses the same policy for availability, application compatibility and signed quotes. The policy timestamp is part of the signed quote identity. If the commercial service and controller disagree about the effective policy, new offers fail closed until the versions agree.

Other hosts retain their existing resource policy. Included encrypted SSD still comes from live host capacity after the mandatory 20% filesystem reserve, infrastructure margin and outstanding commitments. The accepted workspace quota survives Stop and Start. The GPU rate is the only ongoing charge while running under current quotes. Stopped workspaces are subject to the existing retention policy.

## Production capacity baseline

CPU threads, live CPU, RAM and SSD below are from the same pre-rollout controller snapshot. Sustainable CPU keeps five host threads from commercial commitments, comprising the configured four-thread reserve and a one-thread activity margin. RAM admission additionally uses current memory availability. SSD total and free are host filesystem measurements in GiB, rounded for readability. Customer quota is calculated from these measurements and can change between quotes.

| Host | GPU inventory | CPU threads / sustainable / live | Physical / usable system RAM (MiB) | SSD total / available (GiB) | Included vCPU / system RAM per GPU |
| --- | --- | ---: | ---: | ---: | ---: |
| Rig 1 | 1 × RTX 4080, 3 × RTX 4080 SUPER | 36 / 31 / 31 | 128,485 / 115,740 | 1,830 / 1,498 | 7 / 16 GiB |
| Rig 2 | 5 × RTX 4090 | 48 / 43 / 40 | 128,658 / 112,046 | 1,830 / 1,247 | 8 / 20 GiB |
| Rig 3 | 6 × RTX 5080 | 48 / 43 / 43 | 128,762 / 113,332 | 1,864 / 1,595 | 7 / 16 GiB |
| Rig 4 | 5 × RTX 5080 | 48 / 43 / 43 | 128,762 / 113,260 | 1,876 / 1,646 | 8 / 16 GiB |

[Raw capacity baseline](evidence/phase17-2/capacity-before.json)

## Application compatibility

The hardware capacity applies to qualified same-host environments. The existing per-environment RAM minimums, image identity, driver and topology checks remain in effect. On Rig 2, single-GPU application profiles with a 24 GiB system RAM minimum require separate evidence before they can be offered with this package. The RTX 5080 same-NUMA restrictions remain in effect for PyTorch, JupyterLab and vLLM.

## Rollout and automated verification

The policy took effect at **22:32:24 UTC on 25 December 2026** in control-plane and commercial release `phase172-full-gpu-20261225`. Production agents stayed at version 0.4.15. The encrypted backup passed its restore drill, integrity check and second-offsite-replica verification. The rollout verified the pre-existing financial and invitation totals, four historical legal acceptances, the two protected sites and their container identities, and public Coresome routes. The revised English and Romanian terms, billing and storage documents were published as new immutable versions.

All **553 backend and PostgreSQL tests** passed. Both frontend bundles built successfully. Documentation validation and browser acceptance passed, including distinct VRAM and system RAM totals, arbitrary GPU counts, the signed quote submission, desktop and mobile layouts, both themes, and lifecycle event streaming.

[Verified backup](evidence/phase17-2/backup.json) · [Production activation](evidence/phase17-2/activation.json) · [Browser acceptance](evidence/phase17-2/browser.json)

[Desktop hardware](evidence/phase17-2/hardware-desktop-light.png) · [Mobile review](evidence/phase17-2/review-mobile-dark.png). Screenshots use the browser test fixture.

## Five-GPU Rig 2 acceptance

The existing signed vLLM data-parallel environment reached READY on all five RTX 4090s with 40 vCPU, a 102,400 MiB cgroup memory limit and a 750 GiB encrypted workspace reservation. The driver and CUDA independently matched the allocated UUID set. Each GPU created a CUDA context and passed a device-memory write/read check. All five ranks ran a matrix multiply and verified the expected NCCL all-reduce result with PyTorch 2.14.0+cu130, CUDA 13.0 and NCCL 2.30.7.

The marker and exact storage allocation survived Stop and Start. The meter opened no usage interval during provisioning, one in each READY period and none while stopped or after termination. Termination released the workspace. Rig 2 reported 121,793 MiB of available memory after the collective, a full-memory-pressure average of zero over ten seconds and zero cgroup OOM kills in the sampled cgroup check. The probes exercised real compute and resource limits using a small workload.

## Concurrent production acceptance

All **20 GPUs were READY simultaneously** across eight isolated instances. Rig 2 ran five separate one-GPU instances. Rig 1, Rig 3 and Rig 4 each ran one signed Ubuntu + CUDA instance at their full hardware count. Before the fifth RTX 4090 was reserved, its miner still had the same container ID while four Rig 2 rentals were READY. Each canary passed exact device visibility, CUDA memory I/O and cgroup CPU/RAM checks.

| Host | GPUs allocated simultaneously | Instances | Total vCPU | Total system RAM | Included encrypted SSD |
| --- | ---: | ---: | ---: | ---: | ---: |
| Rig 1 | 4 | 1 | 28 | 64 GiB | 1,044 GiB |
| Rig 2 | 5 | 5 | 40 | 100 GiB | 751 GiB |
| Rig 3 | 6 | 1 | 42 | 96 GiB | 1,140 GiB |
| Rig 4 | 5 | 1 | 40 | 80 GiB | 1,180 GiB |

The Rig 2 quotas were four at 150 GiB and one at 151 GiB, reflecting current capacity at each reservation. Rig 2 had 121,899 MiB available and its ten-second full-memory-pressure average was zero with all five independent instances READY. The 20% SSD reserve and live admission checks continued to apply.

[Automated checks](evidence/phase17-2/tests.json)

## Cleanup and mining recovery

All nine test instances were permanently terminated. PostgreSQL showed zero active or orphan GPU claims, zero unreleased test workspaces and zero open test usage intervals. Ten READY usage intervals closed, including two for the five-GPU instance. The 11 pre-existing failed storage reservations remained fenced. Mining returned on all 20 cards with their original power limits and no new NVIDIA Xid errors during acceptance. By 22:53 UTC every miner had logged an accepted share since its current container started.

[Live GPU and lifecycle measurements](evidence/phase17-2/live-acceptance.json) · [Cleanup and metering](evidence/phase17-2/cleanup.json) · [Fresh mining shares](evidence/phase17-2/mining-recovery.json)

## Production catalog after cleanup

Production again advertised **20 available GPUs on four hosts**. Rig 2 offered all counts from one through five with Ubuntu + CUDA. The exact five-GPU vLLM data-parallel profile was also available, including the measured five-replica Qwen3 14B AWQ configuration. The public catalog keeps separate measured profiles for other counts and applications. A fresh five-GPU Ubuntu + CUDA quote was signed for 40 vCPU, 100 GiB system RAM, 750 GiB SSD at that sample and zero ongoing hourly charge while stopped.

[Production environment and model matrix](evidence/phase17-2/catalog.json) · [Signed five-GPU Qwen3 quote](evidence/phase17-2/qualified-quote.json) · [Production pricing screenshot](evidence/phase17-2/pricing-production.png)
