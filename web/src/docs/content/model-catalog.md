# Qualified model catalog

Find an AI model and compare the GPU configurations Coresome has tested. Select **Ready to deploy** to filter by current capacity. Use **GPU and price filters** to narrow the results by device count, total VRAM and hourly rate. Compare measured workloads in [Coresome Compute Benchmarks](/docs/compute-benchmarks).

:::model-catalog

## How to read a model entry

Start in [Apps](/apps) and open an application category to compare models. Model cards show the version, supported tasks and current availability. Where measurements exist, the cards also show example output, timing, a tested hardware configuration and a starting hourly rate.

Select a model to see the recommended setup and other qualified options. **Review deployment** shows the signed total hourly rate, included CPU, system RAM and SSD. GPU Cloud remains the hardware-first path when you already know which GPU family and count you need.

The live deployment flow revalidates the chosen entry. A model in the catalog is not a promise that every GPU count or every host is equivalent. A configuration becomes deployable only when the selected host, image qualification, GPU topology, cache readiness and resource limits all match.

A tested configuration displays **Temporarily out of capacity** when its hardware or verified model files are unavailable. Apps displays **Not currently supported** when there is no qualified configuration for the model. Recommendations use the price and comparable measured performance of available configurations. For other configuration sets, the lowest available rate guides the recommendation.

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
