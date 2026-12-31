# Coresome Video Studio 2.0 · Founder review

31 December 2026 UTC · Private engineering candidate · **Hold production rollout**

## What to try first

Open the extracted review archive's `index.html`. Compare the two thirty-second cuts of *Daylight, Bottled*, then watch the longer versions at about 7 and 38 seconds. The extra shots reveal both the benefits and the limits of final-frame guidance. Try the original villa clip beside the pool retake. The workspace recording shows the source comparison, the cut, undo and redo, and export of an actual saved timeline.

**Use four 4090s as the provisional film candidate and five 5080s for independent batches of five.** On this storyboard, four 4090s were faster and cheaper even at the higher hourly rate. Five 5080s completed the five-shot set in one wave. Neither conclusion establishes a repeatable service level. The results are single observations from private engineering instances. No additional product, account grant, hardware offer or model has been activated.

## Direct Pro comparison

| Measured workload | Rig 2 · 4 × RTX 4090 | Rig 3 · 5 × RTX 5080 |
| --- | ---: | ---: |
| Aggregate nameplate VRAM, separate devices | 96 GB | 80 GB |
| Reference rate | $1.40/h | $1.35/h |
| Five independent shots · 49 frames each | 78.45 s | 51.14 s |
| Five-shot throughput | 3.82 shots/min | 5.87 shots/min |
| Five-shot Ready cost estimate | $0.03869 | $0.03137 |
| First 30 s film including encode and check | 161.27 s | 180.67 s |
| 30 s elapsed compute equivalent | $0.06272 | $0.06775 |
| 60 s film including the earlier 30 s export | 332.77 s | 374.68 s |
| Both film deliveries · full Ready interval | 364.47 s | 402.36 s |
| Both film deliveries · Ready cost estimate | $0.14174 | $0.15089 |
| Max sampled VRAM on any board during shot batches | 15,430 MiB | 13,516 MiB |
| Cumulative rental memory high-water mark by last shot | 44.11 GiB | 55.69 GiB |
| Raw driver activity during batches, including idle lanes | 46.39% | 43.01% |
| Median host round trip · 16 MiB each way | 1.96 ms | 4.73 ms |
| Hottest sampled board during film batches | 66°C | 73°C |
| Successfully decoded film takes | 12 / 12 | 12 / 12 |
| Retake set plus first replacement export | 43.08 s | 49.95 s |
| Retake trial · full Ready estimate | $0.02552 | $0.03114 |

The normal signed scheduler allocated exact device sets to internal test instances. The workloads used a standalone worker per active GPU in the existing protected image. These timings include worker startup, model load, sampling, decode and shot checks. The first six shots used six existing reference images. Another six used decoded last frames with continuation prompts. All native film takes had 121 frames at 832 × 480 and 24 fps. Each cut kept 120 frames per take. The 60 s clock starts before the first shot and includes the shorter master. Do not add the two film times or interpret them as pure inference speed.

Only the first 30 s cut has a prorated partial estimate. No separate 30 s rental was charged. Ready figures include post-processing probes, startup inside the rental, export and collection. They exclude pre-Ready provisioning and future idle or storage time. The account-level reference rates come from the [prior hardware matrix](PHASE_25_CREATIVE_WORKSPACE_MATRIX.md). The signed quote and actual rental interval remain authoritative. No paid inference API or customer funds were used.

## Quality review

- The matched films passed full decode, resolution, timestamp and checksum verification. The shore has visible forward movement and the product stays centered. A yellow ribbon crosses the bottle where the prompt requested a light reflection. The lake is nearly still. The longer cut introduces an unrequested foreground object at the glacier. The four-4090 villa continuation jumps to a new pool composition. The five-5080 continuation also has an abrupt change. These are engineering samples, unsuitable as approved customer advertising.
- The edit tests use the same source, same original frame at index 72, identical seeds and 12 steps. Both retain the first 72 original frames as edit decisions and regenerate only the last 49. Delivery re-encodes the video. The pool retake changes the camera direction. The attempted dusk transformation does not reliably create night. A portrait turn drifts in identity, and the text-only coast shot changes framing abruptly. No identity-lock, object mask, physical camera or relighting guarantee follows.
- Generation on the 4080 SUPER at 512 × 288, 24 fps and eight steps took 33.97, 49.42, 67.99 and 90.06 s for 121, 241, 361 and 481 frames. All decoded. The five-second test broke up severely. The longer takes showed progressively weaker motion. The twenty-second take averaged 0.38 grayscale levels of change per adjacent pair on the review grid. No longer native duration has been added to the customer matrix from these tests.
- The advisory checker measures contrast, consecutive near-identical frames, mean frame change and a large single-frame jump at 96 × 54. It flagged the compact five- and twenty-second examples and two takes per matched film. It missed the unfamiliar foreground object. Review remains necessary. The checker never discards a take or charges for a retry.
- A separate Rig 4 5080 produced a verified 3328 × 1920, 49-frame, 16 fps Detail 1 output in 13.78 s including encoding. The source is 832 × 480 at 16 fps. The first export used 24 fps and shortened playback. It is in the archive under `rejected-clock`. A fresh GPU render preserved all 49 frames and the 3.0625 s duration. This is learned spatial enlargement. No frames were interpolated. The separate warm throughput test times rendering and hashing the same 49 frames at every count. It excludes video encoding. No new high-resolution profile has been released.

## Physical inventory and results

Rig 1 has one 4080 and three 4080 SUPERs. The pair was two SUPERs. Four required a mixed allocation. No homogeneous four-card or base pair was possible. Rig 2 has five 4090s. Rigs 3 and 4 have six and five 5080s. Their tests are reported separately. The second 5080 host used the subsequent film-capable harness with the same worker, weights and generation inputs. Only the exact existing approved hosts and profiles can be rented.

| Rig | GPUs | Takes | Batch s | Raw GPU % | Max MiB / GPU | RAM GiB | PCIe ms | Neural fps | Ready USD |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 1 × 4080 | 1 | 36.78 | 54.7 | 13,120 | 14.99 | 3.82 | 8.25 | 0.00263 |
| 1 | 1 × 4080 SUPER | 1 | 37.83 | 50.7 | 13,158 | 16.00 | 5.29 | 8.17 | 0.00328 |
| 1 | 2 × 4080 SUPER | 2 | 34.34 | 50.9 | 13,150 | 22.66 | 4.55 | 15.18 | 0.00573 |
| 1 | 3 × 4080 SUPER + 1 × 4080 | 4 | 37.51 | 53.2 | 13,152 | 44.37 | 4.65 | 27.62 | 0.01249 |
| 2 | 1 × 4090 | 1 | 38.52 | 29.9 | 13,616 | 20.00 | 1.38 | 8.91 | 0.00572 |
| 2 | 2 × 4090 | 2 | 33.27 | 40.4 | 13,616 | 22.52 | 1.96 | 17.79 | 0.01223 |
| 2 | 4 × 4090 · 96 GB | 5 | 78.45 | 22.2 | 13,618 | 56.53 | 1.96 | 26.34 | 0.03869 |
| 2 | 5 × 4090 · 120 GB | — | — | — | — | — | — | — | Thermal hold |
| 3 | 1 × 5080 | 1 | 36.08 | 49.4 | 13,222 | 12.92 | 4.77 | 8.77 | 0.00466 |
| 3 | 2 × 5080 | 2 | 39.23 | 46.7 | 13,222 | 22.93 | 3.58 | 16.37 | 0.00898 |
| 3 | 4 × 5080 · 64 GB | 4 | 40.64 | 45.0 | 13,234 | 44.59 | 3.58 | 26.29 | 0.01766 |
| 3 | 5 × 5080 · 80 GB | 5 | 51.14 | 36.7 | 13,236 | 69.66 | 4.73 | 28.92 | 0.03137 |
| 4 | 1 × 5080 | 1 | 36.78 | 56.4 | 13,238 | 12.07 | 4.74 | 8.89 | 0.00455 |
| 4 | 2 × 5080 | 2 | 38.18 | 48.6 | 13,238 | 22.95 | 3.57 | 15.56 | 0.01140 |
| 4 | 4 × 5080 · 64 GB | 4 | 42.04 | 41.1 | 13,250 | 44.80 | 3.57 | 25.80 | 0.02693 |
| 4 | 5 × 5080 · 80 GB | 5 | 48.35 | 35.8 | 13,252 | 61.53 | 2.41 | 29.47 | 0.02789 |

Each row used Wan 2.2 TI2V 5B, 832 × 480, 49 frames at 24 fps and eight sampler steps. The one-board rows use the same villa. Unless marked as five takes, larger groups render one independent shot per board. A four-board batch of four on the 5080s differs from the five-shot 4090 test. The first four shots on the 4090s took 45.88 s. A four- or five-card configuration never supplies a single flat address space of 64, 80, 96 or 120 GB.

The memory figure is the Linux cgroup high-water mark including file cache through each measured batch, not host-wide physical usage or process RSS. Driver utilization is a sampled diagnostic averaged over the assigned devices. It may underreport activity. PCIe figures use pinned host memory and both directions, with eight iterations per lane. They do not measure collective overhead. Peak telemetry is sampled, not an absolute device limit. [Full timing, metrics and review flags](evidence/phase29/measurements.json) and [individual model, input and output receipts](evidence/phase29/runs.json) are included.

Two of 25 attempts ended before collection (8%). One was interrupted and one failed during frame-rate conversion. All 82 collected takes and eleven masters passed checksum, full decode and timestamp checks against their encoding recipes. Comparing playback with the input rejected one master for altered timing. These checks do not measure creative success. The examples above include visually failed takes. Each paired Pro film, batch and edit trial completed once, which is insufficient to estimate reliability.

## Local planning and a single-GPU film

*Arrival* used the CPU Qwen3 0.6B planner and one RTX 4080 SUPER. The model returned a three-scene script in 25.18 s. The harness assigned three known Image Studio references and split each scene into two sequential 121-frame takes. The second take in each pair used the previous decoded endpoint. The 30 s delivery at 832 × 480 and 24 fps took 502.53 s from planning through verification. The successful full Ready interval was 532.14 s, about $0.02956 at the reference rate. The first interrupted attempt consumed 239.19 Ready seconds and is included in the campaign total.

This is a planner-driven engineering render. A human assigned the references and the camera constraints. There was no automatic visual asset analysis. The camera remains near the facade instead of providing a true aerial, and the building changes at night. Do not equate this output with end-to-end customer acceptance of AI Director.

## Product changes and limits

| Milestone | Verified on the candidate | Outstanding before release |
| --- | --- | --- |
| 29.1 | [Model and licensing investigation](PHASE_29_RESEARCH.md), isolated trials, matched workloads, per-lane counters and release receipts | Signed candidate runtimes for other models, repeated visual and reliability trials, actual FP4 and attention benchmarks |
| 29.2 | One listing, Essential or Pro, signed hardware review, shared editor, responsive preview, optional timeline, one to four takes and automatic review warnings | Base 4080 full package, longer native grants, end-frame and multi-image conditioning, audio-conditioned generation |
| 29.3 | Original media retained, start-frame retakes, interval replacement, original audio timeline, side-by-side or split playback, undo and redo | Verified instruction edits, object insertion, removal and replacement, masks, segmentation, tracking, occlusion handling and stable identity |
| 29.4 | Local plan, guided changes, automatic render plus assembly after the cost review, independent queue eligibility, selected silent scene export and immutable references | Production parallel worker supervision, visual reference selection and assessment, longer reliable cuts, automatic mix, full customer workflow recording |
| 29.5 | Both Pro layouts on physical GPUs, exact board selection, multitrack controls and validated neural enlargement sample | Repeated distributed scalability and PCIe attribution, consistent temporal enhancement, restoration, 4K and 60 fps acceptance |
| 29.6 | Private browser replay, regression suite, real files, fleet audit and founder archive | No production deployment. Signed integrated release and product, quality, access, rollback and operational acceptance are open |

In the previous distributed Wan A14B trials, four 4090s took 237.75 s for text and 231.66 s for image conditioning. Five 5080s took 290.71 s and 293.49 s. These earlier 49-frame jobs used a different pipeline. They cannot establish a scaling factor for the new independent workers. Both 5080 hosts passed five-device allocation in this campaign. Cross-NUMA collectives remain restricted.

The editor uses the same workspace project schema for both editions. Existing access-controlled portable project downloads and imports remain available only where granted. Transfer requires the same account, a compatible destination and enough encrypted workspace storage. There is no automatic cross-rental asset mount. Export a frame for Image Studio and import a permitted image as a reference using the existing file paths. No direct Image Studio handoff or editor change was released. The queue retains serial execution in ordinary customer workspaces.

All 232 selected tests passed in the CPU-enabled environment. Chrome passed 119 isolated lifecycle checks, six workspace title checks and the desktop and phone editing and marketplace flows. Both application bundles and the documentation checks passed. Marketplace guest captures replay the real public catalog from during qualification, so the capacity shown is historical. Quote fault injection and lifecycle checks used local fixtures with no customer credentials. The workspace recording used real generated media and local media processing. It does not show a live customer rent, inference and billing cycle. [Test evidence](evidence/phase29/tests.json) lists the specific checks.

## Operations and rollback

Total reference-rate cost across recorded Ready time was **$0.62943** including both unsuccessful attempts and the rejected export. Even pricing every board at $0.35/h gives $0.78789 against the [previously recorded $3.49676915 internal allowance](evidence/phase28-2/operations.json). These are engineering estimates. No customer credit was debited.

All 25 internal Ready intervals closed. The controller and direct host reconciliation at 00:31:52 UTC found 20 distinct mining containers, 20 positive reported hashrates, zero GPU claims, zero orphan claims and zero active test instances. Every recorded trial confirmed storage release and retained unrelated miner identities on the tested host. The extra Rig 2 miner remained in place during each four-board run. One device was outside all test allocations and retained its miner identity across the campaign. The final sensor snapshot showed three adaptive limit differences, +5 W and −20 W on Rig 2 and +15 W on Rig 3. No manual power setting, safety threshold, driver, runtime, scheduler rule, price, balance, grant or entitlement was changed. Two Rig 2 boards were on thermal recovery hold at the final check. The 5 × 4090 research case remained unavailable. It is excluded from the commercial shape check unconditionally. See the [pseudonymous fleet and interval reconciliation](evidence/phase29/fleet.json).

The only durable operational addition was the already authorized, pinned Wan cache on Rig 4 after backup, manifest and capacity checks. Leave it under normal cache management. No cleanup should delete cached files or modify miners manually. No service restart or release was performed.

Before any rollout, repeat on the assembled signed image, check model notices, restore a test backup, measure repeatability and input fidelity, validate authenticated launch, cancellation, retry, Stop/Start, same-owner transfer, cross-account refusal and rollback. Preserve all prior held features and signed grants. Use an idle canary and the existing per-service release protocol. On regression stop new admission for that release, restore the previous matching gateway, commercial and worker releases and their policy snapshots, and reconcile active workspaces before reopening. Never terminate unrelated rentals to roll back. New queued assembly jobs require dependency-aware workers, so drain or reconcile them before reverting the worker. There is no schema migration.
