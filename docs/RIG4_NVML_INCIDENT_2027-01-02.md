# Rig 4 GPU telemetry outage · 2 January 2027 UTC

The host remained reachable over SSH and Tailscale. At 10:14 UTC the
controller reported zero claims on Rig 4 and blocked all five GPUs for
stale thermal telemetry. All five miner units were inactive. A nonzero
last reported hashrate in the controller is unreliable in this state.

| Time UTC | Evidence |
|---|---|
| 05:20:36 | The last Video Studio rental on this host had ended. The [T2V scheduling receipt](evidence/phase30/wan-t2v-wave.json) records storage release, interval closure, mining restoration and two unaffected sessions. |
| 06:24:10 | The APT history records `/usr/bin/unattended-upgrade`. The package log records `libnvidia-compute-580-server` moving from 580.196.07 to 580.196.11. The utilities and kernel-common packages followed. |
| 06:24:25–06:24:32 | The five miner units entered the inactive state. The thermal service logged five unavailable indications in the incident window. |
| 06:24:43 | The package log records installation of NVIDIA modules for kernel 6.8.0-163-generic. |
| 10:14–10:15 | Two direct `nvidia-smi` checks failed at NVML initialization with driver/library version mismatch. The running 6.8.0-155-generic kernel had NVIDIA 580.196.07 loaded. The system NVML symlink resolved to 580.196.11. The installed module for 6.8.0-163-generic reported 580.196.11. The host had a reboot-required flag. |
| 10:16 | No containers were running. The thermal service and guard timer remained active. The current APT holds did not include the affected driver libraries or kernel packages. |

This explains the loss of fresh readings. Actual GPU temperatures
during the outage are unknown. The last video trial had returned over
an hour before the automatic package transaction. The later loss of
mining must remain visible alongside the historical release receipt.

## Owner-authorized Rig 4 maintenance

The first successful NVML load with the matching library still reported
zero devices. All five GPUs were bound to NVIDIA. The kernel reported
missing `nvidia/580.196.07/gsp_ga10x.bin` for all five. At 06:25:00 the
unattended package transaction had removed the corresponding firmware.

At 10:19:24 the controller confirmed a Rig 4 maintenance fence, no
instances, no local or scheduler claims and no containers. The operator
preserved package and hold inventories, power and thermal settings,
module parameters, boot files and rollback packages locally. Ubuntu
archive signatures were verified against the installed archive keyring,
then the restricted index and individual SHA-256 digests were checked.
The [20 December snapshot](https://snapshot.ubuntu.com/ubuntu/20261220T000000Z/dists/noble-updates/InRelease)
supplied the 580.196.07 firmware and driver packages. The
[26 December snapshot](https://snapshot.ubuntu.com/ubuntu/20261226T000000Z/dists/noble-updates/InRelease)
also had matching signed modules for the already installed 163 kernel.

- Restoring the missing firmware brought all five devices back with the
  matching diagnostic library. Idle temperatures were 19–23 °C.
- The first local-only APT invocation rejected a package path before
  installing anything. Repeating the simulation with only the verified
  local packages gave the same nine changes. The transaction restored
  seven NVIDIA packages and two prebuilt module packages. It removed
  nothing. Both installed kernels report module 580.196.07. The running
  kernel stayed on 6.8.0-155-generic. Package hooks rebuilt initramfs.
  Both archives were readable and the GRUB configuration was unchanged.
- Re-enabled per-UUID persistence and started the existing NVIDIA
  persistence service. The missing CDI socket returned. All 20 host
  sources and five existing UUID-to-device mappings were checked on the
  host. No driver unload, GPU reset, reboot or container launch occurred.
  Docker, SSH, Tailscale, the agent and thermal service kept their
  original activation timestamps.
- Added 18 package holds on this host under the
  [patch policy](PATCH_MANAGEMENT.md). A simulated upgrade initially
  proposed four toolkit changes. After including the toolkit, the
  simulation proposed no driver, toolkit or kernel changes. Package
  verification and APT dependency checks were clean. Keep these versions
  in the manual patch review. The later kernel was not boot-tested.

## Inspection gate

The [10:27:16 reading](evidence/phase30/rig4-thermal-restored.json)
records five idle boards with at least 331 cool seconds. The thermal
controller and independent guard remain enabled. The controller applied
250 W during inspection. The configured ceilings remain 250 W on the
previously restricted board and 320 W on the other four. The prolonged
telemetry outage latched inspection on all five. None had a supervised
restart token. No site inspection had been confirmed at this reading.
Follow the [physical inspection procedure](PHASE_25_3_THERMAL_MANAGEMENT.md)
before resumption. Verify each miner, its UUID, accepted shares, power,
cooling and scheduler eligibility before declaring recovery complete.

## Returned to service · 10:47:53 UTC

The owner subsequently confirmed on-site inspection of all five cards
and requested resumption. With no claims, zero running containers, all
five cards idle, at least 1,246 cool seconds per board and all protection
services operating, the existing UUID-specific inspection procedure
accepted ticket `R4-NVML-20270102`. Each enabled miner was admitted by
the normal thermal controller. No limits or sensor rules changed.

The [return check](evidence/phase30/rig4-mining-restored.json) matched
all five board aliases to the maintenance inventory. Five independent
containers each exposed exactly their assigned device. Each had one
corresponding host GPU process. All five fans reported rotation. The
five boards earned 12 new accepted shares between the measurement
baseline and release. Total reported hashrate was 1.08624 PH/s. Core
temperatures ranged from 60 to 67 °C at the controller's 250 W caps.
At 10:47:53 the scheduler reported NORMAL with five eligible cards,
zero claims and scheduling enabled. This recovery does not qualify a
new video configuration.
