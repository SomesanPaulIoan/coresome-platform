# Native Full HD • the 30-second beach walk

## What decides the winner

The [reviewed source](PHASE_30_BASELINE.md) is the comparator. Keep the 720p source whenever a new version loses convincing acting, identity, exposure, movement or natural exits, even if the new version is sharper. The target is a **single continuous 30-second take**. A short opening can disqualify an approach. It cannot qualify one.

The original is 15 fps. The [publisher's reference implementation](https://github.com/meituan-longcat/LongCat-Video/blob/58eb336edc5c8c63389838727e40b8c18434e54e/run_demo_image_to_video.py) writes its base I2V at 15 fps. It uses a separate learned spatiotemporal refinement adapter to reach 30 fps. A timing change or motion interpolation cannot establish 30 fps native inference. Test 1920 × 1088 directly on the original clock before combining variables. This exceeds the usual operating grid and is experimental. Crop four rows at top and bottom for the 1920 × 1080 presentation. Retain the full diffusion grid and decoded aperture. No lower-resolution generated footage initializes the direct test.

## First intervention

Start with the exact archived worker and reference, with the original prompt set, seed 31100 at the start, 50 guided Euler steps, shift 12 and guidance 4. The only image preprocessing change is the destination of the center fit. Use the same FP32 stored transformer, BF16 projections, FP32 reductions and modulation, and the same encoder and VAE. No speed adapter or low-precision conversion. Changing the grid changes the shape and spatial arrangement of noise, even when the seed is identical.

The 20-cell opening uses 163,200 tokens. A 23-cell continuation uses 187,680. Keeping keys and values for all of them matters. Compute those tensors before changing any residual. Recompute the query projection a tile at a time from the unchanged slice of that layer's input. Clean queries see the clean context. Noisy queries see all keys. No context truncation. One latent trajectory runs through two concurrent guidance branches. Each branch spans 24 + 24 layers on the four 4090s. Each spans 16 + 16 private layers and the same 16 immutable final layers under a lock on the five 5080s. The earlier five-card split was 19 + 19 + 10. Transfers use host memory. No cross-NUMA collective or device-memory pooling.

Before generation, probe one actual block per device with the largest intended context to check memory. Report this work separately from productive block calls. The complete opening is preserved as an FP32 latent of shape 1 × 16 × 20 × 136 × 240 and a 76-picture preview after removing the initial conditioning frame. Continuing a viable opening must reuse the exact latent and the pinned original token. Retain all incompatible, incomplete and rejected versions.

A reduced CPU comparison against the archived block used 20, 23 and 22 cells with nonaligned query boundaries. All three BF16 test outputs matched exactly. The largest FP32 absolute difference was 2.54 × 10⁻⁷ rounded upward. This tests the calculation on synthetic data. Full GPU precision, memory use, temporal behavior and visual quality require separate measurements.

## How to interpret other approaches

The [reference pipeline](https://github.com/meituan-longcat/LongCat-Video/blob/58eb336edc5c8c63389838727e40b8c18434e54e/longcat_video/pipeline_longcat_video.py) selects a 720p refinement bucket and initializes the denoiser from a resampled source. That path is generative refinement. It cannot certify direct 1080p or independently sampled 30 fps. A direct high-resolution pixel count is also insufficient if the model loses compositional structure beyond its usual training range.

[ConsistI2V](https://arxiv.org/abs/2402.04324) studies first-frame attention and low-frequency initialization. [FreeInit](https://arxiv.org/abs/2312.07537) iteratively revisits noise initialization. [Phase-based noise conditioning](https://arxiv.org/abs/2605.24509) investigates carrying motion from a reference video through the phase of the initial noise. These motivate a controlled reference-guided experiment if the HD choreography diverges. They do not establish that the approach works on this checkpoint. Retain the fully independent HD control and disclose any reference to the 720p motion in the new run. [RIFLEx](https://arxiv.org/abs/2502.15894) addresses temporal length extrapolation. It does not validate spatial enlargement. [ViBe](https://arxiv.org/abs/2603.23326) uses learned spatial adaptation. No unreviewed adapter is in the worker.

## Acceptance and custody

* Evaluate all frames at the full native aperture and normal speed. Use the same source frame for both versions at a given time. Compare faces and hair, arm swing, feet and sand contact, folds and hem lines, surf, highlights and shadows. Keep the center and right walker's cadence under particular scrutiny. Reject a deformed hand or foot, unexpected person, fused subject, wardrobe change, cut, unexplained disappearance, frame freeze or visual reset. Review detector flags in the original frames.
* Require three independently moving people, then a gradual slowdown and a smooth pan toward the sea while the women walk through the edge. Reject an inland swing, an artificial camera crop or re-entry. Verify the last five seconds are free of people. Use the same exposure, background motion, pose, overlap and clock diagnostics as on the original. No detector vote can establish identity or customer acceptance.
* Preserve the complete native first pass before any face work, sharpening, refinement or interpolation. Do not select a post-process from one frame. Keep the original spatial and temporal clocks in the record. Any 4K60 version is a separate derivative.
* Use the existing signed, internal-only path, exact device fencing, immutable weight manifests, verified host keys and unchanged 80 °C stop. Abort if a board is unavailable. Reconcile all Ready time including failed attempts. The opening pair is limited to 16,500 and 23,700 Ready seconds including shutdown reserves, at most $15.31 equivalent across both. The initial reserve is $16 equivalent. Further work depends on reviewing the actual results. No customer accounts or release changes.

## Protecting a performance between runs

A viable opening can be continued from its unmodified FP32 motion state. Review the first 76 pictures, then 228 (15.2 seconds), then all 450. Each additional stage must reconcile the previous scheduler intervals exactly and pass the source, participation, history and timing checks. Only one invocation per stage and rig is admitted. Timing caps for the next stage use measured sampling time, allowance for context length, loading and shutdown, and a hard limit. Earlier samples accrue no second sampling charge. The subsequent rental still includes loading, copying and decoding time.

The first continuation advances two windows. The next advances three. Each later window sees the original clean source cell and the preceding three motion cells. Store the earlier windows intact, exclude their repeated prefixes from the joint latent, and decode the entire accumulated sequence. No video files are used as model inputs. A 15.2-second preview may differ slightly around its endpoint from the final single decode as temporal tiles gain future context. Compare underlying state for equality, then inspect the final decoded footage again.

A CPU round trip used full-sized test tensors. All 58 accumulated cells stayed in the correct order. The receiver rejected a changed byte. This tests the handoff only. The actual camera move and three exits still require visual review.

## Delivery aperture

Change only the H.264 display window, with a stream copy and four hidden lines at each vertical edge. Require matching timestamps and exact equality of every remaining decoded Y, U and V sample. A control on the full 49-frame 1920 × 1088 A14B take succeeded. The printed frame pairs retain each source's original pixels at 1:1. The two-panel viewing copy uses equal 928 × 522 panes for timing and choreography. Never judge fine texture from that smaller copy.
