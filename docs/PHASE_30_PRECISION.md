# Which precision can preserve a Masterpiece take?

1 January 2027 UTC · Internal qualification. Preserve the [approved original](PHASE_30_MASTERPIECE.md), the [15-second cut](PHASE_30_WALK.md), rights controls and current commercial configuration. No customer-facing approval or new prices. The commercial candidates are two 4090s and, conditional on visual quality, two 5080s. Three 5080s are a separate 48 GB capacity control. Only a physical, repeatable quality and time comparison can justify a package change.

## Results from the first hardware test

[Measured operation times, memory, PCIe samples and receipts](evidence/phase30/matrix.json). Each GPU executed the same independent operation. For each device take the median of four CUDA timings after the first invocation, then take the median across devices. The first call and wall timings remain in the file. The inputs here are random matrices shaped like real transformer projections. No film or scene-level speedup follows from them.

| Board | Matrix width | BF16, ms | FP8 multiply only, ms | FP8 including activation packing and output conversion, ms | Unpack weights then BF16, ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| 4090 | 4096 | 0.693 | 0.398 | 0.879 | 0.999 |
| 4090 | 5120 | 1.035 | 0.547 | 1.173 | 1.580 |
| 5080 | 4096 | 1.045 | 0.594 | 1.327 | 1.525 |
| 5080 | 5120 | 1.478 | 0.835 | 1.913 | 2.055 |

Each measurement uses 3,072 rows. The FP8 operation submitted two E4M3FN operands to PyTorch 2.10.0+cu128 with FP32 output and fast accumulation disabled. The full path scales each row, accumulates, restores the scale and returns BF16. Weight packing is a one-time cost excluded from these warm measurements. Explicit repeated weight dequantization was the slowest of these paths. The current dynamic conversion more than consumed the multiply saving in all four cases. The operands and timing do not prove which Tensor Core instructions ran. No hardware counters were read with elevated privileges. An FP8 file alone provides even less evidence.

The dense attention test used a real 3,072-query tile with 40,800 or 163,200 keys and 128 channels per head. The default dispatcher selected Flash. The separate cuDNN path incurred substantial first-use latency. It deserves an independent comparison after the precision test. The operation tests occupied 19.009 s on the 4090 pair and 26.535 s on three 5080s, equivalent to $0.003696 and $0.005970. Their energy samples cover only the intervals between observations. Both test rentals closed and restored their own miners with three other mining containers unchanged per host.

## Rules for comparing actual movies

1. Within each family fix the publisher revision, component hashes, text and conditioning pixels, native spatial grid, prompt pair, noise tensor, step schedule, guidance, sampler, duration, decoder, output encoding and interpolation. Keep the same device order and attention implementation across precision arms. T2V receives the description without an image. It cannot serve as a controlled substitute for I2V. No speed adapter or scan of unrelated models enters the comparison.
2. BF16 is the reference compute path. Preserve the frozen FP32 islands, solver state and supported full attention. Mixed quantizes only feed-forward matrices in interior blocks, retaining the first and last three blocks and all attention projections in BF16. This is a hypothesis about sensitive layers. The FP8 arm additionally quantizes the remaining feed-forward and attention projections. Apply the same quantizer directly to each BF16 source matrix once. Reuse an identical packed matrix when the masks overlap. Do not recover BF16 from an FP8 conversion. Text, VAE, softmax and sampling remain separate. The experiment is W8A8 for selected projections, never an all-FP8 model.
3. For LongCat use a single transformer sharded into contiguous blocks. Positive and negative passes read the same weights sequentially. This changes scheduling relative to the approved two-branch implementation. Isolate precision effects within this group. Measure time for the complete two-branch velocity, individual attention and block CUDA events, each host-staged handoff, the resident tensors and allocator peaks. Nested attention events are included in block time. The difference between peak allocation and the resident weights includes temporary workspaces and positional data. It cannot be attributed entirely to activations.
4. Use seeds 31100 and 72103 for the initial beach test. Run one separate diagnostic guided step at the full 77-picture shape, then generate 17 decoded pictures per short take with all 50 steps. Drop the conditioning picture and keep a real right endpoint for interpolation. This yields a one-second comparison. A single diagnostic step is neither a complete generation nor a visual result. Longer runs require intact short trajectories. Count every stopped, failed or rejected attempt in the ledger.
5. Present all three arms synchronously in a randomized order with a separately held key. Inspect the complete motion, including seams and hands, feet, hair, reflections and background detail at native size. Evaluate anatomical stability, character count and continuity, prompt and camera adherence, motion, color and lighting, distracting temporal artifacts and overall publishability. Treat new people, swaps, cuts, persistent ghosting, clear anatomy failures or lost product structure as rejection reasons. A pixel difference alone has no quality direction. An isolated tie on one scene is insufficient to qualify a reduced-precision mode.
6. Extend to the five requested scenes with matched seeds. Compare minima and typical behavior on supported hardware. Advance candidates to the full 5 s window and then continuity tests up to 30 s if the short comparisons justify the expense. Keep the current 15 s founder cut intact. Evaluate the 10–15 minute target against the actual end-to-end single clip, separately accounting for warm reuse, concurrent lanes, interpolation, rejected attempts and any shared setup. No reduced GPU-count option qualifies on memory fit alone.

## Resource limits

The attended scheduler uses a host-specific lock and a separate internal reference budget of $15 on Rig 2, $15 on Rig 3 and $6 on Rig 4 for this first precision tranche. The worst-case check includes shutdown time. The pre-existing Masterpiece reservation is independent. No external account funds are involved. A repeat requires a new evidence location. The same signed image, exact-device checks, temperature trip, per-GPU mining and release verification apply. No cross-NUMA collective or device reset is used.

## Short review protocol

The [receipt reader](../scripts/phase30profile/receipts.py) reconstructs the exact submitted program, checks input and artifact hashes, compares the initial noise between arms, verifies the expert handoff or inherited cell, and checks the GPU work and stage telemetry. A partial return is retained as a failed or incomplete attempt. Only complete groups enter the three-way comparison.

The [private comparison builder](../scripts/phase30profile/blind.py) produces an offline folder and a ZIP. After extraction, open `index.html`. The simultaneous strip is rendered once from all three 30 FPS tracks. A, B and C switch to the corresponding full-resolution video at the same time. Select native mode for individual 15 FPS review. The one-second extract at 30 FPS uses real endpoint context for the last midpoint. Native files retain the endpoints for inspection. The randomized assignment is held outside the archive. Scores include a tie and a reject-all option. Save the evaluation before closing. No network request is needed.

An offline fixture using three copies of one earlier excerpt exercised playback, switching, notes and score export in Chrome 158, Firefox 141 and WebKit 26.0. No external requests occurred. It is only a browser test. No visual result or speed claim is based on this fixture.

## Two expert trials on the same host

After measuring the first expert handoff, the split of the original $36 internal ceiling was rebalanced to $12, $14 and $10 respectively. This allows both 3 × 5080 Wan controls on Rig 4, including shutdown buffers, without increasing the overall precision budget. The separate Dual campaign is accounted for separately. A queued process waiting for a shared rig lock holds no GPU claim. The runner rechecks the evidence destination, current host view and authoritative ledger after waiting. Existing Image Studio waiters remain ahead of the follow-up.

## Interpreting the measured scorecards

The [scorecard exporter](../scripts/phase30profile/scorecard.py) requires a verified, complete receipt for all three variants at both seeds. Each CSV row corresponds to one physical GPU within one trajectory. Do not sum the repeated clip-wide fields across GPU rows. The paired speed ratio divides BF16 denoising time by the matched trajectory time. Values above one mean faster. The two-seed summary uses medians and retains the complete per-seed table. Case-level time includes measured denoising, VAE decode and encode. It excludes shared setup and downstream interpolation. The group receipt reports the full Ready time and total internal equivalent including the diagnostic steps, downloads and conversion.

Attention percentages refer only to the instrumented steps. Staged bytes are explicit transformer handoffs per direction, independent of the sampled PCIe counters. Energy covers only the observed board intervals. Driver load is a sample-count weighted raw reading. Peak allocation above the pre-run baseline includes temporary workspaces. Weight bytes come from actual tensor censuses, taking the larger per-device value across the two sequential Wan experts. The one-step diagnostic has no playable duration or cost per displayed second.

## Interrupted pilots on 1 January 2027

Two internal trials ended before video decoding. The [verified receipts](evidence/phase30/interrupted-pilots.json) retain the full time and cost of both attempts, including discarded work. The charge equivalents use $0.27 per 5080-hour. Each interval covered three boards. These figures cannot be assigned to individual clips.

| Study | Completed BF16 latent seeds | Ready seconds | Equivalent USD | Highest sampled VRAM per board, MiB | Highest sampled temperatures, °C |
|---|---|---:|---:|---|---|
| Rig 3 · LongCat | 31100, 72103 | 10,051.41 | 2.261568 | 13,913 / 13,843 / 14,825 | 72 / 65 / 73 |
| Rig 4 · Wan I2V | 31100 | 7,852.56 | 1.766826 | 11,573 / 12,539 / 12,257 | 50 / 57 / 56 |

These are periodic host samples across each entire rental. Allocator peaks and per-step timings are unavailable because the worker had not returned its final report. One adaptive power adjustment was recorded on Rig 3. Both original intervals closed, storage was released and mining resumed. Three unrelated miners on Rig 3 and two on Rig 4 retained their sessions.

The private `Safekeeping` directories contain the original signed input checksums, code, settings and completed latent tensors. All three arrays passed archive, SHA-256, finite-value, shape and dtype checks. Both LongCat anchors match the earlier 5080 opening byte for byte. The Wan high-noise solver histories and the unfinished LongCat mixed run existed only in worker memory. Recreate missing trajectories from their original seeds. Exclude both partial groups from the blind precision ranking and paired speed calculation. Keep any independent CPU decodes separate from worker renders.

For future operator handoffs, verify the approved account's live Pro catalog as well as the scheduler. Rig 4 can run internal trials. The deployed Pro profiles use five RTX 5080s on Rig 3 or four RTX 4090s on Rig 2. Check the exact profile before interrupting a study.

## Short clips can conceal weak walking motion

On 2 January 2027 the saved BF16 latents for seed 31100 from both interrupted
pilots yielded playable footage. The [receipts](evidence/phase30/recovered-stride.json)
link each source latent, model-specific VAE, native file, 30 FPS playback and
synchronized comparison to its checksum. Recovery used CPU FP32 tiled decoding
and symmetric RIFE 4.26. The four-line top and bottom display crop preserved
the original samples. CPU recovery times are separate from rental latency.

| First second at 15 FPS | Ankle order reversal, frame from zero, left / middle / right | Ankle movement relative to opening, same slots |
|---|---|---|
| Approved 77-picture LongCat context | 11 / 9 / 10 | 100% / 100% / 100% |
| LongCat, 17-picture context, 3 × 5080 | none / none / none | 24% / 21% / 16% |
| Wan I2V, 17-picture context, 3 × 5080 | 9 / 5 / 6 | 127% / 96% / 119% |

All three people and faces were detected on all 15 native and 30 playback
frames of each sample. No exact playback duplicates were detected. In the
short LongCat sample the raised feet stay suspended while the hair and dress
hems move. By 0.93 s the benchmark shows a weight transfer and visibly larger
expression changes. The Wan pilot shows actual leg alternation, similar timing
in the two rightmost figures and weaknesses in toe shape. Neither pilot
establishes a hardware ranking or a win on precision. The duration of the
model context and decoding path differ from those of the approved opening.

The [private inspection tool](../scripts/phase30profile/stride.py) compares
only the common first second. It excludes lookahead from the gait estimate.
It measures the 10th–90th percentile range of the signed ankle-height difference
divided by person height. A missing reversal with less than half the reference
range calls for inspection of a held step. Coverage below 90% or a missing
reference reversal makes the comparison inconclusive. The threshold is a
review aid chosen after observing these pilots. Ankle ordering cannot establish
identity, correct anatomy, foot contact or natural motion. Keep short probes
for engineering tests and review motion again over a longer matched window
before selecting a finalist.
