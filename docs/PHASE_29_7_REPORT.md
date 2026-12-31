# Coresome Video Studio 2.0 · Creative review

31 December 2026 UTC · Phase 29.7 · Private engineering candidate

## Start with the films

**Keep the release on hold.** Both Pro rentals generated real Full HD coverage. The most useful comparison is the same coastal fly-in on the two machines, then the lower-resolution source beside its generative refinement. The direct takes carry the camera toward the shore and retain palm and reef detail. The refinement follows the wider, quieter 720-class trajectory and softens fine foliage.

Extract the archive and open `index.html`. The masters are full-size H.264 at 24 fps with 48 kHz audio. The archive includes the generated source takes, held examples, original reference assets, audio stems, edit decisions, checksums and measurements. Browser playback may scale a preview to the window.

- **Casa Marea** opens over the island, passes through sunlight and water, and returns to a matching facade at dusk. The approach is the strongest movement. Inspect the blown highlights around 6 s, the soft pool insert at 13 s and similar exterior framing at 9 and 23 s. The property is more consistent than the first 720-class experiment. The middle needs a more convincing interior camera move.
- **Ambre** pairs orange, white flowers, amber liquid and the last sunlight on a wrist. Wider replacement ingredient shots restored readable subjects. Inspect the hand at 20–24 s and the nearly still bottle on the end card. The bottle remains recognizable. Subtle refraction and restrained movement still limit the pack shot.
- **The Blue Bowl** follows a craftswoman through a memory of her mother. A portrait anchors three returns to the same face. Water, the wheel, a stroke of blue and the kiln carry the story. The profile of the vessel, glaze and exact studio geography vary. The film needs another continuity pass.
- **Director draft** is a separate six-take visual plan. Watch it for the reference choices and compare its camera movement with Casa Marea. The three showcase films use human direction and selection. None is evidence of unattended end-to-end commercial delivery.

## What the productions cost

| Master | Delivery | Length | CPU encode | Sampler | Full Ready |
|---|---:|---:|---:|---:|---:|
| Casa Marea | 1920 × 1080 | 30 s | 74.0 s | $0.44161 | $1.10429 |
| Ambre | 720 × 1280 | 30 s | 33.0 s | $0.12709 | $0.33694 |
| Blue Bowl | 1024 × 576 | 60 s | 48.5 s | $0.11764 | $0.33269 |
| Director draft | 832 × 480 | 30 s | 21.3 s | $0.02037 | $0.05357 |

The sampler column prices the selected video denoisers in device-seconds, each source once. Full Ready includes the entire measured rentals that produced the selected files, shared scores, idle lanes, collection and interrupted attempts on the same recipe. These are conservative, overlapping attributions. Adding the rows would double-count shared rentals. CPU finishing and narration ran off-rental. There was no separate customer checkout or standalone production invoice.

## Direct generation and refinement

A Wan 2.2 TI2V 5B worker generated the following coastal takes from one image, prompt and seed 29705. The direct controls use 16 UniPC steps, simple schedule, guidance 5 and shift 8. Times are seconds. Worker time includes model preparation, sampling, decode and file verification. Sampler time excludes those surrounding operations.

| Path | Decoded pixels | Steps | Sampler | Worker |
|---|---:|---:|---:|---:|
| Draft · 5080 | 832 × 480 | 16 | 66.6 | 98.5 |
| Direct · 4090 | 1280 × 736 | 16 | 143.9 | 192.8 |
| Direct · 5080 | 1280 × 736 | 16 | 202.3 | 264.8 |
| Direct · 4 × 4090 rental | 1920 × 1088 | 16 | 549.0 | 670.1 |
| Direct · 5 × 5080 rental | 1920 × 1088 | 16 | 667.5 | 816.5 |
| Refinement only · 5080 | 1920 × 1088 | 9 | 409.4 | 573.3 |

- **Direct generation.** The 121-frame direct Full HD worker sampled [1, 48, 31, 68, 120] and decoded [121, 1088, 1920, 3]. Four rows came off each edge vertically for 1080p. There was no enlargement or interpolation. Five seconds use 120 frames. The 832 × 480 draft latent was [1, 48, 31, 30, 52]. A 1280 × 736 sample can be trimmed by eight rows at each edge for 720p. The original matched run predates shape logging. Its [1, 48, 31, 46, 80] grid is derived from the model and independently observed during re-encoding.
- **Multi-stage refinement.** Re-encode the 1280 × 736 take with the Wan VAE, interpolate only the latent spatial axes to 68 × 120, restore the first-frame anchor and diffuse for nine steps at strength 0.32. The 1920 × 1088 result requires both stages. This is a separate path from direct sampling.
- **Post-generation enhancement.** The earlier [Detail 1 trial](PHASE_29_REPORT.md) processed rendered frames. No learned post-upscale appears in these film masters.
- **Conventional processing.** The browser, contact sheets and edit reel fit media for inspection. The portrait master crops eight columns on each side. All masters include cuts, colour adjustments, titles and audio. No duplicated frames or optical flow extend a shot.

The full-grid path is experimental. The [upstream model](https://huggingface.co/Wan-AI/Wan2.2-TI2V-5B) targets 720p24. Additional pixels are no guarantee of resolved detail or coherent motion. Do not expose a native 1080p preset or advance to 1440p.

## Physical Pro comparison

| Rental and workload | Stage s | Ready s | MiB | GiB | Util. | Ready USD |
|---|---:|---:|---:|---:|---:|---:|
| 4 × 4090 · five matched | 409.2 | 436.7 | 19,596 | 43.8 | 52.1% | $0.16982 |
| 5 × 5080 · five matched | 278.6 | 312.3 | 14,350 | 59.4 | 81.8% | $0.11711 |
| 4 × 4090 · four FHD | 859.8 | 883.7 | 19,316 | 44.4 | 82.9% | $0.34368 |
| 5 × 5080 · four FHD + long | 1057.0 | 1095.8 | 15,828 | 55.3 | 82.9% | $0.41092 |
| 5 × 5080 · fragrance | 302.0 | 332.8 | 14,350 | 57.5 | 82.9% | $0.12479 |
| 5 × 5080 · two waves | 511.1 | 543.8 | 14,350 | 57.9 | 82.1% | $0.20393 |
| 4 × 4090 · pottery | 294.4 | 309.9 | 16,886 | 45.7 | 68.1% | $0.12054 |

The five matched clips have identical requests, seeds and references on both rigs. Four 4090s need a second wave. Five 5080s finish in one. Throughput was 0.73 versus 1.08 shots/minute. On each, two of five were rejected outright for losing the property. The bottle was nearly static. The portrait and island were the strongest. The FHD workloads share only the coastal take. Do not compare their batch times as if they were identical. The successful batches are single observations.

The 4090 rendered that matched Full HD shot in 670.1 s versus 816.5 s on the 5080. One lane handled each take. Separate devices provide 96 and 80 GB nameplate aggregate memory respectively. No memory pooling or linear scaling assumption is used. On these observations only, prefer a 4090 lane for the direct shot and the five-5080 configuration for five independent 720-class tasks.

MiB is maximum sampled use on one board. GiB is peak container system memory in the measured stages. Utilization is sample-weighted driver telemetry across all assigned boards, including idle lanes. Synchronized 16 MiB host round trips averaged 1.96 ms on Rig 2 and 3.82 ms on Rig 3. This microbenchmark cannot isolate in-model communication. No collective was enabled across NUMA domains. The [prior A14B trials](PHASE_25_MULTI_MODEL_RUNTIME.md) used different FP8 placements. No new distributed or FP4 speed claim follows.

Three 4090 campaign interruptions consumed $0.34147 before the complete four-shot return. The controller-side process was interrupted while awaiting output. Its underlying cause remains unresolved. One of four attempts returned all four files. The five-5080 cinema job returned five of five files on one attempt. Repeated controlled production runs remain mandatory.

## Duration and continuity

A single 4090 ran out of memory at 241 frames, after a sampled peak of 22,876 MiB. Staging layers during inference and decoding in overlapping latent windows completed the same direct 1920 × 1088 request. The denoiser saw one full [1, 48, 61, 68, 120] sequence. No refinement, frame synthesis or post-upscale was used. The result lasts 10.04 s at 24 fps. Sampling took 1,642.32 s and the successful Ready interval was 1,866.45 s ($0.18146). Peak sampled use was 18,112 MiB and the container peaked at 13.50 GiB. The shoreline holds but the camera barely approaches and the boats drift. This is a feasibility result on one board. Neither Pro configuration has qualified a ten-second Full HD service.

A separate 5080 shot generated 241 frames at 1280 × 736, with latent [1, 48, 61, 46, 80]. It held the island across ten seconds with too little forward motion. A single 4090 produced a 49-frame 1920 × 1088 exterior with 23,566 MiB peak use. It was also too still. Neither result alone would be a reason to launch.

Controlled 512 × 288 tests used one unchanged villa reference, prompt and seed. Increasing five-second sampling from 8 to 24 steps at shift 8 left severe geometric corruption. Moving to shift 5 reduced the maximum inter-frame luminance difference from 85.74 to 34.26 on the worker’s 96 × 54 proxy. The walls still folded. The 10 s and 20 s shift-5 trials held the facade better but lacked natural travel. This rules out a simple explanation based only on step count or length. The earlier 15 s compact test is documented in Phase 29. Reliable 15 and 20 s high-resolution shots remain open.

Two 832 × 480 continuation windows used the same prompt and seed with either one or nine real frames of history. A large implausible wave appeared in the one-frame sample. Nine frames retained the boat trajectories and a calmer sea. The maximum adjacent luminance change on the same proxy fell from 4.12 to 2.62. This is a promising single pair. The files retain the conditioning frames for inspection. A final assembly must remove overlapping context.

The automatic draft ran Qwen3 0.6B on the brief and SigLIP on six shuffled references. The chosen positions were 4, 5 and 0, corresponding to the island, entrance and dusk. A second take followed each first take using its last frame. Six clips cost 607.88 Ready seconds including planning and handoff. The score and voice cues were prepared separately. The browser test replays the measured logits with real files to verify assignment and persistence. A trusted worker must supply the matcher. Customer activation is disabled.

## Editing and sound

| Single-GPU run | Stage s | Ready s | MiB | GiB | Util. | Ready USD |
|---|---:|---:|---:|---:|---:|---:|
| Bernini-R · four edits | 222.1 | 249.0 | 7,701 | 13.9 | 69.8% | $0.01868 |
| Bernini-R · five edits | 261.5 | 290.0 | 7,701 | 13.9 | 73.7% | $0.02175 |
| VACE · moving mask | 396.6 | 411.4 | 9,375 | 16.0 | 79.7% | $0.03086 |
| BiRefNet and VACE | 172.6 | 191.1 | 7,723 | 15.8 | 59.9% | $0.01433 |
| Director · 4080 SUPER | 587.2 | 607.9 | 14,982 | 13.5 | 76.6% | $0.03377 |
| Audio · 4080 SUPER | 125.1 | 148.0 | 14,576 | 13.1 | 9.9% | $0.00822 |

**Bernini-R.** At 544 × 320, each pair has 33 frames. Daylight becomes night, the perfume turns green, a flowering garden replaces the background and both boats disappear. A cut-glass stopper stays visible under a moving hand. A porcelain vase of roses replaces the bottle, with imperfect finger contact. The yellow seaplane is visible but moves too far. The red balloon changes scale too quickly. Fine edges, hand contact and unrequested background changes prevent general release.

**Wan VACE.** A 49-frame 832 × 480 test tracked the right sailboat using the bright hull. It was removed with a 1.46% mask. Red-sail insertion and motorboat replacement on that shot failed review. A separate BiRefNet Lite experiment estimated a moving matte for a new portrait background. The mask-conditioned product test replaced the bottle with a dark vase. The attempted clean plate retains a silhouette. A flower appears in the subsequent insertion. Green grading also spills onto the cap. A zero exterior pixel difference applies to the masked compositor before video compression only. Heavy occlusions, unbounded camera motion, user-drawn corrections and reacquisition need additional trials.

**Sound.** ACE-Step rendered three new instrumental tracks locally. Piper supplied timed English narration. Coresome effects add surf, wind, birds and restrained transitions. The exports have audible-track energy, full-length stereo audio and finite sample peaks. Review cue placement against the action. No claim is made for lip sync, subjective mix approval, transcription or joint audio-video diffusion.

## Operations and decision

Of 26 internal attempts, two ended before Ready and 24 had closed Ready intervals. Five of those 24 were interrupted and one ran out of memory. Eighteen returned media, including takes that failed visual review. All test allocations terminated with storage released and mining restored. The campaign estimate is **$2.27703** from actual Ready seconds at the existing rates. Counting the previous phase conservatively at $0.78789 leaves **$0.43185** of the documented $3.49676915 internal allowance. No customer credit, external model API, pricing change or new entitlement was used.

The 2026-12-31 10:59:20 UTC snapshot accounts for 20 boards, 15 distinct miners, 15 positive reported hashrates and 5 unrelated active claims. There are zero test claims, orphan claims, open test intervals or active test instances. The unallocated fifth miner was preserved during each completed four-card handoff on Rig 2. Seven power limits differ between snapshots under adaptive control. No manual power, thermal, driver, runtime, scheduler, wallet or network setting changed.

The [rights and implementation review](PHASE_29_7_MODELS.md) covers the exclusion audit, component terms, unqualified alternates and remaining deployment gates. No customer weights or unrelated software were removed. The signed workspace lacks Diffusers and optional FlashAttention, SageAttention and xFormers packages in the measured inventory. Helios, full Bernini and other research candidates need separate signed component qualification. No hosted rights are inferred from availability.

**Do not deploy.** Keep Essential on a single qualified GPU and Pro limited to four 4090s or five 5080s. The [test record](evidence/phase297/tests.json) covers the selected regressions and actual browser media workflows. The benchmark worker supervisor isolates and reaps children. The ordinary queue remains serial. Require repeated paired FHD runs, visual and audio approval, cancellation during distributed work, continuity stress tests, commercial rights and signed package review before launch.

No production rollback is needed. The candidate introduces no new database migration. To withdraw it, keep the optional matcher unset, retain the previous signed workspace and restore the corresponding gateway bundle. Preserve workspaces and input media. The [receipts](evidence/phase297/runs.json) and [fleet record](evidence/phase297/fleet.json) support the reported times and decisions.
