# Creative checkpoint and topology review

## Exact upstream checkpoints

| Checkpoint | Revision reviewed | License and current admission |
| --- | --- | --- |
| Wan 2.2 T2V-A14B | `c8c270b13ee05bfa474194ac9fb07a5868a97cea` | Apache-2.0. Upstream files total 126,201,624,837 bytes. [Model card](https://huggingface.co/Wan-AI/Wan2.2-T2V-A14B/tree/c8c270b13ee05bfa474194ac9fb07a5868a97cea) |
| Wan 2.2 T2V-A14B FP8 repack | `5df3a4a3ed0628002308022198249dbbbd045d09` | Apache-2.0. The approved experiment imports two scaled FP8 denoisers and Wan 2.1 VAE, 28,841,662,582 bytes in total, on Rig 2. It reuses the pinned UMT5 text encoder already in the TI2V cache. [Repack](https://huggingface.co/Comfy-Org/Wan-2.2/tree/5df3a4a3ed0628002308022198249dbbbd045d09) · [Manifest](../../../models/candidates/wan2.2-t2v-a14b-fp8.json) |
| Wan 2.2 I2V-A14B | `206a9ee1b7bfaaf8f7e4d81335650533490646a3` | Apache-2.0. Independent image-conditioning and decode acceptance required. [Model card](https://huggingface.co/Wan-AI/Wan2.2-I2V-A14B/tree/206a9ee1b7bfaaf8f7e4d81335650533490646a3) |
| Qwen-Image-2512 | `25468b98e3276ca6700de15c6628e51b7de54a26` | Apache-2.0. Repository files total 57,704,595,735 bytes. The target needs a sharded denoiser or a verified quantized layout. [Model card](https://huggingface.co/Qwen/Qwen-Image-2512/tree/25468b98e3276ca6700de15c6628e51b7de54a26) |
| Qwen-Image-Edit-2511 | `6f3ccc0b56e431dc6a0c2b2039706d7d26f22cb9` | Apache-2.0. Repository files total 57,720,463,453 bytes. Conditioning and edit fidelity need their own tests. [Model card](https://huggingface.co/Qwen/Qwen-Image-Edit-2511/tree/6f3ccc0b56e431dc6a0c2b2039706d7d26f22cb9) |
| FLUX.2 Klein 9B | `1498bcb8aaebb230bae82c34b02ecc4087beebac` | Published checkpoint is non-commercial. Hosted use requires publisher terms that cover the deployment and distribution model. [Checkpoint terms](https://huggingface.co/black-forest-labs/FLUX.2-klein-9B/tree/1498bcb8aaebb230bae82c34b02ecc4087beebac) · [Commercial terms](https://bfl.ai/legal/self-hosted-commercial-license-terms) |
| FLUX.2 Dev | `e8af80c9dd820ab07ee4171d024f03e5c4b3024b` | Same commercial rights gate. Customer-authorized hosting requires rights that cover the specific provider arrangement. [Checkpoint terms](https://huggingface.co/black-forest-labs/FLUX.2-dev/blob/e8af80c9dd820ab07ee4171d024f03e5c4b3024b/LICENSE.md) |
| HunyuanVideo 1.5 | Published 1.5 release | The community license excludes the EU, including the Romanian hosting sites. Separate rights required. [Tencent license](https://github.com/Tencent-Hunyuan/HunyuanVideo-1.5/blob/main/LICENSE) |
| LTX-Video | LTX-Video 13B 0.9.8 selection reviewed | Check the exact release and weight license for hosted use and redistribution. Lightricks publishes different code and model-weight terms. No LTX release was admitted. [Upstream releases](https://github.com/Lightricks/LTX-Video) · [LTX license portal](https://ltx.io/model/license) |

## Topology and distribution

| Physical scope | Wan A14B | Qwen Image |
| --- | --- | --- |
| Rig 2, 2 × RTX 4090, 48 GiB | Full BF16 dual-expert residency exceeds aggregate capacity before temporary allocations. An FP8 layout has to fit each denoiser and the active working set. | The full 57.7 GB repository is larger than aggregate VRAM. A quantized or component-sharded runtime requires a measured device map. |
| Rig 2, 4 × RTX 4090, 96 GiB | Upstream 40-head Ulysses admits four ranks. The separate FP8 experiment assigns the high denoiser, low denoiser, text encoder and VAE to four devices. | 24 heads divide evenly across four ranks. Measure actual block or tensor placement before admission. |
| Rig 2, 5 × RTX 4090, 120 GiB | Upstream 40-head Ulysses admits five ranks. This is a separate FSDP, loading and runtime qualification. | Equal-head five-way partition is unsupported. Component placement or uneven block sharding is a separate candidate. |
| Rig 3, 4/5/6 × RTX 5080, 64/80/96 GiB | Four and five satisfy the head constraint. Six fails 40-head equal partitioning. Every target group spans NUMA nodes in the current inventory. | Four and six satisfy the head constraint. Five does not. Every target group spans NUMA nodes in the current inventory. |
| Rig 4, 5 × RTX 5080, 80 GiB | Five satisfies the head constraint and spans NUMA nodes in the current inventory. | Five-way equal-head partition is unsupported. A component or block layout must independently pass cross-NUMA communication and memory checks. |

Rig 3 exposes same-NUMA groups of 3, 1, 1 and 1 devices. Rig 4 exposes groups of
2, 1, 1 and 1 devices. Rig 2 reports an unknown NUMA identifier for all five GPUs.
The established RTX 5080 NCCL restrictions still apply. The component experiment
uses explicit CUDA devices and latent transfers. Ulysses and FSDP are a separate
path with a different communication and initialization footprint.
[Upstream Ulysses constraints](https://github.com/Wan-Video/Wan2.2/blob/main/generate.py) · [Wan high/low model loading](https://github.com/Wan-Video/Wan2.2/blob/main/wan/text2video.py) · [Qwen transformer configuration](https://huggingface.co/Qwen/Qwen-Image-2512/blob/25468b98e3276ca6700de15c6628e51b7de54a26/transformer/config.json) · [GPU topology and distributed baseline](../../PHASE_18_ADVANCED_AI_MODELS_REPORT.md)

Component placement must count resident weights separately from intermediate
activations, CPU preprocessing and temporary loading allocations. The candidate
probe records parameter and buffer devices after loading, text encoding, both
denoisers and VAE decode. It reports per-device CUDA allocation and reservation
peaks, driver samples, container memory and actual output decode. A parameter
snapshot is evidence at that checkpoint. PCIe transfers and transient framework
allocations require their own measurements.
