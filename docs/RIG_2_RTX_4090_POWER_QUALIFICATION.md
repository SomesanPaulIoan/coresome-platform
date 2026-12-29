# Rig 2 RTX 4090 power qualification

29 December 2026 · [Board readings](evidence/phase25-3/rig2-power/board-audit.csv) · [Mining measurements](evidence/phase25-3/rig2-power/mining-baseline.json) · [Previous production WAN tests](evidence/phase25-3/recovery/proof.json)

**Retain 320 W on all five boards.** The installed power delivery system could not be verified remotely. The owner authorized progressive qualification. Neither higher stage has been physically attempted or approved. No production controller, profile, miner, rental, firmware or other rig was changed. Four boards entered a legitimate rental during the check. The fifth continued mining.

## Electrical checks

| Item | Observed | Decision |
|---|---|---|
| GPU range | Five GeForce RTX 4090 boards. Four ASUS subsystem IDs, one NVIDIA. All report 600 W maximum. Stock defaults are 450 or 500 W. | Both candidate values fit the driver ranges. These limits say nothing about the installed power path. |
| PSU identity and capacity | Supermicro H12SSL-i. Both SMBIOS type 39 slots have OEM placeholder names, unknown capacity and a not-present flag. The local BMC reported only the built-in FRU. | Installed number of supplies, continuous 12 V ratings, input derating and actual load split remain unknown. |
| Host metering | DCMI reported 0 W for all fields at 09:22:15 and 09:32:58 UTC. GPU telemetry and running workloads contradict the reading. The IPMI session also reported an unexpected response ID during SDR enumeration. | No usable whole-host or rail-current measurement. A 12 V motherboard sensor read 11.856 V at the second check. This cannot demonstrate spare capacity at the GPU plugs. |
| Physical distribution | No verified per-board cable, adapter, riser, PSU rail or connector inspection record. The PDU, upstream circuit limits and other loads on the circuit are unknown. | Both stages blocked pending physical evidence. No live cable handling. |
| Cooling | Three active cooling advisories at 09:36:20 UTC. The [preceding audit](PHASE_25_3_THERMAL_RECOVERY.md) observed zero driver headroom on board `ec074a8c3c5a` after a workload change. | Inspect that board first, followed by `74d03a90e62a` and `95cc03f1ddc9`. An advisory alone does not remove a safely operating card from service. |

The five simultaneous board limits sum to 1,600 W at 320 W each, 1,700 W at 340 W and 1,800 W at 360 W. Raising one card to 340 W with the others at 320 W permits 1,620 W. These sums exclude other system loads, conversion losses and transient demand. They cannot be treated as an AC input measurement or a sufficient PSU rating. Even at the current settings, the driver's short sample windows on two boards showed peaks of 393.78 W and 446.65 W. Those peaks were asynchronous and must not be added as a simultaneous system peak.

## Per-board results

Aliases are the first 12 hex digits of SHA-256 over the GPU UUID. The private owner copy maps the full UUIDs. The PCI bus column is a placement hint for this boot only. Each board retained the same 320 W mining and AI baseline. The final column is a momentary adaptive limit at 09:36:20 UTC.

| Board | PCI | Driver range W | Mining limit W | Mean draw W | Mean T/s | Peak core °C | Minimum margin °C | Closing limit W |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 74d03a90e62a | 01 | 150–600 | 240–250 | 245.41 | 246.88 | 70 | 6 | 260 |
| 408ba247e05d | 81 | 10–600 | 290 | 289.86 | 288.97 | 74 | 9 | 320 |
| ec074a8c3c5a | 82 | 150–600 | 200–210 | 204.00 | 202.08 | 61 | 15 | 220 |
| 95cc03f1ddc9 | C1 | 150–600 | 260–275 | 266.94 | 267.72 | 64 | 6 | 285 |
| eb204fe27ab5 | C2 | 150–600 | 320 | 319.69 | 311.47 | 64 | 20 | 320 |

The [read-only mining sampler](../scripts/phase25_3/mining_baseline.py) matched 327 Pearl progress reports and 23 controller samples per GPU across 09:11:30–09:23:00 UTC. The sum of the five mean rates was 1,317.12 T/s. Mean board draws summed to 1,325.90 W. There were 31 accepted shares and no rejections. These are sample means from different reporting cadences. Share counts over a short interval cannot establish a profitability change. Only board `eb204fe27ab5` held 320 W throughout this mining window.

From 09:23:35 to 09:35:35 UTC, 145 five-second observations per board covered four AI allocations on one rental and one miner. No software or hardware thermal slowdown counter, or hardware power brake counter, increased. All five retained their adaptive controls. No kernel Xid appeared from 09:11:30 to 09:36:20 UTC. At the closing check all four rented GPUs were unavailable due to their allocation, the fifth was eligible, and none was thermally excluded. The short window provides no evidence of long-term 340 W or 360 W stability.

## AI baseline

The same day's authenticated production QA runs used the existing 320 W policy. WAN 2.2 T2V-A14B FP8 took 250.768 s on four boards, starting at effective limits of 260, 240, 230 and 295 W. WAN 2.2 TI2V 5B took 37.765 s on one board starting at 260 W. Both produced 49 decoded frames at 832 × 468. These are different workloads. The board CSV reports sampled peaks for the four-board rental interval. No independent generation time can be assigned to its individual GPUs. No customer content was read, no new QA rental was necessary, and no higher-power speed or efficiency improvement has been measured.

## Conditional software support and next physical checks

The candidate code requires both an ordered per-UUID and per-workload entry in the reviewed release and a matching host-local stage selection. The release grants no elevated stages. The current production version remains unchanged. The feedback law, driver write check and scheduler projection validate identity independently of customer input. Lower existing role caps, idle profiles, all other GPU models and the standard 320 W fallback remain in force. Boot, missing signals, gaps and cooling advisories prevent an elevated restart. Ordinary adaptation remains eligible. No automatic testing or later activation is scheduled.

1. With the equipment safely drained and de-energized, have a qualified technician map each GPU and any powered riser to the actual connector, adapter, cable, rail and PSU. Record continuous ratings at the installed input voltage, other loads, protective devices, available transient margin, connector seating and condition. Check cooling and cable clearance. Use the exact card and PSU manuals. [NVIDIA's reference guide](https://www.nvidia.com/content/geforce-gtx/GeForce_RTX_4090_QSG_Rev1.pdf#page=9) and [ASUS connector guidance](https://www.asus.com/in/support/faq/1049208/) cover distinct cable assemblies.
2. Confirm continuous capacity of each supply, power distribution path and upstream circuit with the site's electrical owner. Include the CPU, motherboard, drives, fans and shared equipment. Obtain reliable whole-host input and distribution measurements under load. Review the [Supermicro motherboard manual](https://www.supermicro.com/manuals/motherboard/EPYC7000/MNL-2314.pdf) for monitoring support. An available header does not prove a reporting PSU is installed.
3. After electrical clearance and release of any customer claims, use a fenced maintenance window. Recheck 320 W, then qualify 340 W on a single cleared board with verified metering. The C2 board is the strongest candidate from this limited sample. Repeat equivalent mining and fixed-workload WAN runs with identical settings, seed, topology and cooling conditions. Require sustained load at the candidate cap, safe margins and no protection events or instability. Validate combined loads before expanding. A cool idle period or an adaptive cap below the trial value cannot qualify the higher target.
4. Proceed to 360 W only on paths that passed 340 W and are independently cleared at 360 W. Allow gradual recovery below 72°C, hold at 72–75°C and preserve emergency isolation. Abort on deteriorating margins, throttling, electrical faults, bad telemetry or failed verification. Restore the last qualified ceiling while keeping any lower active thermal cap. Verify mining recovery and scheduler ownership before releasing the maintenance fence.

## Verification

The [full backend suite](evidence/phase25-3/rig2-power/regression.txt) passed 715 tests with an isolated PostgreSQL instance and the existing Creator Studio media environment. The initial test runner lacked PyAV. The corrected full run had no skips. The [stage tests](../tests/test_rig2_power_stages.py) simulate both power steps, controller recovery, board and workload mismatch, stale telemetry, critical shutdown decisions and revocation without issuing physical power commands. The temporary test database was removed. A final live check confirmed five 320 W mining and AI baselines, no staged configuration and zero thermal holds.
