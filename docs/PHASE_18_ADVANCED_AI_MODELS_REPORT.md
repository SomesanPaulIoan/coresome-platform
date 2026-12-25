# Phase 18 · Advanced AI models and multi-GPU qualification

## Results

The starting point was production commit `0fbebb3`. All four agents were online and all 20 GPUs were mining when qualification began. The workload probes used the internal scheduler path, exact NVIDIA UUIDs, already signed runtime images and verified read-only cached weights. Customer financial operations were outside the qualification path.

### Language-model serving

| Model and mode | Hardware | Long prompt tested | Server ready | First token | Output tok/s | 8 concurrent requests, tok/s | Peak device memory | Peak container memory |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen 2.5 72B Instruct AWQ · pipeline | Rig 2, 4 × RTX 4090 | 3,855 | 77.08 s | 125 ms | 20.99 | 152.99 | 20,666 MiB | 47.86 GiB |
| Qwen 2.5 72B Instruct AWQ · pipeline | Rig 2, 5 × RTX 4090 | 3,855 | 66.06 s | 149 ms | 18.83 | 138.07 | 20,678 MiB | 11.18 GiB |
| Qwen3 14B AWQ · independent replicas | Rig 1, 3 × RTX 4080 SUPER | 3,834 | 67.06 s | 57 ms | 26.81 | 201.95 | 13,780 MiB | 16.06 GiB |
| Qwen3 14B AWQ · independent replicas | Rig 3, 4 × RTX 5080 | 3,834 | 123.09 s | 160 ms | 25.59 | 195.70 | 13,762 MiB | 20.22 GiB |
| Qwen3 14B AWQ · independent replicas | Rig 3, 6 × RTX 5080 | 3,834 | 127.11 s | 143 ms | 26.04 | 185.14 | 13,762 MiB | 29.30 GiB |
| Qwen3 14B AWQ · independent replicas | Rig 4, 5 × RTX 5080 | 3,834 | 125.10 s | 165 ms | 26.75 | 196.25 | 13,770 MiB | 24.03 GiB |

Both models ran with AWQ 4-bit weights and FP16 execution in vLLM 0.33.0 with PyTorch 2.14.0+cu130. The configured context window was 4,096 tokens. All measured servers bound to workload loopback, rejected unauthenticated model-list requests with HTTP 401, generated responses and completed the concurrent and sustained probes. The measurements use the end-to-end single-request rate and wall-clock aggregate throughput for the eight-request test. Driver-reported device memory includes non-allocator memory. Container memory includes file-cache accounting and is sensitive to cache state. vLLM CPU weight offload was configured to 0 GiB. CPU preprocessing, loading and host memory use still occurred.

- Qwen 2.5 72B Instruct AWQ uses revision `698703eae6604af048a3d2f509995dc302088217`, with 41,607,430,773 pinned bytes. Review the Qwen 2.5 License, including redistribution notice and its large-service threshold. [Publisher and license](https://huggingface.co/Qwen/Qwen2.5-72B-Instruct-AWQ/tree/698703eae6604af048a3d2f509995dc302088217)
- Qwen3 14B AWQ uses revision `31c69efc29464b6bb0aee1398b5a7b50a99340c3`, with 9,992,666,255 pinned bytes under Apache-2.0. [Publisher and license](https://huggingface.co/Qwen/Qwen3-14B-AWQ/tree/31c69efc29464b6bb0aee1398b5a7b50a99340c3)

The five-GPU test split one 72B model over pipeline stages and used all five devices. It served the same tested context as the four-GPU run with a lower single-request and aggregate rate, so four GPUs remain the preferred configuration. Five-stage pipeline serving remains an internal measured result. The existing five-GPU replica template is not a five-GPU pipeline product.

On the RTX 5080 hosts each data-parallel worker loaded a complete model. That tested concurrent serving across NUMA nodes without sharding one model across those nodes. The same-NUMA restriction for vLLM tensor/pipeline, PyTorch and JupyterLab remains in force. Distributed training and concurrent applications have separate qualification scopes. The previous fleet run measured independent customers on the same host. [Phase 17.2 live acceptance](evidence/phase17-2/live-acceptance.json)

### Rig 2 communication

PyTorch 2.14.0+cu130 and NCCL 2.30.7 returned the expected all-reduce sum with four and five RTX 4090s. With 64 MiB per rank, the slowest rank's median was 29.56 ms at four GPUs and 30.06 ms at five. Each size used three warmups and ten measured iterations. NCCL reported shared-memory and socket transport markers. PCIe samples included Gen 4 ×8, Gen 4 ×16 and Gen 3 ×16. The measurement scope was isolated all-reduce. [Four-GPU probe](evidence/phase18/rig2-nccl4.json) · [Five-GPU probe](evidence/phase18/rig2-nccl5.json)

### Image and video output

| Model | Host and format | Verified output | Peak VRAM / container memory |
| --- | --- | --- | ---: |
| FLUX.2 Klein 4B FP8 | Rig 3, 1 × RTX 5080 · FP8 diffusion and text encoder | 1024 × 1024, 4 steps, 6.03 s. 1344 × 768, 8 steps, 3.51 s. 768 × 1344, 12 steps, 4.52 s. 1024 × 1024 instruction edit, 4 steps, 4.52 s. | 14,868 MiB / 2.23 GiB |
| Wan 2.2 TI2V 5B | Rig 2, 1 × RTX 4090 · FP16 diffusion, FP8 text encoder | Text-to-video, 832 × 480, 49 frames, 20 steps, 36.07 s. Image-to-video, same dimensions and frame count, 16 steps, 23.04 s. Both streams decoded as VP9. | 23,164 MiB / 19.85 GiB |
| Wan 2.2 TI2V 5B · high-resolution probe | Rig 2, 1 × RTX 4090 · same format | 1280 × 704, 25 frames, 12 steps, 21.04 s in a warmed run. All 25 VP9 frames decoded. | 24,060 MiB / 2.61 GiB for the probe run |

The signed ComfyUI runtime used the existing bounded guided workflows and read-only mounts. Both jobs left zero copied model bytes in the workspace. The evidence includes actual synthetic outputs, GPU-local memory samples, cgroup memory, driver utilization and temperature. Preview files are bounded JPEG derivatives. The original image/video bytes were decoded and hashed inside their temporary workspace before termination.

The current offers still apply their stored minimum resource contracts. Rig 3 provides 7 vCPU for this FLUX configuration and the commercial image rule requires 8. Rig 2 provides 20 GiB system RAM for the Wan configuration and the commercial video rule requires 24 GiB. The internal probes ran at the current included package. Updating the commercial rules requires a verified runtime publication and an explicit resource-contract change.

These measurements cover the specific single-GPU renders. Creative component residency, CPU offloading and per-allocator peaks remain unmeasured. Job wall times include model loading on cold jobs. GPU utilization here is a sampled driver diagnostic.

- FLUX.2 Klein 4B FP8 is pinned to publisher revision `5b4408e59397a4a37ccb46afe426d8ed86379441` plus reviewed encoder and VAE revision `5b3abca5c0dc1ecd4eaf3340868d09063fc1c965`. The Apache-2.0 cache set is 12,451,817,860 bytes. [Image evidence](evidence/phase18/rig3-flux2.json) · [Generated image preview](evidence/phase18/flux2-output.jpg)
- Wan 2.2 TI2V 5B uses the Apache-2.0 Comfy repack at revision `5df3a4a3ed0628002308022198249dbbbd045d09` with 18,144,966,705 pinned bytes. [Video evidence](evidence/phase18/rig2-wan22.json) · [Decoded video frame](evidence/phase18/wan22-frame.jpg)
- The 1280 × 704 result left about 0.5 GiB of nominal device headroom. It is an internal measured result and does not qualify 720p, a longer clip, a cold run or a commercial profile expansion. [High-resolution evidence](evidence/phase18/rig2-wan22-high.json)

## Candidate research and admission decisions

The upstream evidence records model namespaces, immutable revisions, license metadata, gated status and root checkpoint sizes when available. Root checkpoint sizes exclude tokenizer files and other pipeline components. No new weight repository was downloaded. A permissive metadata label does not close the redistribution review for a managed shared cache.

| Priority | Candidate and implementation | Decision |
| --- | --- | --- |
| 1 | Wan 2.2 T2V-A14B, Apache-2.0. Official Wan FSDP for diffusion and T5 with Ulysses sequence parallelism. | Rig 2 is the first target. The upstream 40-head model and head-divisibility guard allow Ulysses widths 4 and 5, while width 6 fails the guard. Width 5 is only a static eligibility check. GPU memory, all-to-all latency and output quality remain unmeasured. Keep both denoising stages, text encoder and VAE instrumented before reporting residency. [Runtime](https://github.com/Wan-Video/Wan2.2) · [Head configuration](https://github.com/Wan-Video/Wan2.2/blob/main/wan/configs/wan_t2v_A14B.py) |
| 2 | Qwen-Image-2512 and Qwen-Image-Edit-2511, Qwen, Apache-2.0. Diffusers BF16 or a pinned SGLang-Diffusion runtime. | Qualify the generation and edit models separately. Inspect the text encoder, transformer and VAE device maps, then choose a sharding or sequence-parallel strategy. Start with one reproducible Rig 2 image before widening the scope. [Upstream implementation](https://github.com/QwenLM/Qwen-Image) |
| 3 | GPT-OSS 20B and 120B, OpenAI, Apache-2.0 with MXFP4 model weights. | Upstream root weights are 13.76 GB and 65.25 GB respectively. The 120B model has 117B total and 5.1B active parameters. First verify kernel support and cache memory, then measure authenticated 20B single-GPU inference and a 120B Rig 2 layout. Upstream hardware claims do not qualify consumer GPUs here. [Publisher model card](https://huggingface.co/openai/gpt-oss-120b) |
| 4 | FLUX.1 Schnell, FLUX.1 Dev, FLUX.2 Dev and FLUX.2 Klein 9B FP8, Black Forest Labs. SDXL Base and Stable Diffusion 3.5 Large, Stability AI. | Keep the measured Klein 4B and SDXL paths. Schnell is Apache-2.0 but upstream access is gated. Dev and Klein 9B weights have non-commercial or production restrictions. SD 3.5 Large is gated under the Stability AI Community License and needs separate terms review. [FLUX licensing](https://huggingface.co/black-forest-labs/FLUX.2-klein-9b-fp8/blob/main/LICENSE.md) · [SD 3.5 model card](https://huggingface.co/stabilityai/stable-diffusion-3.5-large) |
| 5 | Wan 2.1 14B, HunyuanVideo-1.5 8.3B, LTX-Video and CogVideoX 1.5 5B. | The larger Wan weights need an end-to-end run. The published HunyuanVideo-1.5 license excludes the EU, UK and South Korea, so this release is unsuitable for the Romanian fleet under those terms. LTX and CogVideoX require edition-specific redistribution review and signed runtime checks. [HunyuanVideo license](https://github.com/Tencent-Hunyuan/HunyuanVideo-1.5/blob/main/LICENSE) · [LTX-Video](https://huggingface.co/Lightricks/LTX-Video) · [CogVideoX](https://huggingface.co/zai-org/CogVideoX1.5-5B) |
| 6 | Qwen3 8B, Qwen3.5 122B-A10B, DeepSeek-V3.2, Llama 3.3 70B, Mistral Small 3.2 24B, Mixtral 8×7B, Gemma 3 27B. | Immediate candidates are Qwen and Mistral variants with approved formats. The DeepSeek-V3.2 root checkpoint totals 689.48 GB and is outside the GPU-resident scope of this fleet in that format. Review the gated Llama 3.3 and Gemma terms separately. Prefer a reviewed quantization over extrapolating from an upstream BF16 checkpoint. [Pinned model metadata](evidence/phase18/upstream-metadata.json) |
| 7 | Whisper large-v3, Kokoro-82M, Transformers/PEFT/TRL/Accelerate, FSDP and DeepSpeed. | Keep the verified faster-whisper and LoRA/QLoRA paths. Kokoro needs voice and asset rights review in addition to the model license. The existing fine-tuning checkpoint/resume evidence does not establish a distributed training product. [Existing audio and tuning scopes](ADVANCED_MODEL_CATALOG.md) |
| Watch | Qwen-Image-2.1 and FLUX.3 Image Klein. | Qwen-Image-2.1 reports a 7B visual component and uses the Qwen Research License. FLUX.3 Klein uses the FLUX Kommunity License, with a restricted grant for commercial output by qualifying users. Keep both out of the managed catalog pending explicit hosting and redistribution rights. [Qwen license](https://huggingface.co/Qwen/Qwen-Image-2.1/blob/d26bb61231c349cf6b7896fa83353113880e1ba3/LICENSE) · [FLUX.3 model card](https://huggingface.co/black-forest-labs/flux-3-image-klein) |

## Cache and operating limits

The host cache implementation stages downloads, verifies byte counts and hashes, publishes read-only model revisions and refuses eviction for active consumers. This phase added a local 20% filesystem floor to the writer, continued checking it for every chunk, rejected symlink partials and accounted for resumable staged bytes in preflight. This host-agent change passed automated tests. Agent rollout and live disk-pressure qualification remain separate. No runtime, driver, GPU power limit or infrastructure setting changed for these tests.

New candidates need a reviewed manifest and signed, scanned runtime with SBOM. Large downloads should begin on one host with proven storage headroom. New creative profiles require real image/video output, module-level placement, system and device peaks, and disk/CPU-offload measurements before catalog exposure. Local floors do not reserve cache bytes transactionally in the scheduler. A scheduler-visible cache write budget is a prerequisite for concurrent large background imports under load.

Preflight rejected one five-GPU collective attempt while the included-resource offer was incomplete after the preceding release. A fresh capacity sample allowed the retry. Rig 3 replica attempts deferred before allocation at the initial 80 °C threshold. Later tests admitted under the 82 °C cutoff, passed the workload, and retained thermal monitoring. No failed probes were converted into compatibility entries.

The fresh scan of the existing vLLM image reported 686 raw HIGH/CRITICAL findings, 314 with a published fix. It attributed 682 findings to `linux-libc-dev` and four to `orjson` and `transformers`. The current ComfyUI image had 682 raw findings in `linux-libc-dev`, 313 with a reported fix. Both scans reported zero secrets. New runtime and model publication requires remediation or policy review of these findings. [Scan summary](evidence/phase18/runtime-image-scan-summary.json)

All **11** test instances were terminated and their storage reservations released. The 11 usage intervals closed. All **20** miners reported an accepted share from their current containers after the qualification window. The final check showed zero active or orphaned GPU claims, unchanged 320 W GPU limits and zero new Xid events. [Fleet cleanup](evidence/phase18/cleanup.json)

[Upstream metadata](evidence/phase18/upstream-metadata.json) · [GPU and output evidence](evidence/phase18/) · [Platform experience report](PHASE_19_PLATFORM_EXPERIENCE_REPORT.md)
