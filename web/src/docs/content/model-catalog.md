# Qualified model catalog

Find an AI model and compare the GPU configurations Coresome has tested. Select **Ready to deploy** to filter by current capacity. Use **GPU and price filters** to narrow the results by device count, total VRAM and hourly rate. Compare measured workloads in [Coresome Compute Benchmarks](/docs/compute-benchmarks).

:::model-catalog

## How to read a model entry

Start in [Apps](/apps) and open an application category to compare models. Model cards show the version, supported tasks and current availability. Where measurements exist, the cards also show example output, timing, a tested hardware configuration and a starting hourly rate.

Select a model to see every qualified setup. Each card shows the GPU count, memory per GPU, included CPU, RAM and SSD, and hourly rate. Matching packages share one card and each location has its own availability and **Review deployment** action. You can sort by availability, hourly price or measured performance for matching benchmark workloads. The signed quote confirms the configuration and price for the location you chose. GPU Cloud remains the hardware-first path when you already know which GPU family and count you need.

The live deployment flow revalidates the chosen entry. A model in the catalog is not a promise that every GPU count or every host is equivalent. A configuration becomes deployable only when the selected host, image qualification, GPU topology, cache readiness and resource limits all match.

A tested configuration stays visible when it runs out of capacity. Its location shows the availability reason until you can deploy there again. **Other GPU configurations** shows hardware that still requires workload qualification and configurations incompatible with the current model requirements. The recommendation considers available configurations. **Best measured value** uses measured throughput and hourly price for comparable runs. The lowest hourly price guides the recommendation when the available measurements cover different workloads.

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
