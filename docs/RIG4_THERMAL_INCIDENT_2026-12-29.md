# Rig 4 thermal incident at mining restart

29 December 2026 · All times UTC · RTX 5080 · PCI `00000000:42:00.0` · UUID fingerprint `2f87dc3562e0`

**Return at 19:55 UTC.** The [attended inspection and supervised tests](internal/RIG4_42_OWNER_REPORT_2026-12-29.md) supersede the open hold described below. The board returned to mining and compatible scheduling at a fixed 250 W. The original findings and evidence follow.

**Update at 18:53 UTC.** The owner subsequently specified a fixed initial ceiling of 250 W. The [live profile change and clearance requirements](internal/THERMAL_RECOVERY.md#rig-4-fixed-250-w-ceiling) supersede the proposed increase trials below. The measurements and configuration in this investigation describe the earlier incident.

**Keep this board isolated.** The 83°C host trip occurred as mining resumed at the approved 320 W ceiling. The controller reduced this board to its 250 W minimum, blocked admission and stopped its miner. The inspection latch remains set. This investigation used read-only production queries and an offline replay. No production cap, fan, clock, service, claim or eligibility setting was changed.

## What happened

| Time | Measured evidence |
|---|---|
| 17:23:25–17:35:55 | Before AI, the host recorded 68°C at about 320 W. The last six miner tables reported 52–53% fan and 320/320 W. |
| 17:36:03.012–17:36:18.503 | The preceding mining unit stopped for the single-GPU AI rental. |
| 17:48:55 | During AI, the host recorded 55°C, 63.38 W, a 320 W request and 33°C driver margin. The 341 worker samples peaked at 56°C and 85.95 W. Those peaks need not coincide. |
| 17:49:12.335 | The research worker returned its result. |
| 17:49:15.722 | One five-second controller cycle logged a ValueError during teardown. The guard completed at 17:49:15.813. |
| 17:49:15.753–17:49:16.353 | Docker signalled the AI container, then removed it. |
| 17:49:18.287–17:49:18.764 | The miner unit started, then Docker started its container. No AI container overlap was observed. |
| 17:49:21.784 | Immediately after the first mining task, the miner reported **53°C, 24/320 W and 0% fan**. This is the last recovered fan sample before the trip. |
| 17:49:25.679 | The host cycle recorded **83°C, 319.99 W and 4°C driver margin**. Its verified change record shows **320 → 250 W**. Other Rig 4 boards were at 69–72°C, drawing 319.86–320.27 W. |
| 17:49:26.164–17:49:26.257 | The controller logged the trip, systemd began stopping the miner and Docker delivered SIGTERM. |
| 17:49:30.679 | During shutdown, 72°C, 249.98 W and 16°C driver margin. The inspection latch remained set. |
| 17:49:41.289–17:49:41.652 | Docker sent SIGKILL after the stop grace period. The container was removed and the unit stopped. |
| 17:49:55 / 17:50:25 | The host recorded 36°C at 20.96 W, then 33°C at 18.47 W. |
| 17:53:05 | An idle audit recorded 33°C, 18.72 W, 0% fan, 180/405 MHz graphics/memory and 250 W requested and enforced. |

The two reports bracketing the rise are 3.895 seconds apart. The first is a miner log and the second is a host cycle timestamp taken before its sensor query. Sampling and logging differ. They do not establish an exact heating rate, maximum instantaneous power or peak temperature between samples.

## Limits and causes

| Phase | Approved profile | Requested | Enforced evidence |
|---|---|---|---|
| Prior mining | 320 W | 320 W | Direct 320 W in prior audits. Just before rental, steady draw near 320 W and the miner’s 320 W limit corroborate it. |
| AI and release | 320 W | 320 W | Lifecycle checks require a positive driver ceiling no higher than 320 W. Exact readings for each second were not retained. |
| Miner startup | 320 W | 320 W before the trip | Startup table showed a 320 W limit. 319.99 W draw is consistent with that cap. No independent exact enforced sample at the peak survived. |
| Protection and idle | 320 W baseline | 250 W | Immediate readback passed the positive, at-most-250 W check. Subsequent audits directly show 250 W enforced. |

The VBIOS reports 250 W minimum, 360 W default and 380 W maximum. **320 W remains the approved upper bound.** The driver reports a one-second average for board power on this architecture with about ±5 W accuracy. A power ceiling does not regulate temperature directly. 319.99 W was essentially the full approved load. The event stores the draw read **before** the response alongside the **new** cap. Reading that pair as a 70 W overrun reverses the sequence.

**Leading explanation.** The card started mining warmer than usual while fan demand was still zero. The rapid increase in heat generation could outpace fan spin-up and heatsink response. Five starts on 28 December began at 42–44°C and 0% fan. About a minute later the same board showed 71°C, 320 W and 58–63% fan. Those earlier minute-spaced readings cannot exclude short spikes. Prior steady mining at 68°C argues against concluding that 320 W is always excessive. A delayed or failed fan start, restricted airflow, recirculation, poor heatsink contact or a sensor problem remain possible. No ambient, contact, memory junction or hotspot reading resolves them.

**Cooling and clocks.** The 28 December 22:21:12 audit showed 69°C, 320 W requested and enforced, 55% fan and graphics/memory clocks of 2700/14801 MHz. On 29 December at 11:42:35 it was 68°C at 319.95 W with 53% fan. The exact trip fan percentage, actual blade rotation, clocks and AI clock trace were not retained. NVIDIA reports intended fan speed. A 0% reading before load does not diagnose a seized fan. At 18:12:43 both fan channels on the held device reported automatic temperature control and zero speed while idle at 30°C. All four mining peers reported automatic control.

**Thermal throttling.** The board’s reported maximum operating temperature was 88°C and slowdown threshold 90°C. Host policy trips at 83°C even with 4°C of reported NVIDIA margin. Post-event hardware thermal, software thermal and hardware power-brake counters all read zero microseconds. No kernel Xid appeared during the checked incident window. The offline replay produced the same critical isolation at 83°C with all three slowdown flags false. The host threshold alone explains the action.

## Miner and controller audit

- The installed launcher matches the checked-in wrapper by SHA-256. It invokes one GPU per container with proxy, payout, worker and device selection arguments. There are no power, fan or clock controls. The unit checks the thermal admission condition before start. The incident start used the same image reference as the four operating peers, which resolve locally to the same image. All four peers use one device each without privileged mode, added capabilities or tuning variables.
- No tuning messages or contrary limit changes were found. The lower cap took effect while the miner was still running. **No evidence supports a miner override.** The removed container and absence of historical per-call NVML auditing prevent proving every transient setting. The host controls power and isolation. Automatic board firmware/driver policy governs the fans.
- Rig 4 was running agent release `0.4.60-heartbeat-rig4`. Its independent controller was active since 08:54:05 with zero restarts and a 20-second watchdog. All 134 guard invocations from 17:30 to 17:54 completed, including checks immediately around the transfer. The guard accepts a snapshot younger than 15 seconds. A successful guard can coexist with a missed five-second sample.
- The one logged loop exception preceded the AI container kill by 31 ms and the miner container start by about three seconds. Deployed cleanup marks a local allocation terminated before removing its container. The local claim disappears while Docker can still show the container. Offline replay with the deployed ownership logic reproduced `ValueError: Unverified workload ownership` in that interval. The production log records only the exception class. This is a plausible explanation for the missed cycle, with no evidence it caused the heat spike. No later cycle error appeared in the incident window.
- On a workload change, the controller retains the existing cap and safety latch and resets the cooling timer. There is no automatic low-power ramp at miner startup when the existing cap is already 320 W. A load step can cross the target between five-second samples. The response was effective, but continuous coverage through teardown cannot be claimed.

## Required inspection and supervised return

1. Keep the UUID excluded from rentals and mining. Record the physical card, fan and inlet condition, dust, clearance, exhaust recirculation, connector condition and cooler contact. A qualified technician should inspect electrical and mechanical connections in a drained, powered-down maintenance window. Do not disturb live equipment.
2. Document the inspection result and repairs in an operator ticket. Maintain independent maintenance exclusion during any supervised canary. Require the exact idle, unclaimed device and at least five cool minutes before the normal inspection workflow. Cooling alone does not clear the hold.
3. After physical clearance, use an authorized, isolated, signed-image canary for this UUID only. Start at the supported 250 W floor. Verify CUDA, large VRAM readback, memory health and remapped rows where available, Xids, actual fan rotation and accepted mining shares. Log per-fan demand and speed, requested and enforced power, instantaneous and average draw, clocks, temperature, margin, throttle counters, ambient temperature and workload changes at least once per second through each transition.
4. Proposed validation starts with steady operation and repeated warm AI-to-mining transitions. Keep native protection active. Use at most 10 W increases where the existing controller permits recovery below 72°C, with 5 W refinements near the boundary. Hold each candidate for at least 15 minutes after stabilization and repeat at least three warm transfers. Confirm the best candidate for an hour under representative ambient conditions, with other miner identities unchanged. These are proposed acceptance trials, not completed measurements.
5. Reject a setting if the transfer or steady period exceeds 75°C, needs an automatic reduction, shows cooling failure, slowdown, hardware errors or unreliable telemetry. Stop on any unsafe condition. Preserve the 72–75°C control band and every lower electrical, host and board ceiling. **The highest stable limit is undetermined.** Prior steady operation at 320 W is insufficient to qualify that transition. The 250 W inspection cap is temporary. No fleet-wide reduction is justified.

Before reuse, review how to retain verified ownership during teardown, continue sampling even when ownership is uncertain, and capture a short high-frequency transition history. Keep unverifiable ownership fenced. Evaluate a per-board warm restart ramp only under supervision.

## Fleet snapshot

Thermal samples span 18:18:50.063–18:18:53.852 UTC. All 20 requested limits matched driver-enforced limits. All four controllers and guard timers were active. The 18:18:54 scheduler and miner check showed 19 mining containers, zero claims and zero orphan claims. All 19 miner identities matched the 18:12:59 check.

| Rig | PCI | GPU | Requested W | Enforced W | Draw W | Core °C | Fan % | Controller |
|---|---|---|---:|---:|---:|---:|---:|---|
| 1 | 17:00.0 | 4080 | 265 | 265 | 264.66 | 74 | 47 | protecting |
| 1 | 65:00.0 | 4080 SUPER | 320 | 320 | 318.45 | 73 | 70 | healthy |
| 1 | B3:00.0 | 4080 SUPER | 320 | 320 | 318.20 | 70 | 56 | healthy |
| 1 | B4:00.0 | 4080 SUPER | 310 | 310 | 308.96 | 73 | 65 | protecting |
| 2 | 01:00.0 | 4090 | 255 | 255 | 255.23 | 69 | 61 | protecting |
| 2 | 81:00.0 | 4090 | 290 | 290 | 289.65 | 73 | 52 | protecting |
| 2 | 82:00.0 | 4090 | 240 | 240 | 239.79 | 63 | 56 | protecting |
| 2 | C1:00.0 | 4090 | 290 | 290 | 289.90 | 62 | 62 | protecting |
| 2 | C2:00.0 | 4090 | 320 | 320 | 319.56 | 63 | 47 | healthy |
| 3 | 01:00.0 | 5080 | 310 | 310 | 297.55 | 74 | 55 | protecting |
| 3 | 41:00.0 | 5080 | 252 | 252 | 251.99 | 75 | 58 | protecting |
| 3 | 42:00.0 | 5080 | 320 | 320 | 311.60 | 69 | 47 | healthy |
| 3 | 43:00.0 | 5080 | 320 | 320 | 320.15 | 73 | 63 | healthy |
| 3 | 81:00.0 | 5080 | 252 | 252 | 251.94 | 78 | 62 | protecting |
| 3 | C1:00.0 | 5080 | 270 | 270 | 269.99 | 74 | 55 | protecting |
| 4 | 01:00.0 | 5080 | 320 | 320 | 319.95 | 69 | 56 | healthy |
| 4 | 41:00.0 | 5080 | 320 | 320 | 320.13 | 71 | 76 | healthy |
| 4 | 42:00.0 | 5080 | 250 | 250 | 18.57 | 30 | 0 | inspection |
| 4 | 81:00.0 | 5080 | 320 | 320 | 319.82 | 69 | 69 | healthy |
| 4 | C1:00.0 | 5080 | 320 | 320 | 319.98 | 70 | 71 | healthy |

Separate from the Rig 4 incident, the following sensors exceeded the target at this sample. Rig 3 PCI 81:00.0 measured 78°C at a 252 W limit equal to its supported floor. All 60 retained readings for Rig 3 bus 81 were 77–78°C with a 252 W request over about 30 minutes. Review the cooling on that card separately. Do not force a setting below a supported minimum.

## Evidence

The [incident evidence](evidence/rig4-thermal-20261229/incident.json), [host history](evidence/rig4-thermal-20261229/history.csv) and [20-GPU audit](evidence/rig4-thermal-20261229/fleet.csv) contain sanitized data. The history includes core temperature, draw, requested limit and margin at approximately 30-second intervals. At the critical row the limit is the post-action request.

Reference records include the [prior hardware audit](evidence/phase25-3/closing-audit.json), [same-day sample](evidence/phase25-4/fleet-end.csv), [worker measurements](evidence/phase27-1/1x5080.json) and [original inspection record](evidence/phase27-1/inspection.json). NVIDIA documents [power and fan fields](https://docs.nvidia.com/deploy/nvidia-smi/index.html) and [fan-control queries](https://docs.nvidia.com/deploy/nvml-api/620/api/group__nvmlDeviceQueries.html).
