# Adaptive GPU admission and Creator Studio recovery

29 December 2026 · [Fleet readings](evidence/phase25-3/recovery/close.csv) · [Authenticated Pro selection](evidence/phase25-3/recovery/pro-available.png) · [Operations](evidence/phase25-3/recovery/operations-recovered.png)

## Production result

All 20 boards were eligible for compatible work at the closing observation, 09:10:45–09:10:50 UTC. All were unclaimed and mining. Eight ran below their approved 320 W workload limits. The five Studio packages were available in the approved owner's [production catalog](evidence/phase25-3/recovery/web-activate.json), including 4 × RTX 4090 at $1.40/hour. Eligibility is a point-in-time scheduler result. Model, topology, storage, CPU, RAM, access and signed-quote checks still apply.

| Host | Eligible | Below baseline | Effective limits in observed device order |
|---|---:|---:|---|
| Rig 1 | 4/4 | 1 | 260, 320, 320, 320 W |
| Rig 2 | 5/5 | 4 | 240, 305, 200, 260, 320 W |
| Rig 3 | 6/6 | 3 | 320, 252, 320, 320, 252, 275 W |
| Rig 4 | 5/5 | 0 | 320, 320, 320, 320, 320 W |

The CSV uses the first 12 hex digits of SHA-256 over each UUID. The owner copy contains full UUIDs. Missing headroom on three 4080 SUPER cards means the driver did not expose that sensor. Memory and hotspot readings were unavailable. Headroom is the reported NVIDIA T.Limit margin. It can reach zero even when the core temperature appears moderate.

## Why Pro disappeared

At 08:35 UTC, Rig 2 had no customer claim, operator quarantine or active rental. A healthy 295 W card and a 320 W card were eligible. Three other boards had each registered three separate urgent low-margin episodes inside one hour during mining. Their third events occurred at 23:39:57 UTC on 28 December and at 00:08:52 and 06:14:52 UTC on 29 December. The prior policy converted those events into persistent maintenance holds, suppressed the recovery timer and blocked admission indefinitely. Two eligible cards could satisfy a one-GPU request only. [Event history](evidence/phase25-3/recovery/thermal-events.jsonl)

A separate agent heartbeat timeout at 08:36:17 UTC temporarily affected all five cards. During the first Pro test we also saw the telemetry sample age exceed 90 seconds while provisioning. The heartbeat loop performed maintenance that waited for the same lock as long-running lifecycle commands. The agent now collects and submits fresh inventory independently of that work. Mining enforcement, key expiry and container reconciliation still use their original serialization. The scheduler still rejects readings older than 15 seconds. The [145 subsequent database observations](evidence/phase25-3/recovery/heartbeat-ages.psv) during the Essential test peaked at 11.8 seconds. Columns are Unix time, host and age in seconds.

## Recovery and protection

Each trusted host runs the same per-UUID controller. Ordinary adaptive regulation remains eligible. The 72–75°C operating band, trend-based 10 W adjustments, hardware-specific limits and stricter operator policies remain in force. Three urgent episodes create a cooling advisory. Temporary safety holds clear after 300 uninterrupted seconds at or below target with adequate core, memory and hotspot margins, measured T.Limit at least 3°C above the configured danger margin where supported, and no active slowdown or electrical brake. Fresh slowdown counter increments interrupt recovery. Missing signals and sampling gaps invalidate the stability window. Old maintenance holds had to pass this check on new observations.

Power restoration is independent. A role change preserves the current cap and starts a fresh cooling window. Normal recovery requires five cool minutes and adds at most 10 W per minute, bounded by 5% of the approved baseline. Under a repeat-event advisory, recovery requires 15 stable minutes, extra margin and at most 5 W per five minutes. An hour of stability clears the advisory. Hardware minima, approved role limits and the 320 W ceiling still apply. Critical overheating, persistent throttling, Xid, failed power verification and lost monitoring retain their isolation and inspection rules. No manual inspection acknowledgement, reset, forced grant or ceiling increase was used.

Two cards returned automatically at 08:52:05 UTC. The third returned at 08:53:40 after a new slowdown counter increment interrupted its check. Operations displays [the hold and the eligible reduced cards together](evidence/phase25-3/recovery/operations-checks.png). Studio uses scoped, public-safe reasons for cooling, inspection, stale readings, occupancy, maintenance and resource constraints. [This comparison](evidence/phase25-3/recovery/pro-safety-comparison.png) rendered the production account catalog locally during recovery.

## Physical customer-path tests

The production browser used the designated internal QA B account under a temporary scoped grant. The initial QA balance was $8.25406549 with zero open usage. The browser selected hardware, obtained and confirmed each signed price, opened the actual editor, generated a clip, stopped and started the workspace, verified the reopened project and timeline, then terminated the test instance. Both files decoded to 49 sequential frames at 832 × 468. These are short hardware tests.

| Deployment | Rate | Model | Generation | FPS | Metered READY seconds | QA credit |
|---|---:|---|---:|---:|---:|---:|
| [4 × RTX 4090](evidence/phase25-3/recovery/pro-quote.png) | $1.40/h | WAN 2.2 T2V-A14B FP8 | 250.768 s | 16 | 324.338417 | $0.12613161 |
| [1 × RTX 4090](evidence/phase25-3/recovery/essential-quote.png) | $0.35/h | WAN 2.2 TI2V 5B | 37.765 s | 24 | 113.795907 | $0.01106349 |

The first Pro interval began at 260, 240, 230 and 295 W. One board recovered to 305 W after sustained cooling. The fifth miner retained its identity throughout that allocation. At 09:00:45 UTC, on the return to mining, board `ec074a8c3c5a` reported a 72°C core, zero headroom and active software thermal slowdown. The controller reduced 230 W to 200 W and excluded it from the restart. The scheduler used the other four compatible boards and left the held board mining. At 09:05:55 it passed the stability check at 59°C and 19°C headroom. Essential ran at 260 W and resumed on another eligible board at 240 W. Four unaffected miners kept their identities in each interval. The Pro run preceded the heartbeat scheduling fix. The Essential run verified that fix during real provisioning, generation and restart.

[Observed limits and meter reconciliation](evidence/phase25-3/recovery/proof.json) distinguish the hardware readings from the billing interval. On each Stop, one sample straddled miner restoration and the next five-second ownership refresh. Those two transition samples are counted separately from AI readings. Existing billing closes at acknowledged release after cleanup. The ledger records two closed compute intervals per rental and $0.13719510 total internal credit. [Financial checks](evidence/phase25-3/recovery/financial.json) found zero open intervals, unrelated meter changes or new QA payments. [Fleet verification](evidence/phase25-3/recovery/final-fleet.json) found four online hosts, 20 current mining sessions with accepted shares, zero new Xids, zero claims or orphans and no leftover test storage.

## Release and remaining physical work

The controller and agent were upgraded one idle, fenced host at a time, starting with Rig 2. Each release verified the prior archive, new hashes, unchanged miner identities and power, and a verified backup, restore and replica. The final agent is 0.4.60-heartbeat on each host. The commercial release is studio-availability-4306d9c35fe4. It preserves signed pricing and existing gates. QA membership was restored byte for byte. [Authenticated post-restore checks](evidence/phase25-3/recovery/restricted-catalog.json) verified the restricted role at desktop and mobile widths. Owner verification used the actual server-side role and catalog. The browser screenshots come from QA. [Operations viewport checks](evidence/phase25-3/recovery/operations-browser.json) used a redacted live snapshot in Chromium, Firefox and WebKit. [709 tests](evidence/phase25-3/recovery/regression.txt) passed including PostgreSQL, simulated critical isolation, telemetry loss, billing interruption and concurrent lifecycle coverage. No physical overheat or forced hardware fault was induced.

Inspect Rig 2 boards `ec074a8c3c5a`, `74d03a90e62a` and `95cc03f1ddc9` at the next safe maintenance window. Prioritize the first, which hit zero margin on release. Map by UUID, drain and power down safely, then check obstructions, dust, fan operation, intake and exhaust recirculation, and cooler mounting or pad contact with a qualified technician. Rig 3 board `a1b3d11aacd7` remained at 78°C with 10°C margin at its supported 252 W floor. Include it in the airflow review. Neither the driver margin nor the fan target identifies a physical cause. Do not mark an inspection complete based on these tests.

For rollback, keep current protection running. Fence an affected host, verify no claims, use its recorded previous package, verify the live controller and unchanged miners, and require fresh trusted telemetry before restoring scheduling. The previous commercial symlink and retained static assets support rollback independently of the agents. Never restore an old snapshot to clear thermal state.
