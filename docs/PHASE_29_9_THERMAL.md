# Cooling and recovery · 31 December 2026 UTC

## Rig 3 · RTX 5080 · 81:00.0 at inspection

**Leave the independent inspection interlock set.** UUID alias a1b3d11aacd7eb7b reached the 80°C stop twice while mining at the supported minimum of 252 W. The first automatic restart worked. The second stop was necessary. No remote reset, manual fan override, driver change, inspection acknowledgement or workload start on this card.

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

Rebuilt each 0.4.74 installed agent byte-for-byte, compared the archive to the earlier receipt and ran emergency, fault, alert and recovery checks inside all four assembled interpreters. All candidate thermal module digests matched across the hosts. The initial Rig 1 activation stopped before installation because the latest restore receipt was older than 45 minutes. Ran the existing encrypted offsite backup service. The new restore and second replica passed at 13:56:53 UTC. The [Rig 1 rollout](evidence/phase299/thermal/rig1.json) retained all four miner container identities and power limits. A fresh audit verified the new controller, active independent guard, four isolated single-device mining processes and no driver or PCIe errors. [Rig 3](evidence/phase299/thermal/rig3-dry.json) is a dry build only. Its existing supervisor and inspection interlock remain active.

Rebuild using `python -m scripts.phase299.thermal_release rig1` with the appropriate rig name. Activation requires the reviewed archive digest, verified backup, idle host, healthy miners and no holds. The existing fenced release procedure restores the predecessor link and reloads the agent and controller if live verification fails. For a later rollback use the same host maintenance fence, prove quiescence and the predecessor digest from the 28.4 receipt, restore that exact agent, verify live controller, guard, uninterrupted miners and power changes before restoring scheduling. Never clear a hardware hold or remove runtime state during rollback. Stop on any discrepancy.
