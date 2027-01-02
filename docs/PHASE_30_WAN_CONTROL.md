# Wan reference and expert audit

The current [text](../coresome/creator_a14b.py) and [image](../coresome/creator_wan_i2v.py) production workers activate both high- and low-noise checkpoints. They retain both experts across the run, use converted scaled FP8 weights, a scaled FP8 UMT5 XXL encoder and a Wan 2.1 VAE. They use shift 8, Euler with the simple schedule, 20 steps, guidance 3.5 and a fixed midpoint split. No acceleration LoRA appears in either path. This explains why a comparison with an official run would change multiple factors at once. The existing code does not establish that the multiplication instructions execute in FP8.

The earlier [image-to-video control](../scripts/phase29audit/expert.py) used a different converted FP16 pair, sequential staging and a time-based boundary. Preserve those results separately. The shared [snapshot register](evidence/phase30/weights.json) records the source and converted variants. New precision comparisons use the same verified publisher tensors in all three arms. They never compare an unrelated FP8 conversion to a new BF16 source as a test of precision alone.

## Pinned publisher settings

Follow the [publisher CLI](https://github.com/Wan-Video/Wan2.2/blob/1ea34ff48f87168174e12956e200b1d908b1c5ff/generate.py), [text defaults](https://github.com/Wan-Video/Wan2.2/blob/1ea34ff48f87168174e12956e200b1d908b1c5ff/wan/configs/wan_t2v_A14B.py), [image defaults](https://github.com/Wan-Video/Wan2.2/blob/1ea34ff48f87168174e12956e200b1d908b1c5ff/wan/configs/wan_i2v_A14B.py) and [flow scheduler](https://github.com/Wan-Video/Wan2.2/blob/1ea34ff48f87168174e12956e200b1d908b1c5ff/wan/utils/fm_solvers_unipc.py). Both use the high expert while the integer diffusion time is at or above the boundary. Velocity guidance occurs before a single persistent UniPC update. Dropping solver state at the expert switch changes the trajectory.

| Task | Shift | Boundary | High CFG | Low CFG | 40 steps high / low | 50 steps | 60 steps |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| T2V-A14B | 12 | 875 | 4 | 3 | 26 / 14 | 32 / 18 | 38 / 22 |
| I2V-A14B | 5 | 900 | 3.5 | 3.5 | 15 / 25 | 18 / 32 | 22 / 38 |

The [reference check](evidence/phase30/wan-unipc.json) compares identical exogenous FP32 velocity tensors in the local second-order BH2 solver and the publisher implementation. A CPU harness loaded only the pinned scheduler class with its default configuration bound locally. Each trajectory used a generator seeded with 31100 and tensors shaped 1 × 16 × 5 × 8 × 7. Sigmas and integer timestamps matched exactly. The largest absolute deviation was zero across 300 updates, including the handoffs and final lower-order step. This validates the scheduler math only. The publisher default is 40 steps, 81 frames and 16 fps. The planned Full HD, short-window and 15 fps changes are explicit research conditions.

## Original tensor sources

* [I2V](https://huggingface.co/Wan-AI/Wan2.2-I2V-A14B/tree/206a9ee1b7bfaaf8f7e4d81335650533490646a3) and [T2V](https://huggingface.co/Wan-AI/Wan2.2-T2V-A14B/tree/c8c270b13ee05bfa474194ac9fb07a5868a97cea) declare Apache 2.0. [Publisher implementation license](https://github.com/Wan-Video/Wan2.2/blob/1ea34ff48f87168174e12956e200b1d908b1c5ff/LICENSE.txt). Retain notices for distributions. The [existing EU and component review](PHASE_30_MODELS.md) still applies.
* I checked the six original high-noise safetensors headers per checkpoint. All 1,095 tensors per expert are FP32. The high-noise parameter payload is 57,155,604,736 bytes for I2V and 57,153,966,336 bytes for T2V, excluding headers. The patch projection has 36 input channels for conditioned generation and 16 for T2V. Source payload bytes are different from runtime GPU allocation. Validate the complete hashes and every shard at loading time.
* Both snapshots use the same BF16 UMT5 encoder, SentencePiece vocabulary and FP32 Wan 2.1 VAE weights. The exact file hashes are in the register. Bounded header checks on the two PyTorch archives found BF16 and Float storage respectively. Only pinned verified files may enter the isolated worker. Disable remote code and dynamic hub kernels. Retain the restricted tensor-only loader.
* Forty attention heads permit equal head splits across two, four or five devices. An equal three-way head split is invalid. The 32 LongCat heads split evenly across two or four. Contiguous layer partitioning does not require a head split. Arithmetic divisibility alone says nothing about collective support, transfer cost or visual quality.

## Secondary 5B quality check

The earlier [5B sweep](PHASE_30_SHORTS.md) tested 8–20 steps with CFG 3.5 using the existing FP16 conversion. The [5B publisher profile](https://github.com/Wan-Video/Wan2.2/blob/1ea34ff48f87168174e12956e200b1d908b1c5ff/wan/configs/wan_ti2v_5B.py) uses 50 steps, CFG 5, shift 5 and 24 fps. The prior sweep had the same shift and rate. Its results cannot rule out a better guided run. Keep the existing Essential option. A secondary control should isolate guidance and step count first and compare source precision separately. No lower-memory or aggressive quantization study for this model.

## Worker verification before physical trials

The isolated worker validates all twelve DiT shards against the original manifest. It keeps a single expert in VRAM and uses the same FP32 flow state between experts. The expert change is sequential. It runs all queued high-noise passes, drops those weights, measures residual allocation, then loads the low-noise weights and restores each trajectory. GPU ranks exchange hidden state through the host at contiguous layer boundaries. Rolling model setup and shared downloads must be accounted for once per reservation. A short-take sampler time excludes setup and cannot stand in for solo customer latency.

For arithmetic checks I used the pinned [transformer](https://github.com/Wan-Video/Wan2.2/blob/1ea34ff48f87168174e12956e200b1d908b1c5ff/wan/modules/model.py) and [UMT5](https://github.com/Wan-Video/Wan2.2/blob/1ea34ff48f87168174e12956e200b1d908b1c5ff/wan/modules/t5.py) classes with small random layers on CPU. The reference attention was mapped to BF16 PyTorch SDPA. The test covered grids 2 × 8 × 7 and 3 × 2 × 2, the first and later transformer residual types, a 256-wide block, two 128-channel heads, a 128-wide UMT5 block, padding and rotary position code. The maximum absolute difference in all six output tensors was zero. This confirms the small CPU equations only. It does not imply full GPU equivalence. The native Full HD input, framing, local VAE tiling and mask preparation must be assessed as part of this implementation.

Short probes now take priority. The first 17-picture jobs support one second of synchronized playback plus a right neighbor. Reserve longer 2–3 s checks for unresolved movement or motion failures. Five seconds is the experimental ceiling. Defer any further 15–30 s renders until the finalists pass both visual and operational review.

## First complete native Full HD T2V group · 2 January 2027 UTC

The [six trajectories](evidence/phase30/wan-t2v-5080-trio.json) and
[per-device records](evidence/phase30/wan-t2v-5080-trio.csv) are from three
RTX 5080s on Rig 4. Read the
[device index correction](PHASE_30_PRECISION.md#cuda-order-and-reservation-order--2-january-correction)
before comparing driver readings and CUDA allocations. Every output used all three devices in order. Board 0
ran 13 blocks, board 1 ran 13 and board 2 ran 14. Positive and negative
predictions ran serially. Both visits were verified for every step and seed.
The published checkpoint revision is `c8c270b13ee05bfa474194ac9fb07a5868a97cea`.
The worker used the opening prompt without an image, seeds 31100 and 72103,
UniPC with shift 12 and 40 steps. Guidance was 4 for the first 26 updates
and 3 for the final 14. There was no adapter. The FP32 latent at the switch
matched the low expert's input byte for byte. Only 9.125 MiB per board
remained allocated in PyTorch after unloading each expert.

The grid was 1920 × 1088 with a 4-line display crop at both vertical edges.
The one-second screen uses the first 15 of 17 pictures and a real right
neighbor for the last midpoint. The sampler does not take fps as an input.
The native playback clock is 15 fps. The 30 fps files use symmetric RIFE
4.26 in FP32 on CPU. Three original MP4 files have a rounded duration of
17,403 ticks at 15,360 Hz. All 17 PTS values and decoded per-picture
durations were correct. A [packet copy check](../scripts/phase30profile/wan_clock.py)
confirmed the expected 17,408 ticks and identical decoded YUV for every
picture. The original hashes and files are unchanged.

| Precision | Denoising, s | Median step, s | Full native pass per take, s | Peak sampled MiB in selection order | Energy during denoising, Wh |
|---|---:|---:|---:|---|---:|
| BF16 | 2162.72 | 54.05 | 2171.65 | 11573 / 12407 / 12257 | 205.04 |
| Mixed | 2171.42 | 54.28 | 2180.18 | 10083 / 11175 / 11039 | 205.79 |
| FP8 | 2214.86 | 55.38 | 2223.62 | 7435 / 8679 / 7957 | 211.52 |

Times and energy are two-seed medians. Peaks are maxima across both seeds.
The native pass includes decode and encode. Downloads, setup and subsequent
interpolation are separate. The entire Ready interval was 14,574.74 s,
including 1,284.47 s of worker downloads. Cold time to the first expert was
747.61 s, which overlaps the downloads. The six native passes totaled
13,150.90 s. Summed observed GPU energy was 1.2724 kWh. The internal rental
equivalent for the full group was USD 3.279318. No customer was billed.
The cgroup reached its 48 GiB limit and recorded 33,377 max events with zero
OOM kills. This reading includes cache. It cannot establish the minimum
required system RAM. The three temperature maxima were 56, 60 and 64 °C.
One interval closed, storage was released and mining resumed with both
unrelated miners unchanged.

The busiest board by sampled memory used 30.0% less in FP8. Denoising was
2.41% slower. This path packs activation rows for scaled FP8 matrix
operations, rescales FP32 results and returns BF16. Attention stays in BF16.
The four instrumented BF16 steps spent 48.74% of their wall time in the
self-attention calls. Across the complete BF16 trajectory the host bridge
staged 125.31 GiB in **each** direction and took 117.57 s, about 5.4% of
denoising. Eliminating that cost entirely could save at most that fraction
with everything else held fixed. Mean sampled driver utilization during
BF16 denoising was about 32%, 30% and 33%. The placement divides the
weights across boards while each hidden state traverses them in sequence.
The numbers provide no evidence for a threefold reduction in latency.
Do not infer a five-second completion time from a one-second grid.

### Motion screen and the next matched control

Study-04b archived all six originals with a display crop, all six 30 fps
views and two synchronized triplets. The ZIP hash is
`8f83beeac43b381533a02a551fcc19a4cd2aaf4768e49e3178d8dc8f66df433b`.
All three browsers played and downloaded the files offline. The six CPU
interpolations took 625.81 s in total. Decoding the 30 fps files yielded
180 distinct picture positions across the six clips with no within-clip
repeat. The pose and face checks each returned three people at all 180
positions. Two extra body boxes on right-hand context pictures 15 and 16
of a single source cover the same green dress and head as the larger box.
Inspection of both originals showed three people. Keep the raw detections
for analysis. The contact screen therefore had only 84 of 90 local windows
on that take, with full coverage on the other five.

The first composition shows more believable movement in the center. The
direction of the central woman's gaze changes between precision choices.
The feet approach the lower edge and the hem curls away from a leg near
the end. The second composition puts the center figure farther back. Its
wet-sand reflections break up around the feet. The more convincing lighting
does not establish sustained natural motion. At native indices 0–14 the
first seed showed an ankle height reversal on the left and in the center,
the other seed only on the left. This pattern persisted across precisions.
A lack of reversal over one second can reflect a slower gait or occlusion.
It warrants a longer look only after the short comparison is satisfactory.
None of these six is accepted for publication. The input supplied no
identity image, so they cannot qualify persistence of the original cast.

The isolated [wave trial](../scripts/phase30profile/wave_case.py) repeats
one previously measured BF16 seed on the same three-board host. The next
guidance branch starts as the previous branch advances to the next board.
Each expert first makes one additional serial control prediction pair
outside the timed trajectory. Branch hashes, solver state at both boundaries
and all 17 decoded pictures must match the original. Include these extra
checks in the rental total. The CPU test exercises the scheduling barrier
and cancellation. Its synthetic times have no bearing on GPU latency.

### Observed BF16 scheduling gain · Rig 4

The [physical wave receipt](evidence/phase30/wan-t2v-wave.json) passed
a second reconstruction from the private source files. Both first-step
prediction pairs matched the corresponding serial predictions. Both
expert boundary states and the complete 17-picture MP4 matched the saved
serial control. All decoded YUV pictures were compared as well. This is
one paired T2V trajectory at seed 31100. It adds no new visual candidate.

| Phase | Sequential, s | Staggered, s |
|---|---:|---:|
| High noise, 26 updates | 1405.41 | 994.80 |
| Low noise, 14 updates | 756.93 | 534.75 |
| Total denoising | 2162.34 | 1529.55 |
| Native decode and encode | 9.14 | 9.49 |

The 40 updates took 29.26% less time, a 1.414× speed ratio. The peak
sampled footprint rose from 11,573 / 12,407 / 12,257 MiB to
12,419 / 13,271 / 12,305 MiB. Driver load averaged 45.39%, 42.83% and
46.48% across the two expert passes. Each pass still evaluated both
branches. Host staging totaled 125.31 GiB per direction. Summed bridge
spans were 176.93 s. These can overlap with work on another board and
must not be treated as exclusive wall time.

The scheduler recorded 3,209.07 Ready seconds, equivalent to USD 0.722041
for this one-off control. Of this, 1,433.43 s went to fetching the weights
and 108.84 s to extra serial checks. The cold start to the first expert
took 807.85 s and includes early downloads. The sampling gain cannot be
applied directly to a cold rental. Observed board energy was 183.74 Wh
during denoising and 218.83 Wh across the measured setup and trial.
The cards reached 56, 61 and 65 °C. There was no OOM or thermal stop.
The single interval closed, storage was released and mining resumed.
Both unrelated miners retained their sessions. A second seed, other
hardware and image-conditioned generation remain separate qualifications.

## First complete image-conditioned group · Rig 3 · 2 January 2027 UTC

The [six verified trajectories](evidence/phase30/wan-i2v-5080-trio.json)
and [device table](evidence/phase30/wan-i2v-5080-trio.csv) cover the
entire group. The source was Wan-AI/Wan2.2-I2V-A14B at
`206a9ee1b7bfaaf8f7e4d81335650533490646a3`. Both seeds used the opening
reference and prompt pair, 1920 × 1088, 17 pictures at the 15 fps
presentation clock, UniPC order two, shift 5, guidance 3.5 on both sides
of timestep 900 and no LoRA. The high expert ran 15 updates and the low
expert ran 25, each with a separate positive and negative evaluation.
The solver state matched at every handoff. CUDA devices executed 13, 13
and 14 blocks respectively, or 1,040, 1,040 and 1,120 block evaluations
per scene. Each trajectory staged 125.31 GiB in each direction through
host memory. The separate host samples use selection order.

| Precision | Mean denoising, s | Median step, s | Denoising + native encode/decode, s | Peak sampled MiB in selection order | Observed Wh during denoising |
|---|---:|---:|---:|---|---:|
| BF16 | 2175.26 | 54.37 | 2184.47 | 12249 / 11565 / 12531 | 190.50 |
| Mixed | 2180.01 | 54.50 | 2188.98 | 11031 / 10075 / 11287 | 191.55 |
| FP8 | 2208.39 | 55.21 | 2217.31 | 7949 / 7427 / 8789 | 197.42 |

Time and energy use two samples per row. Peak readings take the maximum.
FP8 saved 3,742 MiB at the highest denoising peak and took 1.52% longer.
Mixed saved 1,244 MiB and took 0.22% longer. The first expert became ready
after 1,348.49 s. Total downloads across the job took 1,985.59 s, including
the early fetches. Text encoding took 4.08 s and reference preparation
took 4.81 s. During conditioning CUDA 0 reached 11,310.83 MiB allocated
and 14,824 MiB reserved. The highest driver sample across **all** stages
was 15,119 MiB. Both expert unloads left 24.31, 9.125 and 9.125 MiB
allocated. An FP8 denoising peak alone cannot establish feasibility on
a smaller configuration.

The Ready interval lasted 15,306.21 s for all six clips, USD 3.443898
internal equivalent. Observed board energy totaled 1.19206 kWh. Temperature
peaks were 74, 66 and 74 °C, with no OOM or thermal trip. Storage and the
interval closed. All three miners resumed and the three unrelated sessions
were preserved. The interrupted Rig 4 attempt remains a separate cost.

### Screening decision

The native display removes four lines at each vertical edge. Symmetric
RIFE 4.26 generated 15 intermediate pictures per second on CPU. This pass
took 632.19 s across six clips, after the reservation closed. The original
17-picture frames and the 30-picture extracts passed the checks for
repeated pictures. The offline Study-05 ZIP has SHA-256
`a284ee62fda5cd12f344a9f1171336db3a032d81decfa37fcfc3a9fdf61d08ae`.

All 180 displayed pictures were reviewed in temporal order with full-size
detail checks. Three bodies remain visible. Seed 31100 shows a smile and
a glance to screen left, with ankle order reversals at native indices 9,
5 and 6 for BF16 and FP8. Mixed shifts the right subject to index 7.
On the other seed the central subject turns toward screen right and hair
covers her face. The missing face detections track the turn. Identification
through the occlusion remains unproven. The toes soften into wet sand,
and the contact boundary drifts. Changes to smile timing and chin angle
are visible across variants. No precision consistently won either visual
test. Keep these short samples for a smaller hardware replay. No sample
qualifies a premium five-second performance or long-horizon consistency.

## Repeating both FP8 shots on two 5080s · Rig 3 · 2 January 2027 UTC

The [32 GB trial](evidence/phase30/wan-i2v-5080-pair.json) used the same
physical host, source SHA-256, text embeddings, initial noise, image
conditioning, revision, solver and two seeds. One expert at a time held
20 transformer blocks on each device. The [loader](../scripts/phase30profile/wan_replay.py)
packed eligible matrices on arrival with the same BF16 cast and per-row
FP8 scaling as the previous three-card trial. It avoided placing a complete
BF16 half-expert on a 16 GB device first. The comparison covers both
placement and loading changes. The worker checked UUID order before
sampling. CUDA order was the reverse of reservation order.

| Seed | 3 × 5080 denoising, s | 2 × 5080 denoising, s | Median step on pair, s | Pair Wh during denoising | Equal decoded pictures |
|---|---:|---:|---:|---:|---:|
| 31100 | 2208.47 | 2152.67 | 53.80 | 174.81 | 17/17 |
| 72103 | 2208.31 | 2152.82 | 53.82 | 174.92 | 17/17 |

Both high-noise handoffs, both final latents and both original MP4 files
matched exactly. Mean denoising fell 2.52%. With two devices instead of
three the GPU-seconds fell 35.01%. Per-trajectory host staging fell from
125.31 to 62.66 GiB in each direction. Each GPU executed 1,600 block
evaluations per clip. Mean driver utilization by stage was 48–50%.
The two-card run retained serial guidance. Summed bridge spans were
58.87 and 58.82 seconds.

Peak denoising memory in CUDA order was 11,169 / 10,245 MiB sampled,
9,599.73 / 8,789.24 MiB allocated and 10,500 / 9,656 MiB reserved.
Across the entire job the highest sample reached 15,115 MiB. The first
expert took 876.52 s from cold, including early downloads. The cumulative
fetch time was 1,473.79 s. The Ready interval was 5,912.39 s, equivalent
to USD 0.886858 including both seeds. Observed board energy was 0.36523
kWh. Peaks were 62 and 74 °C. Both miners returned and four other
sessions were unchanged. Storage and billing closed.

The separate `Replay-32GB.zip` contains both pairs of source files. Each
seed has one shared 1080p15 crop and one 1080p30 display copy, reused
after byte equality was established. No duplicate interpolation cost was
incurred. Keep this archive outside the blind review until scoring.
SHA-256 `56308c95e69e89980ed448171bf300050c813c172e48bd8b46d6e18ea75c2282`.
This demonstrates a two-card FP8 path for **one second**. Five-second
memory, sustained gait and acceptability against Masterpiece remain open.

## Image conditioning on two 4090s · Rig 2 · 2 January 2027 UTC

The [complete trial](evidence/phase30/wan-i2v-4090-pair.json) and
[separate CUDA and driver rows](evidence/phase30/wan-i2v-4090-pair.csv)
cover all six clips. Both boards worked on each clip. Each ran 20 of the
40 blocks for both guidance branches at each update. The two experts
ran successively. Every precision used identical starting noise within
each seed, the same source, prompt pair, scheduler, CFG and step count
as in the three-card study. The original controller applied four adaptive
power changes. The runs used a fixed order and only two seeds, so small
timing differences need further replication.

| Precision | Mean denoising, s | Median step, s | With native decode/encode, s | Sampled peak MiB per board in selection order | Mean Wh during denoising |
|---|---:|---:|---:|---|---:|
| BF16 | 1735.68 | 42.15 | 1744.26 | 17453 / 16555 | 162.95 |
| Mixed | 1655.27 | 41.19 | 1663.72 | 15259 / 14523 | 163.62 |
| FP8 | 1675.90 | 41.77 | 1684.31 | 11361 / 10239 | 166.06 |

Mixed saved 4.63% of denoising time and 2,194 MiB at the highest sampled
denoising peak. FP8 saved 3.44% and 6,092 MiB. The highest reading
including setup was 17,633 MiB. Across these runs, sampled attention
accounted for 46–48% of profiled time and bridge spans averaged 56–58 s
per clip. Quantizing the projections left much of the work unchanged.
BF16 remains the reference. The shorter mixed run alone does not justify
a default change.

Cold time to the first expert was 794.22 s. Total downloads including
the initial fetch took 1,856.08 s. Text and reference preparation took
3.55 and 4.78 s. Ready time for the group was 12,156.24 s with a USD
2.363713 internal equivalent and 1.01588 kWh observed on the cards.
Temperatures peaked at 70 and 64 °C. All six trajectories completed.
Storage and the sole interval closed. The two miners resumed and the
three unrelated sessions retained their identities. At 10:13:32 UTC
all five boards had positive hashrate with no remaining claims.

### Creative review

All 180 presentation frames were checked in temporal order alongside
detail crops. CPU RIFE took 632.16 s across six clips after release.
No exact repeats were detected. Three bodies and faces were tracked
through each displayed second. One of the extra native context pictures
in the FP8 31100 clip had a missing face detection. The white dress and
the burgundy hem respond to the breeze. The woman in white turns toward
screen right, with a more distinct smile on the first seed. On the other
seed the woman in burgundy turns toward her. The three ankle height
reversals fell at native indices 10, 8 and 7 on five takes. On mixed
72103 the first changed to 9. These clips show only a fraction of a gait
cycle. At display frames 16–22, the raised foot has a soft, sometimes
truncated toe line and a detached dark mark on the wet sand. The problem
is present in native frames. Reducing precision did not consistently cause
or remove it. There is no visual winner or commercial acceptance here.

The [cross-host comparison](evidence/phase30/i2v-comparison.json)
confirms different text embeddings, anchor and initial noise digests
between Ada and Blackwell, even with matching source files and named
seeds. The worker draws noise with the local CUDA generator. Cross-host
differences cannot be attributed solely to hardware or precision.
Use the within-host triplets to judge precision. The controlled two-
versus three-board 5080 replay above is the exact comparison.
