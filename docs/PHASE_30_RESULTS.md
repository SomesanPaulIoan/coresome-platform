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

## More expression, less independent movement

In [the second hardware comparison](evidence/phase30/longcat-across-hardware.json), the full LongCat 13.6B transformer ran two guidance branches concurrently. On the four 4090s each branch used two boards. On the five 5080s each used two private boards and shared the final ten layers on the fifth. The stored FP32 transformer ran with BF16 projections, FP32 reductions and modulation, dense attention, 50 guided Euler steps, shift 12 and guidance 4 with projection. The original photograph, prompts and seed were unchanged. The local Wan 2.1 decoder, source crop, model cadence, guidance, numerical implementation and latent grid differ from the 5B replay. This evaluates the combination.

| One 77-frame take at 1280 × 720, 15 fps | Four RTX 4090 | Five RTX 5080 |
|---|---:|---:|
| Calls per board | 1200 / 1200 / 1200 / 1200 | 950 / 950 / 950 / 950 / 1000 |
| Weight fetch | 901.00 s | 875.12 s |
| Sum of denoising steps | 2,604.83 s | 3,486.53 s |
| Full Ready interval | 3,724.97 s | 4,572.44 s |
| Logical shard transfers | 55.33 GiB | 110.65 GiB |
| Peak board usage in MiB | 17287 / 17209 / 17315 / 17209 | 14207 / 14085 / 9075 / 14085 / 14241 |
| Peak board temperature | 75 °C | 73 °C |
| Internal rental equivalent | $1.448601 | $1.714664 |
| Left–center, center–right, outside ankle correlations | .903 / .964 / .872 | .924 / .933 / .870 |

Both takes returned. Each had three bodies and three face detections throughout. Every walker changed leading side four times. In the second half, watch the left walker glance across at her companions and the middle walker smile. The faces have more life and the surf washes up past their feet. The legs move almost in lockstep. There is no convincing independent rhythm. I would keep the expression as a reference and reject the take for this brief. This is one seed on two systems, zero accepted takes. The mean absolute luma difference was 2.17 codes on 255 and PSNR was 31.01 dB. The slight differences in expression and water did not resolve the shared fault.

The 29.9 opening uses different people and clothing from the green, white and burgundy exit test. Keeping that original composition is necessary to reproduce the earlier result. Never infer that the opening demonstrates the separate 30-second challenge.

## Thirty seconds in motion

The first trajectory comparison used the 5B release across four or five **independent** workers, each sampling six windows in a persistent process. All windows ran 26 steps at 1280 × 736, 24 fps. Each new window inherited four temporal cells. Only the history-only control omitted the separately masked original reference after the first window. Every raw conditioning frame was excluded from delivered time.

* **Four 4090s.** All four trajectories returned. The first five-second windows in the two beach runs had identical file and tail hashes. Both kept the three garment colors in order on all 360 opening frames. The persistent version shows conversations and gestures, then at 17.2 seconds the redhead passes behind the blonde and comes back into view at a much smaller apparent scale. She passes behind the brunette. This is not a credible shared pace or trajectory. The history-only version has all three turn and walk away to the left. Their directions change instead of the camera sweeping past them. There were 178 and 241 final frames with no detected body, respectively. Neither empty beach cures the broken blocking.
* The original detector flagged four bodies on frame 410 in the persistent take. The extra prediction extended from row 454 to 557 in a 640-pixel square detector input. Only rows 0 through 367 contained any picture. The raw report remains available. The exit review excludes predictions wholly outside the image and keeps partially visible people at the border. Visual inspection found no fourth subject there. On the common 480 × 270 aperture the median area with decoded gray at least 250 rose from 0.85% to 65.90% on the persistent take and to 59.05% on the other. The high-key sky alone cannot explain the lost detail in the clothing and surf.
* **Five 5080s.** Four of five trajectories returned. In the persistent beach take the redhead is still visible on the final inherited image and disappears on the very next picture, frame 360 at 15.00 seconds. The instantaneous change is 4.66 times its neighboring median. This is the strongest evidence against treating latent anchoring as a continuity guarantee. The bottle keeps its outline facing forward, but the lighting becomes a series of distracting patches behind it. The model failed to give a convincing view around its side.
* The 4090 villa has just 0.60 pixels of median half-second travel at 960 × 540 and never crosses the threshold. The 4090 car is more convincing, with a fast-moving road and a recognizable fastback as the camera rises and pulls away. Its 16.15 pixels include the moving subject. The requested rear-quarter move never arrives. These are failed camera briefs. The published raw trials are uncorrected.

The full trials cost $1.114543 and $1.170577 internal equivalent, including the lost 5080 control. Rig 2 used 2,865.97 Ready seconds with a 71.92 GiB cgroup peak. Rig 4 used 3,121.54 seconds and reached 80.00 GiB. Sampling and decoding were interleaved within each lane. The five 5080s have separate 16 GiB devices and a separate **80 GiB host RAM** quota. At 22:57:58 UTC on December 31 the rig kernel logged a memory-cgroup kill of python3, 83,886,080 KiB usage against 83,886,080 KiB allowed, 18,938,832 KiB anonymous RSS in the killed process. This matches the time one worker disappeared and its exit -9. No matching GPU Xid or fallen-bus entry appeared in the 22:56:30–22:59:30 query. The batch supervisor returned no usable media from that process. Its receipt assigns exit -9 to the first slot and skips five dependent entries. That accounting does not establish which exact window was in flight. Work on the other four cards continued and produced 24 windows. Both rigs closed each rental and restored mining.

Subsequent independent-worker controls release denoising references and limit concurrent scratch-heavy decodes to two using a process-held lock in the temporary workspace. The denoising configuration is unchanged. Record the wait and cgroup events on new runs. This mitigation does not recover the lost lane or establish that a repeat of the original warm-worker schedule is safe.

Frame review on the 5080s also found a second visible failure. At frames 425–431 the blonde in white fades into the shoreline near center while a figure in turquoise appears at left behind the brunette. Some boxes overlap in the four-body alert on frame 451. It does not establish four distinct simultaneous people. The loss of the original subjects and replacement clothing are unambiguous. All three complete beach trajectories show the expected torso colors for every frame in the first 15 seconds. The 5080 persistent take still ends with 72.67% near-white area. In the 5080 perfume take the median displacement was 0.044 pixels per half second and similarity-transform support was 1.0 at the analysis grid. That is effectively a locked camera. The four fully returned 5080 lanes together with the four 4090 lanes give eight completed sequences in nine starts, zero accepted against the requested briefs. The results are correlated. There is only one matched seed series per subject.

## Larger sampling grid on four 4090s

The direct Wan A14B control produced 49 samples at 16 fps on a 1920 × 1088 diffusion grid in 8,413.23 Ready seconds ($3.271812). Fetching took 722.15 seconds and sampling took 7,534.14 seconds. High- and low-noise forward calls accounted for 2,781.69 and 4,635.08 seconds respectively. All four boards made 800 block calls. The peak board reading was 18,015 MiB, the peak temperature was 72 °C and the cumulative logical shard payload was 349.20 GiB.

The larger image has cleaner hair and facial edges than the smaller 14B take, especially on the middle walker. On the common three-second clock it also loses the smile and relaxed head movement of the 720p version. All three pace their strides together. The ankle correlations at 720p were .730, .734 and .880, rising to .917, .966 and .892 on the large grid. Left, center and right each changed leading foot four times in the new interval. Three bodies and faces were detected on every picture. More frequent steps are not more convincing when weight transfers look synchronized. Keep the 720p expression and the 29.9 opening as references. Reject the HD run as a clear upgrade. The different clip duration changes the noise geometry, so these changes cannot be attributed to pixel count alone.

The 1080p conform removes four rows at top and bottom. Its 4K derivative uses the same motion-aligned twofold reconstruction at 16 fps. Both retain all 49 pictures, including the final one. The maximum absolute difference averaged over a 480 × 270 gray comparison was 1.65 levels across the aligned frames. This tests frame alignment and approximate preservation, not added detail.

## One GPU, independent workers and shared guidance

With the original five-second Maré reference and both prompts, seed 29911 and a 1280 × 736 sample at 24 fps, a [dedicated 4090 and an independent 4090 worker](evidence/phase30/rig2-alone.json) in a Pro rental produced **identical files**. Sampling took 296.79 and 279.46 seconds respectively. The single rental cost $0.037759 equivalent for 388.38 Ready seconds. The full two-wave Pro control cost $0.309738 for 796.47 seconds. It returned seven samples across eight output files. One pair of files is an intentional duplicate.

[Two workers sharing guidance](evidence/phase30/rig2-guidance.json) exchanged 20 pairs of predictions on matching timestep and noisy-latent inputs. Each sent 438,067,840 bytes including comparison hashes. Both decodes of this single sample were byte-identical. The slowest sampler took 151.18 s, including transfer and synchronization. Comparing to the independent worker cuts sampling time by 46%, using two boards. The paired output differed by only 0.919 mean absolute luma levels from the ordinary one, 42.93 dB PSNR. All three versions show essentially the same poses. This is a timing result. No material quality benefit was visible from splitting guidance.

The BF16 cast of FP16 storage verified BF16 inputs and weights in the first attention block. Casting did not recover information absent in the original checkpoint. The 20-step worker, two-way guidance and BF16 cast all gave 3, 4 and 3 leading-side changes. With 32 steps the changes were 5, 5 and 3. Watch the feet around 2.5 seconds and the slight change in head angle. There is more variation, with no decisive improvement to foot contact. The two waves recorded zero cgroup OOM events. One decode waited 39.98 seconds for a slot. The results do not prove safety of simultaneous warm-worker continuations.

## Explicit camera control on the original villa and perfume

Four independent 4090s generated four five-second samples from [the BF16 camera checkpoint](../scripts/phase29audit/optics.json), FP16 UMT5 and the existing 2.2 VAE. All used 1280 × 736, 121 pictures at 24 fps, 50 guided UniPC steps, shift 5, CFG 6. The original source image, seed and both prompts match the corresponding 29.9 opening. The locked and moving versions within each subject differ only in the ray field. Their settings include the per-frame poses, intrinsics and hashes of the projected fields. The 50 camera injections per sample equal the observed attention calls. The rental cost $0.397574 equivalent for 1,022.33 Ready seconds. The highest board readings were 18,570 MiB and 66 °C.

| Take | Tracked motion | Similarity support | Outside a plane by >2 px |
|---|---:|---:|---:|
| 29.9 terrace | 10.38 px | 34.4% | 39.2% |
| Locked terrace | 0.68 px | 92.5% | 3.4% |
| Forward approach | 13.59 px | 18.8% | 71.9% |
| 29.9 glass | 3.67 px | 100% | 0% |
| Locked glass | 3.40 px | 98.7% | 1.1% |
| 27° orbit input | 3.15 px | 42.3% | 40.7% |

Medians across half-second track sets at 960 × 540. A similarity transform allows translation, rotation and uniform scale. The final column measures residuals against a separate projective fit. Neither moving reflections nor a non-rigid generated building prove true camera travel. The angles describe the requested paths. There is no independent 3D scan here.

**Watch Verre at 2–4 seconds.** In the original the bottle slides up, exposing the base but staying frontal. The orbit reveals its right face, shifts the highlight over the copper cap and changes the view through the glass. It achieves this with *less* median displacement. The base is cropped and the reflection eventually bleaches the amber. Near-white occupancy across the whole picture rises from 0.10% in the opening second to 18.51% during seconds four to five and 22.80% on the final picture. This includes the wall. The locked control loses focus. The original still wins for product legibility.

**Watch Casa Lume from 1.5 seconds.** The original tilts, with median center movement of 10.32 pixels vertically per half second. The new push enlarges the projecting white ledge and the slats against the background with changing perspective. Median scale gain is 2.85% per half second versus 0.29%. It loses a clear view of the doorway and does not go inside. The major improvement is directability. These are useful movement studies, with no approved campaign.

## Replication of direct HD on five 5080s

The same 49-frame Wan A14B shot took 10,650.49 Ready seconds ($3.993935 equivalent), including 719.92 seconds to fetch and 9,759.65 to sample. The high- and low-noise calls took 3,621.92 and 6,033.18 seconds. The five cards executed 480, 720, 720, 640 and 640 blocks. The peak board reading reached 15,509 MiB and the highest temperature was 71 °C. Logical activation transfers totaled 438.62 GiB. Separate allocations of memory, extra host transfers and unequal placement all affect the result.

The [two large-grid runs](evidence/phase30/aperture-across-hardware.json) differed by 2.99 mean absolute luma levels out of 255 with 29.81 dB PSNR. Both keep three visible women throughout. On the common 48 frames at 16 fps the 5080 ankle correlations rose from .730, .738 and .880 on the small grid to .926, .960 and .885 in HD. All three walkers change leading foot four times in the large-grid shot. At two to three seconds, the left walker smiles in the smaller take. Her expression remains tense in HD. The same loss of character and independence seen on the 4090s recurs. Neither large-grid take is a clear upgrade. These two observations use the same seed. The 1080p and temporally enhanced 4K versions retained 49 pictures at 16 fps. They do not address the motion problem.

## Precision and refinement at 1920 × 1088

The first wave is an HD factorial comparison with the same 5B FP16 checkpoint, original image and prompts, seed 29911, guidance 3.5, shift 5 and 121 pictures at 24 fps. Each direct take used one board. All four had three bodies throughout and three changes of leading foot per walker. Their relative timing differs.

| Denoising steps | Text checkpoint | Sample time | Left–center | Center–right | Outside pair |
|---|---|---:|---:|---:|---:|
| 20 | Scaled FP8 | 719.37 s | .381 | .224 | .871 |
| 20 | FP16 | 833.14 s | .330 | .245 | .928 |
| 36 | Scaled FP8 | 1,402.56 s | .071 | −.087 | .840 |
| 36 | FP16 | 1,366.41 s | −.002 | −.048 | .907 |

The center walker's second change moves from frame 76 in the replay to frame 82 in the 36-step FP16 text version. The outside walkers both change on frame 59 in that version. More steps produced some separation in the middle but neither change gives a clear improvement in natural movement. Twelve extra face alerts in the 20-step FP16 text version fall in the palms at left, as in the original. The person count does not increase.

The fourth worker on the new rental tried a different approach. Start with the small direct sampling, encode, interpolate the 48-channel latent lattice from 46 × 80 to 68 × 120, restore the original clean reference token and apply 20 further guided steps at 0.32 strength. This took 587.93 sampling seconds beyond the earlier small take. There is **obvious doubling** of faces, bodies and palm trunks. The still anchor conceals the fault at frame zero. The detector still found three bodies throughout and returned only two faces on 15 frames. This is a rejected refinement. The enhanced 4K derivative is retained as a failure example. The rental for three new direct controls and this failed trial was 1,672.14 Ready seconds, $0.650278 equivalent. The first-stage cost belongs to the lower-grid control rental already listed. No interval is counted twice.

## Placement, seed and precision on the 5080s

One [separate single-card rental](evidence/phase30/rig4-alone.json), the independent worker in the five-card rental, and both workers decoding [one shared-guidance trajectory](evidence/phase30/rig4-guidance.json) returned **the same bytes**, SHA-256 beginning 8629d3c6c253. This control uses the historical 5B release at 1280 × 736. Sampling took 265.92 seconds alone, 234.17 independently within Pro and 139.97 on the slower of the two guidance branches. The 20 synchronized exchanges reduced sampling wall time by 40.2% versus the independent worker. Zero changed pixels means zero visible improvement for that comparison.

The BF16 cast produced 3, 4 and 3 leading-foot changes as in the ordinary run. At 32 steps the changes were 5, 5 and 3. Seed 39911 produced 4, 3 and 3 changes, with much less outside-pair correlation (.004 instead of .589). At the end, the left walker turns to look across. It is an interesting alternative to inspect. The center and right walkers still have a correlation of .633 and the strides do not demonstrate convincing foot pressure. This is a second choice from two seeds on one short shot. It cannot establish a dependable success rate.

The single interval cost $0.027634 equivalent for 368.45 Ready seconds. The five-card test cost $0.345427 for 921.14 seconds, including five independent first-wave samples and four distinct second-wave trajectories. The largest decode wait was 81.03 seconds. Both rentals recorded zero cgroup OOM events. Four other mining containers remained unchanged during the one-board trial.

## Targeted recovery and coastal drive

A separate four-board batch on the 4090s cost $0.414881 for 1,066.84 Ready seconds. All four outputs returned. The original cast token in each repair matched the first window's SHA-256, starting 55dd1004cee3. Five other masked tokens came from the final 17 pictures of the third persistent window. The prompt, negative, seed 31103, anchor, history, solver, shift, guidance and steps were identical within the three repairs. The parent stays unchanged. Frame numbers here refer to raw windows. Subtract 17 to find the frame within the synchronized repair.

* Locked pose. The women become transparent, the beach empties and people reappear at left in a new arrangement. There were 38 four-body alerts including the inherited interval in the count analysis. No reliable natural exit.
* Rightward 42° input. In frames 84–124 the blonde crosses the redhead. The redhead's body disappears and a patch of burgundy moves behind the white dress, then alone. Median horizontal center motion was −63.09 pixels per half-second interval with valid fits.
* Rightward 71° input. In frames 76–86 a new figure in burgundy appears over the blonde as the original redhead dissolves on the sand. The camera moves much more strongly (−75.36 pixels) and the empty wave looks plausible. The transition fails. This was generated within the sample. No editorial dissolve was added.

Zero of three repairs pass. No part was spliced into a finished film. The fourth worker used the coastal fastback reference, same prompts and seed as the initial car window. Median tracked displacement of 14.26 pixels per half second combines car and road motion. There is a convincing curve of paint highlights and an active road, but limited change in visible bodywork. The framing remains close to a front three-quarter view. It is insufficient evidence of a controlled lateral pass or a full 30-second drive.

## What fixed the doubled image and improved the product shot

The second 4090 batch combined four new camera samples and four HD refinements. It ran 1,822.19 Ready seconds for $0.708629 internal equivalent. The first wave took 650.81 seconds and the second 895.69. All eight returned and the four refinement inputs matched their parent hashes. These are one-device jobs. This improvement came from changing conditioning and initialization.

**Maré.** The original failed 0.32 route stretched latent features. The replacement enlarges each of the 121 source pictures with a bicubic center fit, encodes the resulting 1920 × 1088 video with a spatially and temporally tiled VAE, restores the clean first-image token and runs 20 diffusion steps at the same strength. The source bytes, seed, prompts, denoiser, solver, shift, guidance and text weights are identical. In the new result, the arcs of palms, hands and faces remain distinct rather than doubling across the frame. The re-encode took 658.28 seconds of sampling. Three bodies were detected throughout. The one fourth-face box at frame 36 begins at (95, 80) on the palm canopy. The lower 0.18 version samples for 733.42 seconds. Both routes use the same amount of source time. This repair corrects an implementation failure. It does not show that refinement improves an already excellent direct HD take, or that it can invent missing performance.

**Verre.** The biggest visible improvement is at 3–5 seconds, when the new orbit holds an amber core without losing the right shoulder and edge. The [fixed area check](evidence/phase30/glass.json) uses the middle 10% of image width and rows 68–84% inside a 16:9 aperture. This exploratory measurement was specified after seeing the problem. It is sensitive to framing, light and the material itself. Every version begins at a median HSV saturation of 1.00.

| Same image and seed | Median saturation during the fifth second | Final frame |
|---|---:|---:|
| Original frontal replay | 1.000 | 1.000 |
| 27° orbit input, guidance 6 | .376 | .235 |
| 27° orbit input, guidance 3.5 | .535 | .404 |
| 16° orbit input, guidance 3.5 | .876 | .843 |
| Same 16° take with generative HD pass | .875 | .851 |

Reducing guidance helped at the same angle. The smaller orbit retained considerably more color and still revealed the side. The light HD pass preserved the appearance. The foot of the bottle is partially cropped. Use the result as an insert, not a finished pack shot. Neither precise label retention nor glass physics has passed.

**Casa Lume.** At guidance 3.5, an oblique advance with counter-rotation shows the corner return, changes the angle of the roof and carries the timber slats across the glass. The unrefined move has 13.69 pixels of median half-second travel with 13.91% similarity support. The refined result measures 14.08 pixels and 14.60%. Look at the right side of the projecting slab compared to the frontal replay. The visible perspective change is useful. The furniture through the windows and the inferred side of the façade cannot be certified against an unseen floor plan. This remains an approach, not a complete tour.

The working files are the original 1280 × 736 generations, the 1920 × 1088 **generative refinements**, 1920 × 1080 conformed masters and motion-aligned 3840 × 2160 **enhancements**. The camera trials are matched on a single seed per subject. Neither finding supports a population-level success rate.

## Whole-rig beach scene on the four 4090s

**First credible complete exit.** The 30-second source is one continuous latent trajectory at 1280 × 720, 15 fps. It is not a native HD film. The three women move past the camera one at a time without the earlier cross-dissolve, unexplained clothing substitution or reversal. The strongest direction appears in the second five seconds. The women exchange looks, the redhead lifts a hand to tuck her hair back and their spacing starts to open up. The performance has independent business beyond the walk itself.

The clean source token and three inherited temporal cells match bit for bit across all five handoffs. Six guided windows gave a single 114-cell sequence, decoded together using the tiled VAE. We excluded one conditioning picture and two end samples to make exactly 450 delivered pictures. No cuts, editorial reframing, hidden crossfades, retiming or interpolation. There were no duplicate decoded pictures. Boundary changes in mean luma difference divided by the surrounding median were 1.28, 1.01, 1.05, 1.03 and 1.05. These ratios look for jumps. They cannot certify continuous acting or geometry.

| Time | What to examine |
|---|---|
| 0–10 s | Three bodies and the expected green, white and burgundy in order on all 150 pictures. Outside ankle correlation drops from .280 in the opening five seconds to .183 in the second five. The center and right walkers still fall into step (.948 in the second five seconds). Footfall timing remains quite deliberate. |
| 12.40, 13.20 and 13.27 s | Three four-body alerts on frames 186, 198 and 199. The extra boxes occupy the leftmost 14, 43 and 47 pixels of the 640-wide detector input, respectively. Inspection of the actual left edge and adjacent frames shows palms and foliage. Retain the detections. No visible fourth walker in those frames. |
| Around 16.6 s | The brunette's trailing foot reaches the edge after the detector loses her at frame 247. The two remaining women still walk independently of her, with a tighter gap between them. |
| Around 21.5 and 23.9 s | The last edge of the blonde's arm clears at about frame 322. Burgundy follows, with the last sliver of arm gone by frame 358. Those are later than the full-body detector losses at 321 and 356. The final five seconds are visibly empty of people. |
| 24–30 s | Focus returns to the surf. The open water holds its color. The previous five-billion-parameter take lost large areas to near-white. |

**Limitation.** The view turns toward the beach to keep the last pair in frame, crowds their heads out of the picture, then sweeps out to sea. It does not keep a single smooth early rotation to the right as directed. The center and right footprints still have similar timing. We have convincing natural egress and improved character action. Exact blocking, detailed foot contact and an uninterrupted, precisely controlled camera path fall short of the whole commercial brief. Visual correspondence is a judgment about these fictional subjects, not an automated proof of identity.

The private run took 17,303.40 Ready seconds, $6.729102 internal equivalent. Fetching took 847.16 seconds, sampling 16,150.12. All four cards made 7,200 block calls each. Logical transfers between shards totaled 370.41 GiB. Maximum board use was 17,653 MiB. The slower scheduler polls reached 72 °C, while the finer in-rental sampler saw **76 °C**. There was no emergency stop. The memory cgroup peak including file cache was 80 GiB and there were zero OOM kills. Independent telemetry's largest memory sample was 60,590 MB. The rental closed, storage was released and mining returned.

The [background tracks](evidence/phase30/rig2-landmarks.json) quantify the reversal seen on review. In all 30 one-third-second observations between 10 and 20 seconds the tracked upper background moved to the **right**. The first clear leftward movement comes on frames 329–334, near 22 seconds. At frames 344–349 the median landmark moves 109 pixels left on a 640-pixel image. The camera has to complete most of its sweep very late. A person moving out on the left can give the impression of a rightward pan well before the surroundings actually move that way. These are screen coordinates. Parallax, moving water and vegetation preclude a precise yaw estimate.

## The five 5080s could not repeat the exit

**Reject this take.** The opening is attractive. Hands meet, hair blows sideways, and the brunette looks at the blonde. The first 150 frames contain the expected three figures and costume colors. In the next interval their step timing draws much closer together. Between 10 and 15 seconds, the three pairwise ankle correlations on tracked frames reach .904, .854 and .924. This moving shot fails in ways a still image would conceal.

| Time | What happens in the 5080 take |
|---|---|
| 13.4–14.1 s | The redhead overlaps the blonde as they crowd the near edge. Two burgundy dresses emerge where one should be white. The group clears much too soon. |
| 15.4–15.9 s | After empty sand, a translucent green dress and body resolve into view on the left. |
| 18.5–19.1 s | A dark-haired figure in a white two-piece appears. This is inconsistent with the blonde in a white dress. |
| 20.6–26.5 s | A large sweep of burgundy fabric passes in front of the sea without a visible wearer. The detector has already reported an empty frame from frame 306. The signal cannot establish a clean exit. |

All 450 frames decoded with no repeats. The inherited context was bit-exact within this take. Boundary difference ratios were 1.29, .98, 1.07, .76 and 1.29. The failures happened despite those checks. The [landmark tracks](evidence/phase30/rig4-landmarks.json) also fail to demonstrate the requested sustained turn.

**Same instructions, different performances.** Over successive five-second intervals the [mean absolute luma difference](evidence/phase30/divergence.json) between the two 8-bit renders was 2.43, 10.12, 28.96, 35.52, 46.55 and 34.38. The relative RMS difference of the newly generated latent cells was .091 in window one and 1.011 in window five. Differences begin before the first handoff. This measures divergence, with no directional quality meaning. The numerical execution path and layer placement differ. One paired seed cannot distinguish their contributions or establish that a GPU family makes better films.

The 5080 run used 24,775.93 Ready seconds, $9.290974 equivalent. Fetching took 876.52 seconds and sampling took 23,552.29. The first four boards executed 5,700 blocks apiece and the last 6,000. Shard transfers totaled 740.82 GiB logically. The peak board allocation was 14,663 MiB. Maximum temperature was 72 °C. The cgroup including file cache reached 80 GiB with no OOM kills. Independent telemetry observed up to 61,900.8 MB of memory. The [measurements](evidence/phase30/measurements.json) preserve utilization readings. Treat driver percentages as diagnostics. Executed layer counts and exact placements are the participation evidence.

One out of two complete 13.6B takes has credible exits. Zero out of two meets the entire brief. There is no accepted commercial second against which to divide cost. Repeating the prompts and seeds alone is insufficient for retaining a successful performance in a longer film. Preserve the actual motion state, the reference and the full history of generation settings.
