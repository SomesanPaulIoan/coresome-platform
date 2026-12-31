# Cooling and recovery · 31 December 2026 UTC

## Initial interlock · Rig 3 · RTX 5080 · 81:00.0 at inspection

**Initial disposition, pending on-site inspection.** UUID alias a1b3d11aacd7eb7b reached the 80°C stop twice while mining at the supported minimum of 252 W. The first automatic restart worked. The second stop was necessary. No reset, manual fan override or driver change. The interlock stayed in place until the owner reported an on-site inspection.

The [incident record](evidence/phase299/incident.json) aligns 61 miner samples, 41 accepted submissions, no rejected submissions in the observation window, systemd transitions and controller events. One old session reject was already in the cumulative count at the start. Minute-level miner tables can lag five-second controller readings. Use the latter for limit changes and stop times.

| UTC | Observed behavior |
|---|---|
| 11:36–11:38 | 69–70°C, 224 TH/s, 275 W. The other five miners returned at 11:37:38–39. |
| 11:38:38 / 11:39:08 | At 76°C the controller cut the limit to 260 W. At 77°C it reached 252 W. |
| 11:44–12:37 | Three urgent 79°C episodes with prolonged 78°C plateaus. Maintenance advisory at 11:59:43. About 215 TH/s at the minimum. |
| 12:37:13.847 | 80°C, 251.83 W, margin 8°C. Stopped by 12:37:15.763. |
| 12:42:23–24 | Idle at 48°C after five cool minutes. Automatic restart with the same minimum. |
| 12:43:48–12:45:54 | 215 TH/s, 78–79°C, 252 W, 60–62% fan indication. Two accepted, zero rejected after restart. |
| 12:46:43.848 | 80°C, 252.01 W. Stopped by 12:46:45.728. The miner ran for about 261 seconds. Inspection latched at 58°C. |

At 13:48:10–13:50:10, 121 independent one-second samples showed 52–53°C, 54.817–55.291 W, 252 W enforced. The two fan channels turned at 1,146–1,154 and 1,147–1,153 RPM at automatic 30% duty. No increasing hardware or software thermal slowdown or brake counters. No matching kernel Xid or PCIe fault found in the incident review. The board exposed core and thermal margin. Separate memory and hotspot readings were unavailable. Idle fan RPM cannot certify cooling under load. NVIDIA documents that explicit fan speed setting [changes the control policy to manual](https://docs.nvidia.com/deploy/nvml-api/latest/api/group__nvmlDeviceCommands.html). Retain automatic control.

The fault demonstrated is insufficient thermal headroom at the lowest supported mining power with neighboring boards active. The timing suggests checking for recirculated exhaust first. It does not identify a failed component. Inspect the intake and outlet paths, dust and obstructions, fans and cabling, heat sink seating and local ambient temperature. Use an appropriate powered-down service window for physical work. After a documented inspection follow the established exact-board clearance process, confirm no owner or pending claim, verify the minimum limit, independent controller and watchdog, and observe a full neighboring load. Check fan response, trend, margins, power, clocks, errors and accepted work for at least 75 minutes before a higher profile. The earlier floor plateau lasted nearly an hour. No timed clearance of this repeated stop.

## Feedback change

A confirmed rapid rise at 74–75°C now earns an early 5 W step on a loaded device. Do not recover watts while the filtered temperature rise is at least 1°C per 30 seconds. After two continuous minutes above target at the verified driver floor, emit a persistent cooling alert, rate-limited to once per 15 minutes. Keep ordinary mining running. Preserve the stronger emergency, telemetry, stall and hardware protections, the original 300-second cool interval and the one-hour repeat-trip guard. Store slowest fan RPM, hotspot where available, driver floor and trend with events. Emergency readmission still requires the existing ownership checks.

66 tests passed across the thermal policy, shield, receipt, review, recovery, power and new incident cases. The source checkout also has unrelated experimental power and review paths. Install only the thermal delta against a verified production archive and preserve inspection holds.

## Rollout

Rebuilt each 0.4.74 installed agent byte-for-byte, compared the archive to the earlier receipt and ran emergency, fault, alert and recovery checks inside all four assembled interpreters. All candidate thermal module digests matched across the hosts. The initial Rig 1 activation stopped before installation because the latest restore receipt was older than 45 minutes. Ran the existing encrypted offsite backup service. The new restore and second replica passed at 13:56:53 UTC. The [Rig 1 rollout](evidence/phase299/thermal/rig1.json) retained all four miner container identities and power limits. A fresh audit verified the new controller, active independent guard, four isolated single-device mining processes and no driver or PCIe errors. [Rig 3](evidence/phase299/thermal/rig3-dry.json) was a dry build at this point. Activation followed the witnessed return below.

Rebuild using `python -m scripts.phase299.thermal_release rig1` with the appropriate rig name. Activation requires the reviewed archive digest, verified backup, idle host, healthy miners and no holds. The existing fenced release procedure restores the predecessor link and reloads the agent and controller if live verification fails. For a later rollback use the same host maintenance fence, prove quiescence and the predecessor digest from the 28.4 receipt, restore that exact agent, verify live controller, guard, uninterrupted miners and power changes before restoring scheduling. Never clear a hardware hold or remove runtime state during rollback. Stop on any discrepancy.

## Witnessed return · R3-81-20261231-OWNER

The owner confirmed physical inspection after the second trip, both fan rotation and unobstructed airflow. No component diagnosis, change of cooler or ambient measurement was reported. Fenced Rig 3 in scheduler maintenance while idle, checked UUID and PCI identity, no operator quarantine, zero claims and active independent protection. The owner asked to watch above 80°C. The independent stop remained set to 80°C throughout.

Before the start the installed driver already enforced 252 W but the profile still allowed recovery to 320 W. Backed up the operator table on the same host under the thermal service state directory as `R3-81-20261231-mining-gpus.tsv.before`. Changed only the target UUID's 320 W row to 252 W by atomic replacement. Verified both derived workload caps and all five unchanged peer profiles. Confirmed 4,445 cool seconds, idle 52°C and an enforced 252 W. Used the installed inspection command with the owner report reference, waited for fresh clearance and started only its existing enabled, isolated mining service at 14:01:04 UTC.

At full clock the temperature moved from 52°C to 78°C in about one minute with 252 W draw. To reduce actual power below the firmware floor on the limit setting, used the [NVIDIA graphics clock range control](https://docs.nvidia.com/deploy/nvidia-smi/index.html) with the board's advertised low endpoint of 300 MHz. No memory, voltage, fan or driver settings were changed. At 14:02:19 UTC a 2,100 MHz ceiling reduced sustained draw to about 171 W and the core to 67–69°C. After five minutes of cooling, 2,175 MHz yielded about 178 W, 70°C and 184–185 TH/s. A further five minutes of headroom allowed 2,250 MHz at 14:12:26. On the separate 41:00.0 board, persistent 76°C at the 252 W floor and blocked admission resolved after a mining ceiling of 2,400 MHz from 14:07:44. The initial result was 71–72°C at about 215 W. Its power table was unchanged.

Verified the installed [mining caps](evidence/phase299/thermal/clock-installed.json). Only those two UUIDs have a unit-specific `55-coresome-mining-clock.conf` drop-in. The root-owned helper `/usr/local/lib/coresome/miner_clock_299.py` applies a supported range on miner start and restores default graphics clocks on the matching invocation's stop. Start checks the existing thermal controller and board ownership. A runtime marker prevents a skipped start from restoring another invocation's clocks. Reloaded systemd definitions without restarting a miner. A fresh audit found the same five peer containers, one correct CUDA miner per GPU, accepted work on each, no Xids and no PCIe errors. Start and stop transitions were tested offline. The running miners adopted their settings without a forced cycle. A real rental handoff on those exact cards remains to be observed.

The control plane returned Rig 3 to normal scheduling only after all thermal admission blocks cleared. Fenced thermal updates on [Rig 4](evidence/phase299/thermal/rig4.json), [Rig 2](evidence/phase299/thermal/rig2.json) and finally [Rig 3](evidence/phase299/thermal/rig3.json) retained five, five and six mining identities respectively. Subsequent host checks verified each controller and independent guard.

Rollback of the miner limits is separate from controller rollback. Fence the idle host, verify the exact identities, arrange a supervised cooling window and a normal stop of the affected miner. Verify restoration of the graphics clock defaults and removal of the matching marker before retiring only its drop-in. Reload unit definitions. Keep the helper while any unit uses it. Keep the 252 W row unless cooling has been requalified and a higher limit is explicitly authorized. Reconcile only the target row with its backup, never overwrite a later table or clear a safety latch.

## Short thermal transients after compute

The same Rig 2 4090 showed 3°C of slowdown margin at 14:02:00 UTC and 0°C at 14:50:11 on the two mining returns. At the second event core was only 68°C, the fan was around 990 RPM, and the software slowdown counter advanced by about 3.29 seconds. There was no hardware slowdown. The thermal controller cut the limit from 250 to 220 W and margin recovered to 12°C. This is why the temperature of the GPU core alone is inadequate for a restart decision.

Applied the existing per-UUID [idle override](evidence/phase299/thermal/handoff.json) to that board alone. The goal is to enter mining at 190 W while the fan is catching up. Keep all workload profiles and the normal controller's recovery hysteresis. Both snapshots had the same five miner identities and enforced limits. The post-change host inspection found a single CUDA miner on each board, active controller, successful guard, no Xids and no PCIe errors. No forced restart. For rollback, with all five miners healthy and no rental, review the dry run of `sudo -n python3 -IB - --undo <scripts/phase299/handoff.py` before using `--apply --undo`. The helper checks host, exact alias, live ownership, file protections and policy, saves a root-only backup and changes only the idle map. Do not copy the host configuration into evidence.

## Sustained mining verification

The [one-second witness and minute history](evidence/phase299/thermal/recovery.json) cover 14:01:04.819 through 15:50:55.819 UTC. There were 6,592 successive observations spanning 109 minutes and 51 seconds. The longest sample gap was 1.007 seconds. Exactly one mining start and no stops were present in the interval. The core peaked at 78°C during the original ramp. There was no 80°C reading, isolation, hardware thermal slowdown time, software thermal slowdown time or power brake time. Rig 3 kernel journal inspection for this window found zero NVIDIA Xids, zero fallen-off-bus reports and zero PCIe errors referencing 81:00. A second 15-minute receipt verified the isolated CUDA miner on each of the six UUIDs and the independent guard. There was no customer job on the target.

| Graphics ceiling during mining | One-second samples | Mean core | Mean draw | Miner rate samples | Accepted / rejected |
|---|---:|---:|---:|---|---:|
| Original ramp | 75 | 71.52°C | 207.48 W | None in this interval | 0 / 0 |
| 2100 MHz | 305 | 68.64°C | 171.51 W | 5, mean 185 TH/s including transition | 1 / 0 |
| 2175 MHz | 302 | 70.00°C | 177.61 W | 5, mean 183.2 TH/s | 1 / 0 |
| 2250 MHz | 5,910 | 70.92°C | 184.23 W | 92, mean 189 TH/s | 56 / 0 |

All four stages used the 252 W supported power limit. The final 98.5 minutes ranged from 66 to 72°C, 178.43 to 185.60 W and 186 to 190 TH/s. Both fans remained automatic at 49–51% with mean speeds of 1,859 rpm each. The recorded minimum margin to slowdown was 16°C during this final stage. The miner accepted all 58 acknowledged submissions across the full window. The two early rates are rolling miner displays with carry-over from the preceding profile. Do not rank the first two caps by those small samples. The sustained temperature was higher than the founder's early 68°C observation and remained inside the safety envelope. The installed driver did not expose a distinct memory or hotspot reading for this card. Missing channels are reported as unavailable. Ambient temperature, cooler contact and paste condition have no direct measurements. The thermal limit and clock cap remain in place.

## First observed 190 W handoff on Rig 2

The idle override reached 190 W at 15:15:37 UTC. The miner returned at 15:15:42, with 190 W under load by 15:15:59. Over 68 five-second observations through 15:21:13 the minimum slowdown margin was 19°C and the peak core temperature was 59°C. No throttle counters advanced and the controller stepped up to 195 W after sustained headroom. A different 4090 briefly reached 2°C margin at 15:16:12, received a 285 to 255 W reduction and cleared admission by 15:21:17. Continue measuring these transitions. No whole-rig power setting was changed.

## Following the last Pro handoff

The second 190 W handoff on the original Rig 2 board at 16:18:48 showed at least 20°C of margin in the first 18 samples and a peak of 59°C. At 16:33:39 its later ramp to 250 W reached a 3°C margin. Protection cut the limit to 220 W. Mining continued, no additional slowdown time accrued and the admission hold cleared. The initial setting protects the handoff only. It cannot guarantee sufficient headroom later.

Two other 4090s had zero fan rpm at their 16:18:48 mining starts. One had 2°C margin in the previous handoff. On this return its software slowdown counter increased by 2.479 seconds between samples and the limit went from 290 to 260 W. Its fans rose to 2,436 rpm by 16:18:58. The other card had 4°C minimum margin in two of four returns. The operator applied the same [190 W idle limit](evidence/phase299/thermal/handoff-additional.json) to those two UUIDs in turn. Hardware and software slowdown increments across the entire observation period are reported separately in the fleet evidence.

The host helper requires the protected configuration, exact stable identity, expected model and PCI alias, five mining owners and an unchanged thermal policy. Both dry runs passed before applying. Both reverse dry runs passed. Five miner identities and five live power settings matched before and after. The independent guard passed. We have no physical return after either additional change. Let the next normal return supply that evidence without interrupting healthy miners. To roll back one change, use the same protected handoff procedure with `--profile return-1 --undo` or `--profile return-2 --undo`, then repeat with `--apply` after inspecting the dry run. The profiles are limited to aliases 95cc03f1ddc913c9 and 74d03a90e62a3ae9 respectively. Each writes a separate root-only backup.

## Three-hour fleet observation

The [complete fleet summary](evidence/phase299/thermal/fleet.json) covers all 20 devices from 13:48:09–10 through 16:48:13–15 UTC. There were 43,083 device observations. The nominal interval was five seconds and the longest gap was ten. There were 230 observations above 75°C, including 217 from the other Rig 3 card through the 14:07:45 sample as its mining clock treatment took effect, and zero observations at or above 80°C. The two emergency trips preceded this trace. The history includes the initial inspection hold. At the end all 20 devices were mining with no isolation or admission block. The [final host samples](evidence/phase299/thermal/returned.json) also check miner isolation and shares. No other test or trace service remains running from this campaign.

Across the entire interval, two Rig 2 devices recorded hardware thermal slowdown increments of 15,004 and 5,708 microseconds. The first also recorded 2,478,973 microseconds of software slowdown. The board in the original idle experiment recorded 3,293,656 microseconds of software slowdown before the override. No power brake increments were recorded on any rig. All 17 other boards recorded zero thermal slowdown increments. Host samples are discrete. A safe sampled core value alone cannot rule out a short event or an unavailable sensor.
