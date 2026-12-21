# GPU Sanitization Evidence — All Twenty Physical GPUs

Evidence captures: 2026-12-20 (latest read-only qualification snapshot
`2026-12-20T19:51:02Z`)

## Qualification result

All 20 production GPUs remain **`qualified_unsanitized`**. No GPU reset, PCIe
reset, sysfs reset, driver unload, reboot, destructive memory-marker test or
maintenance procedure was performed. This is an honest limitation, not a
sanitization success.

The live read-only checks established:

- 4/4 hosts and 20/20 physical GPU UUIDs matched the fleet inventory;
- each of the 20 independent Pearl miner containers exposed **exactly one**
  GPU UUID matching its unit and the host CDI selection;
- all 20 independent mining units were active and all 20 power limits were
  configured to 320 W;
- 0/20 GPUs were eligible for a reset while production mining was active;
- Rig 3 `GPU-281bcb28-...` and `GPU-8473b220-...` share IOMMU group 32 and a
  reset domain;
- Rig 2 `GPU-4d894d9b-...` reports two historical uncorrectable remapped rows;
- no unsupported reset path was attempted.

Machine-readable evidence:

- `docs/evidence/phase5_3/gpu-preflight-rig1.json`
- `docs/evidence/phase5_3/gpu-preflight-rig2.json`
- `docs/evidence/phase5_3/gpu-preflight-rig3.json`
- `docs/evidence/phase5_3/gpu-preflight-rig4.json`
- `docs/evidence/phase5_3/gpu-health-qualification.json`

## Per-GPU qualification table

`[N/A]` is the value reported by the driver for a non-ECC query and does not
mean verified sanitization. The container ID is the independent Pearl mining
container observed at capture; it is preserved during normal allocation
lifecycle activity.

| Rig | GPU UUID | Model | Driver | IOMMU / NUMA | PCIe now / max | Reset evidence | Mining container | Exact-isolation | Remapped uncorrectable | Temp / draw | Sanitization |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Rig 1 | `GPU-c4883078-f9cb-def5-46a3-559bfc229111` | RTX 4080 | 580.178.04 | 7 / 0 | 8.0 x16 / 16.0 x16 | flr bus | `d200d97e7251` | yes | `[N/A]` | 77 C / 319.04 W | `qualified_unsanitized` |
| Rig 1 | `GPU-e2a3a153-00dc-ac83-badb-ce72f77e37bd` | RTX 4080 SUPER | 580.178.04 | 5 / 0 | 8.0 x16 / 16.0 x16 | flr bus | `d881091e1eb1` | yes | `[N/A]` | 74 C / 319.44 W | `qualified_unsanitized` |
| Rig 1 | `GPU-3dd0c76b-d954-4dc9-7b87-1b2384b322ae` | RTX 4080 SUPER | 580.178.04 | 2 / 0 | 8.0 x8 / 16.0 x16 | flr bus | `21eea73a1a02` | yes | `[N/A]` | 70 C / 318.65 W | `qualified_unsanitized` |
| Rig 1 | `GPU-efdf3787-4161-781d-77eb-2a325347a6bd` | RTX 4080 SUPER | 580.178.04 | 3 / 0 | 8.0 x8 / 16.0 x16 | flr bus | `23654f4fe53e` | yes | `[N/A]` | 75 C / 318.31 W | `qualified_unsanitized` |
| Rig 2 | `GPU-1ec8e934-9f53-ad06-d20c-20b151963b46` | RTX 4090 | 580.178.04 | 49 / -1 | 16.0 x8 / 16.0 x16 | flr | `28ec8f39e85f` | yes | 0 | 69 C / 308.48 W | `qualified_unsanitized` |
| Rig 2 | `GPU-4d894d9b-859c-f833-0513-6f42e8c491be` | RTX 4090 | 580.178.04 | 13 / -1 | 16.0 x16 / 16.0 x16 | flr | `a0a78b9c4c7c` | yes | **2** | 74 C / 319.81 W | `qualified_unsanitized` |
| Rig 2 | `GPU-26bda789-6e57-3c63-21b5-e09b564a35ca` | RTX 4090 | 580.178.04 | 15 / -1 | 8.0 x16 / 16.0 x16 | flr | `0919f9209135` | yes | 0 | 64 C / 275.14 W | `qualified_unsanitized` |
| Rig 2 | `GPU-06177836-e3bb-94f3-4a27-93c4de292fe6` | RTX 4090 | 580.178.04 | 0 / -1 | 16.0 x16 / 16.0 x16 | flr | `993dcf646cde` | yes | 0 | 63 C / 318.96 W | `qualified_unsanitized` |
| Rig 2 | `GPU-95d7455c-26bc-cbc8-90e6-0c6f79355311` | RTX 4090 | 580.178.04 | 2 / -1 | 16.0 x16 / 16.0 x16 | flr | `1f6780ce5730` | yes | 0 | 62 C / 319.44 W | `qualified_unsanitized` |
| Rig 3 | `GPU-15f5fa6c-2058-17c3-89f8-dc2075380927` | RTX 5080 | 580.178.04 | 47 / 3 | 8.0 x16 / 32.0 x16 | flr bus | `0220bbf26a7d` | yes | `[N/A]` | 74 C / 298.23 W | `qualified_unsanitized` |
| Rig 3 | `GPU-5c86d729-b623-7d02-7b9f-dd6e25035c7d` | RTX 5080 | 580.178.04 | 30 / 2 | 8.0 x16 / 32.0 x16 | flr bus | `18f41d5c6c2f` | yes | `[N/A]` | 78 C / 296.77 W | `qualified_unsanitized` |
| Rig 3 | `GPU-281bcb28-66ac-20fa-7a28-ac0a064b755f` | RTX 5080 | 580.178.04 | **32 / 2** | 8.0 x8 / 32.0 x16 | flr bus | `16128296bcc6` | yes | `[N/A]` | 68 C / 311.72 W | `qualified_unsanitized` |
| Rig 3 | `GPU-8473b220-75da-33f4-79f5-a1c442d95226` | RTX 5080 | 580.178.04 | **32 / 2** | 8.0 x8 / 32.0 x16 | flr bus | `445c124c5cc8` | yes | `[N/A]` | 74 C / 320.03 W | `qualified_unsanitized` |
| Rig 3 | `GPU-2804e3f2-bcc7-950c-3c56-103474b7ae03` | RTX 5080 | 580.178.04 | 15 / 1 | 8.0 x8 / 32.0 x16 | flr bus | `8d511c314143` | yes | `[N/A]` | 80 C / 294.73 W | `qualified_unsanitized` |
| Rig 3 | `GPU-8939991c-0fdf-e964-83bb-0350e4382890` | RTX 5080 | 580.178.04 | 0 / 0 | 8.0 x8 / 32.0 x16 | flr bus | `a4941b87e8a5` | yes | `[N/A]` | 76 C / 292.98 W | `qualified_unsanitized` |
| Rig 4 | `GPU-771d085f-6921-12e9-2f44-df31e78fdec8` | RTX 5080 | 580.196.07 | 47 / 3 | 8.0 x16 / 32.0 x16 | flr | `48a2e0dc439b` | yes | `[N/A]` | 75 C / 320.01 W | `qualified_unsanitized` |
| Rig 4 | `GPU-56ecb253-e236-149b-015c-315783c66531` | RTX 5080 | 580.196.07 | 30 / 2 | 8.0 x16 / 32.0 x16 | flr | `225c425d13a9` | yes | `[N/A]` | 75 C / 319.94 W | `qualified_unsanitized` |
| Rig 4 | `GPU-14adb696-1c6e-c7a8-e4f1-306bfb82118a` | RTX 5080 | 580.196.07 | 32 / 2 | 5.0 x16 / 32.0 x16 | flr | `53554a328dc6` | yes | `[N/A]` | 69 C / 320.02 W | `qualified_unsanitized` |
| Rig 4 | `GPU-bb8fe53c-aa4c-5a3d-ffa6-0377b25d678c` | RTX 5080 | 580.196.07 | 15 / 1 | 8.0 x8 / 32.0 x16 | flr | `9ac3f9c2526e` | yes | `[N/A]` | 73 C / 320.01 W | `qualified_unsanitized` |
| Rig 4 | `GPU-665ab39b-4d12-ebd5-ebe4-08920b21dbc7` | RTX 5080 | 580.196.07 | 0 / 0 | 8.0 x16 / 32.0 x16 | flr | `59cc581dc5f1` | yes | `[N/A]` | 74 C / 319.99 W | `qualified_unsanitized` |

## What the evidence does and does not prove

It proves current identity, driver version, topology, negotiated link, active
mining process, exact container-to-UUID exposure, configured power limit and
the absence of an executed reset. It does **not** prove that inaccessible or
reserved GPU memory was cleared, that every allocator returns zeroed memory, or
that a reset will succeed without affecting siblings.

`flr`/`bus` in sysfs is reset-method capability, not safety proof. A reset
experiment must occur only on an explicitly isolated canary or in an approved
maintenance window with adjacent GPUs idle. A marker scan after a CUDA
allocation is not a substitute for NVIDIA-supported sanitization.

## Required next qualification

1. Owner selects dedicated canary hardware or approves an exact production
   maintenance window with one UUID, downtime, adjacent-device impact,
   rollback and mining-restoration plan.
2. Start with an isolated GPU; never run a broad reset.
3. Record pre-state Xid, remapped rows, ECC, temperature, power, PCIe, IOMMU,
   kernel and driver.
4. Use synthetic markers only, revoke access, stop the previous workload,
   confirm context/process termination and execute only the vendor-supported
   procedure.
5. Verify post-state CUDA, siblings, hardware counters and preserved unrelated
   miner container IDs, then restore the exact GPU's miner.
6. Record evidence through the existing append-only sanitization contract. Keep
   `qualified_unsanitized` unless the tested threat model and evidence justify a
   stronger classification.

Until then, sanitization-sensitive workloads are prohibited by policy and the
scheduler's `require_gpu_sanitization` gate.

## Controlled canary attempts — 2026-12-20

The owner authorized controlled single-GPU maintenance. The qualification
script stopped only the target miners, used a read-only image ID, ran an
unprivileged container with no network, no mounts, no capabilities and only the
exact CDI UUID, wrote an 8 GiB synthetic marker, scanned an uninitialized
allocation from a different UID, and always restored the miner. No host reboot,
driver unload, bus reset or broad reset was performed.

Three Rig 1 devices were evaluated as canaries:

| UUID | Synthetic work | NVIDIA default FLR result | Recovery |
|---|---|---|---|
| `GPU-c4883078-f9cb-def5-46a3-559bfc229111` | Target stopped; 1 GiB accessible marker scan | Refused: `nvidia-persistenced` held `/dev/nvidia0` | Miner, all GPUs and 320 W limits restored |
| `GPU-e2a3a153-00dc-ac83-badb-ce72f77e37bd` | Target stopped; 8 GiB marker and uninitialized scan | Refused: device is primary/boot GPU | Miner, all GPUs and 320 W limits restored |
| `GPU-3dd0c76b-d954-4dc9-7b87-1b2384b322ae` | Target stopped; repeated 8 GiB marker and uninitialized scans | Refused: in use by another client even with target monitor/persistenced paused; sibling miners on the same host driver remain clients | Miner, monitor, persistenced, all GPUs and 320 W limits restored |

The mechanical evidence proves exact target isolation, clean process exit,
successful real CUDA allocations, clean sibling container preservation and safe
restoration. **No hardware reset occurred.** NVIDIA's per-GPU reset path is
therefore unsupported on a live multi-GPU mining host without stopping sibling
GPU clients across the rig. That host-wide interruption was not authorized and
was not performed. The remaining route is dedicated isolated canary hardware
or a separately approved full-rig-idle maintenance window.

Evidence files:

- `docs/evidence/phase5_3/gpu-canary-rig1-c4883078-flr.json`
- `docs/evidence/phase5_3/gpu-canary-rig1-e2a3a153-flr.json`
- `docs/evidence/phase5_3/gpu-canary-rig1-3dd0c76b-flr.json`
- `docs/evidence/phase5_3/gpu-canary-rig1-3dd0c76b-flr-final.json`

## Final post-canary twenty-GPU matrix

Captured `2026-12-20T20:32:57Z` in
`docs/evidence/phase5_3/final-gpu-state.json`. All 20 miner containers are
active, each exposes exactly one matching UUID, and every device retains its
320 W limit.

| Rig | GPU UUID | Model | IOMMU / NUMA | Final miner ID | Exact UUID | 320 W | Procedure / result | Classification |
|---|---|---|---:|---|---|---|---|---|
| 1 | `GPU-3dd0c76b-d954-4dc9-7b87-1b2384b322ae` | RTX 4080 SUPER | 2 / 0 | `ac6363d64d9b` | yes | yes | 8 GiB scans; FLR refused with sibling clients active; restored | `qualified_unsanitized` |
| 1 | `GPU-c4883078-f9cb-def5-46a3-559bfc229111` | RTX 4080 | 7 / 0 | `d12d30730d96` | yes | yes | 1 GiB scan; FLR refused by persistenced client; restored | `qualified_unsanitized` |
| 1 | `GPU-e2a3a153-00dc-ac83-badb-ce72f77e37bd` | RTX 4080 SUPER | 5 / 0 | `3ae1903e86d2` | yes | yes | 8 GiB scan; FLR refused as primary GPU; restored | `qualified_unsanitized` |
| 1 | `GPU-efdf3787-4161-781d-77eb-2a325347a6bd` | RTX 4080 SUPER | 3 / 0 | `23654f4fe53e` | yes | yes | Read-only; no reset attempted after canary constraint established | `qualified_unsanitized` |
| 2 | `GPU-06177836-e3bb-94f3-4a27-93c4de292fe6` | RTX 4090 | 0 / -1 | `993dcf646cde` | yes | yes | Read-only; no reset attempted | `qualified_unsanitized` |
| 2 | `GPU-1ec8e934-9f53-ad06-d20c-20b151963b46` | RTX 4090 | 49 / -1 | `28ec8f39e85f` | yes | yes | Read-only; no reset attempted | `qualified_unsanitized` |
| 2 | `GPU-26bda789-6e57-3c63-21b5-e09b564a35ca` | RTX 4090 | 15 / -1 | `0919f9209135` | yes | yes | Read-only; no reset attempted | `qualified_unsanitized` |
| 2 | `GPU-4d894d9b-859c-f833-0513-6f42e8c491be` | RTX 4090 | 13 / -1 | `a0a78b9c4c7c` | yes | yes | Read-only; no reset attempted; two historical remapped rows | `qualified_unsanitized` |
| 2 | `GPU-95d7455c-26bc-cbc8-90e6-0c6f79355311` | RTX 4090 | 2 / -1 | `1f6780ce5730` | yes | yes | Read-only; no reset attempted | `qualified_unsanitized` |
| 3 | `GPU-15f5fa6c-2058-17c3-89f8-dc2075380927` | RTX 5080 | 47 / 3 | `0220bbf26a7d` | yes | yes | Read-only; no reset attempted | `qualified_unsanitized` |
| 3 | `GPU-2804e3f2-bcc7-950c-3c56-103474b7ae03` | RTX 5080 | 15 / 1 | `8d511c314143` | yes | yes | Read-only; no reset attempted | `qualified_unsanitized` |
| 3 | `GPU-281bcb28-66ac-20fa-7a28-ac0a064b755f` | RTX 5080 | 32 / 2 | `16128296bcc6` | yes | yes | Read-only; shared IOMMU reset domain | `qualified_unsanitized` |
| 3 | `GPU-5c86d729-b623-7d02-7b9f-dd6e25035c7d` | RTX 5080 | 30 / 2 | `18f41d5c6c2f` | yes | yes | Read-only; no reset attempted | `qualified_unsanitized` |
| 3 | `GPU-8473b220-75da-33f4-79f5-a1c442d95226` | RTX 5080 | 32 / 2 | `445c124c5cc8` | yes | yes | Read-only; shared IOMMU reset domain | `qualified_unsanitized` |
| 3 | `GPU-8939991c-0fdf-e964-83bb-0350e4382890` | RTX 5080 | 0 / 0 | `a4941b87e8a5` | yes | yes | Read-only; no reset attempted | `qualified_unsanitized` |
| 4 | `GPU-14adb696-1c6e-c7a8-e4f1-306bfb82118a` | RTX 5080 | 32 / 2 | `53554a328dc6` | yes | yes | Read-only; no reset attempted | `qualified_unsanitized` |
| 4 | `GPU-56ecb253-e236-149b-015c-315783c66531` | RTX 5080 | 30 / 2 | `225c425d13a9` | yes | yes | Read-only; no reset attempted | `qualified_unsanitized` |
| 4 | `GPU-665ab39b-4d12-ebd5-ebe4-08920b21dbc7` | RTX 5080 | 0 / 0 | `59cc581dc5f1` | yes | yes | Read-only; no reset attempted | `qualified_unsanitized` |
| 4 | `GPU-771d085f-6921-12e9-2f44-df31e78fdec8` | RTX 5080 | 47 / 3 | `48a2e0dc439b` | yes | yes | Read-only; no reset attempted | `qualified_unsanitized` |
| 4 | `GPU-bb8fe53c-aa4c-5a3d-ffa6-0377b25d678c` | RTX 5080 | 15 / 1 | `9ac3f9c2526e` | yes | yes | Read-only; no reset attempted | `qualified_unsanitized` |

## Rig 1 full-rig-idle plan

The concrete procedure for making Rig 1 fully idle, testing and resetting
each exact UUID sequentially, restoring mining and handling failure is in
[`RIG1_FULL_IDLE_SANITIZATION_PLAN.md`](RIG1_FULL_IDLE_SANITIZATION_PLAN.md).
It requests explicit approval for the proposed Rig 1-only window
**2026-12-22 02:00–04:00 UTC** and does not authorize a host reboot, bus reset,
driver unload or any change to Rig 2/3/4. The current classification remains
`qualified_unsanitized` for all 20 GPUs.
