# Rig 1 Full-Idle GPU Sanitization Maintenance Plan

Status: **EXECUTED 2026-12-21 — NVIDIA RESET REFUSED; RESTORED AND FENCED RELEASED**

Prepared: 2026-12-21 UTC

This plan covers only Rig 1 (`paul-ioan-somesan-rig-ai-1`, Tailscale
`100.121.132.6`). It does not authorize a host reboot, driver unload, PCIe bus
reset, changes to Rig 2/3/4, or changes to any customer, mining, or
educational service outside Rig 1. No production reset was performed while
preparing this plan.

## Why the full rig must be idle

Rig 1 currently runs one independent Pearl miner container per physical GPU.
The NVIDIA driver treats active GPU clients on the same host as users of the
driver reset path. The controlled single-GPU canaries on 2026-12-20 proved:

- a target miner can be stopped cleanly and its container and CUDA process
  disappear;
- the synthetic 8 GiB write/scan and uninitialized-allocation scans work in an
  unprivileged exact-CDI container;
- `nvidia-smi --gpu-reset -i <UUID>` was refused when
  `nvidia-persistenced` held the device;
- it was also refused when sibling GPU miners remained active, even after the
  target monitor and `nvidia-persistenced` were paused;
- stopping and restoring a target miner did not change sibling miner
  container IDs, power limits, temperatures, or Xid counts.

The remaining supported experiment therefore requires all four Rig 1 GPUs and
host GPU clients to be idle at the same time. This is an operational constraint
of the current driver/host, not proof that the hardware cannot be reset.

## Exact Rig 1 preflight

| Field | Value |
|---|---|
| Host | `paul-ioan-somesan-rig-ai-1` |
| Tailscale | `100.121.132.6` |
| CPU | Intel Core i9-10980XE |
| NUMA nodes | 0 only |
| Kernel | `6.8.0-155-generic` |
| NVIDIA driver | `580.178.04` |
| GPUs | 4: 1 × RTX 4080, 3 × RTX 4080 SUPER |
| Configured power limit | 320 W on every GPU |
| Current host clients | `nvidia-persistenced.service`, `coresome-gpu-monitor.timer` |

| UUID | Model | PCIe BDF | PCIe parent/root port | IOMMU group | Boot VGA | Current link | Miner systemd unit |
|---|---|---|---|---:|---:|---|---|
| `GPU-c4883078-f9cb-def5-46a3-559bfc229111` | RTX 4080 | `0000:17:00.0` | `0000:16:00.0` | 7 | no | 8 GT/s x16 | `coresome-miner@GPU-c4883078-f9cb-def5-46a3-559bfc229111.service` |
| `GPU-e2a3a153-00dc-ac83-badb-ce72f77e37bd` | RTX 4080 SUPER | `0000:65:00.0` | `0000:64:00.0` | 5 | **yes** | 8 GT/s x16 | `coresome-miner@GPU-e2a3a153-00dc-ac83-badb-ce72f77e37bd.service` |
| `GPU-3dd0c76b-d954-4dc9-7b87-1b2384b322ae` | RTX 4080 SUPER | `0000:b3:00.0` | `0000:b2:00.0` | 2 | no | 8 GT/s x8 | `coresome-miner@GPU-3dd0c76b-d954-4dc9-7b87-1b2384b322ae.service` |
| `GPU-efdf3787-4161-781d-77eb-2a325347a6bd` | RTX 4080 SUPER | `0000:b4:00.0` | `0000:b2:02.0` | 3 | no | 8 GT/s x8 | `coresome-miner@GPU-efdf3787-4161-781d-77eb-2a325347a6bd.service` |

Each GPU has an independent IOMMU group containing only its display and audio
functions. No two Rig 1 GPUs share an IOMMU group. The two `b3`/`b4` GPUs share
the upstream `0000:b2` root complex path, which is an additional reason to
keep the entire rig idle rather than resetting while a sibling is active.

The exact PCIe capability evidence is `FLReset+` on the GPUs, with sysfs
`reset` present and prior capability assessment reporting `flr bus`. That is
capability evidence only; it is not a guarantee that a reset is safe.

## Preconditions and go/no-go checks

Before any stop or reset, the operator must capture and verify all of the
following:

1. Record current Git/controller/commercial release identifiers, a fresh
   encrypted PostgreSQL/control-plane backup, and its restore verification.
2. Verify the scheduler overview shows `rig1` with **zero active instances**
   and **zero GPU claims**, and that no customer ingress or browser grant
   targets Rig 1. Abort if any customer allocation exists.
3. Verify SSH and Tailscale are active and that an out-of-band console recovery
   path is available. Confirm the host is reachable over Tailscale before any
   change.
4. Capture baseline JSON/evidence: `nvidia-smi -q`, `nvidia-smi -L`, per-GPU
   temperature, power draw/limit, PCIe link, memory usage, compute processes,
   `journalctl -k` Xid count, ECC/remapped-row state, IOMMU groups, PCIe
   ancestors, `/etc/coresome/mining-gpus.tsv`, and the four active miner
   container IDs.
5. Verify the four miner units are active and enabled, the GPU monitor timer is
   active, `nvidia-persistenced.service` is active, and all four power limits
   read `320.00 W`.
6. Verify the local qualification image digest exists and contains the pinned
   PyTorch/CUDA runtime used for synthetic CUDA tests. Record its immutable
   `sha256:` image ID.
7. Set `rig1` scheduler state to `MAINTENANCE` through the private control-plane
   operator endpoint before stopping mining. Do not modify the host agent,
   driver, Docker daemon, PCIe, or BIOS configuration.

## Proposed execution sequence

The sequence is intentionally sequential and uses exact UUIDs. It never uses
a broad `nvidia-smi --gpu-reset` invocation.

### A. Quiesce Rig 1 only

1. Set Rig 1 scheduling state to `MAINTENANCE` and record the reason:
   `owner-approved full-rig-idle GPU sanitization qualification`.

   On the VPS after SSH/Tailscale verification, the exact private admin call is:

   ```bash
   sudo python3 - <<'PY'
   import json, ssl, urllib.request
   from pathlib import Path

   context = ssl.create_default_context(
       cafile="/etc/coresome/pki/ca.crt"
   )
   context.check_hostname = False
   token = Path("/etc/coresome/admin.token").read_text().strip()
   request = urllib.request.Request(
       "https://127.0.0.2:29444/api/v1/hosts/rig1/operator-state",
       data=json.dumps(
           {
               "state": "MAINTENANCE",
               "reason": "owner-approved full-rig-idle GPU sanitization qualification",
           }
       ).encode(),
       headers={
           "Authorization": "Bearer " + token,
           "Content-Type": "application/json",
       },
       method="POST",
   )
   with urllib.request.urlopen(request, context=context, timeout=15) as response:
       print(response.read().decode())
   PY
   ```

   Do not proceed until the response shows `scheduling_enabled: false` and no
   active Rig 1 allocation exists. Return the host to `NORMAL` only after the
   restoration checks in section D pass.
2. Stop only the four Rig 1 miner units, preserving their enabled state:

   ```bash
   for uuid in \
     GPU-c4883078-f9cb-def5-46a3-559bfc229111 \
     GPU-e2a3a153-00dc-ac83-badb-ce72f77e37bd \
     GPU-3dd0c76b-d954-4dc9-7b87-1b2384b322ae \
     GPU-efdf3787-4161-781d-77eb-2a325347a6bd; do
     sudo systemctl stop "coresome-miner@${uuid}.service"
   done
   ```

3. Stop the periodically polled monitor so it does not create new
   `nvidia-smi` clients during reset:

   ```bash
   sudo systemctl stop coresome-gpu-monitor.timer
   sudo systemctl stop coresome-gpu-monitor.service
   ```

4. Verify all four miner units are inactive, no `coresome-pearl-*` container
   remains, `nvidia-smi --query-compute-apps` is empty, and `/dev/nvidia*`
   has no remaining miner process. Do not proceed if a process or container
   remains.
5. Keep `nvidia-persistenced.service` running temporarily for the synthetic
   container phase. The CDI/runc path requires its socket; it will be stopped
   immediately before each reset and restored immediately afterward.

### B. Synthetic accessible-memory test for one exact GPU

Run the existing synthetic writer/scanner only against the exact UUID, using
the existing qualification image in a disposable, unprivileged container:

- `--device nvidia.com/gpu=<exact UUID>`;
- `--network none`, read-only root, `--cap-drop ALL`, no-new-privileges,
  `docker-default` AppArmor, bounded memory/CPU/PIDs, no mounts;
- a fresh random synthetic marker; never real customer or mining data;
- verify `nvidia-smi -L` inside the container reports exactly one GPU and
  that its UUID is the requested UUID;
- write and verify the synthetic marker and scan uninitialized allocations
  from a different UID;
- remove the container and verify zero target compute processes remain.

This test provides accessible-allocation evidence only. It is not a hardware
VRAM sanitization certificate.

### C. Reset one exact UUID while the whole rig is idle

For each target, starting with non-primary `GPU-3dd0c76b-d954-4dc9-7b87-1b2384b322ae`:

1. Reconfirm all four miners, the monitor timer/service, and any leftover
   qualification containers are inactive.
2. Stop `nvidia-persistenced.service` and wait until no
   `nvidia-persistenced` process or `/dev/nvidia*` holder remains.
3. Execute only the exact device reset:

   ```bash
   sudo nvidia-smi --gpu-reset -i GPU-3dd0c76b-d954-4dc9-7b87-1b2384b322ae
   ```

   Replace the UUID only with the next approved target. Never use `-i 0`,
   `-i all`, a PCI bus reset, sysfs reset, or driver unload in this plan.
4. Record the exact command result, driver/kernel messages and Xid state.
   If the command fails, stop the reset sequence and reassess; do not retry
   with a broader command.
5. Restart `nvidia-persistenced.service` immediately and wait for
   `/run/nvidia-persistenced/socket`.
6. Run the post-reset CUDA health check and synthetic-allocation scan in a
   fresh unprivileged container with the same exact UUID. Verify exactly one
   visible GPU, CUDA execution, allocations, no marker-sequence hits, and no
   residual compute process.
7. Verify all four GPUs remain visible, sibling PCIe/temperature/power state,
   driver version, 320 W limits, and no new Xid. Record the result in
   `docs/evidence/` before moving to the next UUID.
8. Reset order, only after the preceding target passes: `GPU-3dd0c76b`, then
   `GPU-c4883078`, then `GPU-efdf3787`, then the boot/primary GPU
   `GPU-e2a3a153`. Keep all four miners stopped between targets.

### D. Restore Rig 1

1. After all approved targets have been processed, confirm no synthetic
   container or compute process remains.
2. Restore `nvidia-persistenced.service` and the GPU monitor timer/service.
3. Start each of the four independent miner units with its exact UUID unit.
4. Verify all four GPU units are active, each has one independent Pearl
   container with exactly one matching UUID, all four containers are running
   the pinned miner image, and all four power limits remain `320.00 W`.
5. Wait for fresh accepted shares/hashrate evidence without restarting the
   rig or Docker daemon. Capture post-maintenance temperature, power, PCIe,
   Xid, and miner IDs.
6. Set Rig 1 scheduler state back to `NORMAL` only after healthy mining is
   confirmed and the owner approves re-opening scheduling.
7. Update the per-GPU matrix and append the evidence record. Leave the
   scheduler classification as `qualified_unsanitized` unless the actual
   procedure and evidence justify a stronger, independently reviewed policy.

## Downtime and ownership

Original proposed maintenance window (superseded by the owner's immediate
execution approval on 2026-12-21): **2026-12-22 02:00–04:00 UTC**, Rig 1 only.

Expected active work: **45–90 minutes** (all four Rig 1 GPUs unavailable to
customer workloads and mining). A 120-minute window is reserved for one failed
target, driver-message collection, and safe restoration. No other rig or
service is expected to be interrupted.

The operation owner must be available for the entire window. If any target
does not reset cleanly, the operator stops the sequence, preserves all logs
and evidence, restores the unaffected mining units, and does not attempt a
host reboot or bus reset without a separate explicit approval.

## Risk assessment and recovery

| Risk | Impact | Control / recovery |
|---|---|---|
| All four Rig 1 miners are stopped | Rig 1 mining revenue pauses for the window | Set scheduler `MAINTENANCE`; stop only exact four units; restore all four afterward |
| Primary/boot GPU reset is refused or fails | Target cannot be qualified in this window | Test it last; do not use bus reset, driver unload or reboot; restore healthy miners and record limitation |
| Shared `0000:b2` upstream path affects adjacent GPU | One GPU reset could disturb a sibling link | Entire rig idle; exact UUID only; verify all four devices after every step; stop on any Xid/removal |
| Synthetic container or host client remains | Reset is refused or safety boundary is unclear | Verify containers, compute processes, monitor, persistenced, and `/dev/nvidia*` holders are absent before reset |
| Power limit or mining configuration changes | Thermal/hashrate regression | Snapshot and compare 320 W limits, temperatures, PCIe and miner image/container state before/after |
| Reset succeeds but VRAM sanitization is not proven | Unsafe to claim full memory erase | Keep `qualified_unsanitized`; synthetic scan is only accessible-allocation evidence; require independent policy review for stronger status |
| Host/driver failure after reset | Rig 1 may need recovery | Stop, preserve evidence, restore reachable GPUs; do not reboot, unload driver, or use broad resets without a new approval. A host reboot requires separate explicit approval and a verified Tailscale/SSH recovery path. |

## Rollback

There is no supported rollback of a completed hardware reset. Operational
rollback is therefore: stop the experiment, restore `nvidia-persistenced`,
monitor and the exact independent miner units that are healthy, leave any
failed GPU quarantined, and record the limitation. If SSH/Tailscale, driver,
or GPU health is lost, do not attempt a host reboot under this plan; request
separate approval for recovery and verify the out-of-band console first.

## Approval request

Approval was requested for **Rig 1 only**, in the proposed window
**2026-12-22 02:00–04:00 UTC**; that request was superseded by the owner's
2026-12-21 approval to execute immediately. The exact approved actions were:

- set Rig 1 scheduling to `MAINTENANCE`;
- stop all four Rig 1 miner units and the Rig 1 GPU monitor for the window;
- stop and restore `nvidia-persistenced.service` per target;
- run synthetic CUDA memory tests and exact-UUID
  `nvidia-smi --gpu-reset -i <UUID>` sequentially on all four listed Rig 1
  GPUs, beginning with `GPU-3dd0c76b-d954-4dc9-7b87-1b2384b322ae`;
- keep Rig 1 idle until all targets have been processed or a stop condition is
  reached;
- restore all healthy miners and 320 W limits and return Rig 1 to `NORMAL`
  after verification.

This approval does **not** include a host reboot, PCIe bus reset, sysfs reset,
driver unload, reset of any Rig 2/3/4 GPU, or changes to educational services.
If the owner approves, execution will begin only after the go/no-go checklist,
fresh backup, and zero-allocation verification pass.

## Execution record — 2026-12-21

The owner explicitly approved immediate execution of this Rig 1-only plan on
2026-12-21. The approval reference used by the maintenance script was
`owner-approval-2026-12-21-rig1-full-idle`. The original proposed December 22
window was therefore superseded. The approved scope remained limited to Rig 1;
no host reboot, NVIDIA driver unload, PCIe/sysfs/bus reset, BIOS change or
change to Rig 2/3/4 was performed.

Before maintenance, the scheduler was fenced at
`2026-12-21T12:07:17Z` with `operator_state=MAINTENANCE`,
`scheduling_enabled=false`, zero active customer instances on Rig 1 and zero
GPU claims. The pre-maintenance fleet baseline is
`docs/evidence/phase5_3/rig1-full-idle-before.json`.

### Attempt 1 — safe abort before reset

The first execution stopped the monitor, all four Rig 1 miners and the
persistence daemon, then verified that no compute processes or containers
remained. A synthetic writer completed, but the reset safety gate found PID
`1285413` holding `/dev/nvidiactl` and `/dev/nvidia0` through
`/dev/nvidia3`. Investigation identified the source as the
`coresome-agent.service` heartbeat, which invokes `nvidia-smi` every five
seconds. The agent had not been included in the initial plan's host-client
list even though suspension of relevant monitoring services was within the
approved maintenance scope. The reset command was **not invoked**.

The maintenance automation was hardened to:

- stop `coresome-gpu-monitor.timer` and
  `coresome-gpu-monitor.service` unconditionally;
- stop and verify `coresome-agent.service` and its spawned `nvidia-smi`
  processes;
- verify that `pgrep` sees no `nvidia-smi` process;
- require `fuser` to report no open `/dev/nvidia*` holders; and
- require a continuous holder-free interval before invoking the exact-UUID
  reset.

Evidence: `docs/evidence/phase5_3/rig1-full-idle-attempt1-failed.json`.

### Attempts 2–4 — exact-UUID reset refused

After the safety gate fix, the sequential procedure targeted only
`GPU-3dd0c76b-d954-4dc9-7b87-1b2384b322ae` (PCI BDF `0000:b3:00.0`, RTX
4080 SUPER). Every reset invocation used the approved exact command:

```text
nvidia-smi --gpu-reset -i GPU-3dd0c76b-d954-4dc9-7b87-1b2384b322ae
```

| Attempt | Quiescence and workload state | Command result |
|---|---|---|
| 2 | Synthetics completed and exited; no compute processes or holders before the command | Return code 255; driver reported `GPU 00000000:B3:00.0: In use by another client` |
| 3 | More than 15 seconds of continuous holder-free state after the synthetic clean-up | Return code 255; the same driver refusal |
| 4 | No CUDA workload started before reset; 30.34 seconds of continuous holder-free state with no GPU agent, monitor, persistenced or `nvidia-smi` client | Return code 255; the same driver refusal |

The driver refusal therefore persisted with the full Rig 1 GPU workload set
stopped, all four miners stopped, the host agent and monitor
stopped, `nvidia-persistenced` stopped, no compute processes and no open
`/dev/nvidia*` descriptors. A successful reset was not observed. No broader
reset, host-wide reset, bus reset, sysfs reset, driver unload or reboot was
attempted.

The approved stop condition halted the sequence after the first target failed.
The remaining three Rig 1 UUIDs were not reset, and no Rig 2/3/4 GPU was touched.

Evidence:

- `docs/evidence/phase5_3/rig1-full-idle-attempt2-reset-refused.json`
- `docs/evidence/phase5_3/rig1-full-idle-attempt3-reset-refused-after-quiescence.json`
- `docs/evidence/phase5_3/rig1-full-idle-attempt4-reset-refused-no-prior-cuda.json`
- `docs/evidence/phase5_3/rig1-full-idle-summary.json`
- `docs/evidence/phase5_3/rig1-full-idle-fence-restored.json`

### Restoration and fence release

After the final refusal, the automation restored `nvidia-persistenced.service`,
the GPU monitor timer, `coresome-agent.service` and all four independent Pearl
miner units. It confirmed:

- 4/4 Rig 1 GPU miner containers active and independent;
- 4/4 Rig 1 compute processes and four visible GPUs;
- 320 W configured limit on all four Rig 1 GPUs;
- restored temperatures, utilization and no new kernel Xid; and
- monitoring, persistence and the host agent active.

The post-maintenance fleet check at `2026-12-21T12:23:17Z` confirmed 20/20
physical GPUs present, 20/20 independent Pearl containers and compute
processes, 320 W limits on every device, all four host agents, persistence and
monitor timers active, zero Xid counts on all hosts, and the exact original
container-ID sets unchanged on Rigs 2–4. The Rig 1 maintenance fence was
released at `2026-12-21T12:23:26Z` after those checks passed; Rig 1 returned to
`operator_state=NORMAL` and `scheduling_enabled=true`.

Evidence:

- `docs/evidence/phase5_3/rig1-full-idle-post-fleet.json`

### Qualification outcome and limitation

**0/4 Rig 1 resets succeeded.** All 20 GPUs remain `qualified_unsanitized`.
The test did not establish that the hardware cannot be reset; it established
that NVIDIA driver `580.178.04` on kernel `6.8.0-155-generic` refused the
supported exact-UUID reset path even when the approved full-idle conditions
were met. The next step is vendor/driver investigation for this exact
driver/kernel/GPU-BDF combination or dedicated isolated canary hardware with a
measured supported sanitization path. Repeating the same production command
without new driver evidence would add no qualification value.

Sanitization-sensitive workloads remain prohibited by the existing scheduler
gate. No command result or accessible-memory scan is treated as proof that
inaccessible, reserved or hardware-internal VRAM state was cleared.

## Post-execution read-only reset-failure diagnostics

After the full-idle execution, a read-only investigation identified two
distinct failure classes. `GPU-e2a3a153` at `0000:65:00.0` is the sole
`boot_vga=1` device and is refused explicitly as the primary GPU.
`GPU-3dd0c76b` at `0000:b3:00.0` has `boot_vga=0`; no fbcon, framebuffer
device, display manager or DRM client was active when the full-idle reset was
refused. The current `nvidia_drm` and `nvidia_modeset` modules are loaded by
udev on every NVIDIA driver bind with modeset/fbdev enabled and are documented
by NVIDIA as GPU client holders before reset. The exact B3 reflection is
therefore attributed most strongly to those optional display modules; it is not attributed to the primary
boot-VGA device or an active Linux framebuffer console. See
[`RIG1_RESET_CAUSE_DIAGNOSTICS.md`](RIG1_RESET_CAUSE_DIAGNOSTICS.md).

## Stage 1 runtime-unload follow-up

The owner approved the Stage 1 runtime-unload canary and it was executed on
2026-12-21. Rig 1 was fenced with zero instances and claims; all four miners,
monitor, host agent and `nvidia-persistenced` were stopped. Non-forced
`rmmod nvidia_drm` and `rmmod nvidia_modeset` returned code `0`, while
`nvidia` and `nvidia_uvm` remained loaded. The exact command
`nvidia-smi --gpu-reset -i GPU-3dd0c76b-d954-4dc9-7b87-1b2384b322ae` returned
code `0` with `GPU 00000000:B3:00.0 was successfully reset.` and `All done.`

The exact-CDI 8 GiB writer and a separate fresh-UID 8 GiB scan passed with only
the target UUID exposed, zero marker hits and CUDA functional. The additional
three-round scanner failed because the harness retained PyTorch tensor views
from round one while allocating round two; the harness bug was fixed in commit
`d7a2e54` without repeating the reset. Modules, CDI, services and all four
miners were restored. Rig 1 returned to `NORMAL` at `2026-12-21T13:21:45Z`
after the 20/20 fleet check confirmed 320 W limits, zero Xid and unchanged
Rigs 2–4 container IDs.

This confirms the B3 failure was caused by the loaded display/KMS modules. It
does not establish persistent headless boot, does not reset the primary
`0000:65:00.0` GPU, and does not prove complete hardware VRAM sanitization.
All 20 GPUs remain `qualified_unsanitized`. Evidence:
`docs/evidence/phase5_3/rig1-stage1-summary.json`.
