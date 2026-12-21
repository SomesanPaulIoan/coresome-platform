# Rig 4 Headless Canary — Recovery Blocker

Date: 2026-12-21 UTC

Status: **BLOCKED BEFORE FENCE / INSTALL / REBOOT — REMOTE BMC RECOVERY NOT VERIFIED**

Owner approval: Rig 4-only controlled maintenance window up to 60 minutes,
conditioned on verified BMC remote console and recovery capability.

No reboot, fence, GRUB change, systemd change, CDI change, kernel module change,
GPU reset or synthetic GPU workload was executed on Rig 4. Rig 4 and all 20
GPUs remained in their normal mining state.

## Evidence-backed blocker

Machine-readable BMC preflight:
`docs/evidence/phase5_3/rig4-bmc-recovery-preflight.json`.

| Check | Observed |
|---|---|
| BMC vendor/controller | TYAN / ASPEED AST2500-class BMC; MC firmware responds |
| In-band KCS | `/dev/ipmi0` present; `ipmitool chassis power status` returns on |
| IPMI SOL | Enabled on channel 1; force encryption false; privilege USER |
| IPMI LAN channel 1 | No configured IP address, no gateway |
| IPMI LAN channel 8 | No configured IP address, no gateway |
| Enabled IPMI users | 0 |
| Enabled IPMI administrators | 0 |
| Stored IPMI/BMC credential config on Rig 4 | None found in the standard owner/system paths |
| Authenticated remote BMC web/IPMI session | Not verifiable: no configured reachable BMC network endpoint or account |
| Remote chassis power control | Not verified |
| Remote HTML5 KVM / SOL console | Not verified |
| Recovery gate | **FAILED** |

In-band KCS is reachable only while the Linux host is running. It cannot provide
out-of-band recovery if the boot fails, if networking is unavailable, or if the
host stops responding during/after the one-shot boot. A Linux serial device
(`/dev/ttyS0` and `/dev/ttyS1`) exists, but there is no active serial console or
serial getty and no remote BMC network path to reach it. Control of the BMC
from inside the host is therefore not evidence of independent recovery.

The owner explicitly required actual BMC remote console access and recovery to
be verified before a reboot. That precondition is not met, so the canary stops
here.

## Prepared Rig 4-specific configuration

The reversible bundle and rendered manifest are prepared but not installed:

- `docs/evidence/phase5_3/rig4-stage2-headless-bundle/`
- `docs/evidence/phase5_3/rig4-stage2-headless-render.json`

Rendered GRUB entry:

```text
menuentry 'Coresome Rig 4 headless canary' --id 'coresome-rig4-headless-canary'
  kernel: /boot/vmlinuz-6.8.0-155-generic
  root:   root=UUID=f71709d0-cb1c-4cf7-a9bc-3155a95250c2 ro
  add:    module_blacklist=nvidia_modeset,nvidia_drm
  initrd: /boot/initrd.img-6.8.0-155-generic
```

Properties of the prepared entry:

- blocks only `nvidia_modeset` and `nvidia_drm`;
- preserves `nvidia`, `nvidia_uvm`, `ecc`, `ast` and `simpledrm`;
- preserves the existing ASPEED `ast` / `astdrmfb` console and deliberately does
  not use `nomodeset` or disable `simpledrm`;
- preserves the existing root argument, kernel, initrd and default Ubuntu boot
  entry;
- uses one-shot `grub-reboot coresome-rig4-headless-canary`;
- includes prepared backup, mode-aware CDI refresh, Docker dependency and
  rollback commands for installation only after the recovery gate is cleared.

The bundle records:

- `recovery_gate_passed=false`;
- `execution_blocked_before_reboot=true`;
- `apply_commands_after_explicit_approval=[]`; and
- `apply-after-approval.txt` contains only a **BLOCKED — DO NOT EXECUTE** notice.

The full `prepared_apply_commands_after_bmc_and_owner_approval` list remains in
the manifest for review only; it is not an executable authorization while the
gate is false.

The Rig 4 CDI helper was checked against the current full-mode system and
reported valid for all five RTX 5080 UUIDs. The CDI helper is mode-aware and
will generate a compute-only NVIDIA spec in headless mode without removing the
ASPEED graphics framebuffer. Its `--require-headless` validation must pass on
the actual one-shot boot before Docker is allowed to proceed.

## Exact actions required to clear the blocker

These actions change persistent BMC management configuration and were not
performed by the implementation agent.

1. Access the Rig 4 BMC through the local physical/BMC path and configure a
   management network that is reachable from an independent control host (for
   example the VPS or Rig 2). Record whether the management LAN uses DHCP or a
   static address; configure the gateway and management VLAN/subnet as required.
   Do not disturb `eno2`, Tailscale, SSH or the existing Coresome host network.
2. Enable a unique owner-controlled BMC administrator account with a strong
   password and no shared/default credential. Store it only in the approved
   secrets location; do not place it in Git, logs, screenshots or reports.
3. From an independent machine (not from Rig 4 itself), verify:
   - authenticated IPMI or BMC HTTPS login succeeds;
   - `ipmitool chassis power status` returns the current power state;
   - the BMC HTML5 KVM or SOL console can display the host console;
   - the remote console can be disconnected and reconnected safely without
     changing power state; and
   - BMC firmware and network configuration exclude unintended public exposure.
4. Record the remote-console evidence without secrets. This is the actual
   recovery proof, not merely a configured IP address or an in-band
   `/dev/ipmi0` response.
5. Re-render the prepared bundle only after the owner verifies the remote
   console and decides to proceed:

```bash
sudo python3 scripts/phase5/stage2/rig4_headless_one_shot.py \
  --bundle-dir <new-bundle-path> --bmc-recovery-confirmed
```

Passing that flag records the owner/operator attestation; it does not itself
configure the BMC. Re-verify the rendered manifest shows
`recovery_gate_passed=true`, `execution_blocked_before_reboot=false`, and only
`module_blacklist=nvidia_modeset,nvidia_drm` added to the existing boot args.

## Canary sequence after the gate is cleared

1. Fence Rig 4 in `MAINTENANCE`, confirm zero active instances and zero GPU
   claims, and record a fresh baseline for all five RTX 5080 GPUs and all
   containers. Confirm Rigs 1–3 remain untouched.
2. Stage the newly rendered bundle, verify SHA-256, install the CDI helper and
   systemd drop-ins, install the one-shot GRUB entry, run `update-grub`, verify
   the default Ubuntu entry is still default, and select only:
   `sudo grub-reboot coresome-rig4-headless-canary`.
3. Reboot Rig 4 only in the approved 60-minute window. Expected outage for the
   five Rig 4 miners is 5–10 minutes; Rigs 1–3 and all websites remain outside
   the maintenance blast radius.
4. Verify after boot:
   - `ast`/`astdrmfb` and `tty0` remain active (ASPEED graphics preserved);
   - `nvidia`, `ecc` and `nvidia_uvm` are loaded; `nvidia_drm` and
     `nvidia_modeset` are absent;
   - `/dev/nvidia-modeset` is absent; NVIDIA CDI has exact UUID-to-`/dev/nvidiaN`
     mappings with no `/dev/dri` entries; ASPEED `/dev/dri` is not passed into
     the NVIDIA CDI;
   - `nvidia-smi -L` lists all five RTX 5080 UUIDs; the CDI helper reports
     headless mode valid; exact-CDI Docker/CUDA checks pass;
   - all five independent Pearl miners are active at 320 W with zero Xid;
   - SSH, Tailscale, BMC remote console/power query and the public websites are
     healthy.
5. Only then run the independent reset canary for the recommended target
   `GPU-771d085f-6921-12e9-2f44-df31e78fdec8` (`01:00.0`) while the four sibling
   miners remain active. Verify sibling container IDs, PIDs, accepted shares,
   hashrate, zero Xid and unchanged service identities. Do not reset any other
   GPU.
6. Run the positive/negative memory-isolation controls and fixed multi-round
   scanner with synthetic markers only; retain `qualified_unsanitized`. The
   commercial different-account scan still requires two separately approved
   Coresome test accounts.
7. Restore normal Rig 4 mining, verify all 20 GPUs/agents/websites, remove the
   one-shot selection and, if the canary failed, remove the prepared boot/CDI
   changes. Keep the default Ubuntu entry and recovery path intact.

## Rollback

Before a reboot, cancel the one-shot selection with
`sudo grub-editenv /boot/grub/grubenv unset next_entry`. After an unsuccessful
canary, remove `/etc/grub.d/41_coresome_rig4_headless_canary`, run `update-grub`,
remove the CDI/Docker drop-ins if full rollback is required, run
`systemctl daemon-reload`, and verify the original full-mode `nvidia_drm` /
`nvidia_modeset` / CDI / mining state. No automatic reboot is performed by any
prepared script; every reboot requires the owner's verified recovery path.

All 20 GPUs remain `qualified_unsanitized`; no commercial launch gate is changed.

Additional evidence:

- `docs/evidence/phase5_3/rig4-stage2-preparation-summary.json`
- `docs/evidence/phase5_3/rig4-bmc-recovery-preflight.json`
- `docs/evidence/phase5_3/stage2-rig4-cdi-current-check.json`
- `docs/evidence/phase5_3/stage2-rig4-post-readonly-fleet.json`
- `docs/evidence/phase5_3/rig4-stage2-headless-render.json`
