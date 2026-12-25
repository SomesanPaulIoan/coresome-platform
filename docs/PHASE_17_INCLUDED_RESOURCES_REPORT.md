# Phase 17 deployment and included resources

The customer deployment flow has three steps. Hardware groups use the same GPU
model while selecting a single location and same-host offer. The environment
catalog searches templates and measured model configurations against that offer
and count. Incompatible environments are collapsed. Review uses the existing
account-scoped sequential name, an optional registered SSH key, and a fresh
authoritative quote. The existing authenticated SSE stream still drives lifecycle
updates.

Production activated at **2026-12-25 21:27:58 UTC** on
`phase17-included-resources-20261225-r3`. All four agents reported
`0.4.15`. The two earlier activation attempts rolled back automatically.
The first exposed a legal configuration validator that still required a
single package version. The second exposed an exact model catalog row that
still quoted a legacy RAM recommendation. Both were corrected before the
successful activation. Coresome briefly returned HTTP 502 during the
rolled-back restarts. Protected sites and containers passed the final checks.

The encrypted backup `control-plane-20261225T211535Z.tar.gz.gpg` passed
integrity, restore and second-replica checks before rollout. The activation
verified zero active instances and GPU claims, 20/20 GPUs mining, unchanged
financial and invitation totals, and four historical legal acceptances.
See [activation evidence](evidence/phase17/activation.json).

The final commercial release, `phase17-included-resources-20261225-final`,
completed at 21:40:12 UTC after a fresh verified offsite backup
(`control-plane-20261225T213920Z.tar.gz.gpg`). The served HTML, JavaScript
and CSS matched the production build byte for byte. The public pricing page
rendered the effective date and zero stopped rate at a 390 px viewport.
Protected containers and sites, invitations and financial counts passed the
release checks again. See [final deployment evidence](evidence/phase17/commercial-final.json)
and [served bundle hashes](evidence/phase17/frontend.json).

## Reservation and billing

Every new included-resources deployment gets 8 vCPU per GPU and system RAM equal
to the sum of the selected devices' nominal VRAM. A two-RTX-4090 deployment gets
16 vCPU and 48 GiB RAM. Host CPU/RAM limits and topology can make a larger
physical configuration unavailable.

The agent measures the actual filesystem containing encrypted backing images.
PostgreSQL serializes the storage reservation, exact GPU claims, CPU, RAM and
port allocation. The controller subtracts 20% of total filesystem capacity,
the configured infrastructure margin and any outstanding reservation bytes
without corresponding materialized backing blocks. Matching backing blocks
already reduce physical free space. Retained workspaces remain reserved on
their original host. Uncertain cleanup keeps storage fenced. Per-GPU capacity
is divided among eligible free GPUs and rounded down to whole GiB before
multiplication by the GPU count. Encryption and filesystem overhead consume
part of the provisioned backing quota. The agent rechecks the reserve at
materialization and preallocates an encrypted hard-quota volume.

Pricing engine 6 charges GPU compute from confirmed readiness through confirmed
shutdown and assigns zero ongoing storage charges to new stopped instances.
Earlier immutable pricing snapshots continue to meter under their original
terms. The new bilingual legal publication updates Terms, Payment and Billing,
and Storage and Retention. It retains the previous editions, the other existing
policy versions and historical acceptances.

## Measured fleet inventory

Read-only inventory and filesystem samples were collected before rollout.
Storage quantities are decimal GB. The 20% reserve is calculated in bytes from
the filesystem's measured total. Reported free bytes are those available to
normal filesystem allocation. Live entitlements can change as infrastructure
usage and reservations change.

| Host | Physical inventory | Nominal aggregate VRAM | Filesystem GB | Available GB | Mandatory reserve GB | Sampled usable vCPU | Sampled usable RAM MiB |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Rig 1 | 1 RTX 4080 + 3 RTX 4080 SUPER | 64 GiB | 1,964.62 | 1,608.16 | 392.92 | 31 | 115,616 |
| Rig 2 | 5 RTX 4090 | 120 GiB | 1,965.17 | 1,339.54 | 393.03 | 39 | 112,343 |
| Rig 3 | 6 RTX 5080 | 96 GiB | 2,001.02 | 1,713.03 | 400.20 | 43 | 113,333 |
| Rig 4 | 5 RTX 5080 | 80 GiB | 2,013.99 | 1,767.85 | 402.80 | 43 | 113,303 |

The generic Ubuntu CUDA environment uses the persisted independent-device
scope. Qualification for distributed runtimes and guided models remains
host-, count-, and mode-specific. The current topology evidence requires
same-NUMA placement for PyTorch, JupyterLab and vLLM on Rigs 3 and 4.
Aggregate VRAM is distributed device memory.

The controller still accounts for 185 GiB across 11 unreleased storage records
from failed instances dated 18 December. These records predate the change.
They remain fenced pending verifiable cleanup evidence. No data or reservation
was deleted based on the failed status alone. See
[post-rollout host capacity](evidence/phase17/host-capacity.json).

## Live supported configurations

Measured at 21:40 UTC. Each entry in the final column is
`GPU count → number of available model profiles` for the chosen offer. The
machine-readable matrix lists the individual models, revisions, precision,
parallelism and environments and includes a verified quote for every offer.

| Rig and offer | Available same-host GPU counts | Included SSD per GPU | Available measured profiles by count |
| --- | --- | ---: | --- |
| Rig 1, RTX 4080 Series, Bistrița | 1–3 | 261 GiB | 1 → 16, 2 → 3, 3 → 1 |
| Rig 2, RTX 4090, Bistrița | 1–4 | 150 GiB | 1 → 9, 2 → 3, 3 → 1, 4 → 2 |
| Rig 3, RTX 5080, Bistrița | 1–5 | 190 GiB | 1 → 8, 2 → 2, 3 → 1, 4 → 1, 5 → 1 |
| Rig 4, RTX 5080, Năsăud | 1–5 | 236 GiB | 1 → 10, 2 → 1, 3 → 0, 4 → 0, 5 → 1 |

Rig 1's sampled 31 usable vCPU fell below the 32 required for a four-GPU
deployment. Rig 2's usable RAM fell below 120 GiB for five RTX 4090s.
Rig 3's 43 usable vCPU fell below the 48 required for six RTX 5080s.
The five-GPU guided scopes shown for Rigs 3 and 4 use measured data-parallel
modes. This does not extend cross-NUMA tensor-parallel or general distributed
training qualification. See the [live matrix](evidence/phase17/catalog.json).

## Live workload checks

On Rig 2, the signed PyTorch environment ran a four-rank FP32 CUDA matrix
operation followed by an NCCL all-reduce on four exact RTX 4090 UUIDs. The
reservation included 32 vCPU, 96 GiB RAM and 600 GiB SSD. All four ranks produced
the expected result. The sample took 0.436–0.506 s per rank and recorded
16,908,800 peak PyTorch-allocated bytes per rank. These are smoke-test
measurements for a 1,024 × 1,024 input, not a model benchmark.

The fifth miner kept its original container ID across the reservation, Stop,
Start and Terminate. A marker written to the encrypted workspace was readable
after Start, and the same quota remained attached. Verified Terminate released
the storage record. All GPU power limits remained at 320 W. Dedicated canary
owners are outside the commercial account ledger. See
[Rig 2 evidence](evidence/phase17/rig2-four-gpu.json).

Two independent one-GPU canary owners then reached READY simultaneously on
Rig 2, each with its own exact UUID. All three unrelated miner container IDs
were unchanged. After both terminations, the fleet returned to 20/20 mining
with zero active instances. See [concurrent canary evidence](evidence/phase17/rig2-concurrent.json).

## Automated validation

The backend and PostgreSQL discovery run passed 550 tests. A billing-focused run
passed 33 tests after the final spending-rate display adjustment. Both frontend
bundles built successfully. Documentation validation covered 38 articles,
300 headings, 78 sitemap routes and 57 code blocks. Browser acceptance covered
arbitrary GPU counts, fixed resources, automatic naming, the three steps, SSE
reconnection and polling fallback. The READY update reached the browser fixture
in 14 ms in the recorded run. See [test evidence](evidence/phase17/tests.json).

## Upstream review

The artifact revisions below were resolved from the upstream repositories.
No new model configurations were published from this review. A qualifying
run still needs a measured host/GPU topology, precision or quantization,
peak VRAM on every device, output resolution/frame count or token count,
elapsed time, GPU-hour cost per completed output and repeated-run failure
behavior.

| Candidate and observed revision | Upstream runtime and license evidence | Publication decision |
| --- | --- | --- |
| Wan 2.2 T2V-A14B `c8c270b13ee05bfa474194ac9fb07a5868a97cea` | Apache-2.0 weights. Upstream documents FSDP with DeepSpeed Ulysses and benchmarks on four/eight Hopper GPUs. [Model card](https://huggingface.co/Wan-AI/Wan2.2-T2V-A14B/tree/c8c270b13ee05bfa474194ac9fb07a5868a97cea) | Fleet and precision qualification pending. |
| Wan 2.2 I2V-A14B `206a9ee1b7bfaaf8f7e4d81335650533490646a3` | Apache-2.0 weights, distinct image-to-video input path and Ulysses/FSDP recipe. [Model card](https://huggingface.co/Wan-AI/Wan2.2-I2V-A14B/tree/206a9ee1b7bfaaf8f7e4d81335650533490646a3) | Fleet and precision qualification pending. |
| Wan 2.2 TI2V-5B `921dbaf3f1674a56f47e83fb80a34bac8a8f203e` and Wan 2.1 T2V-1.3B `37ec512624d61f7aa208f7ea8140a131f93afc9a` | Apache-2.0 model cards. TI2V-5B is a separate 720p model. The live catalog remains authoritative for measured Wan 2.1 scopes. [TI2V-5B](https://huggingface.co/Wan-AI/Wan2.2-TI2V-5B) · [T2V-1.3B](https://huggingface.co/Wan-AI/Wan2.1-T2V-1.3B) | No expansion of existing scopes. |
| Tencent HunyuanVideo `6204ad6aea1a77ff5aba337c88278bb9500eb37d` | The published license excludes the EU, UK and South Korea from its territory. [Tencent license](https://huggingface.co/tencent/HunyuanVideo/blob/6204ad6aea1a77ff5aba337c88278bb9500eb37d/LICENSE) | Excluded for the Romanian fleet under that grant. |
| Qwen-Image `75e0b4be04f60ec59a75f475837eced720f823b6` and Qwen-Image-2512 `25468b98e3276ca6700de15c6628e51b7de54a26` | Apache-2.0 weights. The model cards document Diffusers. The distributed runtime must support the exact selected model and precision. [Qwen-Image](https://huggingface.co/Qwen/Qwen-Image) · [2512](https://huggingface.co/Qwen/Qwen-Image-2512) · [Diffusers](https://huggingface.co/docs/diffusers/en/training/distributed_inference) | Fleet memory, latency and stability measurements pending. |
| FLUX.2 klein 4B `e7b7dc27f91deacad38e78976d1f2b499d76a294` and FLUX.2 dev `e8af80c9dd820ab07ee4171d024f03e5c4b3024b` | Klein 4B publishes Apache-2.0 weights. Dev weights require separate commercial self-hosted rights for this use. [Klein 4B](https://huggingface.co/black-forest-labs/FLUX.2-klein-4B) · [Dev](https://huggingface.co/black-forest-labs/FLUX.2-dev) | Klein 4B is a qualification candidate. Dev needs commercial rights before any publication. |
| LTX-2 `64f65d09e0b76c96202b5bc09997673184cf9b5d` | The pinned card identifies full, distilled, FP8 and NVFP4 variants under the LTX-2 Community License. Its commercial terms include a revenue threshold and component licenses. [Pinned model card](https://huggingface.co/Lightricks/LTX-2/tree/64f65d09e0b76c96202b5bc09997673184cf9b5d) · [Model license](https://github.com/Lightricks/LTX-2/blob/main/LICENSE-2) | Commercial applicability and exact multi-GPU runtime tests pending. |
| LLMs, PyTorch, Diffusers, LoRA and QLoRA | vLLM tensor/pipeline modes, PyTorch FSDP and Diffusers component/data/tensor parallelism use different topology and memory contracts. Library licenses do not grant rights to the base model. [vLLM](https://docs.vllm.ai/en/latest/serving/parallelism_scaling/) · [PyTorch](https://pytorch.org/docs/stable/fsdp.html) · [PEFT](https://huggingface.co/docs/peft/main/en/accelerate/fsdp) | Keep the measured catalog scopes. Expand only after testing exact pinned combinations. |

## Screenshots and evidence

Screenshots use a sanitized browser fixture, including synthetic five- and
six-GPU offers to test the selector. They do not represent fleet capacity.

- [Hardware on desktop, light](../screenshots/phase17/hardware-desktop-light.png)
- [Hardware on desktop, dark](../screenshots/phase17/hardware-desktop-dark.png)
- [Environment catalog](../screenshots/phase17/environment-desktop-dark.png)
- [Review on desktop](../screenshots/phase17/review-desktop-dark.png)
- [Review on mobile, light](../screenshots/phase17/review-mobile-light.png)
- [Review on mobile, dark](../screenshots/phase17/review-mobile-dark.png)
- [Browser test output](evidence/phase17/browser.json)
