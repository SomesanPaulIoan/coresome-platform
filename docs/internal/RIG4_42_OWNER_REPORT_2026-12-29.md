# Rig 4 owner inspection and supervised return

Operator record R4-42-20261229-1931 · 29 December 2026 UTC · [Incident](../RIG4_THERMAL_INCIDENT_2026-12-29.md) · [Return procedure](THERMAL_RECOVERY.md#remaining-supervised-work)

**19:56:05 UTC update.** Mining on 20/20 GPUs. The scheduler admitted 20/20 for compatible work. Rig 4 at 42:00.0 was mining at 63.0°C with a fixed 250 W limit. [Trial evidence](../evidence/thermal-recovery/rig4-42-return.json) · [Fleet snapshot](../evidence/thermal-recovery/rig4-42-return-fleet.csv) · [Available configurations](../evidence/thermal-recovery/rig4-42-return-offers.csv)

## Owner report

The infrastructure owner identified themselves as the person who visited the equipment. They reported that everything was in order and explicitly requested starting the Rig 4 RTX 5080 at PCI 00000000:42:00.0 after the 83°C event. This updates the [earlier account](FLEET_REQUALIFICATION_2026-12-29.md#owner-authorization). The owner reported the visit at 19:31 UTC. The exact site visit time was not supplied. This record was opened here from the owner's report. No third-party inspection certificate, repairs, component measurements or fan observations are implied.

## Before any load

At 19:31:59 UTC the host matched UUID fingerprint 2f87dc3562e0, the model and PCI address. No workload held the GPU. Both inspection latches were set. The requested and enforced power limits, the mining profile and the AI profile were all 250 W. The core measured 29°C, draw was 18.60 W and reported thermal margin was 59°C. The controller, guard timer and agent were active. The host recorded no new Xid for this board after the trip. The fleet check at 19:32:03 UTC found 19 active miners and no GPU claims. Idle readings do not establish fan startup.

The [passive check and image verification](../evidence/thermal-recovery/rig4-42-owner-preflight.json) include 81 readings from 19:33:38 to 19:34:18 UTC. The largest sample gap was 0.529 s. The core stayed at 29°C, average board power readings ranged from 18.41 to 19.30 W and both automatic fan channels reported 0 RPM. The driver reported no hardware or software thermal slowdown and no power brake. The installed agent verified both image signatures and SPDX attestations against the expected Ubuntu CUDA and PyTorch CUDA digests and local IDs. No container was started by these checks.

## Handoff for the supervised test

At preflight the site visit had been reported and fan startup had not yet been observed. The controller retained the inspection interlock. Subsequent observations and operator actions are recorded below.

## On-site update

At 19:39 UTC the owner confirmed being beside Rig 4 for the supervised start. The earlier post-incident answers identified the owner as the person who attended and reported everything in order when asked about cooling, airflow, mounting and the connector. This records the scope of the questions and the owner’s general assessment. It does not assert individual measurements, a powered-down disassembly or independent technician findings. The operator retained the 250 W maximum, the 75°C target and the existing emergency stops. The controller and driver both reported 250 W at 19:40:16 UTC. The pre-test scheduler snapshot showed no customer assignment.

At 19:41 UTC the observer answered the board-specific question on the fans, airflow, heatsink mounting and power connector with “Totul era ok la placa, nimic neobisnuit” (everything was fine with the card, nothing unusual). This is the owner’s own post-incident inspection report. No repair, component-level measurement, ambient reading or prior loaded fan result was supplied. The owner was at the rig for attended startup. The independent operator exclusion was applied through the scheduler at 19:40:45 UTC before any thermal acknowledgment. At 19:41:36 UTC the host verified 6,705 cool seconds, no local claim or compute process, four independent peer miners, the correct image identities, no new matching kernel fault, and an enabled but inactive miner with its thermal condition intact.

## Observed fan startup, power transients and protected stops

The owner confirmed physical rotation during the CUDA test. Both automatic fan channels reported nonzero RPM together from 19:44:00.109 UTC in the paced run. No manual fan commands were issued. The host acknowledged the owner’s inspection at 19:42:51 UTC through the installed, ticketed procedure. The scheduler’s independent operator quarantine remained in place, including when host thermal status first returned to healthy.

The local qualification monitor sampled the board about every third of a second. It checked the UUID and bus, workload ownership, host snapshot freshness, active guard and controller, reported fan response, temperature, T.Limit headroom, thermal and brake indications, requested and enforced power, and the one-second board power reading. Its additional 255 W guard stopped both abrupt starts. The 250 W driver request and enforced limit matched throughout both captures.

| Start | Peak core | Highest one-second reading | Highest instant reading | Outcome |
| --- | ---: | ---: | ---: | --- |
| First CUDA trial | 50°C | 258.69 W | 274.69 W | Diagnostic stopped and removed |
| Paced CUDA and VRAM | 56°C | 213.26 W | 215.27 W | Passed |
| Direct miner start | 54°C | 261.48 W | 299.36 W | Miner stopped and disabled |
| Gradual miner start | 65°C | 253.72 W | 254.23 W | Observed under automatic clocks |

[NVIDIA describes separate fields for one-second average, instantaneous draw, requested limit and current limit](https://docs.nvidia.com/deploy/nvidia-smi/index.html#gpu-power-readings). At the miner stop the instantaneous field read 250.47 W, after an earlier 299.36 W sample. The observations are consistent with a load-step transient. They do not prove an override or determine electrical behavior between samples. No board-level electrical or thermal slowdown indication accompanied the two stops. Neither stopped attempt counts as a pass.

The follow-up used the same checks. The PyTorch test paced the kernels. The miner ran in its original single-GPU unit. Only this GPU received a temporary reduction of its upper graphics clock during startup. The lower bound stayed at its supported 180 MHz. After both fans responded, the upper bound moved from 1,800 MHz through supported steps to 2,640 MHz before the driver resumed automatic clocks. The controller retained the approved 250 W maximum. This test did not reset the device, modify the fan policy, change the driver, edit a service unit or add a permanent clock restriction.

## Supervised return and scheduler decision

- The first paced canary passed 9,948 matrix multiplies and 1,658 convolutions. The repeat passed 9,918 and 1,653 respectively. Each verified a single visible target UUID, numerical correctness and two VRAM write/read trials of 11.68 and 11.79 GiB. The repeat AI peak was 59°C. The signed, network-isolated diagnostic was outside customer allocation. The host classified the unclaimed device as idle during CUDA. The separate host monitor and the in-container monitor both checked it throughout computing.
- The first gradual mining run recorded 134.60 seconds under automatic clocks at an average of 249.98 W before its passing receipt. The pool acknowledged a new share at 19:50:26.983 UTC. The supervisor stopped this session for the warm transition test.
- The continuous repeat trace includes miner shutdown, AI, miner startup and steady mining. The gap between the completed AI check and the command to start mining was 0.275 s. The maximum sensor gap was 0.610 s. During the stopping miner’s grace period the instantaneous field reached 291.93 W at 19:51:25.840 while the one-second field was 250.39 W. The largest one-second reading over the full repeat was 254.05 W.
- The pool accepted one share and rejected none in the last session by the end of the attended test. The first acceptance was at 19:55:29.592 UTC. Its automatic-clock interval lasted 120.12 s, averaged 249.98 W and peaked at 64°C. The monitor required two continuous minutes of load after automatic clocks resumed. It allowed up to ten minutes to observe a fresh share on this final run, given prior intervals up to 507 s. It retained every temperature, power and fan check.
- The operator restored the exact GPU through the control-plane requalification endpoint at 19:55:55 UTC with measured evidence and the original qualified-unsanitized status. No reset or memory sanitization was performed. Remapped Rows, memory temperature and hotspot were unavailable. There were no new Xids, PCIe errors, hardware or software thermal slowdown increments or electrical brakes on the target.
- The remaining 19 mining containers retained their identities. No diagnostic container, claim, orphan claim or open usage interval remained. No customer deployment or billable rental was created. All four thermal controllers, guard timers and agents were active. The commercial evaluator and public listing agreed on 58 available host, template and GPU-count combinations. Template, NUMA, price and access rules were unchanged. This check did not run new distributed benchmarks.

The four host journals recorded 181 accepted shares and one rejected share from 19:39:44 UTC to the final host samples. Every board recorded an acceptance. The Rig 4 target accounted for three acceptances and zero rejections across the two gradual starts. Rig 3 at 81:00.0 remained above target at 77°C under adaptive protection at its 252 W hardware minimum. Keep the prior cooling recommendation for that separate board. No change was made to it.

### Limits of the evidence

These were attended, paced tests using the approved 250 W setting. The value is a power-management setting and does not guarantee every instantaneous sample stays below 250 W. The startup clock reduction was temporary and specific to the diagnostic. No production startup ramp was installed. Abrupt starts tripped the extra power check during these tests. Review startup power telemetry at subsequent handoffs. The original 83°C event did not recur here. Its precise physical cause remains unknown. No increase toward 320 W is scheduled.
