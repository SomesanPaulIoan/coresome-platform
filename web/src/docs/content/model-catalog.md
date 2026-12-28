# Qualified model catalog

Find an AI model and compare the GPU configurations Coresome has tested. Select **Ready to deploy** to filter by current capacity. Use **GPU and price filters** to narrow the results by device count, total VRAM and hourly rate. Compare measured workloads in [Coresome Compute Benchmarks](/docs/compute-benchmarks).

:::model-catalog

The Video Generation card plays a silent excerpt from a Wan 2.2 T2V-A14B render on four RTX 4090s. Use the pause button in the corner to stop it. With reduced motion or data saving enabled, select play to load the video. Individual model samples play on a sustained mouse hover or when you select **Preview**. A preview never starts a rental.

## How to read a model entry

Start in [Apps](/apps) and search by task, model or family. A category shows currently qualified choices and the lowest available hourly rate where capacity allows. Select **Preview** to play a muted model sample where one is available. Additional details include version, precision and license.

Select a model to compare every qualified setup. Each row shows device count, memory per GPU, distributed memory, included vCPU, RAM and SSD, location and hourly total. Each device has its own memory. Availability refreshes while you view the page. Select an available row and choose **Continue to deployment** to review the signed quote. [GPU Cloud](/gpus) starts with hardware instead.

**Lowest hourly price** compares rental rates. **Fastest measured** compares throughput for matching workloads. **Lowest cost/job** combines measured generation time with the hourly rate. The benchmark excludes other billable Ready time. Your prompt and settings can change the result. A busy setup remains visible for comparison. Only the scheduler can confirm capacity at launch.

## Managed Creator Studio video

The five qualified Wan Creator Studio video configurations include the same CPU storyboard, multilingual voice-over, project timeline and export tools. Review the [configuration matrix](/docs/creator-studio-projects#compare-qualified-creator-studio-video-configurations) for native canvas sizes, frame counts, available continuation workflows and current offer rates. The Wan 2.1 guided workflow is a separate application.

## Cache and license status

`Pre-downloaded` means the approved model revision is available from a host cache and is mounted read-only. Shared model preparation takes place before deployment and uses no workspace quota. An application can still need time to load the cached weights into GPU memory during start or on its first request.

`Customer download` means the workflow fetches weights into your encrypted workspace. Those files use your SSD quota and are removed with the workspace when you terminate the instance. Catalog records without a deployable configuration show the reason in the availability field.

Licenses are recorded per model. Apache-2.0, MIT and CreativeML OpenRAIL-M entries have different redistribution, commercial-use and acceptable-use terms. Coresome's catalog entry does not replace the model card, license text or your obligation to review them. Open weights are not uniformly permissive.

## Parallelism and topology

The configuration list is the authority for what a model supports on Coresome. Tensor parallelism splits one model across GPUs; pipeline parallelism stages it; data parallelism runs independent model replicas. Those modes have different memory, communication and concurrency behavior.

On RTX 5080 hosts, qualified tensor/pipeline configurations use same-NUMA placement. Independent data-parallel replicas are labeled separately and do not imply a single model split over all GPUs. Aggregate VRAM shown in the catalog is the sum of allocated devices for planning; it is not a single CUDA memory pool. A larger GPU count is offered only when that exact model count records a supported tensor, pipeline, data-parallel or other measured layout.

## Choosing a model

Use the search field to find a model or workload. Prefer a recommended configuration whose VRAM and GPU count fit the task, then confirm the exact precision and context length. For a new model, start with a bounded request and inspect memory and output. If the model is not listed as deployable, do not assume the API can load it from a generic image; the qualified catalog fails closed.

For a practical inference walkthrough, see [vLLM inference](/docs/vllm) or [Ollama inference](/docs/ollama). For benchmark context, see [Benchmark methodology](/docs/benchmark-methodology).
