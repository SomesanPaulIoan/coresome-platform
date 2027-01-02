# LongCat Dual in the Video Studio qualification campaign

1 January 2027 UTC · The [incoming handoff](LONGCAT_DUAL_HANDOFF.md) is archived at commit `a32e34a4d9d532bcff066c421948a5187b839146`. All nine files matched the handoff ZIP. The sanitized component receipt matched each corresponding field of the private scheduler record. Reconstructing the original probe reproduced its input hashes. Video Studio took the original commit by fast-forward. No writes were made to Image Studio or the separate research worktree.

## What counts as evidence

**A time saving must apply to the same output.** A synthetic pair of attention calls on two 4080 SUPERs took 221.19 ms compared with 439.36 ms serially, with equal outputs. That result cannot settle the cost or visual quality of a complete generation on two 4090s or two 5080s.

Use one private allocation per device family. Reuse the host lock, signed scheduler path, UUID fence, independent temperature guard and release checks. Let queued image jobs keep their place. There is no customer-facing route. The two-device study is preferred to launching the independent interleaved six-block scheduler again. Its experimental adapter is reused separately.

1. Repeat the operator canary at 40,800 positions. Serial and parallel CFG each evaluate **two** independent attention calls. The staged head/token transpose and key/value exchange evaluate **one**. Time one dense linear projection separately from two alternatives with output-channel and input-channel partitioning, including reconstruction of the replicated result. No peer access assumption or cross-NUMA collective. The row split changes the order of summation and may round differently. Report the numerical differences. No theoretical all-to-all speedup is a measured result.
2. Run the exact archived transformer with both guidance branches. Each branch has all 48 original blocks in order and receives the same initial latent field. The positive and negative embeddings stay separate. Combine the two velocities with the original global projection and guidance 4 before the one Euler update. Preserve the anchor, shift 12 and 50 steps. Compare serial, parallel, parallel and serial on the same pair of towers. Confirm both branch hashes, projected velocity and next-state hashes. Capture one actual first block on the shared kernel timeline, outside the timed denoising run. Per-branch wall spans measure overlap of host calls and include waiting. They are distinct from physical kernel overlap.
3. At 77 pictures, compare the single-step update hash against the corresponding measured contiguous BF16 control. This is a grid and memory diagnostic. At 17 pictures, compare complete trajectories at both seeds with the contiguous control, including every saved latent and the decoded video. Report any difference before evaluating it visually. Keep the 15 FPS input clock, 4 pixels of crop at each vertical edge, one second of motion and the real extra picture for the final 30 FPS midpoint.
4. Only after both full BF16 samples, apply the pinned 16-step adapter separately. Each card handles an independent seed. Measure the actual latency per seed and the wall time of both submissions together. A throughput benefit cannot be attributed to latency. Preserve the BF16 takes if an adapter operation fails. Retain the unchanged benchmark even if a faster result looks good.
5. The research target is 10–15 minutes for five native Full HD seconds. Thirty minutes is acceptable with exceptional creative quality. Advance to five seconds only if the short trajectories justify the expense. Long continuity runs follow selection.

## Memory and transport audit

All six pinned safetensors headers were matched to the publisher index. All 1,022 tensors are FP32 on disk. The runtime keeps time, modulation, cross-attention pre-normalization and final projections in FP32, other transformer matrices in BF16. Each block contains 589,497,344 bytes. Shared projections add 87,093,504 bytes. The full runtime inventory is 28,382,966,016 bytes, before activations.

| Planned placement | Prefix per GPU | Pages per GPU | Shared weights staged to each card per pass | Packed host space in header simulation |
|---|---:|---:|---:|---:|
| 2 × 4090 | 24 layers | 2 | 14,147,936,256 B | 14 GiB |
| 2 × 5080 | 12 layers | 2 | 21,221,904,384 B | 20.5 GiB |

These are byte counts and placement calculations. Physical peaks must come from the run. Both resident prefixes are copied from CPU and compared back to their common source. The CPU tail is stored once in bounded pinned slabs. Leave a 3 GiB cgroup margin, check actual allocation and fail closed on insufficient headroom. There are two reusable device buffers per stream. The next layer is prefetched on a copy stream, with a read-complete event before buffer reuse and a ready event before consuming a page. Each pass checks the exact byte count. The loader never changes the memory limit or driver privileges. Measure copy-engine time separately from exposed wait. The latter is the time actually lost by the compute stream at those events.

## Reading an actual trial

Run `python -m scripts.dual.results <guided-folder>` on a closed guided trial. Add `--control <precision-folder>` for a complete matched serial study on the same host. Check the original immutable runtime, files, hardware participation, anchor, initial noise and all 50 steps before comparing. The first serial pass includes a capture, so the step ratio uses the last serial pass divided by the median of the two warm parallel passes. Consult the physical timeline separately. Copy-engine time may overlap computation. Exposed stream wait measures the delay at page dependencies.

The one-step result at 77 pictures is diagnostic only. The full dense ratio uses the two per-seed trajectory times from the separate contiguous control. Keep any non-identical latent or file hashes in the record and review the decoded motion. The adapter section reports two independent per-seed latencies, their combined wall time and throughput. An invalid or partial adapter pair cannot supply that comparison. The trial-wide equivalent includes all setup and failed work. Creative acceptance remains unset.

## Two devices on one conditioned branch

The private `cooperative` probe requires a completed, verified `--guided-reference` on the same host. It shares the existing Dual allowance, host lock and signed reservation path. Keep it separate from the 50-step comparison. It is intended for evaluating latency if the 16-step adapter survives visual inspection.

Both towers compute every key and value with the same rotary coordinates. The two query ranges are disjoint and aligned to the original 3,072-token chunks. The first 8,160 tokens attend to the reference alone. The split balances the number of attention products, leaving 24,576 and 16,224 tokens on the two devices at 17 pictures. At 77 pictures the split is 86,016 and 77,184. Each device executes the original per-token feed-forward and cross-attention operations for its part. A straddling cross-attention chunk keeps its original dimensions and only the owned rows survive the exchange.

A two-party barrier protects a pair of pinned host slices until both devices have consumed the assembled residual. A failure wakes the other participant. There are 48 exchanges, each with a send barrier and a reuse barrier. The staged copies move one complete residual in each direction per block. Measure these costs against one tower on the same loaded weights. Require matching velocities and complete outputs before interpreting the time savings. The probe checks two one-second samples. The 77-picture measurement performs one update and cannot establish five-second quality or latency.

## Blind review of the step adapter

After a guided trial closes, run the same offline presentation tool with the
adapter flag. The command accepts a private trial folder, the verified FFmpeg
binary, the approved interpolation weights directory and a fresh destination.

```sh
python -m scripts.phase30profile.blind --adapter "$trial" "$ffmpeg" "$weights" "$room"
node scripts/phase30profile/blind.cjs "$room" AB
```

The adapter trial needs both original BF16 trajectories and both 16-step
trajectories. The audit checks the initial noise separately at each seed, the
anchor, the worker, the exact settings, the media hashes and the closed
allocation. Missing or unmatched trials stay in the private evidence folder.
The mapping is independently shuffled per seed and retained outside the ZIP.
Each comparison is a single 1920 × 540 file with two synchronized 960 × 540
views. The individual native and interpolated copies retain 1920 × 1080.
Use their full frames to judge hair, skin, hands, toes and edge artifacts.

This A/B test measures the combined effect of the adapter, schedule, step
count and removal of the negative branch. It cannot attribute a visible
difference to any one change. The original A/B/C precision comparison
continues to use three variants of the same sampling procedure.

On 2 January 2027 the two layouts passed local playback, frame stepping,
switching, native viewing and vote export on Chrome 158, Firefox 141 and
WebKit 26 with zero network requests. Those checks used a repeated local
fixture for transport only. No vote or creative result came from it.

## Keep the projection result for one layer

The first 4090 precision run measured about 74% of one guided update in
self-attention at the 77-picture shape. The archived memory-bounded path
computes all keys and values, then evaluates the same QKV projection again
to recover each query. The [queries probe](../scripts/dual/queries.py)
retains the rotated queries only until the current residual update ends.
It preserves the exact key set, chunk alignment and separate clean prefix.
No values persist between denoising steps or prompts.

At width 4,096 the extra BF16 tensor is 318.75 MiB at 40,800 positions and
1,275 MiB at 163,200 positions. These are tensor sizes. Measure allocator
peaks and available memory again inside a loaded tower before using the path.
The CPU test checked equality and counted one projection per chunk in
30 small FP32 and BF16 cases, including non-aligned conditioning boundaries.
The private GPU probe uses synthetic weights. One warm-up per mode precedes
original, retained, retained and original trials on each individual card.
It records time, memory, full equality and maximum error for each trial.
Treat warm timings as component measurements only. Attention products still
have the same quadratic cost.

Use the existing host lock and internal budget. Keep completed video trials
ahead of this brief probe. No change to the frozen or queued worker payloads.

## 4090 loader failure and separate recovery control · 2 January 2027 UTC

The first two-card guided reservation ended after 997.59 s. No output was
recovered. Include its $0.193976 internal equivalent in the cost of the
study. The signed cleanup reported one closed interval, released storage,
restored mining and three unaffected sessions. A fresh scheduler snapshot
showed five mining GPUs before the next independent rental.

The SSH transport ended with status 255 during weight loading. The kernel
recorded a memory-cgroup kill of the Python process while the backing loop
device attempted a file write under `GFP_NOIO`. Usage reached 41,943,196 KiB
against a 41,943,040 KiB limit. File memory accounted for 37.999 GiB,
including 7.393 GiB shared memory. Anonymous and kernel memory accounted
for 1.395 and 0.590 GiB. Sampling saw at most 14,433 and 14,437 MiB of
device memory in use. Those samples cannot establish a full denoising peak.
There was no CUDA OOM receipt. The host retained its independent limits.

The [buffered control](../scripts/dual/shard.py) replaces only the DiT
transport. It streams into one 9,976,452,384-byte host buffer. Each shard
must pass the original byte count and SHA-256 checks before any tensor is
read. The parser accepts only the pinned dense FP32 layout, validates
contiguous spans and creates views in sorted order. The original loader
still copies and verifies each resident matrix and packs the same host
tail. The workspace, thermal guard, time cap and cumulative cost ceiling
remain in force. The original guided worker stays reproducible.

All six archived headers covered exactly 1,022 distinct tensors. The local
test matched a reference safetensors load across buffer reuse and rejected
truncation, digest drift, gaps, overlaps and a changed dtype. Physical
recovery requires a new closed trial. Keep the failed attempt in the ledger.

## Physical results on two RTX 5080s · 2 January 2027 UTC

The [closed trial](evidence/phase30/rig3-guided-b.json) measured both
guidance evaluations of the **same** denoising update on Rig 3. Each
branch used 48 blocks, the original BF16 and FP32 roles, and the same
anchor and noisy field. The positive and negative outputs, projected
velocities and updated states matched exactly across the four controls.

| Test at 1920 × 1088 before display crop | Time | Interpretation |
|---|---:|---|
| Serial, parallel, parallel, serial at 17 pictures | 50.88, 25.44, 25.52, 50.33 s | Warm step ratio 1.975× |
| First actual block, separate replay | 499.57 ms simultaneous kernels in 530.71 ms | 94.13% overlap in this block only |
| One parallel update at 77 pictures | 267.44 s | 10.50× the warm short update |
| Complete 50-step denoising at 17 pictures | 1,281.56 and 1,281.05 s | Each sample used both GPUs |
| Two independent 16-step adapter samples | 438.22 and 445.39 s | Batch wall time 445.42 s, one seed per GPU |

Both BF16 tensors matched **every byte** of their corresponding recovered
three-board pilot states at the same seed. The proof checks all five cells,
including the anchor. The interrupted pilot cannot provide a reliable
wall-time ratio. Neither the one-step 77-picture test nor the timings for
independent seeds establish an accepted five-second render.

Each card kept 12 blocks resident and used two rolling pages. The shared
pinned arena allocated 20.5 GiB. During each full BF16 trajectory each
card copied 1,061,095,219,200 bytes. The two PCIe links negotiated Gen 3
at ×8 and ×16, with no peer access. Timed copies took 76.39 and 152.95 s
per trajectory. The sum of exposed waits at page dependencies was below
6 ms per card and trajectory. Copies overlap kernel execution. These waits
cannot establish the absence of other host or transfer overhead.

The short BF16 passes reached 10,007 and 10,009 MiB of sampled device
usage, with 9,169 MiB allocated and 9,268 MiB reserved by PyTorch per GPU.
Mean driver utilization ranged from 98.01% to 99.89% during denoising.
The longer single-step diagnostic peaked at 12,101 MiB allocated
and 12,238 MiB reserved. Whole-trial sampled peaks were 12,925 and 12,979
MiB. Temperatures peaked at 76 and 75 °C. Both boards together consumed
approximately 0.4724 kWh over 4,574.27 observed seconds. The 32 GiB host
cgroup recorded 72,833 max events and zero OOM events. Do not lower it.

Cold preparation took 1,055.58 s. The Ready interval was 4,622.95 s, or
$0.693442 internal equivalent for the entire trial. The one interval closed,
storage was released, mining returned and four other mining sessions stayed
intact. No sale, package change or creative acceptance is implied.

The synthetic 40,800-token component trial measured 433.83 ms for two serial
attention passes and 220.03 ms for two parallel passes. Graph replay took
220.22 ms. A **single** pass with the staged head transpose took 205.93 ms,
and key/value exchange took 223.91 ms. The two layouts moved 668,467,200
logical bytes each. A local projection took 1.00 ms. Output gather took
4.25 ms and input reduction took 8.10 ms, with a rounding difference in
the latter. Scaled FP8 including packing cost 1.27 ms against 1.01 ms in
BF16. Keep component times separate from production latency.

### Creative screen and follow-up

The private Study-03 archive has SHA-256
`59b1db203f1e512190f32e5419a325367b16906fdd281572a063bb8550c36a23`.
All four 1080p15 samples and the corresponding 30 fps copies were retained.
The anonymous synchronized pairs were checked offline in Chromium, Firefox
and WebKit. All 120 playback pictures retained three detected bodies and
faces. Both 16-step trials failed the visual screen. In the first, the white
dress developed sharp false markings near the end. In the second, colored
patches crossed the central face and the fabric pattern changed. The damage
is present before interpolation, most evident at native indices 11–14.
Neither adapter take showed a complete change of stepping foot. Preserve the
failure examples. Do not spend a longer run on this profile.

The [publisher's demo](https://github.com/meituan-longcat/LongCat-Video/blob/58eb336edc5c8c63389838727e40b8c18434e54e/run_demo_image_to_video.py)
uses the adapter on 93 pictures at 480p. Our 17-picture 1080p test is outside
that example. The [pinned scheduler configuration](https://huggingface.co/meituan-longcat/LongCat-Video/blob/03b55529b1d1d4045f5fbe14d65c8c6e8116b278/scheduler/scheduler_config.json)
uses fixed shift 12. Its raw file hashes to
`3bc8f1aa49f02f0ea23fe02f2c6a6a5a9c037c441a8345fd5938d0bcc61338e9`.
The 16-point grid ends with an update from sigma 0.5106383 to zero.
An artifact late in playback does not prove a defect in the last denoising
update. All temporal cells are updated together.

The [terminal control](../scripts/dual/terminal.py) checks that the original
16th prediction reproduces the saved final tensor byte for byte. It uses
that same prediction to start a shorter last interval, adding only the
missing 3/50, 2/50 and 1/50 points on the shifted grid. This costs three
new evaluations per seed after replay. The seeds, adapter, conditioning,
precision and hardware stay fixed. A failed replay invalidates the pair.
The CPU unit test checks branching arithmetic and abort behavior. Physical
replay and a fresh visual review are required for a quality claim.

## Physical results on two RTX 4090s · 2 January 2027 UTC

The [reconciled retry](evidence/phase30/rig2-buffer.json) used the same
two guided predictions, 50 updates, seed-specific starting field, text,
conditioning image, model, decoder and native spatial grid as the
[contiguous reference](evidence/phase30/longcat-4090-pair.json). Both
complete BF16 latents matched. **Both MP4 hashes matched as well**.
This is a time improvement on the same pair of boards for one scene at a
time. The two outputs keep the creative limitations of the serial controls.

| Work on the 4090 pair | Sequential, s | Concurrent, s | Speed ratio | Evidence |
|---|---:|---:|---:|---|
| Warm update on the same two towers, 17 pictures | 38.50 | 20.48 | 1.880× | Both predictions, guidance and state equal |
| All 50 updates, seed 31100 | 1935.93 | 1011.79 | 1.913× | Same saved tensor and native MP4 |
| All 50 updates, seed 72103 | 1912.34 | 998.17 | 1.916× | Same saved tensor and native MP4 |
| First update only, 77 pictures | 387.01 | 194.44 | 1.990× | Same updated tensor |

The last three rows compare the two-board contiguous worker with Dual.
For comparison, the [founder-approved four-board run](PHASE_30_HD_REVIEW.md)
took 194.70 s for its first update and 9,702.40 s for all 50. The 77-picture
requests, original image hash, anchor hash, checkpoint and VAE match the
four-board run. The old run did not retain the first update hash.
The 194.44 s measurement is a single step and gives no end-to-end speed
ratio against four boards. To fit the 50 updates alone in 30 minutes the
mean would have to be 36 s or less. This measurement is far outside that
target. The 17-picture sample is for one second of display plus support.
Scaling that time linearly to a five-second movie would be misleading.

The two cards ran kernels simultaneously for 353.56 ms of the 393.20 ms
first-block replay, 89.92% on that trace. Each card held 24 resident
blocks. Each received 707,396,812,800 bytes of page transfers per 50-step
trajectory. Transfer engines ran for 57.18 and 29.05 s on the first take.
Exposed waits at the page dependency events were below 4 ms per board.
Do not subtract the full copy durations from the wall time. During the
short BF16 passes mean driver load ranged from 93.92% to 99.76%. Both
allocators peaked at 15,924 MiB allocated and 16,034 MiB reserved.
On the 77-picture update the first allocator peaked at 18,856 MiB
allocated and 18,958 MiB reserved.

The 9,976,452,384-byte ingestion buffer handled all 1,022 tensors without
another OOM. The separate pinned arena allocated 14 GiB. Keep the 40 GiB
host cgroup. It hit the maximum event counter 4,328 times. Cold preparation
took 1,564.81 s. Total downloads across the job took 1,461.20 s, overlapping
preparation. The two 16-step trials ran independently in 343.20 and
346.65 s. Their shared 346.67 s batch time is a throughput observation.
No adapter is active in the BF16 comparisons.

The Ready interval covered all controls, four generations, setup and
teardown within that interval. It lasted 4,350.82 s, equivalent to
USD 0.845993 at the internal rate. Include the failed loader attempt
separately. Observed board energy totaled 0.43023 kWh. Sampled VRAM peaked
at 19,907 and 19,909 MiB. Peak temperatures were 65 and 69 °C. Both GPUs
returned to mining and three unrelated miner sessions survived the trial.
The next probe yielded to a separate workload before obtaining a claim.

### Playback comparison on the 4090 pair

Study-02 has SHA-256
`aeb21cd0c49ff66f94deb171ecb4873e41d4a0ba5f97da7f88e1d7604fcf1bac`.
Both 50-step display crops **and** both symmetric 30 fps playback files
matched the corresponding BF16 copies in Study-01 byte for byte. The four
CPU interpolation jobs, including the adapter failures, took 419.87 s.
The offline room passed the Chromium, Firefox and WebKit playback and
download checks. The review included all 120 displayed pictures in order
and native-size detail checks on faces, hems and foot contact.

All 120 pictures showed three detected bodies and faces. Two alerts at
playback indices 9 and 13 on the first BF16 take were local similarities
to a linear blend. Examining the preceding, inserted and following face
crops showed little motion and no obvious double contour. The first
BF16 take held a stride and the second had almost synchronized steps.
Neither is approved as a new film. The adapter failed on both seeds.
The center dress developed spurious markings. Colored patches on the
second take reached the hairline, eye and cheek. The defects were visible
in the native samples before interpolation. Neither adapter take showed a
change in the relative height order of the ankles for any of the three
subjects. The same failure mode on the 5080 pair warrants the terminal
interval control on one host. It does not warrant a five-second adapter run.

### Measured cost of retaining rotated queries · 2 January 2027 UTC

The [4090 control](evidence/phase30/rig2-queries.json) used synthetic
weights at the exact layer dimensions. All six calls per row produced
identical tensors. Times are medians of the two warm trials per path,
with the original and retained calls interleaved on the same board.

| Picture grid | Slot | Original, s | Retained, s | Time saved | Extra peak allocated, MiB |
|---|---:|---:|---:|---:|---:|
| 17 | 0 | 0.2871 | 0.2663 | 7.24% | 333.625 |
| 17 | 1 | 0.4347 | 0.3475 | 20.06% | 333.625 |
| 77 | 0 | 3.7406 | 3.5513 | 5.06% | 1,300 |
| 77 | 1 | 5.1807 | 4.9041 | 5.34% | 1,300 |

The 77-picture savings apply only to this operation. An extra 1,300 MiB
per device may conflict with resident weights, activation peaks or other
workspaces. A paired full trajectory and memory check are necessary before
using this in the generation path. This isolated trial took 76.53 Ready
seconds, equivalent to USD 0.014882. Observed board energy totaled
3.97 Wh, with peaks of 53 and 60 °C. Both miners returned after release
and three independent mining sessions remained unchanged.

### Measured cost on the 5080 pair

The [corresponding 5080 control](evidence/phase30/rig3-queries.json)
also returned bitwise equal outputs on every call. Slot names here are
CUDA ordinals from the timed operator. They do not designate which
physical card reached a particular temperature.

| Picture grid | Slot | Original, s | Retained, s | Time saved | Extra peak allocated, MiB |
|---|---:|---:|---:|---:|---:|
| 17 | 0 | 0.3578 | 0.3133 | 12.43% | 333.625 |
| 17 | 1 | 0.3607 | 0.3149 | 12.69% | 333.625 |
| 77 | 0 | 4.7353 | 4.5581 | 3.74% | 1,300 |
| 77 | 1 | 4.8205 | 4.6352 | 3.85% | 1,300 |

The 75.36 Ready seconds cost USD 0.011304 equivalent. Observed board
energy was 4.58 Wh. Temperatures peaked at 73 and 64 °C. Both miners
resumed and four independent sessions kept their original identities.
At the longer shape the gain is small relative to 1,300 MiB of added
pressure per device. Keep this experiment outside the default pipeline.

## Terminal interval replay · Rig 3 · 2 January 2027 UTC

**Reject both 19-step adapter clips.** The [measured control](evidence/phase30/rig3-terminal.json)
recovered both original 16-step final tensors byte for byte before
subdividing the last interval. Everything through the 16th prediction
was shared. The added sigma points were 36/83, 24/72 and 12/61. Every
prediction used the positive branch only. Each of the two GPUs generated
a different seed in this experiment.

| Seed | 16 evaluations, s | 19 evaluations, s | Visible failure |
|---|---:|---:|---|
| 31100 | 438.22 | 511.13 | Dots above the hair and dark lines on the white garment |
| 72103 | 445.39 | 526.54 | Colored bands across the hairline, eye, cheek and dress |

The simultaneous pair took 526.61 s for denoising. Weight preparation
took 1,599.25 s. Ready time including both outputs was 2,244.04 s, or
USD 0.336605 equivalent. Measured board energy was 88.26 Wh. Driver
peaks were 11,197 and 12,309 MiB, 75 and 65 °C. Both miners returned
and four unrelated miners retained their sessions. CPU interpolation
took 209.14 s after the rental closed.

All 60 playback pictures were checked in order alongside the 16-step
outputs and the 50-step BF16 controls. Native crops show the same
failure before interpolation. Neither 19-step take showed a reversal
of ankle height order on any track. One interpolation alert at playback
index 23 on seed 72103 coincided with an almost motionless foot in the
two neighboring pictures. Extra terminal steps did not repair the
defects. This test cannot determine whether longer context, different
conditioning or a different adapter would help. The private Control-19
archive contains both failures, both original controls, individual 15
and 30 fps clips and synchronized strips in 50 / 16 / 19 order.
Its SHA-256 is `ee5c60b45ecb0e94fd201fe127156767363f5f7985254bbb0552558609c224aa`.
