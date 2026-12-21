# Rig 1 Stage 1 Runtime-Unload Canary Report

Date: 2026-12-21 UTC

Status: **COMPLETED — B3 RESET SUCCEEDED; ALL STATE RESTORED**

Approval reference: `owner-approval-2026-12-21-rig1-stage1`

Machine-readable summary:
`docs/evidence/phase5_3/rig1-stage1-summary.json`.

## Scope

The owner approved only the Rig 1 Stage 1 experiment on
`GPU-3dd0c76b-d954-4dc9-7b87-1b2384b322ae` at PCI BDF `0000:b3:00.0`. The test
unloaded only `nvidia_drm` and `nvidia_modeset`, preserved `nvidia` and
`nvidia_uvm`, regenerated and validated CDI, attempted one exact-UUID reset, and
restored the original module, CDI and service state. No reboot, GRUB, BIOS,
driver-version change, PCIe bus reset, forced module removal or change to Rigs
2–4 was permitted or performed.

## Preconditions

- Rig 1 was fenced as `MAINTENANCE` at `2026-12-21T13:14:44Z`.
- `scheduling_enabled=false`; zero active Rig 1 customer instances and zero GPU
  claims; all four Rig 1 GPUs were in `MINING` before quiesce.
- The target was confirmed as `boot_vga=0` at `0000:b3:00.0`; the primary
  `boot_vga=1` GPU at `0000:65:00.0` was explicitly excluded.
- Exact qualification image ID:
  `sha256:4e13bfe7565ab1b6190e16b5fe152071e4b96f86b2c5f6aba8e0fef6124bc0dd`.
- The four Pearl miners, GPU monitor, `coresome-agent.service` and
  `nvidia-persistenced.service` were stopped on Rig 1 only.

## Attempt 1 — safe abort before reset

Attempt 1 unloaded `nvidia_drm` and `nvidia_modeset` successfully with
non-forced `rmmod`; `nvidia` and `nvidia_uvm` remained loaded and all four GPUs
remained visible. The script aborted before reset because its strict CDI check
rejected the devtmpfs `/dev/nvidia-modeset` node remaining after the runtime
module unload. `nvidia-ctk` had retained that stale node as a global CDI edit,
while the exact GPU UUID blocks correctly contained only `/dev/nvidiaN` and no
`/dev/dri` nodes.

No reset was attempted. Modules, CDI, services and all four miners were
restored. The validation was corrected to require exact per-UUID isolation and
absence of `/dev/dri`, while recording the stale devtmpfs node as an observation
rather than a live module client. Evidence:
`docs/evidence/phase5_3/rig1-stage1-execution-attempt1.json`.

## Attempt 2 — reset succeeded

Module state and reset result:

| Item | Result |
|---|---|
| `rmmod nvidia_drm` | return code `0`, duration `0.786 s` |
| `rmmod nvidia_modeset` | return code `0`, duration `0.030 s` |
| `nvidia` after unload | loaded |
| `nvidia_uvm` after unload | loaded |
| `nvidia_drm` after unload | absent |
| `nvidia_modeset` after unload | absent |
| DRM card/render nodes after unload | absent |
| Stale `/dev/nvidia-modeset` node | present, module absent, no holders |
| CDI exact UUID mappings | each UUID mapped only to its `/dev/nvidiaN` |
| Reset command | `nvidia-smi --gpu-reset -i GPU-3dd0c76b-d954-4dc9-7b87-1b2384b322ae` |
| Reset return code | `0` |
| Reset stdout | `GPU 00000000:B3:00.0 was successfully reset.\nAll done.` |
| Reset duration | `4.577 s` |
| Kernel Xid after reset | `0` |
| Post-reset GPU visibility | all four GPUs visible; target 0 MiB VRAM used, 320 W limit, 35 C |

Immediately before reset, the host agent, monitor, persistenced and miners were
inactive, compute and `nvidia-smi` process lists were empty, `fuser` returned
no holders for every `/dev/nvidia*` node, the process-device-FD scan returned
zero entries, and that holder-free state was continuous for 5.31 seconds.

The exact UUID reset succeeded only after the display/KMS modules were unloaded
while the CUDA core modules remained loaded. This experimentally confirms that
the earlier B3 `In use by another client` refusal was caused by
`nvidia_drm`/`nvidia_modeset`, not by the primary boot-VGA GPU or an active
Linux framebuffer console.

## Synthetic CUDA and CDI validation

The CDI specification regenerated after the unload was used directly by Docker
containers with exactly `nvidia.com/gpu=GPU-3dd0c76b-d954-4dc9-7b87-1b2384b322ae`:

- **8 GiB writer (`65534:65534`)** passed. It exposed exactly one GPU, the target
  UUID, allocated 8 GiB, synchronized and verified synthetic markers.
- **Fresh-UID scanner `scan_2` (`65532:65532`)** passed. It allocated 8 GiB,
  reported `sequence_hits=0`, `marker1_hits=0`, `marker2_hits=0`, CUDA
  post-cleanup check `true`, and only the target UUID visible.
- **Three-round scanner `scan_1` (`65533:65533`)** failed with a PyTorch
  `CUDA out of memory` error in its second round. The traceback identified the
  scanner process itself holding 8.28 GiB from round one because the Python
  views `chunk`, `a` and `b` retained the base tensor after `del pairs`. This
  was a test-harness defect, not a GPU or reset failure. The scanner now drops
  the views before deleting the base tensor; the fix is in commit `d7a2e54`.

The writer and `scan_2` runs verify Docker/CDI and CUDA functionality without
`nvidia_drm`/`nvidia_modeset`. The reset and accessible-memory results remain
mechanical evidence only and do not prove that inaccessible or reserved VRAM
was cleared.

## Restoration and final fleet verification

Restoration completed successfully:

- `nvidia_modeset` and `nvidia_drm` were reloaded; `/dev/dri` nodes and
  `nvidia_drm.modeset=Y`/`fbdev=Y` returned.
- CDI was regenerated and validated with DRM device paths restored.
- `nvidia-persistenced`, GPU monitor, `coresome-agent.service`, and all four
  independent Pearl miner units were restored.
- Four Rig 1 GPU compute processes and four independent miner containers were
  active; all four GPUs retained 320 W limits.
- Kernel Xid count remained zero; temperatures were present.
- The final fleet check confirmed 20/20 GPUs, 20/20 Pearl containers, 20/20 CUDA
  compute processes, 320 W limits, all four control-plane agents, persistence
  and monitor timers active, zero Xid, and unchanged container IDs on Rigs 2–4.
- `coresome.eu`, `zecelaexamene.ro` and `zecelainfo.ro` each returned HTTP 200
  over valid HTTPS.
- Rig 1 returned to `operator_state=NORMAL` and `scheduling_enabled=true` at
  `2026-12-21T13:21:45Z`.

All temporary remote module/CDI backup files and uploaded test artifacts were
removed after verification.

## Classification and next step

The B3 causal question is answered: `nvidia_drm` and `nvidia_modeset` were the
cause of its `In use by another client` refusal. The primary `0000:65:00.0`
GPU remains a separate boot-VGA reset dependency and was not reset.

All 20 GPUs remain `qualified_unsanitized`. Recommended next steps:

1. Do not repeat the completed B3 runtime reset; its causal objective is met.
2. If persistent headless operation from boot is required, approve a separate
   Stage 2 one-shot boot canary that prevents `nvidia-modeset`/`nvidia-drm`
   autoload, evaluates built-in `simpledrm`/`fbcon` handling, verifies serial or
   physical recovery, and repeats workload qualification across the catalog.
3. To make the primary `0000:65:00.0` GPU reset-capable, evaluate a non-NVIDIA
   auxiliary display GPU selected as UEFI primary; a hardware/BIOS canary is
   required before any fleet change.
4. Keep sanitization-sensitive workloads disabled until independent threat-model
   review and owner risk acceptance define acceptable sanitization evidence.

## Evidence

- `docs/evidence/phase5_3/rig1-stage1-summary.json`
- `docs/evidence/phase5_3/rig1-stage1-before-fleet.json`
- `docs/evidence/phase5_3/rig1-stage1-control-plane-fence.json`
- `docs/evidence/phase5_3/rig1-stage1-execution-attempt1.json`
- `docs/evidence/phase5_3/rig1-stage1-execution-attempt2.json`
- `docs/evidence/phase5_3/rig1-stage1-after-fleet.json`
- `docs/evidence/phase5_3/rig1-stage1-fence-restored.json`
- `docs/evidence/phase5_3/rig1-stage1-websites.json`
