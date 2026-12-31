# Coresome Video Studio • private quality study

**The first large-model comparison improved expression and arm movement. It did not solve independent walking, camera travel or source detail.** Keep the approved customer configurations and existing release restrictions. Do not select a production architecture from one short scene.

Read the [regression analysis](PHASE_30_REGRESSION.md) first. The matched replays establish an exact starting point. The [test protocol](PHASE_29_QUALITY_PROTOCOL.md) defines what counts as a creative failure. The [model investigation](PHASE_30_MODELS.md) separates private test components from unapproved deployment paths.

## What changed when one generation used the whole rig?

Every original first-wave file was reproduced byte for byte, including 1,089 decoded frames across the [four 4090](evidence/phase30/rig2-reproduction.json) and [five 5080](evidence/phase30/rig4-reproduction.json) replays. In that experiment one GPU ran each sample. New replays cost $0.330986 and $0.408337 equivalent for the entire four- and five-take waves respectively.

The 14B experiment assigned every card to one latent trajectory. It kept the original Maré image, both prompts and seed 29911. Wan 2.2 I2V A14B ran two sequential FP16 experts with full FP16 text weights, 40 guided UniPC steps, shift 5 and CFG 3.5. Thirty high-noise and fifty low-noise forward passes include both guidance branches. Each pass traversed all forty blocks. No board held the aggregate workspace. Transfers passed through the host between contiguous shards. There were no cross-NUMA collectives or parallel attempts in these two rentals.

| One 81-frame sample | Four RTX 4090 | Five RTX 5080 |
|---|---:|---:|
| Calls per card over both experts | 800 | 640 |
| Seconds fetching verified weights | 873.87 | 760.35 |
| Sampling, including expert change | 4,264.05 s | 5,547.32 s |
| Full Ready interval | 5,283.76 s | 6,474.21 s |
| Logical tensor transfers via host | 249.20 GiB | 313.04 GiB |
| Peak board usage in MiB | 12605 / 12605 / 14913 / 12605 | 10993 / 10993 / 10993 / 10993 / 13193 |
| Peak board temperature | 73 °C | 72 °C |
| Cgroup memory peak incl. file cache | 80 GiB | 80 GiB |
| Internal rental equivalent | $2.054795 | $2.427830 |

[Hardware and motion reports](evidence/phase30/walks.json) include per-stage traces and sampled PCIe throughput. Logical transfers count tensor size once at the shard boundary. The physical host bridge involves a readback and a new upload. Throughput snapshots are not integrated bus totals. Cgroup peaks include reclaimable cached pages. The 80 GiB limit was reached during these runs, a material headroom concern even though both completed. All nine GPUs returned through normal termination before reuse on their respective rigs. The independent fifth miner on the 4090 host continued running.

The [same-model comparison](evidence/phase30/experts-across-hardware.json) found a mean absolute difference of 0.885 luma codes out of 255 and luma PSNR of 41.33 dB across every frame. The files are different. The nearly identical composition and limb timing offer no evidence of a creative win from the fifth card. One pairing cannot estimate seed-to-seed reliability. The measured result applies to this sharding method only.

## Watch the feet, wrists and expressions

The shorter 14B cadence is 16 fps at 1280 × 720, compared with 24 fps and 1920 × 1088 for the original 5B. Compare the first five seconds in real time. There is one extra frame in each original. The side-by-side file uses a common clock, with no synthesized motion. The different grids, rates, input processing, latent spaces and schedules preclude attributing the difference to model size alone.

* In the 14B take the left walker begins to smile, the center walker tilts her head, and the right walker blinks and lifts her chin near the end. Arms travel farther. Look at the center hand around three seconds. The source feels more animated, though facial detail and foot edges are softer than in the replay. The camera holds the group tightly. The scene still has a posed quality.
* All 81 frames on each rig had three detected bodies and three face detections. No exact duplicate, black frame or large limb-length discontinuity was flagged. The 5B original had three bodies in each of 121 pictures. Some extra face detections on the left overlapped palm foliage. The false positive illustrates why counting face boxes alone is unreliable.
* The left, center and right ankle-height signals changed leading side 4, 4 and 5 times on both rigs, compared with 3, 3 and 3. These are projected changes, not physical footfall measurements. Center wrist excursion rose from roughly 4% to 14% of detected height. The outside pair's ankle correlation fell from about 0.87–0.88 to 0.735, but left and center rose from 0.38–0.41 to over 0.81. The first detected changes for all three walkers are within two frames of each other. Independent timing remains unresolved.
* Both large-model attempts returned. Neither is accepted as a premium replacement for this shot. The two trials test one creative seed. There is no defensible cost per accepted second at zero accepted seconds.

## Why the camera needs a separate control

Measure tracks at 960 × 540 and inspect the actual image. The original Verre macro has a median similarity-transform support of 1.0 on both rigs. Its small move can be explained by reframing. The earlier villa terrace has about 0.34 support with roughly 10 pixels of tracked movement per half second. It shows a changing roofline and relative movement between nearby and distant features. A lower fit also arises from motion of foliage, highlights or deformation. It cannot certify 3D geometry.

In contrast the matched 29.12 villa crane prompt produced median half-second travel of about 0.83 pixels at the smaller grid and just 0.032 at the large one on both rigs. The tree and pool move locally while the roof and openings scarcely change. Neither version delivers the requested crane shot. The blue perfume test asked for a fixed camera, so its lack of camera travel is consistent with the brief. The reflected light must be judged separately.
