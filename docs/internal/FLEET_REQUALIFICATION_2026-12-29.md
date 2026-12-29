# Supervised fleet requalification

29 December 2026 · All times UTC · [Board readings](../evidence/thermal-recovery/fleet-20261229.csv) · [Template decisions](../evidence/thermal-recovery/fleet-20261229-templates.csv) · [Test receipt](../evidence/thermal-recovery/fleet-20261229.json)

**Later update at 19:56 UTC.** [The attended Rig 4 return](RIG4_42_OWNER_REPORT_2026-12-29.md) brought the fleet to 20 mining and 20 eligible. The following measurements describe the earlier observation window.

**19 of 20 mining and 19 eligible at 19:21:39.** All 19 miners recorded accepted shares during observation. The signed test on Rig 2 finished and its one usage interval closed. The Rig 4 thermal inspection latch remains set. Only passive checks ran on that card.

## Owner authorization

29 December 2026 UTC · Operator record FLEET-20261229-1900

The infrastructure owner authorized supervised mining and commercial AI requalification of all 20 GPUs. They requested priority for Rig 4 at 42:00.0 under its fixed 250 W limit and Rig 2 at c1:00.0 under adaptive regulation. They requested continued emergency protections, a 75°C target, retention of compatible multi-GPU scopes and minimal disruption to healthy workloads.

The owner said that the equipment is in order and confirmed that a qualified person had physically checked Rig 4's affected RTX 5080 since the 83°C event. When asked about the individual checks, the owner reported that everything was fine. No technician's dated ticket, component observations or contemporaneous fan-start observation accompanied that general confirmation. This is an authorization record. It does not certify inspection findings or a passed trial.

The [standing Rig 4 procedure](THERMAL_RECOVERY.md#remaining-supervised-work) requires a dated inspection record for this board and observation of fan startup during the supervised return. Neither the journal search nor the owner messages supplied those details. The operator left the persistent and runtime holds in place. Only passive telemetry and container image integrity were checked on the Rig 4 target. There was no manual inspection acknowledgment, remote exception, forced eligibility, power increase or fan override. The idle driver reported 250 W requested and enforced and 29°C across 61 samples. Both fan channels were automatic and reported zero RPM. Standstill at idle cannot verify startup under load.

## Rig 2 at c1:00.0

The mining RTX 4090, fingerprint `95cc03f1ddc9`, had no inspection latch. The scheduler initially withheld new placements. A 62°C core reading coincided with only 5°C of T.Limit headroom, below the 6°C required for the uninterrupted 300-second recovery window. The board had previous slowdown events at 290 W. The operator reduced its live request once from 290 to 260 W through the host's per-UUID power function under the thermal lock. Readback matched. The existing miner continued during this change. Its margin reached 13°C after seven seconds. The controller cleared the temporary hold at 19:07:40 and recovered to 270 W. The signed agent heartbeat restored eligibility.

| Measurement | Result |
|---|---|
| Managed diagnostic | One isolated RTX 4090 using signed PyTorch and CUDA 12.8 |
| Compute | 14,966 BF16 matrix multiplications and 2,494 convolutions with reference and finite-value checks |
| VRAM write and readback | 17.84 GiB and 17.96 GiB, both passed |
| Compute and final memory check | 66.849 s |
| In-workload observation | 109 samples, maximum gap 0.673 s, peak 60°C, minimum margin 19°C |
| Power | 270 W requested and enforced during testing, maximum sampled draw 273.36 W |
| Return | Workload cooled to 47°C before teardown. The miner accepted a share at 19:10:36 and remained active. |
| Post-return monitoring | 668 readings, peak 64°C, minimum margin 4°C. Final observed limit 290 W. |
| Metering | One internal interval of 91.955 s, terminated, zero open intervals. No customer checkout or payment. |

The 320 W host baseline stayed unchanged. The controller made the subsequent upward steps. The first 300 samples under resumed mining load were at 270 W. The next 60 were at 280 W. At 290 W the driver margin dipped to 4°C, just 1°C above the urgent margin threshold. The controller retained protection and the board remained eligible. Lower headroom near 290 W warrants continued monitoring even with moderate core readings. This run does not establish indefinite stability or qualify a higher ceiling.

## Fleet and compatible workloads

| Host | Mining and eligible | Available Ubuntu CUDA counts | Available PyTorch CUDA counts |
|---|---:|---|---|
| Rig 1 | 4/4 | 1, 2, 3, 4 | 2, 3 |
| Rig 2 | 5/5 | 1, 2, 3, 4, 5 | 2, 3 |
| Rig 3 | 6/6 | 1, 2, 3, 4, 5, 6 | 2, 3 |
| Rig 4 | 4/5 | 1, 2, 3, 4 | 1 |

Across 82 distinct host, template and count combinations from the signed qualification rows, 53 were available. Production catalog decisions and public listings agreed. These cover template hardware scopes. Application-specific model, storage, policy and account checks still apply. The test did not interrupt the other miners to repeat existing multi-GPU benchmarks.

All four guard timers, thermal controllers and agents were active. The closing checks found zero GPU claims, orphan claims and open usage intervals. All 18 unrelated mining container IDs were unchanged. Across the sampled mining journals since 19:00:15, there were 254 accepted and 2 rejected shares. The ending timestamps differ slightly by host. There were no new matching kernel Xids or PCIe fault messages. The board CSV separates cumulative remapped rows from changes in thermal slowdown and electrical brake counters.

## Verification method

The scheduler admitted the Rig 2 card after the live stability interval. It reserved that UUID alone through the existing internal qualification workflow. The signed PyTorch image exposed exactly one device. The host retained its ownership checks, emergency stops and adaptive regulation. An additional process checked the visible device, thermal margin, fan, power and slowdown indications during the compute test. A separate host-side trace sampled at about one-second intervals. The other 18 miners remained independent. No manual eligibility or power increase was forced.

GPU admission and template availability are separate checks. The commercial inventory was read in a read-only transaction. Public template results were compared for the hardware counts currently offered. Existing image, product-count, included-resource and NUMA rules remain in force. The generic CUDA counts describe GPU access. They do not imply that every multi-GPU collective or application supports that count.

The internal PyTorch canary exercised compute and memory at the provided resources. The current public single-GPU PyTorch package requires 24 GiB of host RAM on Rig 2, above the 20 GiB included. Rigs 1 and 3 include seven vCPUs where that template requires eight. The public PyTorch and JupyterLab count limit is three on Rig 2. On Rig 4 the current qualified set does not satisfy the two-GPU topology check for PyTorch, JupyterLab or vLLM. These observations do not justify weakening the commercial admission rules.

The operating target is 75°C. Rig 3 at 81:00.0 remained above target at its supported 252 W minimum. Its existing controller retained adaptive protection. Keep it on the cooling inspection list. Rig 2 at 81:00.0 has two previously documented uncorrectable remapped rows. No reset, repair or sanitization claim was made. An occasional rejected share alone does not establish a hardware fault.

## Separate Rig 2 observation at 82:00.0

This card's hardware thermal slowdown counter advanced by 5,745 microseconds at the 19:20:20 sample. The host logged a slowdown and restarted the stability timer. The sampled core was 62°C, the reported fan indication was 100%, and the controller retained 245 W. The slowdown flag was already inactive. No new electrical brake, software thermal slowdown, PCIe fault or Xid accompanied this event. The previous host history also includes a slowdown at 18:44:30. This is a separate cooling concern from the card tested at c1:00.0. The card stayed under its existing adaptive protection. Retain the cooling inspection recommendation. No independent AI test was run on 82:00.0.

## Automated checks

The 61 focused regression tests passed, including thermal admission, inspection and review behavior, power profiles, included-resource policy and the PostgreSQL claim check. Those tests are separate from the physical observations and the signed workload above. The existing orchestrator and scheduler processed the state changes through their normal interfaces. No service restart, controller deployment, template edit or billing override was required.
