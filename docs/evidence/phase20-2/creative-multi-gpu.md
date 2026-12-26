# Creative multi-GPU eligibility review

Reviewed 2026-12-26. These checks cover upstream configuration, licensing and
the previously measured Coresome topology. Commercial qualification still
requires a signed runtime and measured output. Existing single-GPU creative
profiles keep their original qualified scope.

| Checkpoint | Candidate | Result |
| --- | --- | --- |
| Black Forest Labs FLUX.2 Dev, 32B | Rig 2 or Rig 3 | The published checkpoint terms grant non-commercial use of the weights. Commercial provider hosting requires separate rights. The public license distinction for generated outputs does not grant hosted inference rights. |
| Qwen-Image-2512 | Four RTX 4090, four RTX 5080 or six RTX 5080 | The Apache-2.0 transformer configuration has 24 attention heads, divisible by four and six. This clears only an equal-head split constraint. Peak model-loading RAM, per-device denoiser placement and distributed generation remain unmeasured. |
| Qwen-Image-2512 | Five RTX 4090 or five RTX 5080 | A five-way equal-head split cannot divide 24 heads. A five-device component or layer placement strategy needs its own qualification. |
| Wan 2.2 T2V-A14B | Four or five RTX 4090, four or five RTX 5080 | The Apache-2.0 upstream Ulysses path requires its group size to equal the inference world size and divide the 40 attention heads. Four and five meet that divisibility requirement. Each worker loads the high- and low-noise checkpoints before applying FSDP to the corresponding model, so host memory at initialization must be measured independently from denoising VRAM. |
| Wan 2.2 T2V-A14B | Six RTX 5080 | The upstream six-rank Ulysses path is rejected because 40 heads cannot be divided across six ranks. This constraint does not rule out a different sharding strategy. |

Component placement in Diffusers can put distinct pipeline modules on
different GPUs. It does not divide a single denoiser across devices by
itself. The aggregate VRAM figures for the rigs do not remove per-device
capacity constraints. RTX 5080 cross-NUMA NCCL remains outside the existing
distributed qualification. Separate RTX 5080 inference replicas are not
evidence for a sharded creative pipeline.

Sources and hardware evidence

- [FLUX.2 Dev checkpoint terms](https://huggingface.co/black-forest-labs/FLUX.2-dev/blob/main/LICENSE.md)
- [Qwen-Image-2512 transformer configuration](https://huggingface.co/Qwen/Qwen-Image-2512/blob/main/transformer/config.json)
- [Wan 2.2 T2V-A14B checkpoint and license](https://huggingface.co/Wan-AI/Wan2.2-T2V-A14B)
- [Wan 2.2 40-head model configuration](https://github.com/Wan-Video/Wan2.2/blob/main/wan/configs/wan_t2v_A14B.py)
- [Wan 2.2 Ulysses validation](https://github.com/Wan-Video/Wan2.2/blob/main/generate.py)
- [Wan 2.2 model loading and sharding](https://github.com/Wan-Video/Wan2.2/blob/main/wan/text2video.py)
- [Diffusers device maps](https://huggingface.co/docs/diffusers/main/en/using-diffusers/loading)
- [Previously measured RTX 5080 topology and communications](../../PHASE_18_ADVANCED_AI_MODELS_REPORT.md)
