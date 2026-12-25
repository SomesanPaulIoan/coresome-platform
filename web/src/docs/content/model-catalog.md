# Qualified model catalog

The qualified model catalog is generated from Coresome's live public model endpoint. It lists models that have an exact runtime, image, GPU, precision and parallelism record for at least one supported configuration, plus models retained in the catalog for visibility when they are not currently deployable.

:::model-catalog

## How to read a model entry

Each model record identifies the model family and revision, workload type, license, artifact size, required and recommended VRAM, supported GPU models and runtime compatibility. Where a configuration exists, the entry also shows GPU count, parallelism, context length, included CPU/memory/storage, current hourly rate and cache state.

The live deployment flow revalidates the chosen entry. A model in the catalog is not a promise that every GPU count or every host is equivalent. A configuration becomes deployable only when the selected host, image qualification, GPU topology, cache readiness and resource limits all match.

Compatibility and current capacity are separate checks. The catalog distinguishes **Available**, **Compatible — temporarily out of capacity**, and **Not yet qualified**. A qualified configuration remains visible when its GPUs are temporarily reserved, so you can compare alternatives without treating a capacity shortage as a permanent incompatibility. A model without exact runtime, image, GPU and parallelism evidence remains unavailable even if its advertised memory size would fit.

## Cache and license status

`Pre-downloaded` means the approved model revision is available from a reviewed host cache and is mounted read-only. `Customer download` means the workflow fetches the model into the customer's encrypted workspace, where it consumes quota and must be removed before termination unless you have downloaded it elsewhere. Some catalog records are visible for planning while no active configuration is deployable; the availability field explains that state.

Licenses are recorded per model. Apache-2.0, MIT and CreativeML OpenRAIL-M entries have different redistribution, commercial-use and acceptable-use terms. Coresome's catalog entry does not replace the model card, license text or your obligation to review them. Open weights are not uniformly permissive.

## Parallelism and topology

The configuration list is the authority for what a model supports on Coresome. Tensor parallelism splits one model across GPUs; pipeline parallelism stages it; data parallelism runs independent model replicas. Those modes have different memory, communication and concurrency behavior.

On RTX 5080 hosts, qualified tensor/pipeline configurations use same-NUMA placement. Independent data-parallel replicas are labeled separately and do not imply a single model split over all GPUs. Aggregate VRAM shown in the catalog is the sum of allocated devices for planning; it is not a single CUDA memory pool. A larger GPU count is offered only when that exact model count records a supported tensor, pipeline, data-parallel or other measured layout.

## Choosing a model

Use the search field to find a model or workload. Prefer a recommended configuration whose VRAM and GPU count fit the task, then confirm the exact precision and context length. For a new model, start with a bounded request and inspect memory and output. If the model is not listed as deployable, do not assume the API can load it from a generic image; the qualified catalog fails closed.

For a practical inference walkthrough, see [vLLM inference](/docs/vllm) or [Ollama inference](/docs/ollama). For benchmark context, see [Benchmark methodology](/docs/benchmark-methodology).
