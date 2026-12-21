# GPU Sanitization Evidence — All Twenty Physical GPUs

Evidence captures: 2026-12-20 read-only fleet qualification, 2026-12-21 Rig 1
full-idle execution attempts, and 2026-12-21 post-maintenance fleet verification
(`2026-12-21T12:23:17Z`).

## Qualification result

All 20 production GPUs remain **`qualified_unsanitized`**. No hardware GPU
reset completed, and no PCIe/sysfs/bus reset, driver unload or reboot was
performed. The owner-approved Rig 1 full-idle maintenance was executed on
2026-12-21: the driver refused the exact-UUID `nvidia-smi --gpu-reset` command
even with no GPU clients and a 30.34-second continuous holder-free interval.
This is an honest limitation, not a sanitization success.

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

The 2026-12-21 Rig 1 execution additionally established:

- Rig 1 had zero active customer instances, zero GPU claims, scheduling
  disabled and `operator_state=MAINTENANCE` before maintenance;
- all four Rig 1 miners, the GPU monitor, `coresome-agent.service` and
  `nvidia-persistenced.service` were stopped without disturbing Rig 2–4;
- synthetic exact-UUID CUDA writer and scanner containers succeeded on the
  first ordered target `GPU-3dd0c76b-...` in attempts 2 and 3;
- three exact-UUID reset invocations returned NVIDIA driver code 255 with
  `GPU 00000000:B3:00.0: In use by another client`;
- attempt 4 started no CUDA workload before reset and verified 30.34 seconds
  of continuous holder-free state with no agent, monitor, persistenced,
  compute process or `nvidia-smi` client;
- the sequence stopped after the first target failed; the other three Rig 1
  UUIDs were not reset, and no Rig 2/3/4 GPU was touched;
- the final fleet snapshot showed 20/20 GPUs, 20/20 independent Pearl
  containers and compute processes, 320 W limits on all 20 GPUs, active host
  agents/persistence/monitor timers on all four hosts, zero Xid counts and the
  exact original container-ID sets unchanged on Rigs 2–4.

Machine-readable evidence:

- `docs/evidence/phase5_3/gpu-preflight-rig1.json`
- `docs/evidence/phase5_3/gpu-preflight-rig2.json`
- `docs/evidence/phase5_3/gpu-preflight-rig3.json`
- `docs/evidence/phase5_3/gpu-preflight-rig4.json`
- `docs/evidence/phase5_3/gpu-health-qualification.json`
- `docs/evidence/phase5_3/rig1-full-idle-before.json`
- `docs/evidence/phase5_3/rig1-full-idle-attempt1-failed.json`
- `docs/evidence/phase5_3/rig1-full-idle-attempt2-reset-refused.json`
- `docs/evidence/phase5_3/rig1-full-idle-attempt3-reset-refused-after-quiescence.json`
- `docs/evidence/phase5_3/rig1-full-idle-attempt4-reset-refused-no-prior-cuda.json`
- `docs/evidence/phase5_3/rig1-full-idle-summary.json`
- `docs/evidence/phase5_3/rig1-full-idle-post-fleet.json`
- `docs/evidence/phase5_3/rig1-full-idle-fence-restored.json`
- `docs/evidence/phase5_3/rig1-reset-cause-readonly.json`
- `docs/evidence/phase5_3/rig1-reset-cause-postcheck.json`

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

1. Engage NVIDIA/hardware support for the measured refusal on driver
   `580.178.04`, kernel `6.8.0-155-generic`, GPU BDF `0000:b3:00.0`, or
   evaluate dedicated isolated canary hardware with a measured supported
   sanitization path. Do not repeat the identical production command without
   new driver/vendor evidence.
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
restoration. **No hardware reset occurred.** The later owner-approved Rig 1
full-idle attempt stopped all sibling GPU clients and the host agent/monitor,
yet the driver still refused the exact-UUID reset as `In use by another
client`. The remaining route is vendor/driver investigation for this exact
driver/kernel/BDF combination or dedicated isolated canary hardware with a
measured supported sanitization path.

Evidence files:

- `docs/evidence/phase5_3/gpu-canary-rig1-c4883078-flr.json`
- `docs/evidence/phase5_3/gpu-canary-rig1-e2a3a153-flr.json`
- `docs/evidence/phase5_3/gpu-canary-rig1-3dd0c76b-flr.json`
- `docs/evidence/phase5_3/gpu-canary-rig1-3dd0c76b-flr-final.json`

## Final post-maintenance twenty-GPU matrix

Captured `2026-12-21T12:23:17Z` in
`docs/evidence/phase5_3/rig1-full-idle-post-fleet.json`. All 20 miner containers
are active, each exposes exactly one matching UUID, every device retains its
320 W limit and all four hosts report zero kernel Xid entries. Rig 2–4 retained
the exact original container IDs; Rig 1 was restored after the approved
maintenance sequence stopped at the first target.

| Rig | GPU UUID | Model | IOMMU / NUMA | Final miner ID | Exact UUID | 320 W | Procedure / result | Classification |
|---|---|---|---:|---|---|---|---|---|
| 1 | `GPU-3dd0c76b-d954-4dc9-7b87-1b2384b322ae` | RTX 4080 SUPER | 2 / 0 | `0705ab587569` | yes | yes | Full-idle exact-UUID reset refused by driver after 30.34 s quiescence; no reset; restored | `qualified_unsanitized` |
| 1 | `GPU-c4883078-f9cb-def5-46a3-559bfc229111` | RTX 4080 | 7 / 0 | `7f4f8045d746` | yes | yes | Sequence stopped after first target refusal; no reset; restored | `qualified_unsanitized` |
| 1 | `GPU-e2a3a153-00dc-ac83-badb-ce72f77e37bd` | RTX 4080 SUPER | 5 / 0 | `1011a56422f9` | yes | yes | Sequence stopped after first target refusal; no reset; restored | `qualified_unsanitized` |
| 1 | `GPU-efdf3787-4161-781d-77eb-2a325347a6bd` | RTX 4080 SUPER | 3 / 0 | `10b26eb1cd78` | yes | yes | Sequence stopped after first target refusal; no reset; restored | `qualified_unsanitized` |
| 2 | `GPU-06177836-e3bb-94f3-4a27-93c4de292fe6` | RTX 4090 | 0 / -1 | `a436ce2e350c` | yes | yes | Outside scope; untouched; read-only fleet check | `qualified_unsanitized` |
| 2 | `GPU-1ec8e934-9f53-ad06-d20c-20b151963b46` | RTX 4090 | 49 / -1 | `9df92a835980` | yes | yes | Outside scope; untouched; read-only fleet check | `qualified_unsanitized` |
| 2 | `GPU-26bda789-6e57-3c63-21b5-e09b564a35ca` | RTX 4090 | 15 / -1 | `b447837d008b` | yes | yes | Outside scope; untouched; read-only fleet check | `qualified_unsanitized` |
| 2 | `GPU-4d894d9b-859c-f833-0513-6f42e8c491be` | RTX 4090 | 13 / -1 | `983634803d15` | yes | yes | Outside scope; untouched; two historical remapped rows | `qualified_unsanitized` |
| 2 | `GPU-95d7455c-26bc-cbc8-90e6-0c6f79355311` | RTX 4090 | 2 / -1 | `1f6780ce5730` | yes | yes | Outside scope; untouched; read-only fleet check | `qualified_unsanitized` |
| 3 | `GPU-15f5fa6c-2058-17c3-89f8-dc2075380927` | RTX 5080 | 47 / 3 | `4a1828f70f2e` | yes | yes | Outside scope; untouched; read-only fleet check | `qualified_unsanitized` |
| 3 | `GPU-2804e3f2-bcc7-950c-3c56-103474b7ae03` | RTX 5080 | 15 / 1 | `8d511c314143` | yes | yes | Outside scope; untouched; read-only fleet check | `qualified_unsanitized` |
| 3 | `GPU-281bcb28-66ac-20fa-7a28-ac0a064b755f` | RTX 5080 | 32 / 2 | `ec673ca36ff5` | yes | yes | Outside scope; untouched; shared IOMMU reset domain | `qualified_unsanitized` |
| 3 | `GPU-5c86d729-b623-7d02-7b9f-dd6e25035c7d` | RTX 5080 | 30 / 2 | `ae7aaecefd6e` | yes | yes | Outside scope; untouched; read-only fleet check | `qualified_unsanitized` |
| 3 | `GPU-8473b220-75da-33f4-79f5-a1c442d95226` | RTX 5080 | 32 / 2 | `d4b932b9eb30` | yes | yes | Outside scope; untouched; shared IOMMU reset domain | `qualified_unsanitized` |
| 3 | `GPU-8939991c-0fdf-e964-83bb-0350e4382890` | RTX 5080 | 0 / 0 | `a4941b87e8a5` | yes | yes | Outside scope; untouched; read-only fleet check | `qualified_unsanitized` |
| 4 | `GPU-14adb696-1c6e-c7a8-e4f1-306bfb82118a` | RTX 5080 | 32 / 2 | `95c06cdf000a` | yes | yes | Outside scope; untouched; read-only fleet check | `qualified_unsanitized` |
| 4 | `GPU-56ecb253-e236-149b-015c-315783c66531` | RTX 5080 | 30 / 2 | `7076d1a557d6` | yes | yes | Outside scope; untouched; read-only fleet check | `qualified_unsanitized` |
| 4 | `GPU-665ab39b-4d12-ebd5-ebe4-08920b21dbc7` | RTX 5080 | 0 / 0 | `59cc581dc5f1` | yes | yes | Outside scope; untouched; read-only fleet check | `qualified_unsanitized` |
| 4 | `GPU-771d085f-6921-12e9-2f44-df31e78fdec8` | RTX 5080 | 47 / 3 | `48a2e0dc439b` | yes | yes | Outside scope; untouched; read-only fleet check | `qualified_unsanitized` |
| 4 | `GPU-bb8fe53c-aa4c-5a3d-ffa6-0377b25d678c` | RTX 5080 | 15 / 1 | `9ac3f9c2526e` | yes | yes | Outside scope; untouched; read-only fleet check | `qualified_unsanitized` |

## Rig 1 full-rig-idle execution

The approved procedure, exact UUID order, stop conditions and full execution
record are in [`RIG1_FULL_IDLE_SANITIZATION_PLAN.md`](RIG1_FULL_IDLE_SANITIZATION_PLAN.md).
The owner approved immediate Rig 1-only execution on 2026-12-21. The driver
refused the exact-UUID reset despite full-idle conditions; no reset occurred,
the sequence stopped, all four miners and services were restored, Rig 2–4 were
untouched, and Rig 1 returned to `NORMAL` after the final 20-GPU health check.
The current classification remains `qualified_unsanitized` for all 20 GPUs.

## Rig 1 reset-failure read-only causality diagnostics (2026-12-21)

A read-only investigation separated the two reset failure messages without
changing production state:

- `0000:65:00.0` / `GPU-e2a3a153` is the sole `boot_vga=1` and vgaarb owner;
  its reset is explicitly refused as the primary GPU.
- `0000:b3:00.0` / `GPU-3dd0c76b` has `boot_vga=0`, no active `/proc/fb` or
  `/dev/fb*`, only a bound dummy `vtconsole`, no display manager/X/Wayland,
  no open `/dev/dri` holder and no DRM debugfs client. Its `In use by another
  client` refusal is not explained by the primary boot VGA or an active
  framebuffer console.
- `nvidia_drm` and `nvidia_modeset` are loaded on all four GPUs with
  `modeset=Y` and `fbdev=Y`; `/lib/udev/rules.d/71-nvidia.rules` loads them on
  every NVIDIA PCI driver bind. NVIDIA's official DGX known-issues guidance
  identifies these modules as GPU client holders and unloads them before
  reset. This is the strongest evidence-backed cause of the B3 refusal; exact
  confirmation requires an approved runtime-unload canary while retaining
  `nvidia` and `nvidia_uvm`.

The host has no display manager and can run CUDA/Docker/SSH/Tailscale without
`nvidia_drm`/`nvidia_modeset`, but the current boot is not yet qualified as
fully headless: `CONFIG_DRM_SIMPLEDRM=y` and `CONFIG_FRAMEBUFFER_CONSOLE=y`
start a boot framebuffer before udev loads the NVIDIA KMS modules. A dedicated
non-NVIDIA auxiliary display GPU could remove the NVIDIA boot-VGA dependency,
but remains expected architecture rather than measured evidence. Full
evidence and proposed staged remediation/rollback are in
[`RIG1_RESET_CAUSE_DIAGNOSTICS.md`](RIG1_RESET_CAUSE_DIAGNOSTICS.md) and
`docs/evidence/phase5_3/rig1-reset-cause-readonly.json`.
