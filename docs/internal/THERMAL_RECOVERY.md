# GPU temperature excursions and remote requalification

29 December 2026 · Host operations · [Rig 4 decision](../evidence/thermal-recovery/rig4-42-decision.json)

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

## Regression evidence

The final backend regression run passed 781 tests with PostgreSQL enabled. A separate set of 55 focused tests also passed, including an additional PostgreSQL check for revocation on an unreconciled local claim. The counts overlap. The automated tests used simulated sensor and miner responses. Production observations were read-only. No active cooling test was performed.
