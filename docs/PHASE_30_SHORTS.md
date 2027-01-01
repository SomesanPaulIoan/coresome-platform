# Short Full HD clips and the 15-second stopping point

The owner limited the current long-form beach qualification to 15 seconds. Do not start the turn, departure or empty-beach windows in this campaign. Keep both three-window trajectories and their original 228-picture decodes. Deliver indices 0 through 224 at 15 fps. Interpolate the approved way to 450 pictures at 30 fps. Use native frame 225 only as the last right-hand neighbor. Keep the approved five-second reference unchanged. Ending during the walk is intentional.

## Separate short-clip question

Can a customer get a publishable three-second native Full HD clip in around five minutes? The five minutes are a founder observation, with no verified hardware or resolution for that particular job. The founder also observed 50 stills in about 900 seconds. That is 18 seconds per image. The time budget per native video frame depends on native cadence. It is 6.67 seconds at 15 fps and 4.17 at 24 fps for three seconds in 300 seconds. Frames in a diffusion model share compute and context. Dividing by frame count is descriptive, not a way to predict time on a different model.

Use the [previously measured 5B route](PHASE_30_REGRESSION.md) as a challenger. The [publisher](https://huggingface.co/Wan-AI/Wan2.2-TI2V-5B) documents 720p24. Treat direct full-grid operation as a local experiment. Use the [pinned Apache 2.0 weights](../models/cache/wan2.2-ti2v-5b.json), [exact conversion](https://huggingface.co/Comfy-Org/Wan-2.2/tree/5df3a4a3ed0628002308022198249dbbbd045d09) and existing isolated signed runtime. FP16 Wan 2.2 TI2V 5B, scaled FP8 UMT5 XXL, Wan 2.2 VAE. Retain the [license and service conditions](PHASE_30_MODELS.md). Do not enable a new catalog row or change prices.

* Use the original reference image and both opening prompts. Run 8, 12, 16 and 20 UniPC simple steps with CFG 3.5 and shift 5 on each Pro shape. Use the fifth lane on the 5080s for 10 steps. One worker and one independent latent volume per GPU. These are separate candidates, never a speedup from sharding one sample.
* Sample each native 1920 × 1088 × 73 volume at 24 fps and hide four rows at each edge. Compare the first three seconds with the approved 15 fps opening at their real times. The conditioning image, prompts and first seed are identical. The text encoder, video model, frame rate, noise space, sampler and duration differ. A shared seed is not a shared noise field.
* Use 31100 for the cold job, then 31106 for an independent take with the same prompt and loaded models. The warm time includes a different noise realization. Record full worker time to verified local file, sampling, entire batch, rental cost and separate presentation checks. Never divide the batch wall time by the number of clips and call that customer wait time. Browser and remote transfer times require a separate measurement.
* Require three recognizable people with the same clothing, moving naturally, stable hands and feet, changing gestures, convincing contact with the sand, moving air and water and continuous camera tracking. Inspect source and candidate at normal speed and at full size. Retain failures. A low runtime or clean detector trace cannot confer acceptance.
* One signed internal session per rig, after the corresponding 15-second render releases its claims. Maximum 1,620 seconds of work plus 180 seconds reserved for shutdown per rig. Combined session ceiling of $1.375 equivalent at the measured internal rates. No customer accounts or customer charges.

## Short 4090 observations

The [eight complete runs](evidence/phase30/rig2-short.json) all returned native 1920 × 1088 video. Each used one 4090 with its own process. Four simultaneous jobs shared the rental. No GPU was assigned to multiple workers. The common first image and first prompt come from the approved control. A second seed tested each loaded worker. None of the eight 73-picture sources had an exact duplicate. Interpolation was outside the measured times.

| Steps | First take, s | Warm take, s | First sample loop, s | Warm sample loop, s | Peak W |
| --- | ---: | ---: | ---: | ---: | ---: |
| 8 | 299.26 | 239.32 | 190.89 | 165.85 | 241.93 |
| 12 | 363.09 | 285.99 | 263.53 | 216.54 | 258.85 |
| 16 | 473.24 | 433.48 | 365.05 | 351.10 | 209.09 |
| 20 | 359.25 | 336.01 | 272.41 | 271.58 | 328.30 |

The fastest warm file took 3 min 59 s. The eight files took 910.22 s as a batch. All four boards peaked at 16,346 MiB with temperatures of 60, 64, 65 and 65 °C respectively. Ready time was 940.70 s, equivalent to $0.365828 of internal use. Storage was released, one interval closed, four miners returned, and the fifth miner retained its identity. No customer credit was used.

The 20-step worker was faster than the 16-step one on this run. Different boards, measured power and different seed on the warm pass prevent a causal claim about steps or caching. At full size the blonde's eyes are soft and the redhead's smile loses detail. The 8-step trial tends to soften faces further. There is strong agreement between two walkers' footfall timing. Check these features after the following two windows. None of these short previews counts as an accepted fifteen-second take.

## Matched long comparison

Start only after the matching Masterpiece control is complete at 30 fps. Use one internal trial per rig with a 5,400 s work limit on four 4090s and 7,200 s on five 5080s, plus 180 s reserved per teardown. The combined internal ceiling is $4.9375 equivalent. The limits bound work, they are not latency promises. The loader independently rechecks the closed short trial, unchanged production image, cache and thermal guard.

* Use the same image, all three positive prompts, negative prompt and seeds 31100, 31101 and 31102. The 24 fps and 15 fps models have different temporal lattices. Switching instructions at 5 and 10 seconds on Wan is close to the LongCat boundaries at 5.067 and 10.133 seconds. The animation can differ. Do not align gestures by retiming.
* Wan samples 121 pictures followed by two 137-picture windows. Each continuation uses 17 previous pictures, including four whole copied latent cells, plus a clean non-delivery cell representing the original still. Verify each immediate parent digest. Retain the 31 initial cells and only the 30 new cells of each continuation. Decode the 91-cell volume on the original grid. The provisional MP4s supply context only. There are no editorial transitions.
* Compare movement, identities, extremities, expressions, hair, lighting, background geometry, edge behavior and continuity around 5 and 10 seconds. Inspect every candidate, preserve failed jobs and apply interpolation to selected complete trajectories. Select in favor of coherent motion over a small saving in runtime. Keep runtime to first usable native take, whole batch and final presentation distinct.
* For 30 fps output, evaluate the native position 24t for each exact display time t. In fifteen seconds there are 90 common timestamps and 360 new predictions, including the last one between native indices 359 and 360. Use the approved RIFE network in both temporal directions with complementary fractions. Average the predictions and preserve original YUV samples as encoder input at common times. Use the same CRF 9 playback profile. Confirm 450 distinct decoded pictures and inspect the resulting motion.
