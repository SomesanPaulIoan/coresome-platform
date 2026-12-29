# Coresome Compute Benchmarks

These measurements come from physical Coresome hosts on 25–28 December 2026. Compare GPU counts only when the model, precision, runtime, prompt, context and batch settings match. Availability and your signed quote are shown in the live model catalog.

## Large language model inference

### Qwen 2.5 72B Instruct AWQ

Qwen revision `698703eae6604af048a3d2f509995dc302088217`. Both runs used vLLM 0.33.0, PyTorch 2.14.0 with CUDA 13.0, AWQ 4-bit weights and FP16 execution. One model spanned pipeline stages on the same host. The server used a 4,096-token context limit with CPU weight offload set to 0 GiB.

| Configuration | First token | Single request | 8 requests | Peak VRAM per GPU |
| --- | ---: | ---: | ---: | ---: |
| 4 × RTX 4090, pipeline | 125 ms | 20.99 tokens/s | 152.99 tokens/s | 20,666 MiB |
| 5 × RTX 4090, pipeline | 149 ms | 18.83 tokens/s | 138.07 tokens/s | 20,678 MiB |

The streaming probe used a 66-token prompt and generated 192 tokens in the four-GPU run. A separate long-prompt probe reached 3,855 tokens on both configurations. The table shows wall-clock generation rates for the streaming and concurrent probes. Both servers rejected unauthenticated API requests.

At the measured rate of **$0.35 per GPU-hour**, the single-request rate corresponds to about **$18.53** per million output tokens on four GPUs and **$25.81** on five. Each estimate divides the hourly GPU total by the single streaming request’s output tokens per second, then multiplies by 1,000,000 / 3,600. The rate counts generated tokens across the complete timed request, including the wait for the first token. It excludes input tokens from the count and assumes continuous use without gaps. Startup, idle time, different prompts and current tariffs affect actual spend. Four GPUs were faster and lower-cost for this run. The five-stage configuration was an internal benchmark.

On 26 December, a separate internal run used four RTX 4090s and a 16,384-token configured context with the same model revision, AWQ weights and pipeline layout. The authenticated request reached **16,153 prompt tokens** and took **6.83 seconds to first token**. The highest device sample was **18,994 MiB**. This measures a long-context request. Check the live catalog for the context available on a customer deployment.

On 27 December, the separate **four-RTX 4090 tensor-parallel offer** qualified the signed vLLM 0.36.0 image at **$1.40/hour**. The managed workload bridge observed first streamed content at **157.478 ms** and **10.328 decoded tokens/s** for its 64-token response. A separate probe accepted a **3,545-token prompt** with a 4,096-token context cap. These statistics use a different run and request shape from the pipeline table. The live offer uses GPU-hour pricing.

### Qwen3 14B AWQ independent replicas

Qwen revision `31c69efc29464b6bb0aee1398b5a7b50a99340c3`. vLLM 0.33.0 with AWQ 4-bit weights, FP16 execution and a 4,096-token configured context. Each replica loaded its own complete copy of the model. The six-GPU RTX 5080 run generated **185.14 output tokens/s** across eight concurrent requests, measured **143 ms** to first token on the streaming probe, reached a 3,834-token prompt in the long-context probe and peaked at **13,762 MiB** on one device.

For a matching setup, follow the [vLLM guide](/docs/vllm). Choose an available configuration from the [model catalog](/docs/model-catalog) before entering parallelism flags.

### Qwen3 32B AWQ tensor parallelism

The approved vLLM 0.36.0 runtime served Qwen3 32B AWQ on **two same-NUMA RTX 4080 SUPER GPUs** at **$0.40/hour**. The streaming test sent 25 prompt tokens and received 64 output tokens. First content arrived after **81.921 ms**. The remaining 63 tokens divided by the time from first content to stream completion gave **15.647 decoded tokens/s**. A separate batch of eight concurrent requests reached **116.921 output tokens/s in aggregate**, counting all completions over the wall time of the batch. The FP16 runtime used a 4,096-token context, accepted a 3,524-token prompt, and reached **13,560 MiB** on each GPU. The terminal environment uses an authenticated loopback API.

The same runtime served Qwen3 14B AWQ across **two same-NUMA RTX 5080 GPUs** at **$0.54/hour**. One request reached **25.285 output tokens/s** with its first token at **53.079 ms**. Eight requests reached **190.06 output tokens/s**. The FP16 runtime used a 2,048-token context, accepted a 1,778-token prompt and peaked at **13,620 MiB** on each GPU.

An earlier **vLLM 0.33.0** test of Qwen3 32B AWQ on two RTX 4080 SUPERs measured 3.215 seconds to first token with 3,834 prompt tokens. Dividing the input count by the unrounded wait gives **1,192.69 prompt tokens/s**. This includes request overhead and first-token generation. It is a historical prompt measurement, separate from the current runtime’s decode result.

## Adapter fine-tuning

A guided Qwen3 0.6B LoRA run on **one RTX 5080** reached **61.37 training tokens/s** after resuming from checkpoint 3. It ran through step 20 and exported the adapter. The dataset had 26 training and six validation examples. The run used revision `c1899de289a04d12100db370d81485cdf75e47ca`, FP16, 128-token sequences at most, microbatch 1 and two gradient accumulation steps.

A separate command-line QLoRA test used **one RTX 4080 SUPER**, NF4 weights and FP16 execution. It resumed from step 3 through step 12 at **46.86 training tokens/s**. These small runs used different training methods and datasets. They verify checkpoint recovery and training progress. They cannot establish a hardware ranking or predict model quality on your data. [Prepare a training dataset](/docs/training-datasets).

## Guided image generation

Black Forest Labs FLUX.2 Klein 4B FP8 distribution revision `5b4408e59397a4a37ccb46afe426d8ed86379441` with Comfy encoder and VAE artifacts at `5b3abca5c0dc1ecd4eaf3340868d09063fc1c965`. The signed ComfyUI runtime used PyTorch 2.10.0 with CUDA 12.8. The 1024 × 1024 text-to-image run used four steps on an RTX 5080. It took **6.03 seconds** and the probe peaked at **14,868 MiB** of device memory. The image decoded successfully. Component residency and offload timing are outside this measurement.

![A glass observatory in a snowy mountain landscape generated during the FLUX.2 qualification](/docs/benchmarks/flux-klein-observatory.jpg)

## Advanced image generation

Qwen-Image-2512 FP8 generated a **1024 × 1024** product image in Creator Studio on **four RTX 5080 GPUs**. The managed job took **67.02 seconds** with a warm model cache. Loading took **10.83 seconds**. Text encoding and 28 denoising steps took **48.76 seconds**. The transformer was split over two devices, with the text encoder and VAE on the other two. Peak container memory reached **20.29 GiB**, including temporary loading.

![A cobalt perfume bottle beside a BLUE HOUR card rendered by Qwen-Image-2512](/docs/benchmarks/qwen-2512-blue-hour.jpg)

The same prompt, seed and canvas on one RTX 5080 with FLUX.2 Klein 4B FP8 took **8.53 seconds** using its four-step preset. Qwen retained the full lettering and the requested window reflections in this sample. The timings are for their respective presets.

## Guided video generation

Wan 2.2 TI2V 5B used the Comfy repack at revision `5df3a4a3ed0628002308022198249dbbbd045d09` with FP16 diffusion weights and an FP8 text encoder. Text-to-video took **36.07 seconds** for **832 × 480, 49 frames and 20 steps** on one RTX 4090. Peak device memory was **23,164 MiB**. All 49 VP9 frames decoded. The separate internal 1280 × 704 run at 25 frames and 12 steps took **21.04 seconds** in a warmed workload and peaked at **24,060 MiB**. Different frame counts and sampling settings make these separate examples.

Wan 2.2 T2V-A14B used the Comfy scaled-FP8 repack at revision `5df3a4a3ed0628002308022198249dbbbd045d09` on **four RTX 4090s**. Creator Studio produced a silent **832 × 480** H.264 MP4 with **49 native frames at 16 fps**. The two ten-step denoising stages took **203.29 seconds**. Component loading and CUDA materialization took **10.77 seconds**. The application job took **226.27 seconds** through full MP4 validation. At an hourly rate of $1.40, a job of that length represents about **$0.088** of a ready instance’s rental time. Actual billing uses the full elapsed READY interval.

The matched December 27 run used that same revision, FP8 weights, prompt, seed, 832 × 480 native canvas and 20 steps. All configurations decoded 49 frames at 16 fps from an exact 832 × 468 crop.

| Allocation | Job elapsed | Denoising | Highest peak on one GPU | Hourly rate | Estimated job processing cost |
| --- | ---: | ---: | ---: | ---: | ---: |
| 4 × RTX 4090 | 226.71 s | 203.34 s | 18,763 MiB | $1.40 | $0.088 |
| 5 × RTX 5080 | 289.47 s | 264.86 s | 11,671 MiB | $1.35 | $0.109 |
| 6 × RTX 5080 | 290.55 s | 264.86 s | 11,619 MiB | $1.62 | $0.131 |

Both RTX 5080 runs use two GPUs per denoiser and produced the same MP4. Five cards used less instance time cost than six for this workload. The four-RTX 4090 run measured the fastest finish and the lowest estimated processing cost. Actual charges reflect all elapsed READY time.

The **193-frame compact vertical** RTX 4090 run took **839.51 seconds** at 384 × 672 native. Its 378 × 672 MP4 decoded 193 frames at 16 fps for exactly **12.0625 seconds**. The highest device peak was **23,041 MiB**. This shorter canvas allows more native frames and differs from the native 720p landscape preset.

The **288 × 512 long vertical** canvas generated **241 and 321 native frames** at 16 fps. The 15.0625-second clip took **490.86 seconds** with a maximum GPU sample of **21,603 MiB**. The 20.0625-second clip took **766.26 seconds** with a maximum GPU sample of **23,815 MiB**. These runs used the same RTX 4090 configuration and fully decoded both MP4s.

Peak reserved CUDA memory was **17.46, 17.48, 6.94 and 4.38 GiB**. Registered parameters remained on their assigned GPUs at five measured checkpoints through decode. The run copied decoded frames to CPU for encoding. Temporary loading and the transfer path between GPUs were outside the residency measurement. The 5B example used a different checkpoint, precision, frame rate and export format. Each timing describes its own workload.

Wan 2.2 I2V-A14B used the scaled-FP8 Comfy repack at revision `5df3a4a3ed0628002308022198249dbbbd045d09` on **five RTX 5080s**. A warm-cache hardware test generated 832 × 480 landscape and 480 × 832 portrait clips, each with **49 frames at 16 fps** and 20 steps. Loading and device placement took **9.56 seconds**. Denoising took **266.71–267.06 seconds** per clip. The vertical assembly used the preceding clip's decoded final frame and exported 98 frames at 468 × 832.

Each denoiser occupied two GPUs. The fifth GPU held the text encoder and VAE. Peak CUDA reservations were **10.78, 10.28, 10.78, 10.28 and 10.68 GiB**. Container memory peaked at **2.89 GiB**. The runtime initially stages weights on CPU, then places them on the assigned GPUs. Recorded checks confirmed GPU placement after loading and through both denoising stages and decode. The workload transferred intermediate tensors between GPU devices.

![An amber lantern in a vertical scene generated by Wan 2.2 I2V-A14B](/docs/benchmarks/wan-i2v-lantern.jpg)

![A red tram on wet cobblestones, a decoded frame from the Wan text-to-video qualification](/docs/benchmarks/wan-tram-frame.jpg)

A commercial-resource retest used the signed ComfyUI runtime and verified files already on each host. The first generation starts with a new application process. The repeat uses the same dimensions and steps with another seed in the same process. These are end-to-end generation measurements and do not isolate model initialization.

| Model and GPU | First generation | Same-process repeat | Peak device memory | Peak container memory |
| --- | ---: | ---: | ---: | ---: |
| FLUX.2 Klein 4B FP8, 1 × RTX 5080, 1024 × 1024, 4 steps | 6.02 s | 2.51 s | 14,836 MiB | 2.12 GiB |
| Wan 2.2 TI2V 5B, 1 × RTX 4090, 832 × 480, 49 frames, 20 steps | 31.06 s | 29.06 s | 23,164 MiB | 2.54 GiB |

ComfyUI configured CPU as the offload destination for the text encoder and VAE. The run did not quantify transferred weights or activations. See the [FLUX.2 image guide](/docs/comfyui) and [Wan video guide](/docs/video-generation) for the corresponding presets.

The five-RTX 5080 Creator Studio demonstration produced nine sequential I2V clips with verified final-frame handoffs. Each clip used 49 native frames at 832 × 480 and 16 fps. Creator Studio exported a **27.5625-second 1080p** MP4 at 16 fps and verified both the video and original surf audio tracks. At **$1.35/hour**, the generation jobs across the T2V reference and I2V project corresponded to **$1.0957**. The equivalent for both full READY intervals was **$1.1525**. The demonstration used internal qualification with no customer charge.

## First Light landscape measurements

These December 28 runs used Wan 2.2 T2V-A14B FP8, 20 steps, 832 × 480 native, 832 × 468 cropped output and 16 fps. The times include different amounts of generated footage. Compare identical workloads before choosing hardware on cost.

| Configuration | Native playback | Generation | Ready time and cost |
| --- | --- | ---: | --- |
| 4 × RTX 4090 | 81 frames · 5.0625 s | 443.03 s | 462.42 s · $0.1798 |
| 4 × RTX 4090 | 121 frames · 7.5625 s | 814.51 s | 836.41 s · $0.3253 |
| 5 × RTX 5080 | 49 frames · 3.0625 s | 289.57 s | 302.74 s · $0.1135 |
| 5 × RTX 5080 | 81 frames · 5.0625 s | 580.95 s | 605.04 s · $0.2269 |
| 6 × RTX 5080 | 81 frames · 5.0625 s | 581.88 s | 602.92 s · $0.2713 |

The hourly rates were $1.40 for four RTX 4090s, $1.35 for five RTX 5080s and $1.62 for six RTX 5080s. These were internal tests. At 81 frames the four-4090 job finished about 138 seconds sooner than the five-5080 job and cost about $0.047 less in Ready time. Timing depends on the selected workload. The Ready interval includes checking the results. A customer pays for the actual time an instance remains Ready at the rate in its quote.

## What a finished project cost

**Light over the Ridge** used four RTX 4090s at $1.40 per hour. The six video jobs took **1,428.803 seconds**. At that rate the generation time alone corresponds to **about $0.56**. Across two full READY intervals, including editing, review and re-export, the workspace ran for **2,554.537 seconds**. The recorded rental equivalent was **$0.9934**. Both figures describe the same project and should not be added together. Internal qualification credit covered the demonstration. No customer paid for it.

## Multi-GPU communication

PyTorch 2.14.0 with CUDA 13.0 and NCCL 2.30.7 returned the expected sum in a same-host all-reduce. The test sent 64 MiB per rank, with three warmups and ten measured iterations. The slowest rank's median was **29.56 ms** on four RTX 4090s and **30.06 ms** on five. The runtime reported shared-memory and socket transport markers. These are isolated collective timings. Training, pipeline serving and distributed attention have their own communication patterns.

See [benchmark methodology](/docs/benchmark-methodology) for how to interpret measured throughput, memory and context.

### Creator Studio vertical assembly

An RTX 4090 generated nineteen new vertical scenes with Wan 2.2 TI2V 5B.
The native 480 × 832 clips used 49 or 81 frames and ran at 24 fps. Each
continuation used the actual final frame of the preceding native clip.
Creator Studio cropped the output to exact 9:16 at 468 × 832 and verified
every H.264 frame.

| Target | Scenes | Exported length | Decoded frames | Assembly and validation |
| --- | ---: | ---: | ---: | ---: |
| 15 s | 5 | 15.54 s | 373 | 4.69 s |
| 30 s | 10 | 29.75 s | 714 | 8.43 s |
| 60 s | 19 | 60.125 s | 1,443 | 15.92 s |

The three exports use prefixes of the same continuous sequence. The nineteen
clip jobs ran for 738.90 seconds, including their individual encoding steps.
The GPU peaked at 23,132 MiB and the workload at 2.92 GiB of container
memory. The full sequence and its assembly correspond to about $0.073 at
$0.35 per elapsed READY hour. Actual rental time includes additional waiting
and review. The exported durations come from assembly of short native clips
at 24 fps. The sequence uses ordinary cuts and no frame interpolation.

### Wan 2.2 T2V-A14B FP8 research run

A physical four-RTX 4090 test generated **49 frames at 832 × 480 and native
16 fps**. The pinned Comfy repack used scaled FP8 weights and placed the
high-noise denoiser, low-noise denoiser, UMT5 text encoder and VAE on separate
GPUs. The test recorded GPU-resident parameters for all four components after
loading and after each inference stage.

The twenty denoising steps took **203.33 seconds**, VAE decode took
**3.02 seconds**, and MP4 encoding and validation took **1.49 seconds**.
The largest CUDA allocation peak was **16.15 GiB** on one GPU. The complete
3.0625-second export decoded successfully. The scheduler recorded
**236.68 seconds** in READY, equivalent to **$0.092** at $1.40/h for the four
GPUs. This test used warm verified model files and a separate experimental
runner. The managed Creator Studio result appears under Guided video generation.

![An amber lantern over a teal lagoon, decoded from the four-RTX 4090 Wan A14B test](/docs/benchmarks/wan-a14b-lantern.jpg)

## FLUX.2 Klein on RTX 4080 and RTX 4080 SUPER

The fast FLUX.2 Klein 4B FP8 preset generated 1024 × 1024 images in four steps on both Ada GPUs. Each run also generated the balanced and high presets and verified a reference-image edit. The Ada packages include 7 vCPU and 16 GiB RAM. Current SSD capacity and availability appear at each location in Apps.

| GPU | Cold fast preset | Warm fast preset | Peak GPU memory | Verified hourly price |
| --- | ---: | ---: | ---: | ---: |
| 1 × RTX 4080 | 5.52 s | 3.01 s | 14,761 MiB | $0.18 |
| 1 × RTX 4080 SUPER | 5.52 s | 2.51 s | 14,744 MiB | $0.20 |

These are elapsed generation jobs for the specified settings, including their application overhead. Instance charges are based on the time the GPU allocation remains active. [Compare FLUX.2 configurations](/apps/image/comfyui-image-flux2-klein-4b)
