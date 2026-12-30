# GPU temperature excursions and remote requalification

29 December 2026 · Host operations · [Rig 4 decision](../evidence/thermal-recovery/rig4-42-decision.json)

**30 December 2026.** The [production 0.4.73 policy and Rig 1 recovery](RIG1_XID32_RECOVERY_2026-12-30.md#production-behavior) introduce a separate 80°C core stop with guarded cooling recovery on all four rigs. The earlier critical-incident remote review described below remains offline. Never use a core-only cooldown to clear an inspection, Xid or independent hardware interlock.

**19:55 UTC update.** The owner subsequently reported the on-site inspection and observed fan rotation. The [supervised Rig 4 return](RIG4_42_OWNER_REPORT_2026-12-29.md) supersedes the earlier open hold and to-do list below for this incident. Mining and compatible commercial admission were restored after guarded tests at a fixed 250 W. No remote exception was used. The remote-review policy below remains offline.

**Default to isolation when cooling is uncertain.** Every critical event still requests the hardware minimum, checks driver enforcement, fences customer admission and orders the affected workload stopped. A single event can have a physical cause. Count, cause, available evidence and independent holds determine whether remote review is available.

The new supervisor is implemented and tested offline. **No production host is enabled for remote review by this change.** The current Rig 4 hold remains in effect.

## Decision table

| Observation | Response |
|---|---|
| Ordinary regulation or a transient warning below the critical threshold | Keep the existing temperature, stability and admission rules. A lower adaptive cap alone does not disqualify an otherwise healthy GPU. |
| First, well-observed core-temperature excursion during mining that meets all the conditions below | Keep the emergency interlock engaged. Permit an operator to request one supervised trial for the exact incident when authorized. Never start automatically. |
| Suspected mechanical failure, irregular fan behavior, power mismatch, Xid, electrical brake, thermal slowdown, driver limit reached, sustained or repeated critical event | Physical inspection. Stop the affected workload and preserve the evidence. |
| Missing decisive readings, timing gap, lost supervision, reboot while held, failed trial, or a previous inspection latch without contemporaneous evidence | Physical inspection. Waiting at idle cannot establish cooling under load. |
| Operator quarantine, static quarantine, hardware maintenance, sanitization hold or uncertain ownership | No remote trial. Use the existing independent clearance procedure. An operator quarantine requires the exact-UUID signed hardware canary and its evidence. |

The emergency latch is shared for compatibility with the earlier host release. A random review ID attached at the first qualifying sample distinguishes a reviewable excursion. The host cannot reconstruct one from an older hold. Passing a trial records a remote outcome. It never writes an inspection acknowledgment. Physical observations indicating a fault always take precedence over a software candidate. Revoke authorization and retain the independent operator hold if such evidence exists.

## Conditions for a review

The numeric criteria below are conservative **policy choices** for a bounded first trial. They have not been physically qualified across the fleet. They do not alter the existing 72–75°C operating band, emergency thresholds, electrical approvals or per-board ceilings.

- Require a minute of continuous sensor coverage before the event. The normal five-second loop allows up to 7.5 seconds between cycles. Previous urgent episodes in the controller window, an existing hold, a previous remote pass since inspection, or a cooling advisory preclude a new review.
- The core must reach exactly the configured host trip point while both reported device thresholds are higher. An overshoot, missing evidence, low driver margin, abnormal memory or hotspot reading where supported, missing fan response, nonzero thermal or brake counters or an active fault excludes remote review. Fan telemetry measures requested speed. It does not prove that the blades turn.
- Require matching requested, enforced and previous approved cap values under at least 80% load, followed by verified enforcement at the supported minimum. The next cycle must show recovery to target or cooler at the minimum with adequate margin. A new cap change, abnormal sample or recurrence during review invalidates it.
- A fresh, unclaimed idle period of at least five cool minutes is necessary before starting. The systemd unit must be enabled but inactive. The controller, guard timer and miner admission condition must be in service. No alteration to the miner template, fan policy or power profile is necessary.

## Controlled operation after release qualification

1. The control-plane operator identifies the UUID, host, incident and accountable ticket, checks the original readings, checks for hardware concerns and verifies all independent holds. Keep the approved UUID list empty unless remote trials are permitted on that site and device. The trusted controller configuration key `thermal_review_uuids_by_host` maps each host ID to a list of complete approved GPU UUIDs. No browser field can supply this authority.
2. The existing mutually authenticated agent heartbeat returns a short-lived permission for the current review ID only when the board is healthy, unclaimed, mining-enabled and fenced against customer use. Missing local claim reporting, disabled scheduling, maintenance and quarantine deny permission. It expires in 15 seconds or sooner on revocation or reboot. The permission does not create a rental or alter the scheduler’s commercial qualification field.
3. Observe the normal per-UUID miner, host temperature feed and affected card from the approved operator session. Compare neighboring miner identities and power settings before and after the trial. Use the installed module from the trusted host release with the UUID, review ID from the trusted snapshot and a real, non-secret change ticket. Keep the session attended.

```sh
cd /opt/coresome/current
sudo -n /usr/bin/python3 -B -m coresome.thermal_supervisor "$GPU_UUID" "$REVIEW_ID" "$CHANGE_TICKET"
```

4. The foreground supervisor starts only the matching existing systemd unit. Its admission condition consumes one permit. The normal isolated state stays in force for all new allocations. The approved trial power is the verified device minimum. It would be 250 W on the Rig 4 board under investigation. The supervisor never raises a power limit.
5. The supervisor samples about once per second and checks ownership, service health, driver limits, core, margin, fan, thermal and brake indications. The host independently checks the trial during its normal five-second loop, including kernel Xids. A three-second supervisor heartbeat timeout is detected at the next host cycle. Abort on unsafe data, a lost session, a new owner, a changed container, revoked authorization, temperature above target, or failure of fan response. A zero fan indication at 60°C or higher is disqualifying. Below that, require a positive response within five seconds of substantial load and abort on subsequent loss. Use Ctrl-C to abort an attended run.
6. On abort, request a stop of the exact miner unit and shorten the normal shutdown grace to one second only for a matching managed immutable container ID and UUID. The controller independently retries isolation. Confirm the container actually exited. Escalate a failed stop immediately. Never issue broad Docker, GPU-reset or power commands.
7. Success requires at least 120 continuous seconds at 80% or more of the verified floor, positive cooling response, stable readings and an accepted share since launch, within a 240-second trial. Record the ticket, event ID, peak temperature, sample count, loaded duration, accepted share time and outcome. Verify the per-board incident events and ledger, then remove temporary review authorization. A retry of the same incident is prohibited.
8. The existing adaptive controller remains the only component allowed to raise power. The host resets admission and cooling timers on success. It needs a new five-minute stable window before releasing the thermal admission block. Power recovery separately requires five cool minutes below 72°C under default thresholds, then at most 10 W per minute, subject to all stricter limits. The approved 320 W ceiling is an upper bound. Verify the next authoritative heartbeat and actual availability. Other restrictions remain in force.

## Release and rollback

Use the normal single-controller release process with verified rollback material, then an explicitly approved isolated host canary. Package the matching control plane, agent, thermal host, sensors, review rules and foreground supervisor. Qualify loss of the operator connection, minimum-power readback, thermal abort, share acceptance, cooldown, claim denial and unrelated miner continuity before enabling an exact UUID. An earlier host cannot manufacture the new evidence. An earlier controller cannot grant a review. Revoke permissions first on rollback, verify no trial is running, preserve durable interlocks and retain the approved lower caps. Do not restart shared services to evaluate a historical hold.

## Rig 4 decision on 29 December 2026

**Physical inspection remains mandatory for UUID fingerprint `2f87dc3562e0` at PCI `00000000:42:00.0`.** The [original investigation](../RIG4_THERMAL_INCIDENT_2026-12-29.md) found one 83°C trip. A controller cycle failed 9.96 seconds before the critical reading. The last pre-trip miner table reported 0% fan at 53°C. Missing peak fan and independent enforced-limit readings prevent confirming a normal cooling response. These observations leave a physical fault unresolved. No hardware failure has been established.

The [new read-only assessment](../evidence/thermal-recovery/rig4-42-decision.json) confirmed persistent isolation, denial by the miner condition, no inspection acknowledgment and no customer claim. From 18:33:26 to 18:34:27 UTC, 61 passive readings across 60 seconds were 29°C, 18.39–19.04 W draw and 250 W requested and enforced. The scheduler still denied commercial admission at 18:36:40. No trial started. No GPU or production setting was changed. A technician must document fan startup, airflow, obstruction, heatsink contact and connector condition before supervised physical requalification.

The [18:40:43 UTC confirmation](../evidence/thermal-recovery/rig4-42-followup.json) found the four neighboring mining container identities unchanged from 18:18:54 UTC. Both thermal services were active. The target miner had no new start since the trip, and the kernel had no new Xid for this PCI device. No remapped-row result was available in that check. This does not constitute a hardware canary or proof of a functioning fan.

## Rig 4 fixed 250 W ceiling

**Current operator decision, 29 December 2026 at 18:53:23 UTC.** Keep UUID fingerprint `2f87dc3562e0` isolated pending physical inspection. Keep its ceiling at 250 W through any subsequent requalification and return to service. Earlier suggestions to explore higher settings are superseded. There is no scheduled increase. A later change requires a separate explicit decision.

The [change receipt and diagnostic results](../evidence/thermal-recovery/rig4-42-cap.json) cover only the RTX 5080 identified by UUID on Rig 4 at PCI `00000000:42:00.0`. The driver already enforced 250 W because of the incident. The installed table still allowed eventual recovery to 320 W. The operator change lowered one row of `/etc/coresome/mining-gpus.tsv` after matching the deployed table to the repository, checking both inspection latches, verifying idle ownership and validating all five resulting profiles. There was no separate AI or idle override. The table was replaced atomically under the thermal lock after saving and verifying a root-only copy in `/var/lib/coresome-thermal/`. Both workload profiles and the controller's idle baseline now read 250 W. The driver minimum on this board is 250 W. No additional reduction is available at that floor, so prompt workload shutdown remains essential.

No service was restarted. No fan, clock, guard, threshold, claim, eligibility or mining intent changed. The 75°C target, 80°C urgent setting and 83°C critical threshold remain. Preserve this board's 250 W row during any release rollback. Restoring the previous table wholesale would restore the old ceiling and could overwrite other operators' changes.

### Passive diagnostics

- Before and after the table change, each one-minute series comprised 61 idle readings at 29°C, with 250 W requested and enforced. Afterward the board drew 18.28–18.89 W in the first series. A separate 61-sample trace from 18:54:27 to 18:55:27 captured both fan channels, 13 host snapshots and at most 1.014 seconds between driver readings. The board drew 18.44–19.22 W, reported 59°C of thermal margin and recorded no thermal slowdown or power brake.
- Both channels were automatic, with a 30% target, a reported 30–100% setting range and readings of 0% and 0 RPM. No independent fan tachometer was exposed in the device's hwmon directory. [NVIDIA's NVML documentation](https://docs.nvidia.com/deploy/nvml-api/620/api/group__nvmlDeviceQueries.html) cautions that a blocked fan may differ from its reported speed. These idle readings establish neither failure nor successful fan startup. Memory junction, hotspot and remapped-row data were unavailable.
- The target had no new kernel Xid or PCIe fault message since 17:49:15. PCIe AER totals stayed at 10 corrected, zero nonfatal and zero fatal errors. The last matching PCIe journal record was on 16 December at 08:21:17 UTC during boot. The observed counters do not date each error or establish the cause of the temperature excursion.
- At 18:55 UTC the scheduler and both host latches still required inspection. No load or inspection acknowledgment occurred. All 19 other miners retained their container identities and submitted additional accepted shares since 18:18 UTC. The other four Rig 4 limits remained 320 W. No GPU claims or orphan claims were present. The scheduler admitted 18 boards. Rig 2's mining RTX 4090 at `c1:00.0` separately remained under thermal recovery verification and was left untouched.
- The installed feedback function was replayed offline for five profiles, three workload roles and both initial inspection states. Each simulation covered an hour of cool readings followed by a critical sample. The fixed profile stayed at 250 W, held devices remained isolated and a critical sample isolated each board. The focused regression run passed 56 tests including the PostgreSQL claim check. None of these tests qualify physical cooling.

### Remaining supervised work

1. Obtain the actual technician's dated, board-specific ticket. Record inlet and exhaust clearance, dust or obstruction, fan startup and physical rotation, cooler mounting and contact, connector condition, ambient conditions and any repairs. Mechanical and electrical inspection requires an approved powered-down maintenance window. Do not disturb live equipment or interrupt the other miners for this request.
2. After documented clearance, retain a separate admission fence through both tests. Verify the exact UUID, no other owner, current host readings, emergency stop capability and 250 W readback before each stage. Use the approved inspection workflow only with the real ticket. Never infer clearance from idle readings.
3. With the technician observing fan startup, use a signed, isolated one-GPU CUDA and VRAM canary with a representative AI workload, then the normal per-UUID miner. Measure actual fan response, temperature, margin, power, clocks, errors and accepted shares through repeated warm handoffs. Record at least once per second throughout. Stop the target immediately on lost telemetry or supervision, abnormal heating or fan behavior, temperature above 75°C, a power mismatch, a slowdown, a brake or a hardware error. Keep emergency protection enabled independently.
4. Only after both workloads and their transitions pass, check stable recovery and restore normal admission through the existing scheduler. Verify every already-compatible single- and multi-GPU offer while retaining topology requirements. Do not add a single-GPU restriction or raise the 250 W ceiling. No trial or admission restoration has occurred.

## Regression evidence

The final backend regression run passed 781 tests with PostgreSQL enabled. A separate set of 55 focused tests also passed, including an additional PostgreSQL check for revocation on an unreconciled local claim. The counts overlap. The automated tests used simulated sensor and miner responses. Production observations were read-only. No active cooling test was performed.
