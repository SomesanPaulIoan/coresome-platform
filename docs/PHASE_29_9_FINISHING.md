# Private finishing experiments

## From generated pictures to a timeline

`scripts.phase299.master ROOT TARGET.mp4 rig2-first/stride` checks the closed internal receipt, exact worker, grid, length, artifact digest and input clock. For a five-second standalone take it encodes [0,120) at 24 fps. Ten seconds uses [0,240). Only the four rows at each edge are removed, with corresponding chroma rows. Delivery is a fresh H.264 encode. Decode the result, check the number and timestamp of every picture and compare each side of each cut against the selected source. Endpoint luma error must remain below five levels. The original, including any extra context, stays available.

For a chain add the child take names and `--chain`. The first five-second parent uses [1,121) to include the last picture seen by the child. Later clips remove every one of their 9 or 17 context pictures. Each immediate source name and hash must match. This produces the requested duration on a continuous clock. It does not repair errors made during inference.

## One guided colour selection

On the 4090 walking take, select the teal fabric at (1260, 450) on the first 1920 × 1080 picture. Use a colour sample, a connected selection and optical flow to track the region. The first implementation picked up reflected colour on the inside of the forearm around picture 25. Removing narrow connections and checking the component against the transported prior mask kept that reflection out of the revised selection. The reflection itself remains teal. This can look inconsistent after recolouring.

[Revised track and output receipts](evidence/phase299/violet.json) cover 120 pictures. Minimum overlap with the transported estimate was 0.9674. Maximum luma deviation was 0.49 levels. The pre-encode check compared every RGB sample outside the feather with the input and found zero changes. Compression can still change decoded neighbours. No human ground-truth mask was used. This is a colour-guided edit on one distinct garment, with a fail-closed check when tracking breaks. It does not establish semantic segmentation, physical relighting or reliable occlusions. The room preserves both versions of the mask. Reproduce in a new directory with `scripts.phase299.wardrobe ROOT OUT`. Neither study is a new customer operation.

## Held-out restoration study

The previous temporal detail pipeline improved the lagoon but lost spatial fidelity on the curtain. Test a separate small, learned 2× reconstruction from aligned neighbouring patches. Use only two existing private pairs for fitting, the Phase 29.7 lagoon and curtain with their 29.8 degraded encodes. Neither can count as validation. Freeze the resulting coefficients before scoring the new walking, daytime facade and perfume shots. Never use these validation targets for inference. Each evaluation takes the first 120 pictures of a different 1920 × 1088 source, crops four rows top and bottom, reduces to 960 × 540 and simulates a low-bitrate upload at CRF 31. Use the same CRF 16 output encoder for Lanczos, spatial Detail 1, temporally aligned Detail 1 and the new experiment.

Require no worse mean temporal luma error or 95th percentile temporal error, no lower PSNR or block SSIM than Lanczos on **each** held-out take. Report all four metrics separately. Also inspect moving boundaries and smooth textures with synchronized playback. A pass in this small experiment cannot qualify a preset. Changing a method after seeing validation results requires a new untouched set. Training and evaluation stay outside all commercial paths.

## Temporal interpolation

[Withheld odd frames](evidence/phase299/holdouts.json) cover 60 pictures per scene. At each missing instant the inference routine sees the two bracketing pictures, never the missing reference. On the walk the mean luma error on moving pixels fell from 7.65 with a blend to 3.38 with RIFE. On the facade it fell from 9.23 to 2.87. The interpolator beat the blend in whole-picture luma error on all 120 withheld images from those two shots. It lost on 50 of the 60 perfume images. The average moving-region error rose from 5.83 to 6.40. A single always-on inference recipe is inappropriate. The source and reconstructed sequences are separate from the speed correction.

## Results of the held-out restoration study

Fitted 1,440,000 locations in the two earlier sequences using deterministic sampling. The [frozen filters](evidence/phase299/patch-fit.json) estimate the four output luma samples inside one source pixel from a 5 × 5 neighbourhood and a second 5 × 5 neighbourhood of motion-compensated changes. Forward and inverse flow have to agree. Cuts and disocclusions lose neighbour support. A continuous weight based on local variance mixes two linear estimates, with the original colour retained. There are no downloaded weights and no face synthesis.

| Unseen take | PSNR dB | Block SSIM | Mean temporal error | 95th percentile temporal error | Decision |
|---|---:|---:|---:|---:|---|
| Walk | 32.948 → 33.144 | .927534 → .929705 | 1.99250 → 1.94764 | 2.34700 → 2.27099 | 4 of 4 |
| Facade | 28.861 → 29.132 | .890768 → .893192 | 4.58809 → 4.48131 | 5.13411 → 5.00394 | 4 of 4 |
| Glass | 35.133 → 35.172 | .960353 → .959812 | .90251 → .90049 | 1.20466 → 1.20295 | Hold |

The arrows compare Lanczos to the fitted reconstruction. The [four-way results](evidence/phase299/restoration.json) include conventional spatial and aligned model baselines. Only two of three cases met all four thresholds. The temporal error is the absolute change in luma residual against the known target, averaged over pixels. Inspect walk frame 95, facade frame 70 and glass frame 83. The new estimate gives a modest improvement in the slats. All methods lose the fine strands of hair, facial detail and the brushed texture of the copper cap. This is a material limitation even where all metrics pass. Six full-length split views, each with 120 pictures per side, played in Chrome with zero dropped presentations reported and 17 ms 95th-percentile clock difference. No claim of 4K detail recovery follows from the 2× low-bitrate test.

## Motion confidence and 4K viewing copies

The new interpolation experiment uses bidirectional optical flow on a half-width copy and local brightness differences to weight the inferred midpoint. It blends the two sources directly in low-motion regions. It leaves each supplied endpoint unchanged. No reference picture participates in the estimate. The first three cases informed this design. Three different subjects from the ten-second jobs provided a second check. All [360 withheld samples](evidence/phase299/adaptive.json) use the same second-stage recipe and input pairs as the controls in their folder.

| Moving-pixel mean absolute luma error | Blend | RIFE | Adaptive | Role |
|---|---:|---:|---:|---|
| Glass | 5.8262 | 6.3972 | 5.4591 | Development |
| Three walkers | 7.6507 | 3.3811 | 3.3583 | Development |
| Villa | 9.2303 | 2.8686 | 2.8679 | Development |
| Prism | 8.7506 | 10.6121 | 8.8311 | Additional check |
| Portrait | 6.3505 | 6.0932 | 5.3990 | Additional check |
| Atrium | 7.2144 | 7.2485 | 7.0826 | Additional check |

The mask reduced moving-pixel error relative to unmasked RIFE on all six, with an especially small difference on the villa. It beat linear blending on five of six. Prism still lost to a simple blend. Whole-frame luma error also increased against RIFE on the atrium and prism. This is a private experiment. No customer preset or speed control has changed its interpolation policy.

The three 3840 × 2160 patch reconstructions use the frozen filters on the five-second HD walk, facade and perfume. Each has 120 pictures and carries the input and filter hashes. The 300-picture 4K 60 fps walk is a separate Detail 1 and RIFE pipeline. All four are enlargements. The 540p challenge measures recovery against a real HD target. There is no independent UHD ground truth for these four files.

## Motion at a continuation

The first walking child uses nine pictures of the preceding shot. The separate deceleration request gets seventeen. The perfume child uses nine. The generated histories differ a little from their sources and are entirely excluded from the delivered cut. The raw ten-second comparison retains the final parent picture and all 120 new ones. The first jump was largest in the longer-context walking branch. The two instructions differ, so this does not isolate a causal effect of context length.

The first repair reconstructed just two pictures after the cut. In all six trials this deferred a visible jump. The second estimated motion over nine intervals, reassigned presentation positions along a monotone curve, then interpolated adjacent pairs. The third kept this timing and limited inferred corrections to local motion, blending in the original YUV domain elsewhere. All endpoints, output clocks and lengths were checked.

| Peak change relative to local movement | Direct | Two replacements | Balanced timing | Local motion |
|---|---:|---:|---:|---:|
| 4090 walk | 1.925 | 2.464 | 1.511 | 1.617 |
| 5080 walk | 2.107 | 2.660 | 1.505 | 1.671 |
| 4090 slow down | 3.134 | 3.708 | 2.002 | 1.902 |
| 5080 slow down | 2.968 | 3.519 | 2.108 | 2.081 |
| 4090 bottle | 2.318 | 3.032 | 3.270 | 1.879 |
| 5080 bottle | 2.474 | 2.906 | 3.279 | 1.792 |

The [full-window check](evidence/phase299/junctions.json) uses the same direct local median as denominator for all four columns. Its ten intervals include the return to untouched motion. The initial four-interval estimate in the early media sidecars is superseded. The local variant reduced the original peak in six of six cases, though the second method better preserved the pace of steady walking. All six full-length split views for the local method played in desktop Chrome with zero dropped presentations reported and 17 ms 95th-percentile presentation difference. Watch for edge doubling, the apparent distance to the walkers and the lack of actual product motion. This evidence is advisory. Reconstructing a join cannot make a model obey a camera instruction. All derived comparisons remain private and are marked as interpolated.

## Controlled shake results

The [known-motion study](evidence/phase299/steady.json) retained the same 96.667% field of view for the untouched, shaken and corrected versions. Each five-second input was subjected to repeatable whole-pixel translation. The estimator received only the displaced pictures. It fits perimeter movement with forward and backward tracking, rejects insufficient support or a major discontinuity and removes short-period deviation from a 17-sample symmetric path. Linear travel is preserved by construction. The border check includes the correction, the synthetic displacement and the interpolation footprint. All nine 120-picture files decoded with their expected clock.

| Subject | Vibration RMS in pixels | Residual RMS | Reduction | Temporal luma error before → after | Adjustment on untouched source |
|---|---:|---:|---:|---:|---:|
| Walk | 5.657 | 1.140 | 79.85% | 6.686 → 1.196 | 0.351 px RMS |
| Villa | 5.752 | 0.806 | 85.98% | 16.305 → 2.662 | 0.152 px RMS |
| Glass | 5.745 | 0.878 | 84.71% | 3.081 → 0.639 | 0.070 px RMS |

Three of three cleared the synthetic study threshold. Motion on the untouched walk can still influence the estimate. The residual includes independent subject movement and tracker noise. Rotation, real handheld footage, scene cuts in production material and user-controlled crop limits require separate evaluation before shipping.

## Selective water repair

The opening aerial also provided a short local removal study. I outlined the hull, mast and mooring line relative to the original hull centre and selected the first three seconds where the shape could be tracked. The centre moved from approximately (1346, 869) to (1280, 857). The matte followed a measured centre with short symmetric smoothing. A harmonic fill uses uncontaminated boundary colour and a moving patch of nearby water supplies high frequencies. This is a guided visual-effects operation. It does not infer general object semantics or use a new generative checkpoint.

All 72 images were unchanged outside the feather before encoding. The two other boats remain. Check the softer patch above the hull at two seconds, where textured water crosses the mast. The tracker intentionally stops on an inadequate observation. It cannot safely cover the entire original ten seconds as the model changes the yacht into ripples. The room includes the selection, the rendered water and the original. The first automatic assembly preserves the actual disappearance.

## Printing on moving glass

A manually designed copper mark follows the moving bottle. A point inside the liquid seeds a saturated amber component. A reflection near the neck reached the same component in picture 16, separated from the body by 25 narrow rows. Filtering for one continuous vertical run with a wide, stable central band fixed the false shoulder acquisition. The print uses the median side walls, a smoothed subpixel centre and width and a translucent ink response to the light behind it. The tool refuses target loss, interrupted bodies and abrupt jumps. It does not infer a 3D surface or handle occlusion by fingers.

Both [matched transfers](evidence/phase299/ink.json) cover 120 pictures at 24 fps. Each centre travelled about 79 pixels vertically and 14 horizontally. Maximum centre disagreement between the two runs was 0.5 px horizontally and 0.9 px vertically. This measures repeatability on a single common prompt, seed and reference. It cannot establish physical placement accuracy on a new bottle. No pixel beyond the ink coverage changed before compression. Compare the full shots in the screening room. This is a deterministic compositing study separate from generative insertion.

Reproduce with `python -m scripts.phase299.packshot ROOT rig2 NEW_FILE.mp4` or `rig4` and run `tests.test_phase299_packshot` in the private finishing environment. The two controlled checks cover linear translation, a reflected stripe, shape loss, occlusion and a tracking discontinuity. No checkpoint, serving route, customer feature or installation change is involved.

## Group framing study

Before measuring the next framing treatment, hold the untouched walk, its first continuation and the alternate deceleration on both configurations. Use the same three first-picture selections and a constant output aspect ratio. A useful treatment must reduce median horizontal group-centre error and median relative span error by at least 50% each, cap scale at 1.25, preserve the picture count and avoid cutting into the visible heads and feet. Check previously unseen pictures manually. Do not equate steady screen position with a moving physical camera, proof of identity, natural anatomy or successful deceleration.

### What changed on screen

The [four measured comparisons](evidence/phase299/group.json) use a normalized template match around three manually selected heads in the first frame. The camera fit uses the outer pair, their apparent sizes and a smoothed path. The path is constrained to the source raster. Measurements were repeated on the decoded results. They are an internal check using the same measurement method. The method is a screen-space tracker and makes no face identification decision.

| Request | Device | Median horizontal offset, px | Median span error | Peak zoom |
|---|---|---:|---:|---:|
| Hold pace | 4090 | 38.05 → 1.59 | 4.96% → 0.60% | 1.1723× |
| Hold pace | 5080 | 37.75 → 1.42 | 4.95% → 0.68% | 1.1728× |
| Slow | 4090 | 36.89 → 1.42 | 5.00% → 0.79% | 1.25× |
| Slow | 5080 | 36.31 → 1.85 | 4.99% → 0.83% | 1.25× |

All four improved both medians by more than half, retained 240 pictures each and played side by side in desktop Chrome. All four reported zero dropped presentations and 17 ms 95th percentile display mismatch. At five evenly spaced inspections per clip I saw the three heads and feet inside the frame. The slower branch comes close to the lower edge around picture 179. Its last spacing shrinks to 528–534 pixels even after correction, compared with about 588 pixels at the start. The limit prevents over-cropping. The near foot and planted ankle sometimes merge with their reflections. The camera treatment does not fix that defect or prove that the performers stopped. Low-confidence matches and large jumps stop the study. Keep the separate originals for review.

Run `python -m scripts.phase299.group HD_SOURCE TARGET` using an independently verified master and sidecar, or use `--plan` for the geometry estimate only. A 25% maximum zoom is specific to this experiment. Nothing was added to the customer camera selector.

## The two fifteen-second edits

**Maré** opens on the island, cuts to the three adult walkers on picture 26, then moves to surf on picture 264. A first pass through the direct continuation lost subject scale. The chosen treatment uses the timing experiment for the 4090 walk, interpolating pictures 120–127 of the working shot, followed by the measured crop. Its median centre error was 1.592 px and its span error 0.597%. The edit uses 238 of 240 pictures of that version. It is an assembled cut with a digital tracking move. The model failed the separate exit request. The surf is deliberately quiet and the lettering uses dark ink over light sand. The original score and a separate local surf bed are editable sources.

**Verre** uses two distinct ranges of refracted amber light, 45 early flower pictures, the beginning of the generated turn and the complete printed product shot. The first proposed cap framing was larger than the editor permits and was rejected before rendering. The final crop uses 150% scale with top alignment. The camera experiment rotates the bottle too far while the background does very little. I kept an early view of the cap and shoulder and left the narrowing lower bottle out of this cut. Watch the entire Orbit take to judge the defect. The closing shot uses the tracked transfer. It is a five-shot edit with four unique starting sources, a six-picture transition and a local instrumental score.

The two files each contain 360 pictures at 24 fps and 15 seconds of stereo audio. Score alignment at 1, 7 and 12 seconds had zero measured shift in both, with a minimum normalized correlation above 0.998. The onset search favoured 160 and 134.83 bpm respectively, with modest correlations of 0.332 and 0.195, versus the 120 and 100 requests. I treated attack locations as timing hints. The evidence does not establish exact tempo, music originality or commercial clearance.

Regenerate the timing treatment with the private cadence experiment and run `scripts.phase299.group` on its verified pace file. The finished variant has its own Motion directory and carries both the direct and the timing source hashes. Run `python -m scripts.phase299.cuts ROOT mare verre` in a fresh output set. The converter rejects altered parent hashes or changed interpolated intervals. The projects are review decisions, not authenticated customer asset transfers.

## Full-length enhanced 4K masters

The [film checks](evidence/phase299/films.json) cover six HD edits, including rejected first assemblies, and three enhanced versions. The UHD sources are the finished HD edits, including titles and transitions. They are explicitly labelled as enhanced. The small learned filter bank uses aligned temporal neighbours, with no neighbour borrowed across a cut or a dissolve boundary. The training and holdout comparison above limits what this treatment can claim about restoration.

| Film | Pictures at 24 fps | CPU elapsed seconds | Maximum mean luma difference |
|---|---:|---:|---:|
| Casa Lume | 720 | 731.311 | 3.3845 |
| Maré | 360 | 378.282 | 2.1870 |
| Verre | 360 | 366.086 | 1.5504 |

Each 3840 × 2160 master was decoded alongside the HD parent. Every timestamp matched. The luma difference is measured after reducing both to 480 × 270. This checks alignment and gross changes only. The stereo AAC data, packet times and durations matched the HD source for all three films. The final signal metadata identifies the measured limited-range conversion on these authored edits. Hashes of the decoded YUV planes before and after the metadata repair matched on all nine exports. Generated camera originals remain untouched.

For a fresh experiment use `python -m scripts.phase299.film_uhd ROOT casa-r2 --ffmpeg PATH` after the private reconstruction and editorial steps. Run `python -m scripts.phase299.colour_master ROOT PATH casa-r2` and repeat with `--uhd`. The latter tool only handles our verified private compositor outputs. Applying these tags to arbitrary imports could introduce a colour error.
