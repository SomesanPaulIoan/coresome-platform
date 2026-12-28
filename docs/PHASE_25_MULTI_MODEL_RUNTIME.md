# Same-rental execution and release boundary

## December 28, 2026 verification update

This update covers the signed, account-restricted acceptance deployment. Earlier measurements and release decisions below remain a record of the preceding build. See the [current requirements and release decision](PHASE_25_1_ACCEPTANCE.md).

The agent derives grants from the exact host, distinct GPU count, signed local and registry image identities, driver interval, CPU, memory, operator release, approved account and matching pinned read-only mounts. Missing evidence removes the additional renderer or sound tool. Six-card and legacy launches keep their earlier behavior. The queue releases ComfyUI weights before a conflicting job, waits for memory recovery and reuses a warm worker for consecutive compatible requests. The FP8 processes exit after decoding. No model selection invokes the scheduler or opens a new billing interval.

For four 4090s the first and second denoisers occupied devices 0 and 1, the text encoder 2 and the VAE 3. T2V loaded in 20.105 s, I2V in 12.354 s. Peak device memory observed by the sampler was 18,743 / 18,763 / 7,965 / 5,349 MiB for T2V and 18,783 / 18,781 / 7,965 / 5,503 MiB for I2V. Both returned to 396 MiB on each device. On five 5080s each denoiser spanned a different pair. Text and decode used device 4. Model loads were 9.652 s and 10.878 s. The T2V allocator peaked at 10,117,920,256 / 9,840,521,728 / 10,123,291,136 / 9,840,521,728 / 10,300,749,312 bytes. Parameter placement and elapsed load time are separate from sustained utilization and full switch latency. No PCIe throughput claim follows from these numbers.

See the [four-board recording](evidence/phase25-1/proada1/run.json), [five-board job journal](evidence/phase25-1/probw1/journal-report.json) and [exact policy](../coresome/creator_capabilities.py).

## Previous release record

The signed deployment fixes the eligible host, GPU family, count and distinct assigned UUIDs, resources, approved image pair and cache revisions. The existing scheduler controls reservations. [Capabilities](../coresome/creator_capabilities.py) map a validated deployment into the models that its [application server](../coresome/application_server.py) can use. The browser receives model names, input modes, weights, memory and cache state, frame choices, sizes and cadence. A renderer in a saved project cannot expand that list. The public catalog projection depends on the matched backend offer. No model selection endpoint buys compute, edits a quote or reserves another device.

The release maps for switching and music remain empty. A proof from the private queue alone cannot authorize a production workspace. For promotion, verify the host-specific helper package against the installed archive, retain host-specific native limits and extensions, check the exact signed image, cache and SBOM, install through the idle-host updater, and qualify a newly authorized browser workspace before exposing additional choices. The two targets have different installed application helpers. Replacing the complete agent from the repository would also change unrelated code.

## Execution

* The [workspace queue](../coresome/creator_queue.py) stores projects, jobs, request identities and revisions in the existing workspace database. It serializes generation and rendering. Stale edits conflict. Completed media retain their generating renderer and settings. Interrupted work is reported through the existing recovery path. A retry creates a new result.
* An A14B child process releases its CUDA context when it exits. The TI2V worker can stay resident for another TI2V job. Before changing away from TI2V the queue waits for idle, requests unload and free, polls the assigned devices for less than 2,048 MiB each and fails after 45 seconds. Cancellation is checked between polls. The worker supervisor terminates only its own child. There is no reset, peer kill or change to mining policy.
* Conditioned jobs use a decoded first or last image as appropriate. The two switch canaries compared the final-frame bytes with the next staged reference. Independent scenes have no forced reference. One frame guides appearance and composition but cannot encode speed or guarantee identity. A timeline insertion targets a specific revision and clip. Newer edits take precedence and the result is still available.
* Queue control runs inside one deployment. The gateway applies the existing per-deployment authorization. Project and media records remain workspace-local. No new tenant store, billing ledger, payment or administrative endpoint was added. The candidate commercial budget response derives elapsed READY time from the open usage snapshot and the accepted hourly rate.
* [Portable edits](../coresome/creator_portability.py) retain legacy input handling, validate local media and rewrite imported asset references. Read old projects without overwriting the original on open. Duplicate before converting edits and retain a copy of the original portable file. Older helpers cannot interpret a new timeline archive. Keep the newer reader available to recover such projects after rollback.

## Physical canaries

Both runs used immutable deployed runtime images with short-lived candidate code and private job storage on the assigned encrypted workspace. The ordinary signed-in customer application was not changed by these runs. Each output decoded to 49 exact timestamps, 832×480 native with 832×468 delivery. Each job used 20 steps. Settings, seeds, image identities, cache revisions, prompts and file hashes are in the linked receipts.

| Devices and job | Time from queue submission to observed completion | Load inside worker | Sampled peak MiB per device |
|---|---:|---:|---|
| [4 × 4090](evidence/phase25/wan-4090.json) T2V | 232.519 s | 13.774 s | 18743, 18763, 7965, 5349 |
| Conditioned TI2V, 24 fps | 38.050 s | unavailable | 23452, 396, 396, 396 |
| T2V again, 16 fps | 236.571 s | 15.959 s | 18951, 18763, 7965, 5349 |
| [5 × 5080](evidence/phase25/wan-5080.json) T2V | 291.394 s | 9.379 s | 11599, 11119, 11619, 11119, 11671 |
| Conditioned I2V, 16 fps | 294.033 s | 9.909 s | 11639, 11119, 11637, 11119, 11535 |
| T2V again, 16 fps | 291.787 s | 9.680 s | 11599, 11119, 11619, 11119, 11671 |

The workers logged parameter placement and nonzero allocations on each distributed GPU. TI2V and audio used one device. The five-card jobs returned to 272 MiB each. TI2V left 16,028 MiB on its device before switching. After the following T2V job, the four readings were 604, 396, 396 and 396 MiB. Timings include polling. They do not isolate switch latency or characterize warm resident A14B inference. The memory.peak records describe the sampled cgroup only. CPU load and PCIe transfer cost were not isolated.

One earlier run ended before READY. Another was stopped by a test comparing fractional 24 fps media timestamps to a floating-point quotient. The corrected test checks the exact timestamp multiplied by the frame rate against the integer index. Both attempts are accounted for in the [qualification ledger](evidence/phase25/ledger.json) and fleet counts.

[Four-card frame review](evidence/phase25/wan-4090-frames.jpg) and [five-card frame review](evidence/phase25/wan-5080-frames.jpg) show a continuous horizon and similar sunrise lighting at the conditioned join. The camera approaches trees more than the requested descent over water. Water detail softens and speed drifts. No obvious fully frozen output was seen. The third take is independent. Review samples cannot establish a general failure rate or perfect camera control.

## Measurement notes for the production browser runs

The [founder job sequence](evidence/phase25-1/first-light.json) records worker timestamps and the first browser observation of each phase. On the first change from T2V to I2V the browser observed preparation at 0.745 s, loading at 6.651 s, distributed initialization at 9.682 s, prompt and reference encoding at 22.217 s and motion generation at 25.363 s after submission. On the next switch, TI2V reported generating at 0.552 s and completed the entire take in 30.515 s. Its generating state includes preparation. No standalone model-unload duration is inferred from it. The [five-second GPU samples](evidence/phase25-1/live-telemetry.json) cover the model windows on both Pro configurations, including the adjacent mining devices. The first 4090 window begins after the job starts.
