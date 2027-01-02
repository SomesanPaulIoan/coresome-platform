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

### CUDA order and reservation order · 2 January correction

GPU membership was checked by UUID. The original telemetry sampler
iterated in scheduler selection order, while PyTorch used CUDA ordinal
order. Both can enumerate the same set differently. On the 5080 I2V
trio, CUDA 0 recorded 14,824 MiB reserved during conditioning while the
largest driver sample for the whole interval occurred on selection 2.
The old table's single slot column could associate unrelated readings.

The published CSVs now put totals on one `run` row per trajectory.
`cuda` rows describe block calls, tensor weights and allocator peaks.
`driver` rows describe sampled memory, power, heat and utilization.
Keep their indices separate. The private legacy tables are preserved
for exact replay. Every value in the revised records was checked against
those originals. This correction leaves wall times, energy sums, maximum
observed memory, trajectories and all existing media unchanged.

Future paired precision workers enumerate the visible UUIDs with the
CUDA driver before the first sample. They reject missing, repeated or
unexpected devices, sample in CUDA order and return only the permutation
to scheduler order. A `mapped` row requires the matching worker hash and
a complete permutation. The two-device 4090 I2V reservation was checked
twice with the same driver enumeration in a separate read-only process
inside its own workspace. The observed order was [0, 1]. Its original
worker had already started, so the historical export still separates
both index spaces. No mapping is inferred from temperature or load.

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

## Two RTX 4090s · completed LongCat precision trial

**2 January 2027 UTC. Lower precision saved memory. It did not materially shorten these clips.**
The [trial summary](evidence/phase30/longcat-4090-pair.json) and
[per-device CSV](evidence/phase30/longcat-4090-pair.csv) cover the full attempt.
Every arm used the same pinned source, prompt pair, initial noise per seed,
image anchor and flow Euler schedule with shift 12 and guidance 4. Each of
the 50 steps evaluated both guidance branches. The 48 blocks were split
contiguously, 24 per device. Both GPUs participated in the same scene.
The control ran the two branches serially. The Dual experiment has its own receipt.

| Variant | 31100 denoise, s | 72103 denoise, s | Typical step, s | Peak in selection order, MiB | Observed board energy per take, Wh |
|---|---:|---:|---:|---|---:|
| BF16 | 1,935.93 | 1,912.34 | 38.46 | 15,639 / 15,733 | 189.21 |
| Mixed | 1,911.13 | 1,868.91 | 37.75 | 12,935 / 13,031 | 188.32 |
| FP8 | 1,938.29 | 1,908.99 | 38.45 | 9,767 / 9,793 | 193.22 |

These one-second probes used 17 generated pictures at 1920 × 1088.
The decoder dropped the conditioning picture and retained an endpoint
for 30 FPS playback. Display crop removes four lines at each edge, with no
spatial scaling. The three variants ran in a fixed order on a warm model.
With only two seeds, fixed ordering and no repeat of the same seed and
precision, the 1.8% Mixed improvement is insufficient evidence of a stable
speedup. FP8 was slower on one seed and faster on the other. The largest
per-card memory reading fell by 5,940 MiB, about 38%.

| Five-second grid, one step only | Guided update, s | Timed self-attention | Explicit handoff, s | Peak in selection order, MiB |
|---|---:|---:|---:|---|
| BF16 | 387.01 | 74.4% | 2.33 | 18,683 / 19,591 |
| Mixed | 380.38 | 75.2% | 2.25 | 15,985 / 16,033 |
| FP8 | 382.35 | 74.5% | 2.22 | 12,793 / 12,839 |

The 77-picture diagnostic produced no playable clip. The strongest
evidence for the bottleneck is the measured split between dense attention
and the explicit sharding handoffs. At this grid the BF16 handoff consumed
0.6% of the update. That leaves much less room for improvement from copying
optimizations alone than from concurrent branch execution or faster dense
attention. The attention percentage includes nested GPU events. It must not be
added to wall time. These numbers cannot predict the end-to-end speed of a
different parallelization strategy or establish a minimum GPU count.

A cold process took 1,633.11 s to reach resident weights. The verified source
downloads totalled 1,551.17 s, transformer loading 43.76 s, text preparation
23.95 s and reference encoding 1.14 s. Persistent reuse could avoid much
of this setup. Each native decode and encode took 7.53–8.48 s. Interpolation
was scheduled separately on CPU. The 40 GiB host memory cgroup recorded
147,173 max events and zero OOM events. The cgroup peak includes file cache.
Keep the memory limit and check reclaim stalls before reducing RAM.

The 14,342.26 s Ready interval cost the internal equivalent of $2.788774
at $0.35 per card-hour, including all six clips and three diagnostic steps.
The two boards consumed about 1.264 kWh over the observed 14,312.47 s.
Host and cooling power were not metered. The peak temperatures were 64 and
72 °C. All six returned arrays matched the safeguarded copies. The single
interval closed, storage was released, mining returned and three unrelated
miners retained their sessions. The report reader initially failed on an
unimported path type. After repair, two exports from the same raw trial were
byte-identical. No second rental was needed.

**Native visual review.** Each group preserved all three subjects and faces
throughout. With seed 31100 all arms held a step. With 72103 all had leg
alternation, similar stepping rhythms and visibly weak toe shapes near
foot contact at 0.6–0.93 s. In one version the center subject smiled much
more clearly. Expression differences alone do not establish degradation.
All six files returned and none passed this initial review for publication.
Accepted-second cost is undefined at zero acceptances. Keep the letter
mapping separate until founder review. Preserve BF16 as the control.

## Playback and local inspection · 2 January 2027 UTC

The private Study-01 archive has SHA-256
`969ae260ddbcd2951338294e3c2a6a67ccaca2a0b0894fce23da6bff00916401`.
All six native files matched their earlier blind copies byte for byte. RIFE
4.26 in symmetric FP32 CPU mode used 639.43 s for six playback encodes.
One second uses 15 native pictures and 15 interpolations. The real sixteenth
picture is the last right neighbor. No playback repeated a picture. At the
retained timestamps the worst mean absolute luma error was 0.4753 levels.
That measures compression on originals only. All 90 inserted pictures were
reviewed in the synchronized triplets. The stalled step in the first group
and the synchronized walk in the second persisted. Playback and vote export
worked offline in Chromium 158, Firefox 141 and WebKit 26 with zero network
requests. The archive and its private key of randomized labels stay separate.

The [local interpolation audit](../scripts/phase30profile/contacts.py) uses
pose detections from the two native neighbors to choose the same region
in all three pictures. It looks for a held endpoint, near-linear blend or
an excessive excursion on moving pixels. A missing joint, large coordinate
jump or low-motion region cannot establish visual quality. The detector
does not identify people. Run the audit after the pose and stride checks.

```sh
python -m scripts.phase30profile.contacts "$reference_root" "$sample"
```

In the original opening all 90 local regions had enough motion. None raised
an alert. In the recovered three-board BF16 pilot, 76 of 90 regions had
enough motion at seed 31100. Frame indices 9, 11 and 13 raised a near-blend
alert around the middle face. Inspection at 1:1 showed a slight expression
change with limited displacement and no clear double outline. At seed 72103
all 90 had enough motion and no alerts fired. Native pictures bracketing
playback index 21 still showed poorly resolved toes and an implausible
foot silhouette. Adjacent native pictures localize the problem before
interpolation. A clean motion audit cannot clear anatomical defects.

The six two-board clips produced 540 local checks. Of these, 494 had enough
motion. All five near-blend alerts occurred around the center face on the
slower seed from 0.30 to 0.43 s. The three-picture views show small changes
of expression without a clear second contour. All 180 playback pictures
had three detected bodies and three detected faces. Detection counts alone
cannot establish identity or natural movement.

## What a shorter sample actually controls

The 17-picture and 77-picture trials share the same first conditioning cell,
image, prompt, negative prompt, seed 31100 and sampler. Reconstructing the
CPU input matched all six recorded starting hashes for this seed across
the two grids and three precision choices. The comparison between precision
choices is valid at each fixed duration.

PyTorch draws the field in batch, channel, time, height, width order. Reducing
the time dimension from 20 to 5 moves every subsequent channel's starting
offset. Only **one of 16 channels** matched over the first four noisy cells
when the two durations were compared. Their overall Pearson correlation was
0.0628614. This is a property of the starting field. It is not a quality
metric or a causal explanation for the stalled walk.

The [prefix control](../scripts/phase30profile/prefix.py) makes the original
20-cell random draw, retains the first five cells in each channel and installs
the unchanged reference cell. CPU replay of the generated worker produced
the exact prefix of the 77-picture diagnostic. No denoised motion is copied
from the approved film. The shorter network still lacks the later keys and
values. It can produce different motion even with a matched prefix.

The separate `cat-prefix` trial is restricted to the two-board 4090 setup,
one seed, BF16, 50 guided updates and the existing per-host allowance. The
receipt must match before the signed run, with both text and anchor hashes
verified in the worker. Compare the newly sampled clip with the previous
one-second BF16 control. Use the approved opening only as a visual reference.
The three-way export fixture used a repeated control to test transport and
was discarded. Physical sampling and creative acceptance remain separate.

## Two 4090s and three 5080s with a common decoder

The [paired recovery record](evidence/phase30/decoder-control.json) links the
two saved seeds to the native and playback files. The 5080 pilot was stopped
before its full precision sweep, so its rental interval cannot give a speed
comparison. No new GPU rental was used for this control. Each saved latent
was decoded with the same FP32 CPU VAE, tile size and overlap. The original
4090 GPU outputs were retained separately. The comparison files in the
private Control-48GiB archive show two native-size pictures side by side,
with the 4090 pair on the left.

| Seed | 4090 original vs CPU decode, mean Y difference | 4090 vs 5080 with CPU decode, mean Y difference | Native ankle height reversals on both rigs |
|---|---:|---:|---|
| 31100 | 0.543 | 0.794 | None across all three subjects |
| 72103 | 0.594 | 1.308 | Left, center and right at picture indices 11, 10 and 9 |

These are absolute luma differences in 8-bit levels over 15 pictures, with
no temporal alignment adjustment. The additional right neighbor is excluded.
The first column also includes differences between decoder implementations
and encodes. The starting anchor differed between rigs by 0.306% in relative
L2 norm with respect to the 4090 input, despite identical source pixels. The
four generated cells differed by 3.30% and 5.50% respectively. None of these
differences measures quality loss.

All four copies retained three visible bodies and faces throughout the first
second. The held stride and the later matched rhythm survived decoding on
both systems. At full size the middle subject's mouth and individual strands
of hair differ on the moving take. Soft foot contact is visible on both. No
clear creative winner emerged. These short probes do not establish equivalent
long-term consistency or justify a change to the commercial configurations.

## Matching the opening's noise across all channels · 2 January 2027 UTC

The [independent prefix run](evidence/phase30/rig2-prefix.json) drew the
original 20 temporal cells at seed 31100, kept the first five in **every**
channel, then conditioned the first cell as before. Generating the shorter
tensor directly with the same seed had matched only channel zero. The
reference excerpt matches the first 30 playback pictures of the frozen
opening in decoded YUV and timestamps. Each short run used 50 BF16 guided
updates on two 4090s and the same anchor and text.

| First 15 native pictures | Relative ankle height range, left / center / right | Order reversal indices |
|---|---|---|
| Approved opening | 0.14723 / 0.15983 / 0.13934 | 11 / 9 / 10 |
| Short draw | 0.03320 / 0.03304 / 0.02971 | none |
| Matched prefix | 0.10864 / 0.08244 / 0.07248 | none |

Every ankle track was available for all 15 native and 30 playback
observations. The matched prefix gives more travel but still holds the
stride. The extra face detection at native index 14 and playback index
27 lands in the hair at the green shoulder. Reviewing all 30 pictures
showed three people, with no fourth person entering. Keep the detection
in the raw evidence. The 17-picture probe is useful for performance and
gross defects. It cannot certify walking in a 77-picture take. This
one-seed control also cannot isolate every effect of changing the context.

Cold preparation took 987.90 s and denoising took 1,904.38 s. The Ready
interval lasted 2,928.29 s, equivalent to USD 0.569389. CPU interpolation
took 105.80 s separately. Samples reached 15,627 and 15,733 MiB, 64 and
69 °C and 0.20307 kWh across both cards. One adaptive adjustment occurred.
The interval closed with storage released and both miners restored. Three
independent mining sessions kept their original identities.
