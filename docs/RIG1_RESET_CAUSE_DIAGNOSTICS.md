# Rig 1 GPU Reset-Failure Causality Diagnostics

Date: 2026-12-21 UTC

Status: **READ-ONLY DIAGNOSTICS COMPLETE — STAGE 1 CAUSAL CANARY COMPLETE**

Machine-readable evidence:
`docs/evidence/phase5_3/rig1-reset-cause-readonly.json`.

The read-only phase changed no hardware, BIOS, kernel command line, kernel
module, driver, Docker configuration, miner service, controller fence or
production service. The separately approved Stage 1 runtime-unload canary was
subsequently executed on Rig 1 and fully restored; no reboot, BIOS, GRUB,
driver-version or persistent module-policy change was made. Rigs 2–4 were not
touched, and the final fleet check confirmed all 20 GPUs mining.

## Result

The investigation found **two distinct reset failure classes** and does not
support treating all Rig 1 reset failures as one primary-GPU problem.

1. `GPU-e2a3a153-00dc-ac83-badb-ce72f77e37bd` at `0000:65:00.0` is the only
   `boot_vga=1` device. Its earlier reset attempt was denied with the explicit
   message `GPU Reset couldn't run because GPU 00000000:65:00.0 is the primary
   GPU.` The boot-VGA/primary-display dependency is confirmed for this GPU.
2. The actual full-idle reset target,
   `GPU-3dd0c76b-d954-4dc9-7b87-1b2384b322ae` at `0000:b3:00.0`, has
   `boot_vga=0`. Its reset attempt was denied with `In use by another client`.
   There was no active Linux framebuffer device, fbcon binding, display
   manager, Xorg/Wayland process, open `/dev/dri` holder or DRM debugfs client
   at capture time. Therefore neither the primary boot VGA device nor an
   active Linux framebuffer console explains the specific B3 refusal.

The strongest evidence-backed explanation for B3 is the continuously loaded
NVIDIA display stack: `nvidia_drm` and `nvidia_modeset` were loaded since boot,
register DRM devices on all four GPUs, and are loaded automatically by the
NVIDIA udev rule on every NVIDIA PCI driver bind. NVIDIA's own DGX OS known
issues documentation identifies `nvidia_drm` and `nvidia_modeset` as GPU client
holders that must be unloaded before reset and documents the same `In use by
another client` message. **Stage 1 experimentally confirmed this cause for
B3.** After non-forced `rmmod nvidia_drm nvidia_modeset` with `nvidia` and
`nvidia_uvm` still loaded, `nvidia-smi --gpu-reset -i
GPU-3dd0c76b-d954-4dc9-7b87-1b2384b322ae` returned code `0`,
`GPU 00000000:B3:00.0 was successfully reset.` and `All done.` The modules,
CDI specification, services and all four miners were then restored.

## Hardware and firmware

| Item | Observed value |
|---|---|
| Host | `paul-ioan-somesan-rig-ai-1` |
| Motherboard | ASUSTeK COMPUTER INC. `WS X299 PRO`, Rev 1.xx |
| BIOS | American Megatrends Inc. version `4803` |
| BIOS SMBIOS date | 2026-03-17 |
| Boot mode | UEFI (`/sys/firmware/efi` present; EFI v2.7) |
| EFI boot entry | `Boot0000 Ubuntu` |
| Active kernel | `6.8.0-155-generic` |
| NVIDIA driver | `580.178.04`, CUDA reported by `nvidia-smi` as `13.0` |
| Kernel command line | `BOOT_IMAGE=/vmlinuz-6.8.0-155-generic root=/dev/mapper/ubuntu--vg-ubuntu--lv ro` |
| Non-NVIDIA VGA/BMC device | None observed in PCI enumeration |

The official ASUS WS X299 PRO specification does not list onboard display
output. The `/SE` variant has an ASPEED AST2500, but this machine is the
non-`/SE` WS X299 PRO and `lspci` shows only the four NVIDIA VGA controllers.
The official specification also lists a COM header; `ttyS0` and `ttyS1` are
present as 16550A UARTs.

## Exact PCI BDF to GPU UUID and boot-VGA mapping

| PCI BDF | NVIDIA UUID | Model | `boot_vga` | DRM card | DRM render | Display active |
|---|---|---|---:|---|---|---|
| `0000:17:00.0` | `GPU-c4883078-f9cb-def5-46a3-559bfc229111` | RTX 4080 | 0 | `card1` | `renderD128` | Disabled |
| `0000:65:00.0` | `GPU-e2a3a153-00dc-ac83-badb-ce72f77e37bd` | RTX 4080 SUPER | 1 | `card2` | `renderD129` | Disabled |
| `0000:b3:00.0` | `GPU-3dd0c76b-d954-4dc9-7b87-1b2384b322ae` | RTX 4080 SUPER | 0 | `card0` | `renderD130` | Disabled |
| `0000:b4:00.0` | `GPU-efdf3787-4161-781d-77eb-2a325347a6bd` | RTX 4080 SUPER | 0 | `card3` | `renderD131` | Disabled |

The kernel's VGA arbiter initially selected `0000:17:00.0`, then overrode it
with `0000:65:00.0`. After the NVIDIA driver bound, `0000:65:00.0` retained
`owns=io+mem`; the other three NVIDIA VGA controllers reported `owns=none`.
All four GPUs report `Display Attached: No` and `Display Active: Disabled`.

Earlier reset evidence remains:

- `GPU-e2a3a153` / `0000:65:00.0`: return code `3`,
  `GPU Reset couldn't run because GPU 00000000:65:00.0 is the primary GPU.`
- `GPU-3dd0c76b` / `0000:b3:00.0`: return code `255`,
  `The following GPUs could not be reset: GPU 00000000:B3:00.0: In use by
  another client`, including the final full-idle attempt with **30.34 seconds**
  of continuous holder-free state and no CUDA workload before reset.

## Framebuffer, VT console and userspace display state

At early boot, the kernel started `simpledrm` on the UEFI simple framebuffer,
switched the console to a colour framebuffer and created `simpledrmdrmfb`.
After `nvidia_drm` loaded, it initialized on all four GPUs and the NVIDIA driver
deactivated the VGA console on `0000:65:00.0`.

The **current** state is not a framebuffer-console state:

- `/proc/fb` is empty;
- no `/dev/fb*` nodes exist;
- `/sys/class/graphics` contains only the `fbcon` control object;
- the sole VT console class entry is `vtcon0`, name `(S) dummy device`, bound;
- `/proc/consoles` lists only `tty0`;
- the active serial getty list is empty; `getty@tty1` is the only active getty;
- `display-manager.service` is absent and GDM, GDM3, LightDM, SDDM and XDM are
  inactive;
- no Xorg, Xwayland, Wayland compositor, GDM, display or graphics process is
  running;
- no process holds `/dev/dri/card*`, `/dev/dri/renderD*`, `/dev/fb*` or
  `/dev/nvidia*` outside the current miner processes;
- every `/sys/kernel/debug/dri/*/clients` file contains only its header and no
  client entries.

`simpledrm`/`fbcon` was therefore a boot-time graphics consumer, but it had
been displaced before the later full-idle reset attempts. An active fbcon or
userspace display-manager client does not explain the B3 `In use by another
client` result at the time of those attempts.

## Kernel graphics stack and autoload chain

| Module/parameter | Observed state |
|---|---|
| `nvidia` | loaded; required by `nvidia_uvm` and `nvidia_modeset` |
| `nvidia_uvm` | loaded; depends on `nvidia` only |
| `nvidia_modeset` | loaded; depends on `video,nvidia` |
| `nvidia_drm` | loaded; depends on `nvidia-modeset` |
| `nvidia_drm.modeset` | `Y` |
| `nvidia_drm.fbdev` | `Y` |
| `/etc/modprobe.d/nvidia-graphics-drivers-kms.conf` | `options nvidia_drm modeset=1` |

`/lib/udev/rules.d/71-nvidia.rules` explicitly loads `nvidia-modeset`,
`nvidia-drm` and `nvidia-uvm` whenever
`DEVPATH=="/bus/pci/drivers/nvidia"` receives an `add` event. This explains why
the display modules are loaded on a machine with no display manager, no GUI,
no connected monitor and no framebuffer console.

No other third-party or in-tree GPU display driver is currently loaded:
`simpledrm` has already been displaced, and `efifb`, `vesafb`, `nouveau`,
`i915`, `amdgpu`, `radeon` and `nvidiafb` are absent. The remaining
kernel-level graphics consumers are `nvidia_drm`, `nvidia_modeset` and the
built-in `vgaarb` state that assigns ownership to `0000:65:00.0`. The
`nvidia` core and `nvidia_uvm` are the compute stack and must remain.

This matters for both functions:

- The **CUDA compute path** needs `nvidia` and `nvidia_uvm`. `modinfo` confirms
  `nvidia_uvm` depends only on `nvidia`, not on `nvidia_drm` or
  `nvidia_modeset`.
- The **display/KMS path** is `nvidia_modeset` plus `nvidia_drm`. NVIDIA's DGX
  known-issues procedure for `In use by another client` unloads exactly
  `nvidia_drm` and `nvidia_modeset` to release their GPU client references.

Kernel build options matter for a persistent headless design:

| Option | Value | Consequence |
|---|---:|---|
| `CONFIG_VGA_ARB` | `y` | VGA arbitration and boot-VGA ownership remain active |
| `CONFIG_VT_CONSOLE` | `y` | Virtual-terminal console support is built in |
| `CONFIG_DRM` | `y` | DRM core is built in |
| `CONFIG_DRM_KMS_HELPER` | `y` | KMS helper support is built in |
| `CONFIG_DRM_FBDEV_EMULATION` | `y` | DRM fbdev emulation support is built in |
| `CONFIG_DRM_SIMPLEDRM` | `y` | `simpledrm` is built in and cannot be disabled by a module blacklist |
| `CONFIG_FB` | `y` | Framebuffer support is built in |
| `CONFIG_FRAMEBUFFER_CONSOLE` | `y` | `fbcon` is built in |

The kernel symbol `simpledrm_platform_driver_init` is present in
`/proc/kallsyms`. The documented `initcall_blacklist` kernel parameter could
prevent that built-in initcall on a one-shot canary boot if a configuration
with no Linux GPU framebuffer is required. This has not been tested or applied.

## Headless feasibility

The Rig 1 workload stack is capable of operating without a graphical session:

- there is no display manager, X server, Wayland compositor or desktop user;
- all four GPUs report display output disabled;
- Docker, SSH, Tailscale, scheduling, monitoring and miner workloads do not
  depend on a display session;
- the CUDA dependency layout allows `nvidia` and `nvidia_uvm` to remain loaded
  while `nvidia_drm` and `nvidia_modeset` are absent;
- `nvidia-persistenced` uses the NVIDIA core device path and does not require a
  display manager.

However, the **current boot is not fully headless at the kernel/console layer**:
UEFI starts `simpledrm`, `fbcon` takes over early, udev loads
`nvidia_drm`/`nvidia_modeset`, and DRM card/render nodes are present. A
production statement that Rig 1 is fully headless is not justified until a
controlled boot canary demonstrates it.

A persistent headless configuration for the non-primary NVIDIA GPUs would
need all of the following, on a canary first:

1. Keep `nvidia.ko` and `nvidia-uvm.ko`, and prevent the udev-requested loads
   of `nvidia-modeset.ko` and `nvidia-drm.ko` while preserving the rest of the
   NVIDIA compute stack.
2. Decide whether the built-in `simpledrm`/`fbcon` framebuffer is acceptable on
   the firmware-selected boot GPU. `nomodeset` alone does **not** establish a
   no-framebuffer environment: Linux documentation states that it leaves the
   system framebuffer available. If no Linux GPU framebuffer is required,
   evaluate `initcall_blacklist=simpledrm_platform_driver_init` on the exact
   canary kernel, with the symbol rechecked after every kernel update.
3. Provide a verified serial console or physical recovery path before removing
   the graphical console. The ASUS board has a COM header, but no serial
   console or serial getty is currently configured, so the cable, UEFI
   redirection and console access must be proven first.
4. Regenerate the volatile `/var/run/cdi/nvidia.yaml`. The current CDI file
   contains 48 `/dev/dri` references and one `/dev/nvidia-modeset` reference;
   after unloading those modules it would reference missing device nodes.
   The existing refresh path watches `/dev/nvidiactl`, not DRM removal, so the
   CDI refresh must be performed explicitly during the canary.

Even if a fully headless OS configuration succeeds, it does **not** move the
firmware `boot_vga=1` designation or VGA-arbiter ownership away from
`0000:65:00.0`. The primary-GPU reset refusal is therefore expected to remain
for that specific GPU until firmware primary selection or hardware changes.

## Auxiliary display GPU analysis

The WS X299 PRO used here has no onboard graphics or BMC display controller.
The four NVIDIA GPUs occupy `PCIEX16_1` through `PCIEX16_4`. DMI reports
`PCIEX4_1` (x4, short) as available, but physical clearance, airflow, power and
slot availability must be inspected before considering an auxiliary card.

A dedicated **non-NVIDIA** display GPU, selected as the firmware primary
display, would be expected to:

- become the `boot_vga=1` device;
- own the UEFI/simpledrm framebuffer and console path;
- make all four NVIDIA GPUs non-primary and release the NVIDIA primary-GPU
  reset restriction on `0000:65:00.0`;
- avoid adding a fifth device to `nvidia-smi` and the CUDA scheduler.

That is an expected architectural result, not a measured result. An auxiliary
display GPU **alone would not fix B3** while the udev rules still load
`nvidia_drm` and `nvidia_modeset` on the NVIDIA cards. The complete route is an
auxiliary display GPU plus a verified policy that keeps the NVIDIA display/KMS
modules unloaded while preserving `nvidia` and `nvidia_uvm`, followed by a
per-UUID canary. The exact UEFI primary-display menu and physical installation
feasibility have not been changed or tested.

## Proposed remediation plan

Every mutating stage below requires a new explicit owner approval. The read-only
investigation itself performed none of these actions.

### Stage 1 — runtime-unload canary for the non-primary B3 GPU (COMPLETED)

This completed test directly isolated the `nvidia_drm`/`nvidia_modeset`
hypothesis without rebooting or changing BIOS.

Observed result on 2026-12-21:

- `rmmod nvidia_drm` and `rmmod nvidia_modeset` both returned code `0` without
  forced removal.
- `nvidia` and `nvidia_uvm` remained loaded; all four GPUs remained visible.
- The regenerated CDI spec mapped each exact GPU UUID only to its own
  `/dev/nvidiaN` node and contained no `/dev/dri` nodes. The devtmpfs
  `/dev/nvidia-modeset` node remained after the runtime unload and was retained
  as a global CDI reference by `nvidia-ctk`; `nvidia_modeset` was absent and the
  node had no holders.
- The exact B3 reset returned code `0` with
  `GPU 00000000:B3:00.0 was successfully reset.` and `All done.`
- A post-reset 8 GiB exact-CDI writer and a separate fresh-UID 8 GiB scanner
  both succeeded, each exposing exactly the target UUID. The fresh-UID scan
  reported zero synthetic sequence hits and `post_cleanup_cuda_ok=true`, and
  verified Docker/CDI functionality without the NVIDIA display modules.
- The additional three-round scanner failed with a PyTorch OOM because the test
  harness retained tensor views from round one while allocating round two. The
  OOM identified the scanner process itself and was not a GPU failure; the
  harness was corrected in commit `d7a2e54` without repeating the reset.
- The first Stage 1 attempt aborted before reset on the overly strict CDI
  validator for the stale `/dev/nvidia-modeset` node; it also restored cleanly.
  Attempt 2 performed the only reset.
- Restoration checks all passed: `nvidia_drm`/`nvidia_modeset` reloaded,
  `/dev/dri` and CDI returned, four independent miners and CUDA processes
  resumed at 320 W, host agent/persistenced/monitor timers were active, and
  kernel Xid remained zero. Rig 1 was unfenced after the 20/20 fleet check.

The steps below remain the reproducible procedure for the completed canary.

1. Fence Rig 1, confirm zero active instances/claims, back up the volatile CDI
   spec, record module/device/GPU state, and stop only the four Rig 1 miners,
   host agent, monitor and `nvidia-persistenced` for the fenced window.
2. Verify no DRM/FB/NVIDIA holders or nvidia-smi processes remain, then unload
   only `nvidia_drm` and `nvidia_modeset`. Do not unload `nvidia` or
   `nvidia_uvm`.
3. Confirm `nvidia` and `nvidia_uvm` remain loaded, `/dev/dri` and
   `/dev/nvidia-modeset` disappear, and the exact UUID/device mapping is
   unchanged.
4. Regenerate `/var/run/cdi/nvidia.yaml` and verify it contains only existing
   `/dev/nvidia*` paths. Do not start containers against the stale CDI file.
5. Run the exact approved command for the non-primary target only:
   `nvidia-smi --gpu-reset -i
   GPU-3dd0c76b-d954-4dc9-7b87-1b2384b322ae`.
6. If the reset succeeds, run a fresh exact-UUID synthetic CUDA writer/scanner
   under a separate UID, verify all four GPUs remain visible, 320 W limits are
   preserved, no new Xid occurs and all sibling health remains normal. A reset
   success remains only mechanical evidence; it does not promote the GPU to
   `sanitization_verified`.
7. Reload `nvidia_modeset` and `nvidia_drm`, regenerate CDI, restore
   persistenced, monitor, host agent and all four miners, and verify 20/20
   fleet mining and unchanged Rig 2–4 container IDs before unfencing.

Stop conditions: any nonzero DRM holder before unload, any unexpected GPU
removal or Xid, any reset result other than success, or any CUDA/CDI failure.

### Stage 2 — persistent headless one-shot boot (PREPARED, NOT EXECUTED)

Stage 1 succeeded. The concrete all-rig audit, one-shot GRUB bundle, CDI
refresh, lifecycle harness, memory-isolation probes, expected downtime,
recovery requirements and rollback are prepared in
[`STAGE2_PERSISTENT_HEADLESS_PLAN.md`](STAGE2_PERSISTENT_HEADLESS_PLAN.md).
The owner prioritized **Rig 4** as the first headless boot canary. Its bundle is
prepared, but the canary stopped before fence/install/reboot because Rig 4's
IPMI LAN channels are unconfigured and no remote BMC console can be verified:
[`RIG4_HEADLESS_CANARY_BLOCKER.md`](RIG4_HEADLESS_CANARY_BLOCKER.md). The Rig 1
bundle remains a prepared fallback. Nothing in Stage 2 has been installed on a
rig and no reboot has occurred.

- Keep `nvidia` and `nvidia_uvm` enabled.
- The one-shot test uses `module_blacklist=nvidia_modeset,nvidia_drm` so the
  default boot entry stays unchanged. A local modprobe drop-in is prepared for
  a later persistent policy; the package-owned udev rule is not edited.
- NVIDIA supports disabling KMS explicitly with `nvidia_drm.modeset=0` (and
  `fbdev=0`); that is a less invasive alternative to preventing the module
  load, but it leaves the modules present. Because the reset workaround is
  defined in terms of unloading the display modules, Stage 1 tests that route
  first and Stage 2 may compare it with `modeset=0`/`fbdev=0` on the canary.
- If complete absence of a Linux GPU framebuffer is required, evaluate the
  `initcall_blacklist=simpledrm_platform_driver_init` parameter on a one-shot
  GRUB entry and verify the exact symbol on the canary kernel. Keep the
  known-good GRUB entry selectable.
- Configure and physically verify `console=ttyS0,115200n8` and a serial getty
  before relying on a headless entry, or retain a tested KVM/physical recovery
  path.
- Boot the one-shot entry and verify: no `nvidia_drm`/`nvidia_modeset`, CUDA
  and Docker/CDI work, SSH and Tailscale return, exact UUID isolation still
  holds, no new Xid, 320 W limits remain, and the workload qualification suite
  passes. Only then consider a fleet rollout.

Expected limitation: `0000:65:00.0` remains `boot_vga=1`; persistent OS-only
headless configuration is not expected to make that GPU individually
resettable.

### Stage 3 — auxiliary display GPU for the boot GPU

If resetting `0000:65:00.0` is required, evaluate a dedicated non-NVIDIA display
GPU after physical slot/clearance inspection, preferably in the free
`PCIEX4_1` slot. Changing BIOS to select it as primary is a separate,
explicitly approved maintenance decision. Verify `boot_vga=1` moves to the
auxiliary device, all four NVIDIA devices become `boot_vga=0`, the auxiliary
device does not appear in `nvidia-smi`, and the complete headless + reset canary
passes before any fleet change.

## Rollback procedure

The runtime rollback below was exercised successfully after both Stage 1
attempts, including module reload, CDI regeneration, service/miner restoration
and the final 20-GPU fleet verification.

### Runtime canary rollback

If Stage 1 stops before reset or the reset fails:

1. Do not issue a broader reset or unload `nvidia`/`nvidia_uvm`.
2. Remove any synthetic container and confirm no leftover DRM/CUDA holders.
3. Reload `nvidia_modeset` and `nvidia_drm` (`modprobe nvidia_modeset` then
   `modprobe nvidia_drm`, or `modprobe nvidia-drm`, which resolves its
   dependency), verify `/dev/dri/card0` through `card3` and render nodes return.
4. Execute `nvidia-cdi-refresh.service`, or run the recorded equivalent
   `nvidia-ctk cdi generate` command, and verify the CDI spec again contains the
   original device set and exact UUID mappings.
5. Restore `nvidia-persistenced`, monitor, host agent and all four miner units;
   verify four visible GPUs, four CUDA compute processes, four independent Pearl
   containers, 320 W limits, temperatures and no new Xid. Unfence only after
   these checks pass.
6. If module reload fails, keep Rig 1 fenced, preserve the exact failed command
   and journal output, and do not attempt a reboot or further module removal
   without new approval. The original configuration remains the rollback
   target.

### Persistent headless rollback

- Boot the recorded known-good GRUB entry or remove the one-shot canary entry.
- Remove the local `nvidia-modeset`/`nvidia-drm` load-blocking drop-in only
  after recording it for audit; verify the previous `nvidia_drm.modeset=1` and
  `nvidia_drm.fbdev=1` state returns.
- Verify the previous framebuffer/VT console, `/dev/dri` nodes, CDI spec, four
  GPUs, four miners and 320 W limits are restored. Keep the previous boot entry
  available until the canary is accepted.

### Auxiliary-GPU rollback

Power down under an approved maintenance window, remove the auxiliary display
GPU or restore the previous UEFI primary-display selection, verify
`0000:65:00.0` returns to `boot_vga=1`, and restore the previously qualified
boot and module policy. Do not alter BIOS, driver settings or the educational
infrastructure without separate approval.

## Evidence and official references

- Read-only machine evidence:
  `docs/evidence/phase5_3/rig1-reset-cause-readonly.json`
- Stage 1 execution summary:
  `docs/evidence/phase5_3/rig1-stage1-summary.json`
- Stage 1 reset-success evidence:
  `docs/evidence/phase5_3/rig1-stage1-execution-attempt2.json`
- Stage 1 preflight-abort evidence:
  `docs/evidence/phase5_3/rig1-stage1-execution-attempt1.json`
- Stage 1 post-maintenance fleet/fence evidence:
  `docs/evidence/phase5_3/rig1-stage1-after-fleet.json`,
  `docs/evidence/phase5_3/rig1-stage1-fence-restored.json`
- Post-diagnostic fleet check (20/20 GPUs, 20/20 miners, unchanged container
  IDs, zero Xid): `docs/evidence/phase5_3/rig1-reset-cause-postcheck.json`
- Full-idle execution evidence:
  `docs/evidence/phase5_3/rig1-full-idle-summary.json`
- NVIDIA DGX OS 8 known issues — GPU reset `In use by another client`: [NVIDIA DGX documentation](https://docs.nvidia.com/dgx/dgx-os-8-user-guide/latest/known-issues.html)
- NVIDIA Linux driver installation guide, `nvidia_drm.modeset`/`fbdev`: [NVIDIA driver README](https://download.nvidia.com/XFree86/Linux-x86_64/580.142/README/installdriver.html)
- Linux kernel parameters (`nomodeset`, `initcall_blacklist`): [Linux kernel documentation](https://docs.kernel.org/6.8/admin-guide/kernel-parameters.html)
- ASUS WS X299 PRO specifications: [ASUS product page](https://www.asus.com/motherboards-components/motherboards/workstation/ws-x299-pro/techspec/)
- ASUS WS X299 PRO BIOS listing: [ASUS BIOS support page](https://www.asus.com/me-en/motherboards-components/motherboards/workstation/ws-x299-pro/helpdesk_bios?model2Name=WS-X299-PRO)

All 20 GPUs remain `qualified_unsanitized`. The Stage 1 reset success is
mechanical evidence for the B3 causal test; it is not a complete hardware
sanitization classification and did not promote any GPU.
