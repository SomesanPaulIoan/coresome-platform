# Wan reference and expert audit

The current [text](../coresome/creator_a14b.py) and [image](../coresome/creator_wan_i2v.py) production workers activate both high- and low-noise checkpoints. They retain both experts across the run, use converted scaled FP8 weights, a scaled FP8 UMT5 XXL encoder and a Wan 2.1 VAE. They use shift 8, Euler with the simple schedule, 20 steps, guidance 3.5 and a fixed midpoint split. No acceleration LoRA appears in either path. This explains why a comparison with an official run would change multiple factors at once. The existing code does not establish that the multiplication instructions execute in FP8.

The earlier [image-to-video control](../scripts/phase29audit/expert.py) used a different converted FP16 pair, sequential staging and a time-based boundary. Preserve those results separately. The shared [snapshot register](evidence/phase30/weights.json) records the source and converted variants. New precision comparisons use the same verified publisher tensors in all three arms. They never compare an unrelated FP8 conversion to a new BF16 source as a test of precision alone.

## Pinned publisher settings

Follow the [publisher CLI](https://github.com/Wan-Video/Wan2.2/blob/1ea34ff48f87168174e12956e200b1d908b1c5ff/generate.py), [text defaults](https://github.com/Wan-Video/Wan2.2/blob/1ea34ff48f87168174e12956e200b1d908b1c5ff/wan/configs/wan_t2v_A14B.py), [image defaults](https://github.com/Wan-Video/Wan2.2/blob/1ea34ff48f87168174e12956e200b1d908b1c5ff/wan/configs/wan_i2v_A14B.py) and [flow scheduler](https://github.com/Wan-Video/Wan2.2/blob/1ea34ff48f87168174e12956e200b1d908b1c5ff/wan/utils/fm_solvers_unipc.py). Both use the high expert while the integer diffusion time is at or above the boundary. Velocity guidance occurs before a single persistent UniPC update. Dropping solver state at the expert switch changes the trajectory.

| Task | Shift | Boundary | High CFG | Low CFG | 40 steps high / low | 50 steps | 60 steps |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| T2V-A14B | 12 | 875 | 4 | 3 | 26 / 14 | 32 / 18 | 38 / 22 |
| I2V-A14B | 5 | 900 | 3.5 | 3.5 | 15 / 25 | 18 / 32 | 22 / 38 |

The [reference check](evidence/phase30/wan-unipc.json) compares identical exogenous FP32 velocity tensors in the local second-order BH2 solver and the publisher implementation. A CPU harness loaded only the pinned scheduler class with its default configuration bound locally. Each trajectory used a generator seeded with 31100 and tensors shaped 1 × 16 × 5 × 8 × 7. Sigmas and integer timestamps matched exactly. The largest absolute deviation was zero across 300 updates, including the handoffs and final lower-order step. This validates the scheduler math only. The publisher default is 40 steps, 81 frames and 16 fps. The planned Full HD, short-window and 15 fps changes are explicit research conditions.

## Original tensor sources

* [I2V](https://huggingface.co/Wan-AI/Wan2.2-I2V-A14B/tree/206a9ee1b7bfaaf8f7e4d81335650533490646a3) and [T2V](https://huggingface.co/Wan-AI/Wan2.2-T2V-A14B/tree/c8c270b13ee05bfa474194ac9fb07a5868a97cea) declare Apache 2.0. [Publisher implementation license](https://github.com/Wan-Video/Wan2.2/blob/1ea34ff48f87168174e12956e200b1d908b1c5ff/LICENSE.txt). Retain notices for distributions. The [existing EU and component review](PHASE_30_MODELS.md) still applies.
* I checked the six original high-noise safetensors headers per checkpoint. All 1,095 tensors per expert are FP32. The high-noise parameter payload is 57,155,604,736 bytes for I2V and 57,153,966,336 bytes for T2V, excluding headers. The patch projection has 36 input channels for conditioned generation and 16 for T2V. Source payload bytes are different from runtime GPU allocation. Validate the complete hashes and every shard at loading time.
* Both snapshots use the same BF16 UMT5 encoder, SentencePiece vocabulary and FP32 Wan 2.1 VAE weights. The exact file hashes are in the register. Bounded header checks on the two PyTorch archives found BF16 and Float storage respectively. Only pinned verified files may enter the isolated worker. Disable remote code and dynamic hub kernels. Retain the restricted tensor-only loader.
* Forty attention heads permit equal head splits across two, four or five devices. An equal three-way head split is invalid. The 32 LongCat heads split evenly across two or four. Contiguous layer partitioning does not require a head split. Arithmetic divisibility alone says nothing about collective support, transfer cost or visual quality.

## Secondary 5B quality check

The earlier [5B sweep](PHASE_30_SHORTS.md) tested 8–20 steps with CFG 3.5 using the existing FP16 conversion. The [5B publisher profile](https://github.com/Wan-Video/Wan2.2/blob/1ea34ff48f87168174e12956e200b1d908b1c5ff/wan/configs/wan_ti2v_5B.py) uses 50 steps, CFG 5, shift 5 and 24 fps. The prior sweep had the same shift and rate. Its results cannot rule out a better guided run. Keep the existing Essential option. A secondary control should isolate guidance and step count first and compare source precision separately. No lower-memory or aggressive quantization study for this model.

## Worker verification before physical trials

The isolated worker validates all twelve DiT shards against the original manifest. It keeps a single expert in VRAM and uses the same FP32 flow state between experts. The expert change is sequential. It runs all queued high-noise passes, drops those weights, measures residual allocation, then loads the low-noise weights and restores each trajectory. GPU ranks exchange hidden state through the host at contiguous layer boundaries. Rolling model setup and shared downloads must be accounted for once per reservation. A short-take sampler time excludes setup and cannot stand in for solo customer latency.

For arithmetic checks I used the pinned [transformer](https://github.com/Wan-Video/Wan2.2/blob/1ea34ff48f87168174e12956e200b1d908b1c5ff/wan/modules/model.py) and [UMT5](https://github.com/Wan-Video/Wan2.2/blob/1ea34ff48f87168174e12956e200b1d908b1c5ff/wan/modules/t5.py) classes with small random layers on CPU. The reference attention was mapped to BF16 PyTorch SDPA. The test covered grids 2 × 8 × 7 and 3 × 2 × 2, the first and later transformer residual types, a 256-wide block, two 128-channel heads, a 128-wide UMT5 block, padding and rotary position code. The maximum absolute difference in all six output tensors was zero. This confirms the small CPU equations only. It does not imply full GPU equivalence. The native Full HD input, framing, local VAE tiling and mask preparation must be assessed as part of this implementation.

Short probes now take priority. The first 17-picture jobs support one second of synchronized playback plus a right neighbor. Reserve longer 2–3 s checks for unresolved movement or motion failures. Five seconds is the experimental ceiling. Defer any further 15–30 s renders until the finalists pass both visual and operational review.
