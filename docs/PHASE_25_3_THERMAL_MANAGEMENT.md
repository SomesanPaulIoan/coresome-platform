# Fleet thermal control and Rig 2 inspection

28 December 2026 · [Operations evidence](evidence/phase25-3/operations-thermal-1440.png) · [Per-board CSV](evidence/phase25-3/fleet.csv) · [Release and Studio correction](PHASE_25_STUDIO_DEPLOYMENT_CORRECTION.md)

**29 December update.** [The recovery release](PHASE_25_3_THERMAL_RECOVERY.md) supersedes the repeated-event inspection rule below. Temporary safety holds now clear after a measured recovery window. Critical inspection holds remain in force.

## Operational result

All four hosts run the independent thermal service and guard timer. The release covered 20 physical GPUs with UUID-specific state. All 20 kept their existing individual miner identities during controller activation. The subsequent signed lifecycle probes intentionally released four Rig 2 miners for compute. The fifth miner stayed up. The last [post-release reconciliation](evidence/phase25-3/after-studio-fleet.json) found 20 current mining sessions with accepted shares, four online agents, zero GPU claims, zero orphan claims, no retained test storage, no open test intervals and no new Xid events. [Service health](evidence/phase25-3/closing-health.json) includes a verified restore and encrypted replica.

**Inspection is still needed.** The three Rig 2 cards with the smallest initial margins improved under power regulation. Their cumulative slowdown counters continued to advance intermittently. Rig 3 board `a1b3d11aacd7` remained at 78 °C at its supported floor of 252 W. Its reported margin was 10 °C and its slowdown and brake counters were unchanged. Do not force a lower unsupported setting or raise a ceiling to work around cooling.

## Local controller and operating limits

- Each host uses a five-second sampling loop with monotonic control time, persisted per-UUID state, a 20-second systemd watchdog and a separate ten-second guard timer. Host power writes use UUIDs under a shared host lock, followed by driver readback. The agent, miner and provisioning paths respect the lower limit. Host control needs no inbound customer API or control-plane connection. The driver retains its own protections.
- Mining and AI profiles are independent. Every approved baseline at this audit was 320 W. Idle uses the lower approved profile or a stricter configured idle limit. The supported board range, configured workload profile and 320 W ceiling all constrain the result. A workload change cannot clear an active reduction. New boards need a reviewed per-UUID profile before admission.
- Hold power from 72 through 75 °C when the remaining sensors are safe. Above 75 °C, the normal first decrement is 10 W. The filtered 30-second temperature trend selects a 30, 45 or 60 second settling period. A continued rapid rise can increase a subsequent step to 15 W. Targets are absolute watts. Five continuous safe minutes below 72 °C, acceptable memory readings and adequate margin permit at most 10 W of recovery per minute, capped at 5% of the approved baseline per step.
- Above 80 °C, at a reported T.Limit of 3 °C or less, close to a stricter hardware limit, or on active slowdown or electrical brake, block new allocation and reduce by 20–30 W, reassessing after 15 seconds. The urgent hold persists until five minutes of stability. Three distinct urgent episodes within one hour require inspection. Sustained heat at the supported minimum escalates after 120 seconds.
- At 83 °C or an earlier applicable manufacturer limit, 95 °C memory or hotspot where supported, continuous hardware thermal slowdown for 15 seconds, any continuous thermal slowdown for 60 seconds, or a new Xid, request the supported minimum and isolate the affected workload. Lower manufacturer limits constrain all bands. The host checks a managed container against its allocation, instance and UUID claims before stopping it. For mining it stops only that UUID's unit.
- A missing core reading, loss of a previously available optional channel, invalid profile or stale telemetry cannot authorize a power increase. Bad samples block admission immediately. Lost monitoring escalates after three bad samples or ten seconds, with earlier action for disappearance or unverifiable power control. Stale controller observations older than 15 seconds cannot admit GPUs. A missing heartbeat does not release a claim. A matching thermal stop receipt closes metering at the bounded stop timestamp, marks the instance interrupted and keeps ownership fenced for reconciliation.
- Review operating status, current and baseline limits, reduction, headroom, last incident and sample age in Operations. The history contains up to 60 trend points and recent events per board. Persistent central events complement the local window. Tightening requires an authorized administrator, MFA, exact target confirmation and a valid host or GPU policy. This control does not grant authority to raise power ceilings. After physical inspection a trusted operator may run `sudo /usr/bin/python3 -B -m coresome.thermal_host inspected GPU-UUID TICKET` from `/opt/coresome/current` with the exact UUID and a real ticket. The board must be unclaimed, idle and cool for at least 300 seconds. Resume only through normal lifecycle reconciliation.

## Observations by physical GPU

The [before capture](evidence/phase25-3/pre-thermal.json) began at 21:20:58 UTC. The [closing capture](evidence/phase25-3/closing-audit.json) was taken near 22:21 UTC. The two snapshots include ordinary mining variability. IDs below are the first 12 hex characters of SHA-256 over the full UUID. The owner has a separate private UUID map. Rig.index and PCI addresses describe this observation only. Whole-watt draw values below are truncated. The CSV retains the measured precision. SW and HW are additional software and hardware thermal slowdown microseconds over the full window including the pre-controller baseline. No electrical brake counter increased.

| Rig.index | Board ID | RTX | Limit W | Draw W | Core °C | Margin °C | Fan % | Δ SW / HW µs |
|---|---|---|---:|---:|---:|---:|---:|---:|
| 1.0 | `6625af26edad` | 4080 | 320 → 260 | 319 → 259 | 77 → 74 | 6 → 10 | 65 → 46 | 0 / 0 |
| 1.1 | `cf1e9164e91a` | 4080 SUPER | 320 → 320 | 319 → 319 | 74 → 74 | — → — | 72 → 71 | 0 / 0 |
| 1.2 | `cbfb8f72f494` | 4080 SUPER | 320 → 320 | 318 → 319 | 70 → 70 | — → — | 57 → 56 | 0 / 0 |
| 1.3 | `b00c679f97ad` | 4080 SUPER | 320 → 320 | 318 → 318 | 75 → 75 | — → — | 68 → 67 | 0 / 0 |
| 2.0 | `74d03a90e62a` | 4090 | 320 → 270 | 310 → 269 | 69 → 69 | 1 → 5 | 98 → 73 | 225724830 / 153537 |
| 2.1 | `408ba247e05d` | 4090 | 320 → 320 | 319 → 319 | 74 → 75 | 9 → 8 | 54 → 54 | 0 / 0 |
| 2.2 | `ec074a8c3c5a` | 4090 | 320 → 250 | 272 → 249 | 65 → 63 | 0 → 6 | 100 → 65 | 266624073 / 118103 |
| 2.3 | `95cc03f1ddc9` | 4090 | 320 → 300 | 319 → 299 | 63 → 62 | 2 → 5 | 96 → 73 | 1194141 / 95966 |
| 2.4 | `eb204fe27ab5` | 4090 | 320 → 320 | 319 → 319 | 62 → 62 | 22 → 22 | 44 → 46 | 0 / 0 |
| 3.0 | `cec39a988eba` | 5080 | 320 → 320 | 297 → 296 | 74 → 74 | 14 → 14 | 56 → 55 | 0 / 0 |
| 3.1 | `b3bdfdbcfb11` | 5080 | 320 → 255 | 296 → 254 | 78 → 74 | 10 → 14 | 65 → 56 | 0 / 0 |
| 3.2 | `f3e32df89faa` | 5080 | 320 → 320 | 306 → 312 | 68 → 68 | 19 → 19 | 47 → 47 | 0 / 0 |
| 3.3 | `8ed215b8c659` | 5080 | 320 → 320 | 319 → 319 | 74 → 73 | 14 → 15 | 65 → 62 | 0 / 0 |
| 3.4 | `a1b3d11aacd7` | 5080 | 320 → 252 | 294 → 252 | 80 → 78 | 7 → 10 | 81 → 62 | 0 / 0 |
| 3.5 | `d6ade9ff3bed` | 5080 | 320 → 275 | 293 → 275 | 76 → 74 | 11 → 14 | 60 → 56 | 0 / 0 |
| 4.0 | `b43690be9202` | 5080 | 320 → 320 | 320 → 320 | 74 → 74 | 14 → 14 | 73 → 73 | 0 / 0 |
| 4.1 | `cf8d9f4cb6d7` | 5080 | 320 → 320 | 319 → 319 | 74 → 74 | 12 → 12 | 82 → 82 | 0 / 0 |
| 4.2 | `2f87dc3562e0` | 5080 | 320 → 320 | 319 → 320 | 70 → 69 | 18 → 19 | 58 → 55 | 0 / 0 |
| 4.3 | `5f49bb856eaa` | 5080 | 320 → 320 | 320 → 320 | 72 → 72 | 14 → 14 | 78 → 78 | 0 / 0 |
| 4.4 | `1dbdbf32aa01` | 5080 | 320 → 320 | 320 → 319 | 74 → 74 | 14 → 14 | 77 → 77 | 0 / 0 |

Every board had the same default temperature policy. Hardware floors, maxima, manufacturer thresholds, approved AI and mining baselines, requested and enforced power, utilization, clocks, events and history appear in the closing capture. The three RTX 4080 SUPER cards did not report T.Limit. The installed interfaces returned no usable memory or hotspot temperatures across these 20 cards. Missing channels remain unknown. NVIDIA describes [T.Limit and the fan command](https://docs.nvidia.com/deploy/nvidia-smi/index.html) separately from core temperature and measured rotor speed. A high requested percentage alone cannot confirm correct fan rotation.

## Rig 2 findings and physical checklist

The earlier [Phase 25.2 samples](evidence/phase25-2/thermal-trial.json) and [cooling review](PHASE_25_FINAL_CLOSURE_REPORT.md) motivated a [three-minute, 37-sample-per-board mining canary](evidence/phase25-3/rig2-canary.jsonl). No synthetic heat was applied. At the end of the canary, PCI 01:00.0 had moved from 320 to 280 W and reported 69 °C with 5 °C margin. PCI 82:00.0 reached 260 W, 63 °C and 4 °C margin. PCI C1:00.0 reached 300 W, 62 °C and 5 °C margin. All three active thermal flags were clear at the final canary sample. After that sample their hardware counters still advanced by 5,738, 48,689 and 95,966 µs respectively through the closing audit. The second card also added 220,207 µs of software slowdown. Short events can fall between five-second samples.

The signed four-device CUDA smoke test sampled 32–47 °C and 13–33 W on the four claimed devices while the fifth card continued mining. This exercised the compute lifecycle at light load. It cannot characterize sustained AI heat. Mining at the same approved ceilings showed substantial board-to-board differences. Restricted airflow, fan wear, recirculation, cooler contact or a hotter unreported sensor remain plausible. The evidence does not establish a specific defect. Linux exported no reliable physical slot mapping for these cards.

1. Match the private UUID list to the chassis and label the three Rig 2 boards and the Rig 3 floor-limited board. Record inlet and exhaust temperatures and adjacent obstructions before changes.
2. Check fan rotation, noisy bearings, blocked inlets, filter and fin dust, cable clearance, spacing and recirculated exhaust. Keep hands and tools clear of live fans and terminals.
3. In a drained, powered-down maintenance window, have a qualified technician inspect heatsink seating, contact, connectors and signs of overheating. Do not disturb live PCIe devices.
4. Repeat the same mining observations at comparable ambient temperature and the approved ceilings. Compare margin, counter deltas, draw, fan command and accepted shares. Schedule a separate bounded AI workload comparison after cooling inspection. Keep unresolved boards held if they trip an inspection condition.

## Qualification, alerts and remaining limits

The release started on Rig 2 and continued to the other three hosts. The [controller record](evidence/phase25-3/control.json), per-rig release receipts, and [host audit](evidence/phase25-3/closing-audit.json) document activation. Each daemon used roughly 11 MiB and averaged 4.65–6.77% of one CPU core in the observation window. All four recorded zero daemon restarts. The [external monitor](evidence/phase25-3/notifications.json) reported seven delivered thermal protection notifications, an empty pending queue and zero failed checks. Delivery is distinct from human acknowledgment.

Four authorized lifecycle attempts were reconciled. The first restart was refused for insufficient eligible capacity. The second runner was interrupted and its exact owned test instance was explicitly terminated. A later probe rejected a legitimate automatic power recovery because its strict comparison required unchanged watts. The miners had returned, although that check timed out. The [successful probe](evidence/phase25-3/probe.json) waited for fresh eligibility with stable limits, verified the exact four UUIDs and the unrelated fifth miner, ran CUDA, then verified the same SSH identity and workspace file after Stop/Start. It terminated with two closed READY intervals totaling 48.466 seconds. [All attempts](evidence/phase25-3/lifecycle-usage.json) totaled 204.684 READY seconds at $1.40 per hour, equivalent to $0.07959923. No customer charge or payment was initiated. [Financial check](evidence/phase25-3/spend-final.json).

The [702-test regression](evidence/phase25-3/regression.txt) included simulated boundaries, stabilization, profile changes, restart state, failure handling, repeated overheating, isolated shutdown, scheduler fencing, stop-meter attribution and role checks. Physical emergency overheating, induced driver faults, cutting control-plane connectivity, a host reboot and a 100-GPU load test were not performed. Concurrent independent customer allocation remains covered by regression and prior acceptance rather than a new live two-customer rental in this window. No unrestricted tenant security or sanitization claim follows.

[Desktop](evidence/phase25-3/operations-thermal-1440.png), [light theme](evidence/phase25-3/operations-thermal-1280.png) and [mobile](evidence/phase25-3/operations-thermal-390.png) show the actual Operations component with a redacted production snapshot in a local harness. [Nine viewport checks](evidence/phase25-3/operations-browser.json) covered Chromium, Firefox and WebKit. These are separate from a live administrator MFA session and physical device testing.

For rollback, preserve the current lower caps and inspection holds. Drain and fence one affected host at a time, verify exact miner IDs and UUID ownership, and reconcile the host package and policy against its release receipt before re-admission. Keep the autonomous guard operating while rolling back a central or web release. A legacy power writer must never take ownership of an actively protected board. Compare ledger intervals and claims again before restoring normal scheduling.
