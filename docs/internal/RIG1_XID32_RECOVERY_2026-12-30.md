# Rig 1 RTX 4080 SUPER recovery and fleet thermal policy

30 December 2026 UTC · Operator record `R1-65-20261230-2036`

## Incident and decision

The board fingerprint is `cf1e9164e91a2844`, the first 16 hexadecimal characters of SHA-256 over its NVIDIA UUID. The PCI address was 65:00.0 behind 64:00.0. All state changes used the UUID. At 20:33:29 the fleet had 19 mining containers. The affected GPU was idle at 49°C and 14.15 W, limited to 150 W and ineligible for placement.

At 14:45:19 the kernel recorded Xid 32 on the miner's channel 0x0200001d, intr1 00000008, HCE_DBG0 00001418 and HCE_DBG1 00000180. The CUDA miner reported launch failure 719 and exited with code 76. The first controller reading four seconds later was already idle at 47°C and 19.17 W. That reading cannot establish the temperature at failure. The retained kernel history back to 4 December showed one such event on this device. Driver 580.178.04 reported no recovery action, no replay or rollover and no further error on the endpoint or upstream path. Remapped rows, ECC, hotspot and board memory temperature were unavailable. No missing reading was counted as a zero.

[NVIDIA's Xid catalog](https://docs.nvidia.com/deploy/xid-errors/latest/analyzing-xid-catalog.html) identifies Xid 32 as a PBDMA error. The application and PCIe transfer path both warrant investigation. The evidence supports treating this as an isolated recoverable event. It cannot rule out an intermittent board, slot, riser or power fault. A recurrence needs fresh investigation and does not inherit this clearance.

The owner confirmed inspection of this board, reported it was fine and requested mining. The record does not assert an exact visit time, individual mechanical findings, repairs or an on-site fan observer. At 20:39:37 the operator used the normal inspected action after checking the exact incident, both stored latches, cool interval, claims, power, image identity and scheduler quarantine. The separate commercial quarantine stayed in place through physical requalification. No remote exception, GPU or bus reset, reboot, driver change, fan override or hardware erase was used.

## Supervised return

- Verified the signed Ubuntu CUDA and PyTorch image digests, SBOM attestations and local identities. Verified one visible device in the diagnostic container. Both checks used the installed native CDI route and the 150 W hardware minimum.
- Two cold probes stopped when the 60°C guard saw zero RPM. An independent sample then saw both channels rotating. The first complete CUDA and memory test passed, followed by 120.8 seconds of loaded mining with two accepted shares. Stopped only this miner for an extended DMA test. A test harness variable collision invalidated one run. Two further guarded cold starts stopped before fan engagement. These attempts are recorded in [the trial data](../evidence/thermal-recovery/rig1-20261230/trials.json).
- With gradual warmup, both NVML tachometers registered fan startup at 60°C at 20:49:28 and accelerated under load. Repeated the CUDA 12.8 test with PyTorch 2.10.0, verified data against independent patterns for 8 GiB each way in 12.21 seconds and witnessed Gen3 ×16 under load. The two successful runs completed 10,437 and 10,487 BF16 matrix multiplications, 1,739 and 1,747 convolutions and four VRAM round trips above 11 GiB each. Highest external core sample in either successful compute run was 63°C. No new replay, AER, thermal slowdown or brake was detected.
- The second isolated miner started at 20:50:38 and submitted a fresh accepted share during the supervised two-minute load test. Maximum sample gap across each successful guarded run was below 0.39 seconds. The driver enforced 150 W until the controller observed five minutes of safe cooling. At 20:55:43 the exact miner, UUID visibility, power, thermal admission, error history and absence of claims were rechecked. At 20:55:55 the operator requalified the board through the control plane. Its classification remains `qualified_unsanitized`. Sanitization-sensitive work remains excluded.
- [Power and cooling samples](../evidence/thermal-recovery/rig1-20261230/ramp.csv) show the adaptive controller's subsequent steps. A supplementary read-only observer exited during the Rig 1 service change at 20:56:18. Its replacement began at 20:56:26. The report keeps the two intervals separate. The same miner continued across that gap.

## Production behavior

The live 0.4.73 agents regulate toward 72–75°C. They reduce power above target and intervene faster above 78°C or with low driver headroom. A safe adaptive reduction alone does not block rental admission. At 80°C the controller orders a workload stop on the affected board and requests the hardware minimum. Lower site and device limits still take precedence. The legacy 83°C critical setting remains a separate inspection threshold. The live `core_stop` field reports the effective earlier stop. The existing advanced panel's critical setting alone does not show both actions.

For a first, fully observed core-only stop, five continuous minutes idle below 72°C with safe margins and verified minimum power allow a restart of a previously mining, enabled, unclaimed device through its guarded systemd unit. New rental admission needs another five minutes of sustained stability. The controller does not restart a customer instance. A sustained or repeat trip, brake, critical memory or hotspot reading when supported, fan fault, unreliable telemetry, Xid or existing inspection hold prevents this recovery. Xid classification distinguishes first from recurrent errors and never clears a hold. The experimental remote-review path remains offline.

On Rig 2 a separate 4090 at 82:00.0 briefly reached only 2°C of driver headroom at a 65°C core after an adaptive step from 250 to 260 W. Its hardware slowdown counter rose by 5,737 microseconds. The controller backed off to 230 W at 20:57:29. Mining continued. The five-minute admission check passed at 21:02:34. This is why core temperature alone cannot determine safe operation.

## Rollout and tests

The production agent uses the attested 0.4.72 base and only the selected delta. The [rollout receipts](../evidence/thermal-recovery/rig1-20261230/rollout.json) include source revisions, archive and file digests, backup restore verification and replica checks. Installed hashes matched the receipts on all four hosts. Rigs 3 and 4 used `87d85b3`, Rigs 1 and 2 used `403fe62` with revised rollout verification. The four thermal module digests match across rigs. The fixed 250 W limit on Rig 4 at 42:00.0 was preserved.

Initial Rig 1 and Rig 2 rollout checks rolled back on legitimate controller increments of 160 to 170 W and 285 to 290 W respectively. A reused command identity on Rig 1 returned the earlier result and timed out waiting for a fresh heartbeat. A Rig 2 preflight refused to proceed during the headroom event. The revised installer uses a distinct retry version and accepts changed watts only with a fresh, contiguous, per-UUID controller record and verified readback. The successful cutovers preserved all miners and readbacks. No shared Docker or unrelated customer service was restarted.

The final runtime and installer revision passed 858 regression tests in 344.701 seconds with isolated PostgreSQL. The focused thermal and rollout suite passed 64 tests. A repeat with the four additional receipt tests passed all 68. The additional tests verify share and rate parsing, distinguish absence of data from zero and check container and CUDA process ownership. The emergency-temperature path was exercised with controlled test inputs. Production GPUs were never deliberately overheated.

For rollback, fence one idle host through normal maintenance, verify no claims and use the agent release rollback procedure to restore the matching `0.4.72-documents-rigN` predecessor in its receipt. Verify the restored agent heartbeat, thermal process, guard, miner identities and enforced watts before re-enabling scheduling. This removes the new 80°C stop, so keep the host fenced if equivalent protection is unavailable. Never restore a stale inspection or claim file over live state.

## Measured fleet result

At 21:12 UTC all four agents were online, in normal mode and accepting placements. The scheduler showed 20 commercially qualified GPUs, zero claims and zero open usage intervals. None had an orphan claim. All 20 had an active single-GPU miner, exactly one corresponding active CUDA client and only the assigned GPU visible inside its container. The 19 unaffected containers retained their original IDs. Their unit journals recorded no starts or stops. The controller, agent and guard timer were active on every rig, with successful guard results. Kernel journals on all four hosts showed zero new Xids, AER events, PCIe bus errors or devices falling off the bus over this observation.

The [fleet receipt](../evidence/thermal-recovery/rig1-20261230/fleet.json) counts pool submission acknowledgments between 20:33:29 and the individual host observations at 21:11:37–21:11:47. The one rejected submission was marked stale on Rig 4 at 21:02:02. Each GPU submitted accepted work. The rates are individual miner readings. Counts and limits are point-in-time observations.

| Host | Mining and eligible | Pool accepts | Rejected | Core range |
| --- | ---: | ---: | ---: | ---: |
| Rig 1 | 4/4 | 83 | 0 | 70–74°C |
| Rig 2 | 5/5 | 113 | 0 | 62–73°C |
| Rig 3 | 6/6 | 142 | 0 | 71–78°C |
| Rig 4 | 5/5 | 112 | 1 | 63–73°C |
| Fleet | 20/20 | 450 | 1 | 62–78°C |

Rig 1's recovered RTX 4080 SUPER reported 215.48 TH/s with 12 accepts and zero rejects across the two supervised sessions, including 10 accepts in the continuing session. It reached 300 W at 21:10:18. At the fleet check it was at 72°C, with both channels at 2,032 and 2,026 RPM, zero replay count and Gen3 ×16. Its approved ceiling for both mining and AI remains 320 W. It entered the requested temperature band at 300 W so no operator forced a further increase. Ten GPUs were operating below their policy baseline and remained eligible.

The pool subsequently accepted another share on this board at 21:13:26, during the 300 W plateau. At 21:13:39 the continuing miner had 11 accepted, zero rejected, zero replays and no new errors. This later check is separate from the fleet totals above.

At 21:14:48 the scheduler again reported all 20 mining and commercially qualified, with no claims or open usage. At 21:15:33, after five minutes at 300 W, the recovered GPU had 12 accepts in the continuing session and 14 including the earlier supervised trial, with zero rejections. Its core was 72°C and its PCIe replay counter was still zero.

### Placement scope

The [admission evidence](../evidence/thermal-recovery/rig1-20261230/admission.json) records a read-only evaluation of live commercial template rules with each GPU UUID individually preferred, its model required and the returned UUID checked for equality. All 20 were in the live rentable set. Rig 1's recovered GPU passed nine single-GPU decisions covering Ubuntu CUDA, PyTorch CUDA, JupyterLab, vLLM, Ollama, image, video, audio and PyTorch fine-tuning. The public model catalog exposed three available 4080 SUPER devices for compatible profiles including FLUX.2 Klein 4B, Qwen3 8B via Ollama and Qwen3 14B AWQ via vLLM. The public hardware offers covered 4 + 5 + 6 + 5 devices.

These were placement checks. No paid rental, customer deployment or new product qualification was created. Exact package, account, cache, model and topology rules continue to apply. For example, on Rig 2 the general single-GPU Ubuntu CUDA template passed on all five 4090s. Seven other general single-GPU templates still require 24 GiB host RAM where the standard offer supplies 20 GiB. Separate model-specific profiles such as DeepSeek R1 Distill Qwen 7B and Wan 2.2 TI2V 5B remained available there. No minimum, price, grant or security requirement was changed.

### Cooling follow-up

- Rig 3 at 81:00.0 reached 78°C at the driver minimum of 252 W, with 10°C T.Limit headroom, both reported channels above 2,280 RPM on the focused check, no replay and no thermal or brake counter increase. The 72–75°C target cannot always be achieved with further power reductions here. Check physical airflow, spacing, dust and fan condition at the next service window. The firmware remains in charge of the fans.
- From the pre-rollout sensor sample around 20:50 to the final fan readings, Rig 2 at c1:00.0 and 82:00.0 accumulated respectively 5,002 and 10,738 microseconds of hardware thermal slowdown. The latter includes the earlier 5,737 microseconds. The instantaneous flags had cleared and stability timers restarted. Neither board reported a new brake, software thermal slowdown, PCIe error or Xid. Keep both on the cooling inspection list. Their reduced limits were 290 W and 250 W. Existing hardware history, including the separately documented remapped rows at Rig 2 81:00.0, was not erased or reclassified.

## Repeat the audit

Run `scripts/thermal_recovery/host_receipt.py` via the existing pinned host access as a privileged operator, passing `--since` with an epoch second in the last hour and `--verify-miners`. The latter checks the immutable managed container ID and UUID label before running a read-only visibility query. It correlates the host's active CUDA process list with each miner's process tree. A non-CUDA helper is not a second mining client. Compare the pseudonymous IDs with `scripts/phase27/health.py` and recheck live scheduler claims and commercial capacity. Retain the controller's stop and inspection authority during all diagnostics.
