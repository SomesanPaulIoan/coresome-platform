# Stage 2 — Persistent Headless GPU Infrastructure Plan

Date: 2026-12-21 UTC

Status: **RIG 4 PRIORITIZED — BLOCKED BEFORE REBOOT ON BMC REMOTE RECOVERY; NO PRODUCTION CONFIGURATION, MODULE POLICY, BOOT ENTRY, FENCE, REBOOT OR RESET EXECUTED**

This plan builds on the successful Stage 1 result: unloading `nvidia_drm` and
`nvidia_modeset` while retaining `nvidia` and `nvidia_uvm` made the exact
`GPU-3dd0c76b` reset succeed. The objective of Stage 2 is a reversible,
persistent, per-rig headless configuration that preserves CUDA, Docker, SSH,
Tailscale, 320 W limits and independent Pearl mining.

No persistent production change was made while preparing this plan. All 20 GPUs
remain `qualified_unsanitized`; no sanitization or unrestricted-onboarding gate
is changed.

## Current owner priority — Rig 4 first

The owner prioritized Rig 4 over Rig 1 for the first headless boot canary
because Rig 4 already uses an ASPEED AST2500 BMC as boot VGA and all five
RTX 5080 GPUs have `boot_vga=0`. The Rig 4-specific reversible bundle is
prepared, but **the recovery gate failed before any fence, install or reboot**:
both IPMI LAN channels are unconfigured, no IPMI administrator is enabled and
there is no verifiable remote BMC console. The canary is stopped pending the
owner BMC remediation in [`RIG4_HEADLESS_CANARY_BLOCKER.md`](RIG4_HEADLESS_CANARY_BLOCKER.md).
The Rig 1 bundle remains a prepared fallback and was not applied.

Evidence and prepared artifacts:

- `docs/evidence/phase5_3/stage2-headless-fleet-audit.json`
- `docs/evidence/phase5_3/stage2-headless-image-presence.json`
- `docs/evidence/phase5_3/stage2-preparation-summary.json`
- `docs/evidence/phase5_3/stage2-post-readonly-fleet.json`
- `docs/evidence/phase5_3/stage2-cdi-current-check.json`
- `docs/evidence/phase5_3/stage2-lifecycle-dryrun.json`
- `docs/evidence/phase5_3/rig1-stage2-headless-render.json`
- `docs/evidence/phase5_3/rig1-stage2-headless-bundle/`
- `docs/evidence/phase5_3/rig4-bmc-recovery-preflight.json`
- `docs/evidence/phase5_3/rig4-stage2-headless-render.json`
- `docs/evidence/phase5_3/rig4-stage2-headless-bundle/`
- `scripts/phase5/stage2/headless_cdi_refresh.py`
- `scripts/phase5/stage2/rig1_headless_one_shot.py`
- `scripts/phase5/stage2/rig4_headless_one_shot.py`
- `scripts/phase5/stage2/gpu_lifecycle_canary.py`
- `scripts/phase5/stage2/memory_isolation_probe.py`
- `scripts/phase5/stage2/files/`

## 1. Read-only audit across all four rigs

### Platform, display and recovery summary

| Rig | Board / BIOS | Boot VGA | Non-NVIDIA display | NVIDIA GPUs | Kernel / driver | Serial / BMC |
|---|---|---|---|---:|---|---|
| Rig 1 | ASUS WS X299 PRO Rev 1.xx / AMI 4803 (2026-03-17) | **NVIDIA `65:00.0`** | None | 4 | `6.8.0-155-generic` / `580.178.04` | `ttyS0`, `ttyS1`; no BMC/IPMI; no active serial getty |
| Rig 2 | Supermicro H12SSL-i Rev 1.10 / AMI 3.3 | ASPEED AST2500 `43:00.0` | AST2500 BMC VGA | 5 | `6.8.0-147-generic` / `580.178.04` | `ttyS0`, `ttyS1`; `/dev/ipmi0`; `ipmitool` absent |
| Rig 3 | TYAN S8030GM4NE-2T / AMI V4.03 | ASPEED AST2500 `03:00.0` | AST2500 BMC VGA | 6 | `6.8.0-155-generic` / `580.178.04` | `ttyS0`, `ttyS1`; `/dev/ipmi0`; `ipmitool` present |
| Rig 4 | TYAN S8030GM2NE / AMI V4.04 | ASPEED AST2500 `03:00.0` | AST2500 BMC VGA | 5 | `6.8.0-155-generic` / `580.196.07` | `ttyS0`, `ttyS1`; `/dev/ipmi0`; `ipmitool` present |

All four rigs report all 20 GPUs as `Display Active: Disabled`, retain 320 W
power limits, run 4/5/6/5 independent Pearl miner containers and 4/5/6/5
CUDA compute processes, and have `nvidia`, `nvidia_uvm`, `nvidia_modeset` and
`nvidia_drm` loaded at audit time.

### Kernel and display-module findings

- All four kernels have `CONFIG_DRM_SIMPLEDRM=y`, `CONFIG_FRAMEBUFFER_CONSOLE=y`,
  `CONFIG_VT_CONSOLE=y`, `CONFIG_DRM_FBDEV_EMULATION=y` and `CONFIG_VGA_ARB=y`.
- The package udev rule `71-nvidia.rules` explicitly runs `modprobe
  nvidia-modeset`, `nvidia-drm` and `nvidia-uvm` when the NVIDIA PCI driver is
  added. Kernel `module_blacklist` is currently `(null)` on Rig 1.
- `nvidia_uvm` depends only on `nvidia` on all four rigs. On Rigs 2–4 `nvidia`
  additionally depends on `ecc`, which is part of the compute core and must not
  be blacklisted.
- `nvidia_drm` depends on `nvidia-modeset`; neither is required by
  `nvidia_uvm`. Blocking only the two optional display modules preserves the
  CUDA core.
- Live parameters are `nvidia_drm.modeset=Y` and `fbdev=Y` on Rigs 1–3.
  Rig 4 currently reports `nvidia_drm.modeset=N` with `fbdev=Y`, while
  `nvidia_drm` and `nvidia_modeset` remain loaded.
- Rig 1 has no active framebuffer console at capture (`/proc/fb` empty, no
  `/dev/fb*`, dummy vtconsole). Rigs 2–4 show `astdrmfb` on the ASPEED BMC with
  the framebuffer vtconsole bound; their NVIDIA modules are separate clients.
- CDI contains `/dev/dri` and `/dev/nvidia-modeset` references on Rigs 1, 2
  and 4. Rig 3's current CDI already contains neither; any per-rig headless
  rollout must regenerate and validate its own CDI rather than copying a file.
- Current images: the exact local PyTorch+CUDA ID is
  `sha256:4e13bfe7...` on Rigs 1–2 and `sha256:5b5225f8...` on Rigs 3–4.
  The host-specific local IDs are recorded in `stage2-headless-image-presence.json`.

### Per-GPU reset and topology dependencies

`FLR` and `reset_method` are capability evidence, not a guarantee of independent
reset safety. Root-complex and IOMMU sharing are tracked as reset dependencies.

| Rig | GPU UUID | BDF | boot_vga | IOMMU group | Shared reset dependency | Capability | Lifecycle qualification order |
|---|---|---|---:|---:|---|---|---|
| 1 | `GPU-c4883078-f9cb-def5-46a3-559bfc229111` | `0000:17:00.0` | 0 | 7 | None | `flr bus` | **First Rig 1 target** |
| 1 | `GPU-e2a3a153-00dc-ac83-badb-ce72f77e37bd` | `0000:65:00.0` | **1** | 5 | Primary boot VGA | `flr bus` | **Do not independently reset; blocked** |
| 1 | `GPU-3dd0c76b-d954-4dc9-7b87-1b2384b322ae` | `0000:b3:00.0` | 0 | 2 | shares root complex `pci0000:b2` with `efdf3787` | `flr bus` | Later, after exclusive target |
| 1 | `GPU-efdf3787-4161-781d-77eb-2a325347a6bd` | `0000:b4:00.0` | 0 | 3 | shares root complex `pci0000:b2` with `3dd0c76b` | `flr bus` | Later, after exclusive target |
| 2 | `GPU-1ec8e934-9f53-ad06-d20c-20b151963b46` | `0000:01:00.0` | 0 | 49 | None | `flr` | **First Rig 2 target** |
| 2 | `GPU-4d894d9b-859c-f833-0513-6f42e8c491be` | `0000:81:00.0` | 0 | 13 | shares root complex `pci0000:80` with `26bda789`; two historical uncorrectable remapped rows | `flr` | **Blocked pending separate hardware-health decision** |
| 2 | `GPU-26bda789-6e57-3c63-21b5-e09b564a35ca` | `0000:82:00.0` | 0 | 15 | shares root complex `pci0000:80` with `4d894d9b` | `flr` | Later |
| 2 | `GPU-06177836-e3bb-94f3-4a27-93c4de292fe6` | `0000:c1:00.0` | 0 | 0 | shares root complex `pci0000:c0` with `95d7455c` | `flr` | Later |
| 2 | `GPU-95d7455c-26bc-cbc8-90e6-0c6f79355311` | `0000:c2:00.0` | 0 | 2 | shares root complex `pci0000:c0` with `06177836` | `flr` | Later |
| 3 | `GPU-15f5fa6c-2058-17c3-89f8-dc2075380927` | `0000:01:00.0` | 0 | 47 | None | `flr bus` | **First Rig 3 target** |
| 3 | `GPU-5c86d729-b623-7d02-7b9f-dd6e25035c7d` | `0000:41:00.0` | 0 | 30 | shares root complex `pci0000:40` with `281bcb28`/`8473b220` | `flr bus` | Later |
| 3 | `GPU-281bcb28-66ac-20fa-7a28-ac0a064b755f` | `0000:42:00.0` | 0 | **32** | shares IOMMU 32 and root `pci0000:40` with `8473b220`; also shares root with `5c86d729` | `flr bus` | **Blocked pending shared-IOMMU canary** |
| 3 | `GPU-8473b220-75da-33f4-79f5-a1c442d95226` | `0000:43:00.0` | 0 | **32** | shares IOMMU 32 and root `pci0000:40` with `281bcb28`; also shares root with `5c86d729` | `flr bus` | **Blocked pending shared-IOMMU canary** |
| 3 | `GPU-2804e3f2-bcc7-950c-3c56-103474b7ae03` | `0000:81:00.0` | 0 | 15 | None | `flr bus` | Eligible after first target |
| 3 | `GPU-8939991c-0fdf-e964-83bb-0350e4382890` | `0000:c1:00.0` | 0 | 0 | None | `flr bus` | Eligible after first target |
| 4 | `GPU-771d085f-6921-12e9-2f44-df31e78fdec8` | `0000:01:00.0` | 0 | 47 | None | `flr` | **First Rig 4 target** |
| 4 | `GPU-56ecb253-e236-149b-015c-315783c66531` | `0000:41:00.0` | 0 | 30 | shares root complex `pci0000:40` with `14adb696` | `flr` | Later |
| 4 | `GPU-14adb696-1c6e-c7a8-e4f1-306bfb82118a` | `0000:42:00.0` | 0 | 32 | shares root complex `pci0000:40` with `56ecb253` | `flr` | Later |
| 4 | `GPU-bb8fe53c-aa4c-5a3d-ffa6-0377b25d678c` | `0000:81:00.0` | 0 | 15 | None | `flr` | Eligible after first target |
| 4 | `GPU-665ab39b-4d12-ebd5-ebe4-08920b21dbc7` | `0000:c1:00.0` | 0 | 0 | None | `flr` | Eligible after first target |

### Headless capability conclusion

All 20 commercial GPUs are technically capable of operating in CUDA-only mode:
`nvidia_uvm` depends only on `nvidia`, all GPUs report no active display, and
Stage 1 proved an exact-CDI PyTorch/CUDA container works with `nvidia_drm` and
`nvidia_modeset` absent on Rig 1. The 19 GPUs beyond the Stage 1 target have no
identified driver dependency on the display modules, but their actual headless
operation, Docker/CDI, NCCL/vLLM, creative applications and mining automation
must be validated on their respective rigs before being declared qualified.

## 2. Prepared reversible Rig 1 headless configuration

### Boot configuration (one-shot first)

The rendered one-shot entry is in
`grub.d/41_coresome_headless_canary` inside the bundle. It preserves the
current root argument and adds only:

```text
module_blacklist=nvidia_modeset,nvidia_drm
initcall_blacklist=simpledrm_platform_driver_init
console=ttyS0,115200n8
```

No `nomodeset` is used: Linux documentation leaves the pre-initialized system
framebuffer in use under `nomodeset`. The built-in `simpledrm` initcall is
blacklisted explicitly, and the serial console is the recovery console. The
entry does **not** blacklist `nvidia`, `nvidia_uvm` or `ecc` (Rigs 2–4).

The entry has stable ID `coresome-headless-canary` and is selected for one
boot only with `grub-reboot coresome-headless-canary`. The original Ubuntu
entry remains default after that boot. The bundle records `/boot` as
ext4/UUID `e5ad0283-1931-40a2-9b01-fbb9dd32f83e` and root as
`/dev/mapper/ubuntu--vg-ubuntu--lv`; the renderer must be rerun if either or
the kernel changes.

### Persistent policy prepared but not installed

`scripts/phase5/stage2/files/99-coresome-headless.conf` contains the future
persistent defense-in-depth policy:

```text
install nvidia-modeset /bin/false
install nvidia-drm /bin/false
```

It is intentionally **not installed for the one-shot test**. The one-shot boot
uses the kernel `module_blacklist` parameter, so the default entry is untouched.
After a successful canary the owner may approve making the headless entry the
default or installing this drop-in; both are reversible.

### CDI generation on every boot

The prepared mode-aware helper is installed as
`/usr/local/sbin/coresome-headless-cdi-refresh` by the post-approval apply
commands. It:

1. waits for `nvidia` and `nvidia_uvm`, the exact UUID set from
   `/etc/coresome/mining-gpus.tsv`, `/dev/nvidiactl`, `/dev/nvidia-uvm` and each
   `/dev/nvidiaN`;
2. detects headless mode from the absence of `nvidia_drm`/`nvidia_modeset`;
3. runs `nvidia-ctk cdi generate` to a temporary file;
4. validates exact UUID-to-`/dev/nvidiaN` mappings, absence of `/dev/dri` and
   `/dev/nvidia-modeset` in headless mode, and all referenced device paths;
5. atomically replaces `/var/run/cdi/nvidia.yaml` only after validation; and
6. fails closed on missing GPUs, missing paths, wrong UUID blocks or an
   unexpected display-node reference.

The prepared systemd drop-in replaces the current shell loop with this helper.
A separate Docker drop-in makes `nvidia-cdi-refresh.service` a required
predecessor of `docker.service`. Both are mode-aware: the same helper validates
the full CDI on the original rollback boot. The current read-only check against
Rig 1's full-mode CDI passed.

Power limits and mining automation are not modified. The existing
`coresome-gpu-power-limit.service`, four independent `coresome-miner@UUID`
units, Docker, SSH and `tailscaled` remain in place and are verified after boot.

### Recovery gate

Rig 1 has `ttyS0` and `ttyS1` UARTs but currently no active serial console or
serial getty, no active `serial-getty@ttyS0.service`, and no BMC/IPMI device.
The COM header is available on the board, but a cable and UEFI serial-console
redirection have not been physically verified. **Before installing or selecting
the one-shot entry, the operator must verify a physical serial console or a
physical keyboard/monitor/KVM recovery path.** The bundle therefore records
`software_physical_confirmation=false` and refuses to claim serial recovery
is completed. Rigs 2–4 have AST2500 BMCs and `/dev/ipmi0`; Rig 3/4 have
`ipmitool`, while Rig 2 does not, so their BMC console must be verified
separately before any future reboot.

## 3. Exact Stage 2 execution plan

The current first execution target is **Rig 4**; its exact Rig 4-specific
procedure and BMC blocker are in
[`RIG4_HEADLESS_CANARY_BLOCKER.md`](RIG4_HEADLESS_CANARY_BLOCKER.md). The
sequence below is the previously prepared Rig 1 fallback and remains
unexecuted.

### Gate 0 — approval and backup before any change

1. Obtain explicit owner approval for the Rig 1 one-shot reboot, the maintenance
   window and the serial/physical recovery path.
2. Verify zero Rig 1 customer instances and zero GPU claims; fence Rig 1 in
   `MAINTENANCE`. Record baseline of all 20 GPUs, all four host agents and the
   existing protected service container IDs.
3. Verify SSH and Tailscale reachability and create an encrypted control-plane
   backup plus a copy of `/etc/default/grub`, `/etc/grub.d`, `/boot/grub/grub.cfg`,
   `/boot/grub/grubenv` and `/var/run/cdi/nvidia.yaml` in the protected backup
   location. Confirm Rigs 2–4 are healthy and unchanged.
4. Confirm the serial/physical recovery path and the original Ubuntu GRUB entry
   are selectable before proceeding.

### Step 1 — stage the reversible headless bundle (no reboot)

Upload the rendered bundle to `/tmp/coresome-stage2-rig1`, verify every SHA-256
in `manifest.json`, and run only after approval:

```bash
sudo install -d -m 0700 /var/backups/coresome/stage2-rig1-<timestamp>
sudo cp -a /etc/default/grub /etc/grub.d /boot/grub/grub.cfg /boot/grub/grubenv \
  /var/run/cdi/nvidia.yaml /var/backups/coresome/stage2-rig1-<timestamp>/
sudo install -D -m 0755 /tmp/coresome-stage2-rig1/files/coresome-headless-cdi-refresh.py \
  /usr/local/sbin/coresome-headless-cdi-refresh
sudo install -D -m 0644 /tmp/coresome-stage2-rig1/files/systemd/nvidia-cdi-refresh.service.d-20-coresome-headless-cdi.conf \
  /etc/systemd/system/nvidia-cdi-refresh.service.d/20-coresome-headless-cdi.conf
sudo install -D -m 0644 /tmp/coresome-stage2-rig1/files/systemd/docker.service.d-20-coresome-headless-cdi.conf \
  /etc/systemd/system/docker.service.d/20-coresome-headless-cdi.conf
sudo install -D -m 0755 /tmp/coresome-stage2-rig1/grub.d/41_coresome_headless_canary \
  /etc/grub.d/41_coresome_headless_canary
sudo systemctl daemon-reload
sudo systemctl restart nvidia-cdi-refresh.service
sudo update-grub
sudo grub-reboot coresome-headless-canary
```

Do not install `/etc/modprobe.d/99-coresome-headless.conf` for the one-shot test.
Do not reboot automatically. Verify the original Ubuntu menuentry is still the
default and the new entry ID is present in `/boot/grub/grub.cfg`.

### Step 2 — one-shot boot and verification

With explicit reboot approval and the verified recovery path available, reboot
Rig 1 only. The one-shot entry runs for one boot; the next ordinary reboot
returns to the original Ubuntu entry unless a persistent default change is
separately approved.

Expected boot downtime: **5–10 minutes for all four Rig 1 GPUs/miners**; reserve
a **60-minute maintenance window** for boot, checks and rollback. Rigs 2–4 must
remain online and mining. The boot is fenced, so no customer allocation is
allowed during the window.

Post-boot checks, in order:

1. `/proc/cmdline` contains the three Stage 2 parameters; `lsmod` shows `nvidia`
   (and `ecc` on Rigs 2–4 if applicable) and `nvidia_uvm`, with `nvidia_drm` and
   `nvidia_modeset` absent.
2. `/proc/fb` is empty on Rig 1; `/dev/nvidia-modeset` and NVIDIA
   `/dev/dri/card*`/`renderD*` nodes are absent; `ttyS0` is the active serial
   console and its getty/recovery path is usable.
3. `nvidia-smi -L` lists exactly the four expected Rig 1 UUIDs; all power limits
   are 320 W, no new Xid is present, and `nvidia-cdi-refresh.service` and the
   Docker dependency are successful.
4. The generated CDI contains exact UUID-to-`/dev/nvidiaN` mappings and no
   `/dev/dri` or `/dev/nvidia-modeset` paths. A short exact-CDI Docker/CUDA
   container check succeeds; if it is run with the target miner active, only
   query-level visibility is tested first and resource-heavy CUDA is scheduled
   through the lifecycle window.
5. Four independent Pearl containers/miners are active, 320 W limits remain,
   the host agent and monitor timer are active, and SSH/Tailscale are reachable.
6. Run the existing qualified commercial workload matrix on Rig 1 with the
   headless boot, preserving `require_same_numa=1` on Rigs 3/4 and preserving
   all existing image digests and security profiles. Any image that requires
   host `/dev/dri` or a display server is recorded as a headless limitation; do
   not weaken container isolation to make it pass.
7. Restore the normal `NORMAL` scheduling state only after the fenced checks
   pass.

Post-boot verification command template:

```bash
cat /proc/cmdline
grep -E '^(nvidia|nvidia_uvm|nvidia_drm|nvidia_modeset|ecc) ' /proc/modules
cat /proc/fb
ls -la /dev/dri 2>/dev/null || true
test ! -e /dev/nvidia-modeset
nvidia-smi -L
nvidia-smi --query-gpu=uuid,power.limit,display_active --format=csv,noheader
sudo /usr/local/sbin/coresome-headless-cdi-refresh \
  --check-only --require-headless --wait-seconds 60
sudo systemctl status --no-pager nvidia-cdi-refresh.service docker.service
sudo systemctl is-active coresome-agent.service coresome-gpu-power-limit.service \
  coresome-miner@GPU-c4883078-f9cb-def5-46a3-559bfc229111.service \
  coresome-miner@GPU-e2a3a153-00dc-ac83-badb-ce72f77e37bd.service \
  coresome-miner@GPU-3dd0c76b-d954-4dc9-7b87-1b2384b322ae.service \
  coresome-miner@GPU-efdf3787-4161-781d-77eb-2a325347a6bd.service
```

The test must also confirm SSH, Tailscale, the serial/physical recovery path,
website health and unchanged Rigs 2–4 container identities before any unfence.

### Step 3 — persistent rollout decision (separate approval)

After the one-shot boot and workload qualification pass, the owner may approve:

- installing the prepared `99-coresome-headless.conf` module drop-in;
- making the headless GRUB entry the default or adding the same parameters to
  the existing default entry; and
- rolling the same configuration out to Rig 2, Rig 3 and Rig 4 individually,
  each with its own AST2500/BMC recovery verification, CDI check and workload
  qualification.

No rollout to Rigs 2–4 is part of the Rig 1 one-shot approval. Rig 4's differing
`nvidia_drm.modeset=N` configuration and Rig 3's shared IOMMU group 32 are
explicit per-rig checks.

## 4. Independent GPU lifecycle qualification

The prepared script is
`scripts/phase5/stage2/gpu_lifecycle_canary.py`. It is dry-run by default and
requires `--execute --approval-reference ... --confirm-rig-fenced` for future
use. Its current Rig 1 dry-run correctly reports ineligible because the
production host still has the full-mode NVIDIA DRM stack loaded.

For each target, the future canary will:

1. require persistent headless mode (`nvidia_drm`/`nvidia_modeset` absent, exact
   headless CDI, no unexpected NVIDIA framebuffer), a fenced rig, zero customer
   containers, and all sibling Pearl miners active;
2. stop the target Pearl miner only, pause the host agent, monitor and
   persistenced, and leave all sibling Pearl miners running;
3. record sibling container IDs, host PIDs, systemd restart counts and monitor
   accepted/hashrate counters;
4. poll sibling `/proc/<pid>/stat` continuity without opening a GPU device;
5. execute exactly one `nvidia-smi --gpu-reset -i <target-uuid>` while sibling
   real workloads remain active;
6. run a fresh exact-CDI Docker/CUDA check for the target and measure reset,
   CUDA, target restart and total downtime;
7. restore the target miner, persistenced, monitor and agent; verify sibling
   container IDs/PIDs/restart counts, process continuity, accepted/hashrate
   counters, 320 W limits and zero new Xid; and
8. record `INDEPENDENT_RESET_PASSED`, `SIBLING_WORKLOADS_BLOCK_RESET`, or
   `FAILED` without broad reset attempts or hidden quarantine changes.

Future command template (not executed):

```bash
sudo python3 scripts/phase5/stage2/gpu_lifecycle_canary.py \
  --target-uuid GPU-c4883078-f9cb-def5-46a3-559bfc229111 \
  --output /tmp/stage2-lifecycle-preflight.json

# Only in a separately approved maintenance window with the rig already fenced:
sudo python3 scripts/phase5/stage2/gpu_lifecycle_canary.py \
  --execute --approval-reference <owner-approval-reference> \
  --confirm-rig-fenced \
  --target-uuid GPU-c4883078-f9cb-def5-46a3-559bfc229111 \
  --output /tmp/stage2-lifecycle-result.json
```

Recommended order after Stage 2 headless boot:

1. Rig 1: `GPU-c4883078` (`17:00.0`), the exclusive-root, exclusive-IOMMU,
   non-primary target.
2. Rig 2: `GPU-1ec8e934` (`01:00.0`), exclusive root/IOMMU; Rig 2 has an
   ASPEED boot VGA. Do not reset `GPU-4d894d9b` until its historical remapped
   rows receive a separate hardware-health decision.
3. Rig 3: `GPU-15f5fa6c` (`01:00.0`), then `GPU-8939991c`; do not independently
   reset `GPU-281bcb28` or `GPU-8473b220` until a separate shared-IOMMU hazard
   canary is approved.
4. Rig 4: `GPU-771d085f` (`01:00.0`), then `GPU-665ab39b`; test the shared-root
   pair `GPU-56ecb253`/`GPU-14adb696` only after the exclusive cases.

The expected target-miner downtime is **20–60 seconds** if the reset succeeds,
with a **15–30 minute fenced maintenance window per target** for setup,
observation and restoration. If reset is refused because sibling clients remain,
target restoration is expected immediately and no wider reset is attempted.
The exact latency will be recorded by the harness; these ranges are planning
estimates, not measured results. A sibling block does not change the Stage 1
causal conclusion: it means the driver/GPU reset path requires rig-wide idle for
that target and that independent lifecycle reset remains unsupported until a
reviewed alternative exists.

## 5. Memory isolation qualification and cross-account controls

The prepared in-container probe is
`scripts/phase5/stage2/memory_isolation_probe.py`. Its fixed multi-round scanner
puts all tensor views inside `scan_tensor()`, deletes the views before returning,
and deletes the base allocation plus calls `gc.collect()` / `cuda.empty_cache()`
before allocating the next round. The unit test in
`tests/test_stage2_headless_prep.py` verifies that the previous fake allocation
is released before the next round; the probe must still be exercised on a real
CUDA GPU during an approved maintenance window. No GPU synthetic workload was
run while all 20 miners were left mining during this preparation task.

Required controls during the approved GPU window, on the target GPU only:

1. **Positive control:** allocate the test region, fill it with the unique
   marker sequence, scan it in-process and require positive hits; overwrite it
   with a distinct alternate pattern and require zero target-marker hits.
2. **Negative control:** allocate a fresh region filled with the alternate
   pattern and require zero target-marker hits plus a CUDA sanity check.
3. **Pre-reset writer:** fill an accessible 8 GiB synthetic region with unique
   random markers (never customer data), verify the write, and exit cleanly.
4. **Sensitivity scan (optional but recommended):** scan the same target without
   resetting from a different container UID/process. This establishes whether
   freed accessible allocations retain markers in this driver/cache state; if
   it reports zero, a post-reset zero cannot be treated as strong sensitivity
   evidence and must be reported as such.
5. **Exact reset:** reset only the target UUID under the approved Stage 2
   procedure; stop safely if the reset or sibling verification fails.
6. **Post-reset scan:** from a different container UID and, for the final
   qualification, a different approved Coresome test account, allocate and scan
   the same region for multiple rounds with a fresh process. Record zero and
   positive-control results without printing marker values.
7. **Cross-account commercial test:** the host-level different-UID test is not
   proof of commercial account isolation. Once the owner designates two
   approved Coresome test accounts, account A must allocate the target GPU and
   run the writer probe through its authenticated instance; the target is
   released/reset; account B must allocate the same exact GPU and run the
   scanner probe through its authenticated instance. The admin API records
   verify distinct account IDs, instance IDs and the same GPU UUID. This
   commercial cross-account run is **prepared but not executed** and requires a
   separately approved controlled allocation window; do not use customer data
   or weaken the scheduler fence to perform it.

Probe command template (run inside an exact-target CUDA container with the
probe file placed under `/workspace`; marker values are synthetic and must
never be customer data):

```bash
export TARGET_UUID=GPU-<exact-target-uuid>
export MEMORY_M1=<random-62-bit-integer>
export MEMORY_M2=<random-62-bit-integer>
export MEMORY_M3=<different-random-62-bit-integer>
export MEMORY_M4=<different-random-62-bit-integer>

python3 /workspace/memory_isolation_probe.py --mode positive --gib 8
python3 /workspace/memory_isolation_probe.py --mode negative --gib 8
python3 /workspace/memory_isolation_probe.py --mode writer --gib 8
# After the approved exact-UUID reset, from the different test account:
python3 /workspace/memory_isolation_probe.py --mode scanner --gib 8 --rounds 3
```

The operator must record only the marker SHA-256 and probe JSON, not raw card,
account, authentication or customer data. The exact-image CDI container must
expose exactly one UUID; the probe itself rejects a different visible GPU set.

**Coverage and limitation:** accessible CUDA allocations up to the tested size
and number of rounds are covered. The probe does not prove clearing of
inaccessible/reserved VRAM, GPU firmware or driver caches, ECC/internal memory,
compression artifacts, peer-GPU memory, or physical remanence. A zero scan or a
successful reset is not a `sanitization_verified` classification. All 20 GPUs
remain `qualified_unsanitized`.

## 6. Recovery requirements and rollback

### Recovery requirements

- Rig 1 must have a verified physical serial console on the board COM header at
  `115200 8N1` with UEFI redirection, or a verified physical keyboard/monitor/KVM
  path, before the one-shot entry is selected. Rig 1 has no BMC/IPMI.
- Rigs 2–4 must have their AST2500 BMC/IPMI console verified separately before
  any future reboot; do not assume the current BMC device node proves console
  access.
- Keep the original Ubuntu GRUB entry as default, keep the one-shot entry
  selectable, and keep the encrypted control-plane backup and boot-file backup
  available. A failed boot must never overwrite a known-good boot entry.
- No automatic reboot is performed by the prepared scripts. Every reboot needs
  a new explicit approval and a verified recovery path.

### Rollback procedure

Before the one-shot reboot (cancel selection, no reboot):

```bash
sudo grub-editenv /boot/grub/grubenv unset next_entry
```

After a failed or rejected canary:

```bash
sudo grub-editenv /boot/grub/grubenv unset next_entry
sudo test ! -e /etc/grub.d/41_coresome_headless_canary || \
  sudo unlink /etc/grub.d/41_coresome_headless_canary
sudo update-grub
sudo test ! -e /etc/modprobe.d/99-coresome-headless.conf || \
  sudo unlink /etc/modprobe.d/99-coresome-headless.conf
sudo test ! -e /etc/systemd/system/docker.service.d/20-coresome-headless-cdi.conf || \
  sudo unlink /etc/systemd/system/docker.service.d/20-coresome-headless-cdi.conf
sudo test ! -e /etc/systemd/system/nvidia-cdi-refresh.service.d/20-coresome-headless-cdi.conf || \
  sudo unlink /etc/systemd/system/nvidia-cdi-refresh.service.d/20-coresome-headless-cdi.conf
sudo test ! -e /usr/local/sbin/coresome-headless-cdi-refresh || \
  sudo unlink /usr/local/sbin/coresome-headless-cdi-refresh
sudo systemctl daemon-reload
```

If the one-shot boot has already happened, the next normal reboot returns to the
original Ubuntu entry because `grub-reboot` selected the headless entry for one
boot only. Before any further reboot, verify SSH/Tailscale or the physical
serial console, inspect `/boot/grub/grub.cfg` and `grubenv`, and use the saved
backup only after review. After rollback, verify `nvidia_drm`/`nvidia_modeset`
load, the full CDI regenerates, `/dev/dri` returns, all four miners are active,
320 W limits are preserved, zero new Xid exists, and SSH/Tailscale and the
websites remain healthy.

Runtime recovery after a headless boot (only if SSH/Tailscale is usable and no
reboot is desired) is to remove any module-load blocking drop-in, run
`modprobe nvidia-modeset` and `modprobe nvidia_drm`, regenerate the full CDI
with the same helper, verify `/dev/dri` and the four miners, then leave the
original boot entry as the rollback target. Never unload `nvidia` or
`nvidia_uvm` as part of this rollback.

## 7. Current launch gates

No gate is promoted by this preparation:

- all 20 GPUs remain `qualified_unsanitized`;
- `gpu_sanitization_status` remains unsatisfied;
- no real payment, invoice, public registration or unrestricted onboarding is
  enabled; and
- no change is made to Rigs 2–4, websites, credentials, databases or protected
  educational services.

Stage 2 execution remains blocked pending explicit owner approval for the
one-shot boot, verified serial/physical recovery, the future lifecycle reset
window, and a later controlled cross-account memory window.
