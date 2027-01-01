# Coresome Video Studio Pro · Masterpiece qualification

**The founder's visual benchmark is the approved four-4090 Full HD opening.** Preserve it byte for byte. The objective is to carry that performance through a single coherent 30-second shot. The master has a native Full HD spatial grid, 15 generated pictures per second and 30 displayed pictures per second. No new 4K or 60 fps study is authorized by this direction. Masterpiece is a prospective mode within Pro. The release, product catalog, billing, pricing and existing enhancement tools stay unchanged.

## Preserve the performance

The [frozen manifest](evidence/phase30/openings.json) binds the reference still, worker programs, per-rig trajectory, settings, display aperture and both opening takes. The [first comparison](PHASE_30_HD_REVIEW.md) documents the measured tradeoffs. The 4090 presentation hash is `87821bd5a45b4034a2f04690828363587fb9e6e1edb430e638aff35382e6c0f6`. The two independent openings differ even in their encoded reference cells. Each continuation must verify and inherit its own earlier state.

* Use the [pinned 13.6B transformer](https://huggingface.co/meituan-longcat/LongCat-Video/tree/03b55529b1d1d4045f5fbe14d65c8c6e8116b278), UMT5 XXL, Wan 2.1 VAE, full dense attention and the same mixed precision in the signed image. Preserve FP32 stored weights, BF16 projections, FP32 reductions and modulation, and FP32 sampling state. No acceleration adapter, quantization, restoration, retouching or spatial scaling. Check the [model and runtime record](PHASE_30_MODELS.md).
* Preserve the same still, crop, prompts, seeds 31100–31105, 50 guided flow Euler steps per window, shift 12 and projected guidance 4. Each trajectory is split over two guidance branches, with the original 24 + 24 and 16 + 16 + 16 HD layer placement on the two rigs. Reserve the full rig. One GPU's free memory cannot satisfy another GPU's allocation.
* Retain the original source cell and the preceding three cells at each continuation. Diffuse 19, 19, 19, 19, 19 and 18 new cells. Reassemble only verified latent state. The resulting 114-cell trajectory has one global tiled decode. Never join edited video files to conceal a handoff. Preserve all unsuccessful attempts. Use the last good state for any repair. If a repair changes the end state of an interval, the affected later motion has to be conditioned again.
* Keep the actual 1920 × 1088 source and the 1920 × 1080 display crop. The source has 453 decoded pictures, including one conditioning picture. Keep decoded indices 1 through 450 inclusive. Retain the next picture at index 451 for temporal support. This adds no denoising work.

## Presentation at 30 fps

Use the [publisher's RIFE 4.26 weights](https://huggingface.co/hzwer/RIFE/tree/01fdc7e97404120c243c3ea7b427046e5dc7643e). The author's [explicit MIT grant for model downloads](https://github.com/hzwer/Practical-RIFE/blob/0ad9b77d61b63121219e605f0c00649ad05aeab0/README.md), [notice](licenses/Practical-RIFE-MIT.txt) and [inner and outer hashes](PHASE_27_1_MODELS.md) apply. The private CPU evaluator loads the pinned FP32 tensor bytes using the existing static inventory. No executable checkpoint code or remote inference is involved. Keep the existing separate delivery, codec and security reviews.

For a 30-second take, put the 450 original YUV pictures at even output indices. Estimate the midpoint of each pair at the 450 odd indices. Derive index 899 from the original sample at 449/15 seconds and the extra native picture at 30 seconds. Never pad with a freeze or slow the shot. Preserve the native file separately. The H.264 playback copy is high-quality lossy compression. Check every retained picture against the original and report luma error independently of intermediate-frame assessment.

Compare hold, average blend, RIFE, confidence-masked RIFE and RIFE with both temporal orders. Hide all 37 interior odd pictures between native indices 0 and 74 of each opening. Each prediction sees only its two neighbors. Use the real middle picture only for scoring. The gap in this test is twice the actual delivery gap. Compare whole-picture error, moving pixels and localized face, hand and foot regions. Investigate the worst cases visually and watch the actual interpolated footage, especially hands meeting, hair in profile, overlapping bodies, left border exits and waves. Reject severe ghosting or extra limbs even when the average improves.

## Decision criteria

A visually successful opening is not a full-length approval. Verify each three-person walk, independent gestures, headroom, camera trajectory, border crossings and roughly five seconds of vacant shore. Check for wardrobe or identity changes, flashing detail, unmotivated changes of direction and visible transitions. Keep the unaltered reference available for the first five seconds. Never repeat it to fill a 30-second comparison. Compare the longer action to the original 720p take on the same clock. A later shot can only be called a successful continuation after the entire take is inspected.

Show a time and cost estimate before future customer use. Base it on measured model setup, sampling windows, final decoding and playback processing for the selected hardware. Include uncertainty and the cost of any agreed regeneration policy. The engineering ledger records internal equivalents only. These are not new customer prices.

### Measured opening holdouts

All values are mean absolute luma error in 8-bit levels. Lower is better. The true intermediate picture remains invisible to every predictor. These are offline tests using the two actual native openings. The two samples share staging and seed, so they do not represent independent productions.

| Input | Prediction | Whole | Moving | Face region | Wrist region | Ankle region |
|---|---|---:|---:|---:|---:|---:|
| [4090](evidence/phase30/rig2-holdout.json) | Average blend | 3.986 | 15.743 | 11.793 | 12.073 | 8.860 |
| 4090 | RIFE | 2.099 | 6.723 | 4.389 | 4.874 | 4.553 |
| 4090 | With confidence mask | 2.094 | 6.723 | 4.387 | 4.873 | 4.553 |
| 4090 | Both temporal orders | **2.066** | **6.629** | **4.339** | **4.797** | **4.481** |
| [5080](evidence/phase30/rig4-holdout.json) | Average blend | 3.959 | 15.624 | 11.718 | 12.020 | 8.924 |
| 5080 | RIFE | 2.083 | 6.642 | 4.350 | 4.792 | 4.530 |
| 5080 | With confidence mask | 2.078 | 6.642 | 4.348 | 4.791 | 4.530 |
| 5080 | Both temporal orders | **2.051** | **6.556** | **4.296** | **4.719** | **4.459** |

Averaging two independently predicted midpoints with reversed input order improved mean luma error over the forward prediction on all 74 withheld pictures. The improvement over one pass is small. A linear blend of the two source pictures has much larger motion errors. The highest whole-frame error for both two-pass predictions was at source frame 39. In the native views, the fingers and toes are already soft. In the held-out reconstruction the contour of the lifted foot is softer still. The facial expressions and hairline remain recognizable. Use both temporal orders for the first 30 fps playback. Inspect the actual output at the real sampling gap before accepting it.

### Five-second playback review

The [4090 playback](evidence/phase30/rig2-opening-playback.json) took 534.85 seconds on the CPU. The [5080 playback](evidence/phase30/rig4-opening-playback.json) took 530.23 seconds on the same CPU. These timings are separate from the [physical generation intervals](PHASE_30_HD_REVIEW.md). The first 75 native frames in each take supply the even timestamps. Frame 75 supplies the final right-hand neighbor. Each viewing copy contains 150 different pictures at 30 fps. Both retain an average luma error of 0.419 levels at even timestamps, with no frame over 0.485. This describes compression error only. All 150 pictures on each side yielded three body and three face detections. No midpoint triggered the asymmetric-motion or excess-change checks. The smiles, exchanged glances and blowing fabric carry through the inserted pictures. Soft toes and closely matched steps in the source remain visible.

Extract `Shore-Opening.zip` and open `index.html`. The [archive and browser record](evidence/phase30/opening-room.json) covers all 24 file hashes and playback in Chrome, Firefox and WebKit without a network request. The first pair has randomized source order. The other views compare the delivery cadence to the original and the approved 4090 opening to both takes. Use the individual sources to inspect native detail. The paired MP4s reduce the display size to fit two panels and follow a common clock without looping the opening.

### Approved frame rate and reproducibility

The founder approved the 4090 comparison. Freeze native generation at 15 fps and symmetric interpolation to 30 fps. The [reference manifest](evidence/phase30/masterpiece.json) records the approved native source, viewing master, side-by-side file, original reference conditioning, opening latent, programs, licenses, dependency versions and weight identifiers. The read-only `Masterpiece-Reference.zip` was extracted and every checksum verified separately. It contains no model weights.

An independent CPU replay from the native MP4 took 530.788 s and reproduced the entire 30 fps H.264 file byte for byte, SHA-256 `c2226188d5ccf03ab1606b378e933f690adaed55a653fb7db060e2b0910cb09e`. This was a reproduction of playback from the approved input. No GPU diffusion was repeated.

The [4090](evidence/phase30/rig2-opening-midpoints.json) and [5080](evidence/phase30/rig4-opening-midpoints.json) audits examine each odd picture against both independently decoded native neighbors. On pixels where the neighboring samples differ by at least 24 luma levels, the smallest normalized distance to either endpoint was 0.50281 and 0.50167 respectively. A compressed hold approaches zero for one distance. Neither opening produced a hold, near-blend, large excursion or detection-count alert. The thresholds are diagnostic. They cannot rule out localized interpolation artifacts.

Apply this pipeline once across each complete coherent native take, with real temporal support at the end. Inspect 30 fps frames 151, 303, 455, 607 and 759 and their neighborhoods. Each of these bridges a conditioning boundary. Keep the two original source files separately available.

### Camera and exit checkpoints

After the 228-picture review, evaluate the remaining windows individually. The first new interval ends after 304 pictures (20.27 s). The second ends after 380 (25.33 s). The third has the final empty-shore footage. The `--reviewed-window` path restricts each signed session to one window and uses its own new output directory. Review before dispatching the following session. This incurs additional setup and decode time, but avoids spending hours continuing a failed exit. Compute each timeout from the measured preceding window plus 22% and 2,100 seconds for setup, global decode and transport. The existing per-rig limit check and separate shutdown allowance also apply.

The inherited FP32 trajectory must have exactly the reviewed sources. Verify the SHA-256 of every archive and transport chunk, the content of each inherited cell, every anchor and handoff, the model paths, each denoiser's layer calls and the combined latent volume. The 77-, 96- and 114-cell volumes each get a fresh global decode. Preview tails can change slightly with later decode context, so compare every decoded prefix as well as the exact latent state. The final master alone is used for full-sequence interpolation.

Offline tests reconstructed all three volume shapes from synthetic FP32 cells and checked for missing and repeated cells, including the shorter last window. The sampling loop and computations before volume assembly match the original worker. All nine worker inputs and the probe digest were rechecked against both running walk receipts. These checks cover handoff integrity only. Final camera direction, human motion and continuity require actual footage.
