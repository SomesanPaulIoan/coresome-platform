# Supported GPU families

Coresome's fleet is built from NVIDIA GeForce GPUs qualified for controlled compute workloads. Every offered GPU belongs to a physical host that is online, has enough CPU, RAM and storage margin, and has passed the corresponding image qualification checks.

## GPU classes

| GPU | Nominal memory per GPU | Architecture family | Same-host quantity | Qualified scope |
| --- | ---: | --- | ---: | --- |
| RTX 4080 | 16 GB | Ada Lovelace | 1–4 in the RTX 4080 Series offer | Single-GPU AI, development, inference, image/video and fine-tuning profiles |
| RTX 4080 SUPER | 16 GB | Ada Lovelace | 1–4 in the RTX 4080 Series offer | Same qualified single- and same-host multi-GPU profiles as the host scope permits |
| RTX 4090 | 24 GB | Ada Lovelace | 1–5 | Larger-memory models and qualified multi-GPU inference |
| RTX 5080 | 16 GB | Blackwell | 1–6 on one host and 1–5 on the other | Qualified single-GPU workloads and same-NUMA multi-GPU configurations |

The RTX 4080 and RTX 4080 SUPER share a host and are sold as a mixed-rate offer. The live catalog shows which model each requested GPU will be, the exact aggregate VRAM and the resulting rate. Do not infer a price from the model name alone; use the accepted quote.

Memory is physical memory attached to each GPU. Two 16 GB GPUs do not become a transparent 32 GB pool. A model that requires 24 GB of addressable VRAM on one device needs a single 24 GB GPU or a runtime that explicitly supports model parallelism across the allocated devices.

## Included package

CPU choices depend on live host capacity and the minimum requirements of the selected environment. The current RTX 4090 location includes 20 GiB system RAM per GPU. A five-GPU instance there includes 100 GiB system RAM, with 120 GB nominal VRAM distributed across five 24 GB GPUs. Other GPU offers include system RAM equal to their nominal VRAM. The host must be able to reserve the entire package before accepting a deployment.

The deployment quote also shows the included encrypted SSD. Capacity is measured on the selected host after the mandatory 20% filesystem reserve. New deployments retain their workspace at no ongoing charge during Stop, subject to the retention policy. Earlier accepted quotes keep their terms.

## Availability and allocation

Available quantities reflect qualified GPUs that are not reserved, rented or offline. An offer is deployable only when the selected GPU count fits on one host and the selected template is qualified for that exact combination.

On the RTX 5080 hosts, PyTorch, JupyterLab and vLLM require same-NUMA placement. Cross-NUMA execution is not offered because measured distributed communication failed in the qualified environment. The catalog enforces that topology rule instead of presenting a count that is more likely to fail during startup.

Additional host-specific restrictions can include GPU model, image digest, CUDA compatibility and available memory. These restrictions are evaluated for the deployment, not copied from a generic GPU table.

## Workload fit

Use a 16 GB class GPU first for development, smaller quantized language models, transcription, image workflows and lightweight fine-tuning. Use the 24 GB RTX 4090 when a single-GPU model or image/checkpoint needs more memory, or when a qualified multi-GPU profile is defined for that host.

For multi-GPU training or inference, choose only a configuration that appears in the catalog for the requested GPU count. General parallel machinery such as tensor, pipeline or data parallelism is not equivalent to tested support for every model and GPU combination. The [model catalog](/docs/model-catalog) exposes qualified parallelism, runtime, precision and VRAM requirements from the current catalog.

## Dedicated GPU versus dedicated host

A reservation gives you exclusive ownership of the selected GPU devices for its lifetime. The physical host can still run other customer instances on unallocated GPUs. Coresome does not currently advertise an exclusive physical-host product.

That distinction matters for security, performance and billing. Other workloads on the host share the host kernel and NVIDIA driver, while the GPU devices assigned to your container remain isolated by the CDI allocation and scheduler controls. The [shared responsibility model](/docs/shared-responsibility) describes the customer controls that remain yours.
