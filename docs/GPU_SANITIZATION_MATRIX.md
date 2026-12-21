# GPU Sanitization and Safe Handoff Matrix

## Current status

All 20 production GPUs are commercially qualified for the existing
trusted-internal Docker platform. **None has verified hardware sanitization**
within a defined threat model. The API/database default is
`qualified_unsanitized`; sanitization-sensitive workloads remain prohibited.
The scheduler has a `require_gpu_sanitization` gate that restricts allocation
to GPUs marked `sanitization_verified`.

Phase 4.1 update (2026-12-20): no production GPU reset, bus reset, NVIDIA
driver unload, reboot or destructive memory test was executed. The final
deployment preserved 20/20 mining GPUs and zero active claims. No row in this
matrix has been promoted to `sanitization_verified`; the honest production
classification remains `qualified_unsanitized` for all 20 devices.

Rig 1 full-rig-idle execution update (2026-12-21): the owner explicitly
approved and the platform executed the Rig 1-only full-idle qualification
procedure. The exact-UUID command `nvidia-smi --gpu-reset -i
GPU-3dd0c76b-d954-4dc9-7b87-1b2384b322ae` was refused by NVIDIA driver
`580.178.04` with `In use by another client` even after all four Rig 1 miners,
the monitor, host agent and `nvidia-persistenced` were stopped, no compute
processes or `/dev/nvidia*` holders remained, and a 30.34-second continuous
holder-free interval was verified. No hardware reset occurred. The sequence
stopped at the first target, all miners and services were restored, the fence
was released after 20/20 fleet health checks, and all 20 GPUs remain
`qualified_unsanitized`.

Stage 1 update (2026-12-21): the owner approved and the platform executed the
runtime-unload canary. With only `nvidia_drm` and `nvidia_modeset` unloaded and
`nvidia`/`nvidia_uvm` retained, the exact B3 reset returned code `0` and
`GPU 00000000:B3:00.0 was successfully reset.` All modules, CDI, services and
four miners were restored, the fleet returned to 20/20 mining at 320 W with
zero Xid, and Rig 1 was unfenced. The reset succeeded mechanically, but all 20
GPUs remain `qualified_unsanitized`; an accessible-memory scan and reset
success do not prove complete hardware VRAM sanitization.

Rig 4 Stage 2 update (2026-12-21): the owner prioritized Rig 4 for the first
persistent-headless canary. Its reversible one-shot bundle is prepared with
only `module_blacklist=nvidia_modeset,nvidia_drm`, preserving ASPEED and CUDA
modules, but the canary stopped before fence/install/reboot because IPMI LAN
channels 1 and 8 are unconfigured, no IPMI administrator is enabled and remote
BMC console recovery cannot be verified. Rig 4 and all 20 GPUs were left
untouched and mining. See [`RIG4_HEADLESS_CANARY_BLOCKER.md`](RIG4_HEADLESS_CANARY_BLOCKER.md).

## Phase 5 implementation update (2026-12-20)

The Phase 5 release adds an executable, fail-closed sanitization evidence path
without performing any production reset:

- control migration `019_phase5_gpu_sanitization.sql` adds append-only
  `gpu_sanitization_evidence` with a unique evidence digest per GPU UUID;
- `Orchestrator.record_gpu_sanitization()` accepts only a complete measured
  evidence contract for `PASSED`, including exact UUID verification, stopped
  workload, terminated processes, revoked sessions, released contexts, idle
  adjacent devices, synthetic marker write/recovery denial, post-cleanup CUDA,
  sibling preservation, no hardware-error increment, driver/kernel/reset
  mechanism, pre/post state and a SHA-256 synthetic marker;
- embedded credential/secret field names are rejected from evidence;
- `FAILED`, `RECOVERY_REQUIRED` and `UNSUPPORTED` outcomes automatically
  quarantine and commercially disqualify the exact GPU UUID while preserving
  any active fence for acknowledged cleanup;
- a manually quarantined GPU remains manually quarantined even if sanitization
  evidence later passes;
- a request/configuration `require_gpu_sanitization` gate prevents allocation
  of `qualified_unsanitized` devices when the sanitization-sensitive policy is
  active;
- `scripts/phase5/gpu_sanitization_preflight.py` is read-only and contains no
  reset, driver-unload, power, container or mining mutation path;
- `coresome-ctl record-gpu-sanitization` requires a private evidence file,
  explicit actor and separate approver, and records the evidence in one
  transaction.

The read-only preflight was executed on all four physical hosts. Redacted
machine-readable results are stored as
`docs/evidence/phase5/gpu-sanitization-preflight-rig1.json` through
`rig4.json`.

| Host | Driver / topology observed | GPU count | Active mining | Shared reset domain | Safe to reset now |
|---|---|---:|---:|---|---:|
| Rig 1 | 580.178.04; IOMMU groups 2,3,5,7; `flr bus` capabilities | 4 | 4/4 | none | 0 |
| Rig 2 | 580.178.04; IOMMU groups 0,2,13,15,49; `flr` capability | 5 | 5/5 | none; historical Remapped Rows on `GPU-4d894d9b` | 0 |
| Rig 3 | 580.178.04; groups 0,15,30,32,47; two GPUs share group 32 | 6 | 6/6 | group 32 | 0 |
| Rig 4 | 580.196.07; IOMMU groups 0,15,30,32,47; `flr` capability | 5 | 5/5 | none | 0 |

The preflight correctly reports `mutations_performed=false` and no GPU eligible
for reset while production mining is active. No actual sanitization run,
reset, marker-write test or driver reload has been executed in Phase 5.

### Remaining hardware gate

All 20 production devices remain `qualified_unsanitized`. The later Rig 1
full-rig-idle execution removed the mining-client constraint, but NVIDIA driver
`580.178.04` still refused the exact-UUID reset as `In use by another client`.
Until NVIDIA/hardware support provides a supported method for this
driver/kernel/BDF combination or a dedicated isolated canary measures one,
sanitization-sensitive workloads remain prohibited and the scheduler gate must
not be waived.

No production GPU reset, PCIe reset, driver unload, or destructive memory
test was run. Read-only assessment used
`scripts/phase2a2/assess-gpu-reset.py` on all four rigs on 2026-12-20. Full
per-host JSON is under `docs/evidence/phase4-gpu-reset-rig*.json`.

## Phase 5.3 live read-only requalification (2026-12-20)

The read-only preflight was repeated on all four hosts and all 20 exact GPU
UUIDs. The live snapshot confirmed 20/20 independent miners active, a 320 W
configured power limit on every GPU, and exact one-UUID CDI visibility inside
each corresponding miner container. No GPUs were eligible for a safe reset
while production mining was active. Rig 3 IOMMU group 32 still contains two
RTX 5080 GPUs, and Rig 2 `GPU-4d894d9b-859c-f833-0513-6f42e8c491be` still reports
two historical uncorrectable remapped rows.

The full per-UUID table, negotiated PCIe links, temperatures/draw, miner
container IDs and remaining limitation are recorded in
[`GPU_SANITIZATION_EVIDENCE.md`](GPU_SANITIZATION_EVIDENCE.md) and
`docs/evidence/phase5_3/gpu-health-qualification.json`. The classification
remains `qualified_unsanitized` for all 20 devices.

### Controlled canary result (2026-12-20)

Three Rig 1 canaries were tested with synthetic CUDA allocations and exact
one-UUID containers. The target miner was stopped each time and restored; all
sibling miner container IDs and all 320 W limits were preserved. NVIDIA
default FLR was refused on the two non-primary candidates: one because the
host `nvidia-persistenced` client held the device, and one because sibling GPU
mining clients remained active even after monitor/persistenced pause. The
other candidate was the boot/primary GPU. No reset, bus reset, driver unload
or host reboot occurred.

The single-GPU canary conclusion was operational, not a claim that the hardware
is incapable. The later full-rig-idle attempt removed the sibling-client
constraint and still received the driver's `In use by another client` refusal.
The remaining route is vendor/driver investigation for this exact
driver/kernel/BDF combination or dedicated isolated canary hardware with a
measured supported sanitization path. All 20 GPUs remain
`qualified_unsanitized`; sanitization-sensitive workloads remain prohibited.

The companion read-only `tools/phase4_hardware_inventory.py` run recorded:

| Host | CPU / virtualization flags | NUMA nodes | IOMMU groups visible | GPU families |
|---|---|---:|---:|---|
| Rig 1 | Intel i9-10980XE, `vmx` | 0 | 86 | 1 × RTX 4080, 3 × RTX 4080 SUPER |
| Rig 2 | AMD EPYC 7402P, `svm`, `sev`, `sev_es` | 0 | 65 | 5 × RTX 4090 |
| Rig 3 | AMD EPYC 7402, `svm`, `sev`, `sev_es` | 0-3 | 63 | 6 × RTX 5080 |
| Rig 4 | AMD EPYC 7402, `svm`, `sev`, `sev_es` | 0-3 | 63 | 5 × RTX 5080 |

No host had an explicit iommu kernel argument in `/proc/cmdline`; the kernel's
default configuration still exposed IOMMU groups and each GPU resolved to an
IOMMU group through sysfs. This is evidence of the current boot state, not a
claim that all DMA translation is configured or that VFIO is safe. No unsafe
ACS override or DMA-protection weakening was performed. Full machine-readable
inventory is in `docs/evidence/phase4-hardware-inventory-rig*.json`.

## Per-GPU handoff status

| Host | GPU UUID | Model | IOMMU group | Shared GPU group | FLR | Reset method | Handoff status | Reset safety |
|---|---|---|---:|---|---|---|---|---|
| Rig 1 | `GPU-c4883078-f9cb-def5-46a3-559bfc229111` | RTX 4080 | 7 | No | Yes | `flr bus` | `qualified_unsanitized` | full-idle sequence stopped at first UUID; no reset attempted |
| Rig 1 | `GPU-e2a3a153-00dc-ac83-badb-ce72f77e37bd` | RTX 4080 SUPER | 5 | No | Yes | `flr bus` | `qualified_unsanitized` | full-idle sequence stopped at first UUID; no reset attempted |
| Rig 1 | `GPU-3dd0c76b-d954-4dc9-7b87-1b2384b322ae` | RTX 4080 SUPER | 2 | No | Yes | `flr bus` | `qualified_unsanitized` | exact-UUID reset succeeded after runtime unload of `nvidia_drm`/`nvidia_modeset`; mechanical evidence only, not full sanitization |
| Rig 1 | `GPU-efdf3787-4161-781d-77eb-2a325347a6bd` | RTX 4080 SUPER | 3 | No | Yes | `flr bus` | `qualified_unsanitized` | full-idle sequence stopped at first UUID; no reset attempted |
| Rig 2 | `GPU-1ec8e934-9f53-ad06-d20c-20b151963b46` | RTX 4090 | 49 | No | Yes | `flr` | `qualified_unsanitized` | requires isolated canary |
| Rig 2 | `GPU-4d894d9b-859c-f833-0513-6f42e8c491be` | RTX 4090 | 13 | No | Yes | `flr` | `qualified_unsanitized` | historical Remapped Rows count 2; no production reset |
| Rig 2 | `GPU-26bda789-6e57-3c63-21b5-e09b564a35ca` | RTX 4090 | 15 | No | Yes | `flr` | `qualified_unsanitized` | requires isolated canary |
| Rig 2 | `GPU-06177836-e3bb-94f3-4a27-93c4de292fe6` | RTX 4090 | 0 | No | Yes | `flr` | `qualified_unsanitized` | requires isolated canary |
| Rig 2 | `GPU-95d7455c-26bc-cbc8-90e6-0c6f79355311` | RTX 4090 | 2 | No | Yes | `flr` | `qualified_unsanitized` | requires isolated canary |
| Rig 3 | `GPU-15f5fa6c-2058-17c3-89f8-dc2075380927` | RTX 5080 | 47 | No | Yes | `flr bus` | `qualified_unsanitized` | requires isolated canary |
| Rig 3 | `GPU-5c86d729-b623-7d02-7b9f-dd6e25035c7d` | RTX 5080 | 30 | No | Yes | `flr bus` | `qualified_unsanitized` | requires isolated canary |
| Rig 3 | `GPU-281bcb28-66ac-20fa-7a28-ac0a064b755f` | RTX 5080 | 32 | Yes | Yes | `flr bus` | `qualified_unsanitized` | shared reset domain |
| Rig 3 | `GPU-8473b220-75da-33f4-79f5-a1c442d95226` | RTX 5080 | 32 | Yes | Yes | `flr bus` | `qualified_unsanitized` | shared reset domain |
| Rig 3 | `GPU-2804e3f2-bcc7-950c-3c56-103474b7ae03` | RTX 5080 | 15 | No | Yes | `flr bus` | `qualified_unsanitized` | requires isolated canary |
| Rig 3 | `GPU-8939991c-0fdf-e964-83bb-0350e4382890` | RTX 5080 | 0 | No | Yes | `flr bus` | `qualified_unsanitized` | requires isolated canary |
| Rig 4 | `GPU-771d085f-6921-12e9-2f44-df31e78fdec8` | RTX 5080 | 47 | No | Yes | `flr` | `qualified_unsanitized` | requires isolated canary |
| Rig 4 | `GPU-56ecb253-e236-149b-015c-315783c66531` | RTX 5080 | 30 | No | Yes | `flr` | `qualified_unsanitized` | requires isolated canary |
| Rig 4 | `GPU-14adb696-1c6e-c7a8-e4f1-306bfb82118a` | RTX 5080 | 32 | No | Yes | `flr` | `qualified_unsanitized` | requires isolated canary |
| Rig 4 | `GPU-bb8fe53c-aa4c-5a3d-ffa6-0377b25d678c` | RTX 5080 | 15 | No | Yes | `flr` | `qualified_unsanitized` | requires isolated canary |
| Rig 4 | `GPU-665ab39b-4d12-ebd5-ebe4-08920b21dbc7` | RTX 5080 | 0 | No | Yes | `flr` | `qualified_unsanitized` | requires isolated canary |

FLR capability is hardware evidence only, not a production reset guarantee.
Rig 3's two GPUs in IOMMU group 32 share a reset domain. Rig 2's
`GPU-4d894d9b` has a historical uncorrectable Remapped Rows counter of 2 and
must not be reset while the rig is producing.

## Safe handoff procedure for trusted-internal reuse

1. Confirm the workload/container is stopped and the allocation fence is
   acknowledged by the agent.
2. Confirm no customer container, OpenSSH process, LUKS mapping, or NVIDIA
   compute process remains for that allocation. Do not use `nvidia-smi`
   health alone as sanitization proof.
3. Do not reset a GPU while any GPU in a shared IOMMU/PCIe reset dependency is
   active. Run resets only inside an explicitly approved, fenced maintenance
   procedure that names the exact UUID and stop conditions.
4. Release only the exact GPU UUIDs and restart the corresponding independent
   miner unit. Preserve all unrelated mining container IDs.
5. Record the GPU as `qualified_unsanitized`; it remains usable only for the
   approved trusted-internal model. It is not `sanitization_verified`.
6. If stop/cleanup evidence is uncertain, keep the claim/quarantine fence
   and require acknowledged recovery; never advertise the GPU as available.

## Future isolated-canary qualification

Only dedicated canary hardware with no mining or customer workload may run:

- a disposable CUDA allocation filled with a unique synthetic byte pattern
  (never real customer data), followed by destruction of all contexts and
  verification of process/context termination;
- the vendor-supported reset/sanitization path for the exact GPU, recording
  driver state, Xid, Remapped Rows, temperature, power, and PCIe link;
- a fresh context under a separate test identity that scans only synthetic
  uninitialized allocations; a single allocator result is not proof;
- sibling-GPU and unrelated-process preservation checks, including shared
  PCIe/IOMMU topology;
- repetition on every GPU family/board/driver pair before changing status.

Until that exists, the honest status is **not sanitized**. The platform must
disclose the limitation and prohibit sanitization-sensitive workloads.

## Dedicated isolated-canary qualification requirement

No approval was requested automatically because any reset on a production rig
is disruptive. When isolated canary hardware or an approved maintenance
window with all adjacent GPUs idle is available, the procedure must:

1. record the exact GPU UUID, PCIe functions, IOMMU/reset dependencies,
   driver/kernel version, temperature, power, Xid and Remapped Rows state;
2. allocate a disposable synthetic workload containing only unique test
   markers, never customer weights, prompts, files or memory contents;
3. confirm context destruction, no residual process/container, ownership
   fence acknowledgment and absence of adjacent active workloads;
4. execute only the vendor-supported reset/sanitization path approved for
   that GPU family, logging every driver/kernel event and checking sibling
   GPU preservation after each step;
5. start a new identity/context and evaluate only synthetic uninitialized
   allocations plus whether any prior marker is reachable; a negative scan is
   evidence for the tested threat model, not proof of all hardware state;
6. repeat on each GPU family/board/driver revision, record results under
   `docs/evidence/`, then update the per-GPU status: `sanitization_verified`,
   `recovery_required`, `unsupported` or `quarantined`.

Until step 6 succeeds and is independently reviewed, no GPU is released to a
new untrusted customer on the basis of a standalone process kill, `nvidia-smi`
result, FLR capability or memory-marker scan alone.

## Rig 1 full-rig-idle execution

The exact Rig 1 host, UUID, PCIe, IOMMU and NUMA topology, preparation,
sequential synthetic-test and exact-UUID FLR procedure, downtime estimate,
risk controls, recovery and rollback are in
[`RIG1_FULL_IDLE_SANITIZATION_PLAN.md`](RIG1_FULL_IDLE_SANITIZATION_PLAN.md).

The owner approved and the maintenance was executed on 2026-12-21 for Rig 1
only. The exact-UUID reset for the first ordered target was refused by the
driver despite a verified full-idle, holder-free state; no reset occurred. The
sequence stopped, services and all four miners were restored, Rig 2–4 were
untouched, the fence was released, and all 20 GPUs remain
`qualified_unsanitized`. The exact attempts, timestamps, device-holder history,
final fleet checks and limitations are in
`docs/evidence/phase5_3/rig1-full-idle-summary.json` and
[`GPU_SANITIZATION_EVIDENCE.md`](GPU_SANITIZATION_EVIDENCE.md).

## Rig 1 reset-failure root-cause diagnostics (2026-12-21; Stage 1 completed)

Two failure classes were confirmed:

- `GPU-e2a3a153` at `0000:65:00.0` is the only `boot_vga=1` device and has the
  separate reset error `GPU 00000000:65:00.0 is the primary GPU`;
- the failed full-idle target `GPU-3dd0c76b` at `0000:b3:00.0` has
  `boot_vga=0`; there is no active fbcon, framebuffer device, display manager,
  Xorg/Wayland or DRM client. Its `In use by another client` error is instead
  caused by continuously loaded `nvidia_drm` and `nvidia_modeset` (modeset/fbdev
  enabled and autoloaded by udev), which NVIDIA documents as GPU client holders
  before reset. Stage 1 confirmed this: unloading only those two modules while
  keeping `nvidia` and `nvidia_uvm` loaded made the exact B3 reset succeed.

The board is an ASUS WS X299 PRO with BIOS 4803, no onboard display device and
no non-NVIDIA VGA/BMC controller. A non-NVIDIA auxiliary display GPU could move
the firmware boot-VGA role off the NVIDIA fleet, but it would not by itself fix
the `nvidia_drm`/`nvidia_modeset` client issue. The read-only diagnostic phase
made no production change; the separately approved Stage 1 canary temporarily
unloaded and fully restored those two modules. All 20 GPUs remain
`qualified_unsanitized`. Full evidence, headless
feasibility, Stage 1 result and rollback plan are in
[`RIG1_RESET_CAUSE_DIAGNOSTICS.md`](RIG1_RESET_CAUSE_DIAGNOSTICS.md) and
`docs/evidence/phase5_3/rig1-stage1-summary.json`.
