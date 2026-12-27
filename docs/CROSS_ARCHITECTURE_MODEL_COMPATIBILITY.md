# Cross-architecture model compatibility

## Reading the evidence

The live catalog lists signed-quote configurations for exact model revisions, runtimes, GPU counts, and locations. A measured candidate appears in this report before it can appear as a deployable option in Apps. Availability is checked against the scheduler and the host's verified cache and included CPU, RAM, and workspace package. Compare profiles at the same model precision, context, batch size, frame count, resolution and sampling steps. Aggregate VRAM describes the total across physical devices.

| GPU family | Physical scope | Distribution considerations |
| --- | --- | --- |
| RTX 4080 and RTX 4080 SUPER | 16 GiB each. One RTX 4080 and three RTX 4080 SUPER on the same host | Mixed-family placements need their own evidence. Ada FP8 creative execution and a single-GPU training configuration are measured. |
| RTX 4090 | 24 GiB each. Five on one host | Four-GPU components and TP4/PP4 are measured. Five-GPU PP5 was measured on the Qwen 72B laboratory workload. |
| RTX 5080 | 16 GiB each. One six-GPU host and one five-GPU host | vLLM tensor/pipeline operations retain the same-NUMA constraint. Independent replicas and direct CUDA layer transfers use different runtime contracts. |

## Exact creative measurements

| Model and measurement | Physical allocation | Latency | Peak per GPU | Commercial notes |
| --- | --- | ---: | ---: | --- |
| FLUX.2 Klein FP8, 1024 × 1024, 4 steps, product image | 1 × RTX 4080 | 5.52 s | 12,937 MiB | Commercial at $0.18/h. Full presets and reference editing also passed. |
| FLUX.2 Klein FP8, same product image | 1 × RTX 4080 SUPER | 11.04 s | 12,952 MiB | Commercial at $0.20/h. Full presets and reference editing also passed. |
| FLUX.2 Klein FP8, same product image | 1 × RTX 5080 | 8.53 s | 13,818 MiB | Recorded commercial rate $0.27/h. |
| Wan T2V-A14B FP8, 832 × 480, 121 frames, 20 steps | 4 × RTX 4090 | 823.42 s | 23,030 MiB | $1.40/h, approximately $0.32 for this measured processing time. |
| Wan T2V-A14B FP8, 384 × 672, 161 frames, 20 steps | 4 × RTX 4090 | 630.65 s | 22,803 MiB | $1.40/h, compact vertical with exact 9:16 export. |
| Wan T2V-A14B FP8, 384 × 672, 193 frames, 20 steps | 4 × RTX 4090 | 839.51 s | 23,041 MiB | $1.40/h, 12.0625 s compact vertical. |
| Wan T2V-A14B FP8, 288 × 512, 241 frames, 20 steps | 4 × RTX 4090 | 490.86 s | 21,603 MiB | $1.40/h, 15.0625 s native vertical. |
| Wan T2V-A14B FP8, 288 × 512, 321 frames, 20 steps | 4 × RTX 4090 | 766.26 s | 23,815 MiB | $1.40/h, 20.0625 s native vertical. |
| Wan T2V-A14B FP8, 1280 × 720, 49 frames, 20 steps | 4 × RTX 4090 | 769.54 s | 23,843 MiB | $1.40/h, native 720p. |
| Wan T2V-A14B FP8, 832 × 480, 49 frames, 20 steps | 4 × RTX 4090 | 226.71 s | 18,763 MiB | Commercial at $1.40/h, $0.0882 of the ready interval for the measured job. |
| Wan T2V-A14B FP8, same canvas, prompt, seed and steps | 5 × RTX 5080 | 289.47 s | 11,671 MiB | Commercial at $1.35/h, $0.1086 for the measured job. Both denoisers were layer-sharded and the GPU-resident run decoded every frame. |
| Wan T2V-A14B FP8, same canvas, prompt, seed and steps | 6 × RTX 5080 | 290.55 s | 11,619 MiB | Commercial at $1.62/h, $0.1307 for the measured job. The sixth device held the VAE. The MP4 matched the five-GPU file byte for byte. |
| Wan I2V-A14B FP8, 480 × 832, 49 frames, 20 steps | 5 × RTX 5080 | 267.06 s denoising | 11,639 MiB | $1.35/h on the qualified placement. Text and VAE share the fifth GPU. |
| Wan I2V-A14B FP8, 480 × 832, 33 frames, 20 steps | 6 × RTX 5080 | 157.60 s denoising | 13,101 MiB | Qualification candidate. A dedicated sixth GPU held the VAE. Model placement stayed GPU-resident after load. The frame counts differ from the five-GPU benchmark. |

The measured Ada FLUX fast preset used 7 vCPU and 16 GiB RAM. It took 5.52 s cold on both GPUs and about 3.01 s warm on the RTX 4080 and 2.51 s warm on the RTX 4080 SUPER. The physical checks included the balanced, high, and reference-edit workflows, decoded images, verified the immutable image, and retained other miners. Signed live quotes verified both Ada prices and zero stopped compute cost. [RTX 4080 evidence](evidence/phase22/cross-architecture/flux-4080/) · [RTX 4080 SUPER evidence](evidence/phase22/cross-architecture/flux-4080-super/) · [RTX 5080 product comparison](evidence/phase21-2/flux-klein-blue-hour.json) · [Commercial activation](evidence/phase22/cross-architecture/flux-ada-production.json)

The six-GPU Wan output assembled two 33-frame vertical clips into a 4.125-second H.264 sequence. It reused the previous clip's final frame and also produced a standalone 832 × 480 clip. The physical probe used CUDA layer transfers and verified denoiser blocks, text and VAE stayed on their assigned GPUs after staging. [Physical benchmark and samples](evidence/phase22/cross-architecture/wan-i2v-6x5080/) · [Five-GPU physical baseline](evidence/phase21-2/wan2.2-i2v-a14b-fp8.json)

The five-GPU managed T2V benchmark used 35 vCPU and 80 GiB RAM. The six-GPU run used 42 vCPU and 96 GiB RAM. GPU peer access was unavailable for every pair. The runtime moved activations via CUDA device transfers and kept model parameters on the assigned GPUs after loading. Under matched managed settings, five RTX 5080s were faster and lower-cost than six. Four RTX 4090s had the shortest processing time and lowest processing cost across all three runs. Actual billing uses the full READY interval. [Matched commercial benchmark](PHASE_22_1_CREATOR_STUDIO_FINAL_COMPLETION.md) · [Earlier standalone five-GPU benchmark](evidence/phase22/cross-architecture/wan-t2v-5x5080/) · [Earlier standalone six-GPU benchmark](evidence/phase22/cross-architecture/wan-t2v-6x5080/)

## Exact inference and training measurements

| Model and placement | Physical allocation | Result | Benchmark conditions |
| --- | --- | --- | --- |
| Qwen3 14B AWQ, FP16 TP2 | 2 × RTX 5080, same NUMA | 23.46 output tok/s, 50.63 ms first token, 174.51 tok/s with eight concurrent requests | 2,048-token configured context, 1,788 verified prompt tokens, 14,232 MiB peak on each card, 113.09 s server load, zero CPU parameter offload. Qualification candidate at the reference GPU rate of $0.54/h. |
| Qwen3 14B AWQ, DP2 | 2 × RTX 5080 | 26.49 output tok/s, 52.14 tok/s for two concurrent requests | Two independent replicas, 2,048 context. |
| Qwen3 14B AWQ, DP5 | 5 × RTX 5080 | 26.79 output tok/s, 68.82 tok/s for five concurrent requests | Five independent replicas, 2,048 context. |
| Qwen3 14B AWQ, single | 1 × RTX 4090 | 93.40 output tok/s, 319.21 tok/s for four concurrent requests | Historical 4,096 context configuration and different concurrency. |
| Qwen3 32B AWQ, FP16 TP2 | 2 × RTX 4080 SUPER, same NUMA | 14.58 output tok/s, 75.14 ms first token, 109.10 tok/s with eight concurrent requests | 4,096-token configured context, 3,834 verified prompt tokens, 14,202 MiB peak each, 70.06 s server load. Qualification candidate at the reference GPU rate of $0.40/h. |
| Qwen3 14B AWQ, FP16 TP2, vLLM 0.36.0 | 2 × RTX 5080, same NUMA | 25.285 output tok/s, 53.079 ms first token, 190.06 tok/s with eight concurrent requests | Commercial at $0.54/h. Context 2,048 and prompt 1,778 tokens, peak 13,620 MiB per card, 107.090 s load. |
| Qwen3 32B AWQ, FP16 TP2, vLLM 0.36.0 | 2 × RTX 4080 SUPER, same NUMA | 15.647 output tok/s, 81.921 ms first token, 116.921 tok/s with eight concurrent requests | Commercial at $0.40/h. Context 4,096 and prompt 3,524 tokens, peak 13,560 MiB per card, 62.060 s load. |
| Qwen3 0.6B, BF16 adapter | 1 × RTX 5080 | 62.50 training tok/s, 2,337.3 MiB peak | Signed image, guided LoRA, resume from step 3 to step 20, 20.24 MB adapter. |
| Qwen3 0.6B, NF4 adapter | 1 × RTX 4080 SUPER | 46.48 training tok/s, 1,797.6 MiB peak | Signed image, QLoRA, resume from step 3 to step 12, adapter reloaded. |
| Qwen3 0.6B, BF16 DDP adapter | 2 × RTX 5080, same NUMA | 185.13 combined training tok/s after resume, 1,644 MiB allocated per rank | Signed image, 16 original records, checkpoint at step 4, completed step 8, 4.60 MB adapter. Short steady-state check, with model loading and checkpoints outside the throughput window. |
| Qwen3 4B Instruct 2507 LoRA, FP16 | 1 × RTX 5080 | 36.05 training tok/s after resume, 8,840.3 MiB peak | Commercial terminal profile at $0.27/h. Resumed from step 3 to step 12, 24 original records and 66.13 MB adapter reloaded. |
| Qwen2.5 7B Instruct QLoRA, NF4 and FP16 compute | 1 × RTX 4080 SUPER | 68.11 training tok/s after resume, 8,914.1 MiB peak | Commercial terminal profile at $0.20/h. Resumed from step 3 to step 12, 24 original records and 80.79 MB adapter reloaded. |

The Qwen3 14B TP2 server rejected unauthenticated API access, then streamed under authentication. It used the real signed runtime and the 45-input/192-output-token benchmark. Throughput figures for different concurrency, context, or precision describe their own experiments. [TP2 physical evidence](evidence/phase23/cross-architecture/qwen3-14b-awq-2x5080-tp2.json) · [Historical production comparisons](MULTI_GPU_BENCHMARKS.md) · [Fine-tuning and resume evidence](PHASE_23_ADVANCED_AI_TRAINING_REPORT.md)

## Remaining compatibility work

| Candidate | Configuration under review | Qualification dependency |
| --- | --- | --- |
| Wan I2V-A14B FP8 | 4 × RTX 4090, component placement; 6 × RTX 5080, split denoisers | The I2V artifact needs 35.58 GB. The RTX 4090 host had 19.27 GB of uncommitted cache budget during the snapshot. Six-GPU managed workflow and 49-frame comparison remain release gates. |
| Qwen-Image-2512 FP8 | 4 × RTX 4090 as an alternative to the existing 4 × RTX 5080 layer split | The 30.07 GB cache exceeds the observed uncommitted budget of 19.27 GB on the RTX 4090 host. |
| Qwen-Image-Edit-2511 | Exact FP8 artifact and supported reference path on both architectures | Upstream declares Apache-2.0. The dependency pins, editing workflow and memory footprint require physical validation. [Upstream model card](https://huggingface.co/Qwen/Qwen-Image-Edit-2511) |
| Qwen 2.5 72B Instruct AWQ | Five RTX 4090s via PP5; five or six RTX 5080s via a separate model distribution strategy | RTX 4090 PP5 is historical internal evidence. Cross-NUMA vLLM collectives on RTX 5080 remain outside commercial qualification. Five GPUs do not imply a supported TP5 layout. |
| Other large LLMs and adapters | 32B, 70B and 100B–120B where the model and runtime fit | Artifact licensing, exact memory layout and same-host QLoRA or inference evidence determine eligibility. |

Every live model's hardware matrix is available from the model's **Other GPU configurations** control. This includes pending and incompatible GPU counts alongside the qualified locations shown on the main setup list. [Updated catalog snapshot](evidence/phase23-1/fleet-model-compatibility.json) · [Release and configuration counts](PHASE_22_23_FINAL_COMMERCIAL_READINESS.md) · [Public model catalog](https://coresome.eu/docs/model-catalog)
