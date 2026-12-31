# Why the newer films looked worse

**The quality target changed during production.** Both campaigns used the same Wan 2.2 TI2V 5B FP16 denoiser, FP16 video autoencoder and scaled FP8 E4M3 UMT5 XXL text encoder. The strongest 29.9 films came from direct 1920 × 1088 samples. In 29.12 the production cuts used 832 × 480 diffusion sources, only 19.1% as many pixels. They were cropped and enlarged for HD. The 1088-line studies were separate technical tests. No 29.12 founder cut used those renders as its primary generated footage. Neither campaign used multiple GPUs to denoise a single film take. Four or five independent workers improved concurrency. No evidence supports a direct visual benefit from that concurrency.

The earlier films had limitations too. The Maré walk uses a short overlap, editorial reframing and eight interpolated pictures. The beach cutaways avoid an unsuccessful continuous exit. Casa Lume cuts away from a disappearing boat. Its automatic counterpart draws on related compositions and original assets. The bottle's typography is tracked in post. Matching those edits requires matching the sources, framing, selection and finishing as well as model weights.

The two phases also differed in negative conditioning. The 29.12 chain added explicit exclusions for duplicates, changing clothes, synchronized marching, static photographs and other artifacts. The eight grid pairs use that same extended text on both sides. The opening replays use the shorter 29.9 text. Revision 2 of the register corrects the negative field for the 199 chain records using the actual [worker template](../scripts/phase2912/lanes.py). No video, cost or seed changed.

## Read the records

[Shot register](evidence/phase30/productions.csv) joins every use of a raw take to its master, including the eight enhanced versions. [Full lineage](evidence/phase30/lineage.json) records the source timings, frame ranges, output hashes, reference hashes, positive and negative prompts, seed, sampler, steps, guidance, shift, overlap, latent carry, guide, tile and offload options, timings and parent rental. Search by cut key for the join. Frames are zero-based. Blank optional fields mean absent or unavailable. Model file paths, sizes and digests are under components. See also the [cache declaration](../models/cache/wan2.2-ti2v-5b.json). The denoiser begins with SHA-256 456f9013, UMT5 with c3355d30, VAE with e40321bd. The pinned conversion revision is 5df3a4a3ed0628002308022198249dbbbd045d09. Precision describes stored weights. Historical receipts do not prove the precision of every arithmetic operation.

The table reports total worker seconds for the unique raw video sources drawn on by each edit. Lane USD applies the rate of one allocated card to those seconds. Simultaneous work, shared sources and discarded sections make this different from both elapsed time and rental cost. Excludes planning, scoring, partial setup, 3D rendering, CPU work and finishing. For Bernini only sampling time was recorded. Do not add rows. The [29.9 ledger](evidence/phase299/accounting.json) totals **$6.70040087** in ten rentals. The [29.12 ledger](evidence/phase2912/accounting.json) totals **$3.47624864** in 31 scheduler attempts, 30 paid internal intervals. These include unsuccessful tests. There are no separate film invoices. The equivalent excludes lost mining and power. There were no customer charges.

| Cut or alternate | Raw video takes | Source GPU s | Lane USD | What reached the edit |
|---|---:|---:|---:|---|
| 29.9 Casa Lume, first and revision | 7 each | 10998.83 | 0.92148 | UHD version of revision. Same sources, revised trims |
| 29.9 automatic, first and revision | 6 each | 10013.72 | 0.82648 | Reordered assembly, same takes |
| 29.9 Maré | 4 | 5082.69 | 0.47037 | Stride plus nine-frame context continuation, island and surf. Also UHD |
| 29.9 Verre | 4 | 4339.58 | 0.40132 | One source reused, DPM++ 2M orbit attempt, tracked brand. Also UHD |
| 29.12 Néri (glass) | 1 | 84.28 | 0.00819 | Three seconds of generated water. Three authored ray-traced views occupy the other 15 s. Also UHD |
| Serra (road) | 9 | 838.45 | 0.07199 | Ten selections including repeated chrome. Also UHD |
| Thyra (villa) | 9 | 982.21 | 0.09117 | Inferred views. Also UHD |
| Thyra miniature (villa-model) | 0 | 0 | 0 | Seven authored 3D shots. No diffusion cost assigned |
| Silk, 4090 | 5 | 488.52 | 0.04749 | Unguided, 25 s. Also UHD |
| Silk, 5080 | 5 | 646.60 | 0.04849 | Alternate unguided 25 s |
| Silk pan and final | 5 each | 536.14 | 0.05212 | Two-plane pan and optical-flow timing. Also UHD of final |
| Silk guided 4090 and Silk coast | 6 each | 666.43 | 0.06479 | Edited future guide frames in first five windows. Coast adjusts final exposure |
| Silk guided 5080 | 6 | 680.94 | 0.05107 | Same guided design |
| Ember | 15 | 1361.29 | 0.13235 | Independent four-second selections |
| Rime and 15-second cut | 6 / 3 | 588.15 / 294.29 | 0.03267 / 0.01635 | Independent shots and three-shot extract |
| Edit bench, first and plus | 6 / 9 | 368.81 / 787.41 | 0.02766 / 0.05906 | Includes composited derivatives and replay. Sampler-only timing for six edits |

All listed primary masters are 1920 × 1080 at 24 fps. Each UHD derivative uses the same local twofold temporal reconstruction on the edited HD master, model hash 75ccb509…c544. This is post-production. All 29.9 source films use 16–20 steps with either 121, 129 or 241 frames, generally UniPC simple, CFG 3.5 and shift 5. Headland uses CFG 5 and shift 8. The 29.12 cuts generally use 18 steps with 121 frames or 137 including 17 frames of context. Ember uses 97 frames, Rime 16 steps. Guided Silk uses 14 steps and a 32% treatment of the first five blocks. Adjacent-window VAE decoding conserves memory. It does not regenerate fine structure missing in the initial sample.

The editing reel uses one RTX 5080 per job. Bernini-R 1.3B uses two pinned shards cast to BF16, 544 × 320 × 49, 24 shifted Euler steps, CFG 4. Wan 2.1 VACE 1.3B FP16 uses 832 × 480 × 49, 28 UniPC steps, CFG 5. Both use shift 5. Bernini and VACE share the 2.1 VAE and the cached scaled UMT5 encoder. The protected and resized variants are composites. [Prior edit and model caveats](PHASE_29_12_RIGHTS.md) still apply.

## What the archive can and cannot tell us

There are 47 earlier and 199 later reported video-generation slots plus nine later edits. One later slot exited with -9. Missing returns, failed downloads and pre-Ready failures remain in the ledgers. The two 29.9 first assemblies were superseded. Three later unguided 30-second exits failed visual review. Ember and Rime each replaced one flagged generation. Guided versions inherited an editorial pan and slowdown. Their face-count scores cannot certify an independent camera turn. Other creative rejection counts were never logged exhaustively. An unused take might be a duplicate control, a comparison or an alternate, so rejection totals remain unknown. [29.9 review](PHASE_29_9_REPORT.md) and [29.12 review](PHASE_29_12_REPORT.md) document these decisions.

### Controlled playback

The grid pairs use four matching initial images, prompts, seeds, 18 steps and sampling parameters on each host. The grid changes the noise tensor. Only the larger 4090 run also changed weight streaming. Both 5080 runs streamed weights. View full motion above and a fixed 940 × 404 delivery crop below. At about 4.6 s the lower-grid fashion take has cut off the walkers' legs. The larger one keeps more of the bodies visible, though the left woman's arm moves across her chest. Watch the villa window edges and pool stones. The larger image is more legible but neither result supplies a convincing walkthrough. The car's distance evolves differently. The glass remains essentially frontal. The alternate preview comparisons isolate the additional viewing-copy loss at 720p in 29.9 and 540p in 29.12.

Median fine-scale residuals for 5080 rise from 1.60 to 2.41 on the car, 0.72 to 0.90 on the cast, 0.55 to 0.72 on the bottle and 1.80 to 2.71 on the villa. All four rise on the 4090 as well. This is a fixed-crop luma measurement sensitive to contrast, scale, noise and texture. It is not a quality score. It cannot distinguish preserved identity, naturally timed gestures or physical parallax. Across phases the scripts, artwork, camera demands and selection all changed, so no numerical fraction of the subjective regression can be assigned to any one cause.
