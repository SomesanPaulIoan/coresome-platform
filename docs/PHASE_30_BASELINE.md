# The reviewed beach walk

The founder selected the 4 × RTX 4090 **LongCat** take as a promising creative reference on 1 January 2027. Preserve its timing, staging, light and wardrobe. It has not passed final commercial review. The hand gesture, glances, three physical exits and return to water matter more than the raster size. Inspect the pair's matched footfalls, granular toes and sand around frames 184–200, reduced headroom and the late camera reversal near 22 seconds.

## What is frozen

* The source is `phase29audit/rig2-horizon/scene.mp4`, SHA-256 `580297fe0d2ca691d81abef737280b49fe793d7451d67ce5a214140aee8d2e2d`. The unmarked picture is 1280 × 720, exactly 450 frames at 15 fps. No retiming, interpolation, cuts, compositing or generated audio. This is the original H.264 CRF 12 viewing file. The six full FP32 latent tensors are separate.
* `inputs/cast0.png` is the only conditioning photograph, SHA-256 `1409d650c373b713156c03db305903fe9825c7395bff4c1516c072e04a9effed`. The 1280 × 704 source was center-fitted with Lanczos. The other three PNGs and the small-model worker were part of the inherited harness payload. They did not condition this scene.
* The exact in-rental worker is `inputs/setup_case.py` from Git `bc3f41f3aa75bec840b9cebb0b12137f570ef353`. Ten transmitted files and the instrumented safety probe match their recorded digests. The recipe is reconstructed in `settings.json`. All prompts, negatives, seeds, targets, solver and complete weight identifiers are present. The original signed image, pinned runtime, observed software versions, temperature, memory, PCIe samples and per-step timings are in `trial.json`. The archive contains no large model weights, SSH credentials or customer content. Use the approved internal rental harness, never run the payload directly on a host.

## Exact generation method

1. Use Meituan LongCat-Video 13.6B revision `03b55529b1d1d4045f5fbe14d65c8c6e8116b278`. Six original DiT shards and the release UMT5 XXL text encoder with local tokenizer. BF16 projections, FP32 normalization and modulation paths, FP32 latent state. The decoder and encoder use the Wan 2.1 VAE, SHA-256 `2fc39d31359a4b0a64f55876d8ff7fa8d780956ae2cb13463b0223e15148976b`. MIT LongCat, Apache 2.0 UMT5 and Wan. See the licensing report for hosting and distribution limits.
2. Encode the original image as a permanent clean token. Sample both guidance branches concurrently. Each uses 24 transformer layers on each of two private devices, transferring through host memory between shards. Dense attention for every noisy query, clean context keys only for clean queries. No distilled adapter, quantized text encoder, step cache or sparse attention.
3. Use six CPU noise streams, seeds 31100–31105, 50 guided flow Euler steps each, shift 12 and projected guidance 4. Every window after the first keeps the original token plus the previous three clean temporal cells. Tensor temporal lengths are 20, 23, 23, 23, 23 and 22. Discard conditioned prefixes when constructing the joint latent. Its shape is 1 × 16 × 114 × 90 × 160. Its raw FP32 SHA-256 is `2b46d7b7a1ca82f7e8f04bbf0747b38b6bb15c9c04a4e97a2023bf37b0a9eef3`.
4. Decode the volume once with spatial tiles 52 × 44, overlap 8, temporal tile length 12 and overlap 3. Remove the reference and the last two surplus samples from the 453-picture decode. New intervals start at pictures 0, 76, 152, 228, 304 and 380. No final-frame-only restart. Verify all six tensor digests, conditioning handoffs, the full decoded timeline and last frame.

The original rental took 17,303.40 Ready seconds, including 16,150.12 seconds of sampling. The internal rental equivalent was $6.729102. Each card executed 7,200 transformer blocks. Maximum observed board temperature was 76 °C. All four returned to mining without a trip. A repeat on different hardware can diverge even with identical inputs. The frozen original remains the comparator.

## Verification

After extracting the checkpoint on macOS, run `shasum -a 256 -c SHA256SUMS` from the directory containing this file. The separate Git evidence manifest binds the archive, every input, the original scene and its latent history. New trials write to independent directories. Never write into the original or replace this checkpoint.
