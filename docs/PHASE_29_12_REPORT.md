# Coresome Video Studio · Founder screening

31 December 2026 UTC · Phases 29.10, 29.11 and 29.12

**Keep this build in internal review.** The most promising footage combines generated motion with precise art direction, a fixed 3D subject or a tracked matte. Several clean encodes fail their creative brief. The automatic productions are useful first cuts. A founder score, independent creative approval and a customer rollout remain outstanding.

## Where to start

Extract either archive and open `index.html` in Chrome. Select a shot from the menu, pause and step one frame at a time. In the complete edition, use the divider for synchronized comparisons. Open the separate crop links at 100% to inspect individual pixels. Review the untrimmed material in `Library.html`. The Highlights edition uses 540p previews. Full HD denotes the delivery raster of the finished films. Only the Direct HD collection demonstrates native video sampling at that size.

| Screening cut | What to watch and what was done |
|---|---|
| Néri · 18 s | Fresh generated water followed by three full-resolution ray-traced views of one bottle. A human set the arc, macro framing, lights, material properties, editable lettering and trims. The fixed geometry avoids the changing glass silhouette in the diffusion studies. The liquid interior is static. Look at the moving highlights and base. |
| Serra · 30 s | Original green coupe references and new moving coastal shots. Human selection, trims, grade and title. Road motion and the overtaking shot are the strongest cues to depth. The wheel, trim and paint vary across independent shots. This does not certify an exact vehicle model. |
| Silk · 25 s | The aligned editorial version combines new moving footage, a gradual optical-flow slowdown and a synthetic rightward pan across registered plates. Three successive face departures at frames 436, 465 and 481 leave the last 119 frames clear. Compare the earlier horizon defect and both unassisted exits. Check hair, the centre outfit, feet and the transition to open water. |
| Thyra · 30 s | A human selected exterior, pool, interior and dusk studies. Attractive light, weak camera response and inconsistent storey count. Unseen elevations are inferred. |
| Thyra in miniature · 35 s | Seven physical virtual-camera views of one authored 3D model including side, rear and overhead views. This is a separate stylized property. Video-to-video treatments inherit that motion and sometimes distort the roof. There is no survey-grade reconstruction. |
| Ember · 60 s | A new glassworks brief, three planned acts, fifteen independently generated four-second selections, one flagged take and one automatic retake. Original music, algorithmic scoring and selection, fixed lens and title templates. No borrowed footage or manual swaps. The tools and glass change shape and scale. The pipeline was launched in stages by the operator. |
| Rime · 30 s and 15 s | Separate Essential commission with local planning, music and six new shots plus one retake in a single allocation. The shorter cut chooses one shot per act. The original first act specified a lone figure despite the exclusion. A separate bounded replan returned no usable proposal twice and stopped before new video work. The interface returned null for both, so the precise rejection reason for each is unknown. Both original cuts remain on hold. |
| The edit bench · 79.625 s | Thirteen comparisons, 49 source frames each, first at normal speed and again at half speed. Silent by design. This includes protected versions and manual scale corrections. It is not thirteen independent AI successes. |

The five main titles share no raw video with the previous showcases. Earlier internal footage is explicitly identified in editing, browser and historical comparisons. The short Rime edit, alternate fashion cuts, enhanced masters and editing variants reuse their own sources. Retain the per-cut receipts for source, trim, generated or rendered origin and intervention. All campaign and product names are working titles.

## Instruction editing

Six Bernini-R and three VACE outputs were recovered on a single 5080. All nine completed 49 frames. The original beach removal left the hulls in view. The first insertion was implausibly large. The day-to-twilight and room-to-forest edits changed the intended setting but also altered other pixels. The bottle replacement through a moving hand and the moving swimsuit recolour require edge review. No task has the required sample size for an acceptance percentage.

The protected versions of two existing generations retained **every exterior pixel before encoding**. Median decoded exterior absolute error fell from 8.060 to 2.133 for the vessel and 4.804 to 1.953 for clothing, in 8-bit levels. Lossy encoding and matte errors remain visible. Inspect the neck, fingers, straps and adjacent skin. These mattes use case-specific colour keys.

Tracked VACE removal eliminated the bright hull signature in all 49 frames. The tracked region previously contained 313–367 bright pixels per frame. A dim residual remains possible. The insertion and replacement were both oversized. Their improved versions use a manually scaled tracked patch and generated clean water. The per-frame measurements include change outside the mask, edge error and optical-flow differences. Those are diagnostic proxies for visual preservation.

## Product and verification

* The workspace retains Essential on one 4080, 4080 SUPER, 5080 or 4090, and Pro on four 4090s or five 5080s. Prices, quotes, rental review, controls on access and billing policies were left in place.
* The private editor can create a separate local take from a saved moving clip, compare it and replace it with undo. Draw a box or a 3–32 point outline, choose the time range and feather, then request one supported colour change, blur, small removal or night grade. The local operation uses bounded language, tracking and image processing. It cannot perform open-ended semantic replacement. The model-based edits above ran as private experiments. The local editing and media archive settings remain server-controlled and off by default.
* Camera options include lateral movement, reveal and reverse orbit. Review warnings call out black frames and suspiciously flat motion. Before accepting a physical camera move, inspect parallax, occlusion and changing spatial relationships. Head counts and colour patches cannot establish identity or anatomy.
* The export panel groups timeline, selection, editable project and validated media ZIP deliveries. Soundtrack presets and beat navigation use an editable tempo and offset. Six instrumental cues came from local generation. A requested tempo is a guide. The cut receipts include analysis of the resulting recordings. Narration, ambience and effects were outside the new physical samples.
* On loopback, Chrome, Firefox and WebKit completed the desktop dark and phone light paths. The original timed-out attempt and an outline that bled into skin are included. A tighter outline improved the result, with some original colour left on the edge. Tracking support alone did not predict skin spill.
* A ten-second marker clip at half speed reached source frame 239 in 480 output frames over 20 seconds. Audio stayed at 440 Hz with matching end times. Both the new and recovered Chrome projects placed the cue about 2.8 ms late. The standalone render measured 3.0 ms. Other rates, individual selection, framing and linked audio are in the regression evidence.
* The private workspace was tested locally. No live release, entitlement change or production rollback was performed. Keep the existing deployment and release gates. Reverting the application commits or keeping the new switches disabled leaves the existing runtime in place. A signed deployment and rollback drill, complete per-device cancellation and recovery matrix, assistive-technology audit and independent security and visual reviews are outstanding.

## Direct HD, movement and finishing

The two Pro hosts used the same four prompts, seeds, initial images and 18 steps for the native comparison. Both produced all four. The fifth 5080 produced a separate text-only cliff control. Each raw sample is 1920 × 1088 with 121 frames. A five-second presentation uses 120 frames with four rows trimmed from each edge and no enlargement. The car and walkers moved. The crane request scarcely moved, the bottle had a distracting glint and the cliff remained nearly static. Raising resolution did not solve direction. The single 5080 recovery adds one more complete direct sample.

The first single-5080 attempt exited with signal 9 at the 16 GiB system memory ceiling. This is consistent with memory pressure. Without a separate kernel event the exact killer is uncertain. Evicting terminal denoiser weights and bounding decode windows allowed the retry to complete. Never evict weights from a worker which still has a continuation to produce.

Independent workers handle parallel generation. The distributed experiment divided only VAE decoding of an enlarged common latent into five overlapping windows, using per-worker memory and the private workspace. All 983,900,160 RGB channel values matched the serial decode on each host and on repeat. Four workers process five windows unevenly. Five workers can process them together. Include staging, startup and transfer before extrapolating the benefit. The result says nothing about pooling VRAM or distributed denoising.

The first matched fashion sequences showed exactly three visible faces for all of the first 360 frames on both shapes. The 4090 sequence had one four-face detector flag in 600 frames. Inspection at the flagged instant showed two boxes on the redhead. The 5080 version lost sight of the redhead for 48 frames and she re-entered. Neither ended correctly. Across the first 15 seconds the detrended vertical head paths had pairwise correlations of 0.53–0.78. Camera motion can raise all three. Feet often leave the frame. Independent gait has not been established. The prior reported fourth-person failure remains a release blocker.

A destination latent could produce a clear beach by substituting or merging the walkers. That fails the exit test. The next comparison supplies the camera and departure with a moving editorial guide. The initial six short guided trials all ended with a clear last second according to the detector. The complete 30-second trials test the approach and the crossings too. The 5, 10, 15, 20, 25 and 30 second boundaries are inspectable within these chains. They are correlated prefixes, not independent samples of each duration.

Enhanced 3840 × 2160 versions of Néri, Serra, Thyra and two Silk cuts use adjacent frames within shots. The first Serra encode exceeded the size limit. A lower bitrate retry retained every frame. Audio packet and timing checks accompanied these masters. Compare the direct HD crops separately from the cubic resize, temporal enhancement and 24-to-60 fps interpolation. No native 4K sampling is claimed.

## Thirty-second head-to-head

All nine sequences begin with three detected faces throughout the first 360 frames. None produced a four-face flag anywhere in the 720-frame review copies. Six used a motion guide for five windows and extended without it for the sixth. Three used an initial still and generated history alone. Each continuation retained 17 context frames and four complete latent history cells. The untrimmed windows are retained. The complete chains omit replayed context.

**All three unguided exits failed visual review.** On four cards a bright rectangular opening replaced part of the beach. On five cards the central walker shrank into the distance while fragments remained at the edges. With a different initial image the group abruptly became a different person. A face detector alone would have treated the empty end of that shot as a success.

All six guided runs had a monotone sequence of three, two, one and zero detected faces without a wardrobe patch warning. At 32% denoise, both configurations crossed at frames 436, 466 and 482 and had 238 frames with no faces at the end. The stronger 72% pass introduced a distracting dark speck and altered fabric. The two scored Open coast versions therefore use the 32% passes. They share the same composite guide and music. The guide and unassisted controls use different starting images. This demonstrates feasibility of a guided workflow only. It does not isolate a causal effect or qualify an autonomous exit.

**The coast collection** applies an additional exposure and contrast match to the final five seconds of the 4090 version. The Finishing comparisons show this operation on each host. In the 10-second extracts, the largest adjacent-frame mean brightness step from the final join onward fell from 5.76 to 0.62 on the 4090 and 7.21 to 0.68 on the 5080, on a 0–255 scale. Both use a 208 × 120 sample of the decoded pictures. Tonal matching can suppress an exposure jump. It cannot reconstruct detail already clipped. A new review warning separately checks for at least half the small luma image reaching 248 for half a second. Original automatic decisions were preserved.

| Physical study | 4 × 4090 | 5 × 5080 |
|---|---:|---:|
| Direct HD worker wall time | 956.56 s, 4 takes | 990.72 s, 5 takes |
| Direct HD peak per board | 11,576 MiB, 72 °C | 8,870 MiB, 73 °C |
| Thirty-second chains | 24 windows in 671.23 s | 30 windows in 685.17 s |
| Observed windows per worker-group hour | 128.72 | 157.62 |
| Peak per board in these chains | 15,836 MiB, 68 °C | 8,036 MiB, 73 °C |
| Warm median seconds per window | 98.55 | 98.70 |
| Serial VAE decode | 130.83 s | 129.44 s |
| Distributed decode, first and repeated | 47.96 s and 47.63 s | 27.50 s and 27.49 s |
| First decode speedup | 2.73× | 4.71× |

These are measured batch results. They exclude rental preparation and teardown. Four lanes used matched prompts and seeds. The fifth 5080 did additional work and the 5080 workers streamed weights. This comparison does not imply a per-card throughput guarantee. On Rig 2 the fifth miner retained its identity during the successful four-board trials. No GPU reset, driver change, thermal override or global service restart was used.

## Essential and accounting

Each Essential device ran the same three seeds at 18 steps, one car take and a two-window walk. The 4090 kept a larger resident model. The 16 GiB boards streamed weights. The fastest batch here was the 4080 SUPER. One batch per shape and different host conditions are insufficient for a purchasing recommendation.

| Single board | Returned | Batch s | Ready s | Peak MiB | Peak °C | Internal USD |
|---|---:|---:|---:|---:|---:|---:|
| 4080 | 3/3 | 348.24 | 359.19 | 7,938 | 74 | 0.017959 |
| 4080 SUPER | 3/3 | 342.48 | 368.88 | 7,976 | 67 | 0.020493 |
| 5080 | 3/3 | 347.24 | 372.10 | 8,016 | 69 | 0.027907 |
| 4090 | 3/3 | 400.99 | 415.78 | 15,824 | 58 | 0.040423 |

The scheduler and local receipts matched for **31 terminated attempts, 30 closed Ready intervals, $3.47624864 internal rental equivalent and zero customer debits**. The predeclared ceiling was $10.74. Per-host equivalents were $0.084911, $1.609580, $0.262139 and $1.519619 respectively, rounded independently. Physical electricity and foregone mining revenue were not separately metered. No external inference service was purchased. The two editing runs that returned media cost $0.036300 and $0.039973. Their failed starts are additional lines in the ledger. The Ember video run cost $0.212135, with planning and five cues sharing a separate $0.015857 run. Rime's original run cost $0.042701. The repair attempt is counted separately.

Twenty-two attempts returned normally. The SUPER run also returned footage, but an independent rental present at admission closed during the test. The two other miner identities stayed unchanged. Separate scheduler and mining witnesses confirmed release. The coexistence criterion failed. That leaves eight attempts without a complete return.

* One Pro attempt stopped before Ready when an unrelated container changed. It incurred no charge.
* Three execution sessions ended before result retrieval, covering Director, five-card coverage and editing. The ledger includes the time spent. No successful footage is inferred from interrupted sessions.
* Bernini and VACE each had a failed weight transfer. A separate VACE admission refusal created no scheduler attempt or interval. The eventual successful run used bounded verified transfer retries.
* The first Essential direct-HD render exited at the memory ceiling. The separate Rime replan exhausted its two attempts. No result was silently substituted.

The worker receipts contain 198 returned video windows out of 199 reported slots. The 24,806 decoded frames include context. The original automated review marked 92 windows for inspection. No black frame or exactly repeated small luma image was found outside context. The later highlight diagnostic is reported separately. Attempts interrupted before reporting slots remain in the allocation count. Editing, stills, audio and distributed decoder probes use separate receipts. The 344 tests across 50 modules passed in 115.130 seconds. These technical figures cannot establish a creative acceptance rate.

The highest observed workload temperature was 76 °C. The existing 72–75 °C target, adaptive limits, 80 °C emergency protection and independent hardware protections stayed in place. At closeout, all 20 distinct miners reported positive hashrates and shares. The highest closing sample was 74 °C. The controller reported ten healthy, eight actively protecting and two recovering, with all 20 eligible. Adaptive limits differed from the opening sample on nine cards. Seven never-claimed miner identities were unchanged. There were no active test instances, test claims, other active claims, open test intervals, isolation holds or orphans. This run did not induce an emergency thermal event.

## Evidence and decision

See [conditions](PHASE_29_10_PROTOCOL.md), [release floors](PHASE_29_8_GATES.md) and [weight rights](PHASE_29_12_RIGHTS.md). The room links to per-attempt costs, machine-readable review results, regression results and, in the complete edition, generation receipts and fleet reconciliation. The original signed canaries are separate from the installed customer image. Keep the candidate private. The next acceptance run needs verified independent gait, reliable physical camera control across unseen subjects, multi-view identity, robust semantic tracking through occlusion and independent review of whole productions. A 120-second autonomous film, general video editing, unrestricted public access and a founder rating have not been qualified.
