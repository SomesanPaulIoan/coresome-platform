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

Only read-only diagnostics were performed. The thermal block remains
in force. The [patch policy](PATCH_MANAGEMENT.md) calls for a reviewed
driver and kernel maintenance window. Before choosing recovery, verify
console recovery, remote access, rollback packages, boot configuration,
and active reservations again. The earlier [console check](RIG4_HEADLESS_CANARY_BLOCKER.md)
alone cannot establish current recovery readiness. Reconcile package
holds with the approved patch policy. After restoring compatible
versions, verify fresh independent temperature readings, CDI mapping by
UUID, per-card limits, separate miner sessions, accepted shares, and
scheduler eligibility before requalifying the rig.
