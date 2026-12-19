# Coresome AI Templates

Date: 2026-12-18 UTC

## Catalog model and signed images

Coresome deployments use maintained, versioned environments rather than empty
Linux containers or customer-supplied images. Each deployment stores the
template ID, version, signed registry digest, resolved host-local image ID,
accepted qualification contract and pricing snapshot.

All four production templates now use signed private-registry manifests under
`100.106.202.56:9500/phase2b2/`. The catalog, quote service, scheduler and
agent enforce the exact registry digest, resolved local image ID and signed
SPDX attestation. Docker's containerd image store reports the manifest/index
digest as `.Id`; classic overlay2 reports the config digest. Both identities
are recorded per host, so one signed manifest can be verified across the
fleet without conflating the two values.

The old Phase 1 images remain cached on the hosts and in the registry as a
rollback path. Docker tag deletion remains disabled.

## Ubuntu + CUDA developer base

Definition: `containers/base/Dockerfile`.

- Ubuntu 24.04 and digest-pinned NVIDIA CUDA `12.8.1` development base;
- Python `3.12.3`, working `python`, `python3`, `pip`, `pip3`,
  `python3 -m venv`, `ensurepip`, setuptools `81.0.0` and wheel `0.48.0`;
- bash, OpenSSH client/server, SCP/SFTP, Git, Git LFS, curl, wget, rsync,
  tar, zip/unzip, jq, tmux, nano and vim;
- GCC/G++, make, CMake, Ninja, pkg-config and zlib development headers;
- ping, traceroute, DNS tools, `nc`, `ss`, `file`, `less` and procps;
- `/usr/local/bin/coresome-new-env`, which creates a workspace virtual
  environment with `--system-site-packages`.

The root filesystem, `/root` and `/etc` remain read-only. Durable work and
caches live in quota-controlled encrypted `/workspace`; bounded tmpfs is used
for `/tmp` and framework fallback caches.

Signed registry reference:

```text
100.106.202.56:9500/phase2b2/cuda-ubuntu@sha256:460aa13f0c7a0d0f45b5dcfc16f60cea8f2a41e626ec94d743a3f01c522a1e66
```

Local Docker IDs:

- containerd store (Rigs 1 and 2):
  `sha256:460aa13f0c7a0d0f45b5dcfc16f60cea8f2a41e626ec94d743a3f01c522a1e66`;
- overlay2 (Rigs 3 and 4):
  `sha256:5f6fe5c90d9aee0e3b79607565fd458544c2f9c0f2cdc4a8d35852e00e07e46d`.

Image-list size is 15.8 GB. Single, dual and maximum-package live tests passed
for every marketed GPU family, including five GPUs on Rigs 3 and 4.

## PyTorch + CUDA AI developer

Definition: `containers/pytorch/Dockerfile`.

The image deliberately retains the PyTorch/CUDA/NCCL stack qualified on the
RTX 5080 fleet:

- PyTorch `2.10.0+cu128`;
- TorchVision `0.25.0+cu128`;
- TorchAudio `2.10.0+cu128`;
- NCCL `2.27.5`;
- Triton `3.6.0`.

The complete pinned library set is in `containers/pytorch/requirements.txt`
and the verified installed package list is in
`docs/AI_LIBRARY_CATALOG.md`. It includes the requested CUDA development
tooling and pinned NumPy, SciPy, Pandas, scikit-learn, plotting/vision,
Transformers, Accelerate, Hugging Face Hub, Datasets, Tokenizers, Safetensors,
SentencePiece, Sentence Transformers, PEFT, TRL, einops, tiktoken,
TensorBoard, Jupyter, IPython, ipywidgets, Plotly, requests and httpx
packages.

`python -m pip check` is clean. The runtime sets `USE_HUB_KERNELS=NO`, keeping
model loading on the PyTorch implementations shipped in the reviewed image
instead of fetching unqualified kernel repositories at model-load time.

Signed registry reference:

```text
100.106.202.56:9500/phase2b2/pytorch-cuda@sha256:7da3a5426adccea0607f0b8f360e066cab44aa18cfc7b25047b64cd3ba46fd70
```

Local Docker IDs:

- containerd store (Rigs 1 and 2):
  `sha256:7da3a5426adccea0607f0b8f360e066cab44aa18cfc7b25047b64cd3ba46fd70`;
- overlay2 (Rigs 3 and 4):
  `sha256:b881ee271be481c1d9bee8d59c320c1ff636471722673262f700e609a6e063ea`.

Image-list size is 29.3 GB. FP16/BF16 matrix multiplication, NCCL all-reduce,
all preinstalled imports, a workspace virtual environment, an additional
package install and no-broken-requirements checks passed.

Rig 3 and Rig 4 RTX 5080 multi-GPU qualification requires all selected GPUs to
be on one NUMA node. Cross-NUMA PyTorch NCCL pairs failed with a driver/NCCL
segmentation fault even on the legacy image, so the catalog fails closed:

- Rig 3: 1–3 same-NUMA RTX 5080 GPUs qualified;
- Rig 4: 1–2 same-NUMA RTX 5080 GPUs qualified;
- Rig 1: maximum three 4080 SUPER or one 4080 qualified;
- Rig 2: maximum four qualified RTX 4090 GPUs, excluding quarantined GPU 81.

Optional acceleration packages (`bitsandbytes`, FlashAttention, xFormers,
DeepSpeed and unreviewed Triton extensions) remain unqualified and are not
installed in the developer image.

## JupyterLab

Definition: `containers/jupyter/Dockerfile`.

This image builds on the signed PyTorch image and adds:

- JupyterLab `4.7.0`, Notebook `7.7.0`, IPython `9.19.1` and ipywidgets
  `8.1.9`;
- Plotly, Matplotlib, Pandas, NumPy, PyTorch and the rest of the inherited
  developer stack;
- example notebooks that check CUDA visibility and run a GPU computation.

Jupyter binds only to `127.0.0.1`, opens no browser and disables remote
access. SSH forwarding remains disabled by the workload profile. Approved
private customers reach it only through the isolated Coresome Jupyter gateway,
which authenticates the browser and injects a per-instance container secret
inside the fixed bridge. The direct port is never exposed; full details are
in [`JUPYTER_ACCESS.md`](JUPYTER_ACCESS.md).

Signed registry reference:

```text
100.106.202.56:9500/phase2b2/jupyterlab@sha256:5c672f53c5b5a4acdd575f0d4ec640cd7c9203e53f1df4fafc19d65a61b1488d
```

Local Docker IDs:

- containerd store (Rigs 1 and 2):
  `sha256:5c672f53c5b5a4acdd575f0d4ec640cd7c9203e53f1df4fafc19d65a61b1488d`;
- overlay2 (Rigs 3 and 4):
  `sha256:d291a76bea0c769612cc56d684d7cd989789d94b9e3785d17d6b37e9fa4e9b53`.

Image-list size is 29.3 GB. Notebook execution, imported library versions,
`pip check` and multi-GPU NCCL passed for every catalog scope. Jupyter follows
the same same-NUMA limits as PyTorch on Rigs 3 and 4.

## vLLM Inference

Definition: `containers/vllm/Dockerfile`.

The signed image is derived from the digest-pinned
`vllm/vllm-openai:v0.33.0` image. It contains:

- vLLM `0.33.0`;
- PyTorch `2.14.0+cu130`, CUDA `13.0`, NCCL `2.30.7`;
- Transformers `5.20.2` and Hugging Face Hub `2.4.0`;
- compressed-tensors `0.17.0`, FlashInfer `0.7.2.post1` and Safetensors
  `0.8.0`;
- pip `25.1.1` with `python3 -m pip check` passing.

The serving process binds to `127.0.0.1` and requires an API key. No
unauthenticated model-serving endpoint is published. Customers may start a
loopback server inside the hardened workload and use it from the same
container.

Signed registry reference:

```text
100.106.202.56:9500/phase2b2/vllm-cuda@sha256:344e2e2e7f68c13c34ca6639b94a60eb5c17053afa2365ef0e202916ee9d1929
```

Local Docker IDs:

- containerd store (Rigs 1 and 2):
  `sha256:344e2e2e7f68c13c34ca6639b94a60eb5c17053afa2365ef0e202916ee9d1929`;
- overlay2 (Rigs 3 and 4):
  `sha256:5f47e78b6daea564906b18c2dbc4a362cd0d438d15f72b2cf6f78f7c0370a8b7`.

Image-list size is 37.1 GB. Actual Qwen2.5-0.5B-Instruct inference passed on
RTX 4080, RTX 4080 SUPER, RTX 4090 and RTX 5080:

- single-GPU and TP2/NCCL modes;
- unauthenticated requests returned HTTP 401;
- warmed throughput was approximately 71–73 tokens/s for one GPU and
  53.6–58.1 tokens/s for TP2;
- RTX 5080 incurs approximately 42 seconds of one-time kernel compilation on
  the first request, while warmed requests run normally;
- RTX 5080 multi-GPU is restricted to 1–2 same-NUMA GPUs; larger or
  cross-NUMA sets remain disabled.

Quantized serving has not been live-qualified in this phase. The image carries
vLLM's supported quantized-kernel library stack, but no quantized model is
advertised as qualified until architecture-specific serving tests pass.

## Phase 3B Coresome Apps templates

ComfyUI Image Generation and ComfyUI Video Generation share one signed
ComfyUI image but use separate catalog profiles. The image is built on the
signed PyTorch + CUDA base with:

- ComfyUI commit `3345662d7ab15b79fad722a618152b8d3d4dc7a7`;
- PyTorch `2.10.0+cu128` and CUDA `12.8`;
- pinned `comfyui-frontend-package 1.62.3`,
  `comfyui-workflow-templates 0.11.142`, `av 19.1.0`,
  `aiohttp 3.14.5`, `alembic 1.20.1`, `SQLAlchemy 2.1.10`,
  `torchsde 0.2.6`, `einops 0.8.2` and the companion pinned packages in
  `containers/comfyui/requirements.txt`;
- disabled custom, partner and external API ComfyUI nodes by default;
- a loopback-only ComfyUI process and fixed `/opt/coresome/application_server.py`
  allowlist API. The image contains no downloaded model weights.

ComfyUI's upstream source is GPL-3.0. Internal qualification and signed image
publication do not resolve external distribution or commercial-offering
obligations; those require legal review before unrestricted public launch.

Signed registry reference:

```text
100.106.202.56:9500/phase3b/comfyui@sha256:f299db4b504433b4ebb4d4a703f6b251b561d5afb7402fb00bfde477738ec792
```

Local Docker IDs: Rigs 1–2 containerd
`sha256:f299db4b504433b4ebb4d4a703f6b251b561d5afb7402fb00bfde477738ec792`;
Rigs 3–4 overlay2
`sha256:7e6b9098cfd5bba0f57df7d9af089e5e7c2a22dae6da7ab000eee3d6c3aabf65`.

Qualified model manifests (downloaded only after customer confirmation):

- Stable Diffusion 1.5 repository `stable-diffusion-v1-5/stable-diffusion-v1-5`
  revision `451f4fe16113bff5a5d2269ed5ad43b0592e9a14`,
  `v1-5-pruned-emaonly.safetensors`, 4,265,146,304 bytes, SHA-256
  `6ce0161689b3853acaa03779ec93eafe75a02f4ced659bee03f50797806fa2fa`,
  CreativeML OpenRAIL-M. Workflows: text-to-image, image-to-image and 2x
  upscaling.
- Wan 2.1 T2V 1.3B repository
  `Comfy-Org/Wan_2.1_ComfyUI_repackaged` revision
  `d6258323e18f14c60d37899da97ca555f3118259`, Apache-2.0. Files:
  `split_files/diffusion_models/wan2.1_t2v_1.3B_fp16.safetensors`
  (2,838,303,560 bytes, SHA-256
  `be531024cd9018cb5b48c40cfbb6a6191645b1c792eb8bf4f8c1c6e10f924dc5`),
  `split_files/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors`
  (6,735,906,897 bytes, SHA-256
  `c3355d30191f1f066b26d93fba017ae9809dce6c627dda5f6a66eaa651204f68`)
  and `split_files/vae/wan_2.1_vae.safetensors` (253,815,318 bytes,
  SHA-256 `2fc39d31359a4b0a64f55876d8ff7fa8d780956ae2cb13463b0223e15148976b`).
  The guided workflow is bounded to 240–832 × 240–480, 9–33 frames and
  4–40 steps. The catalog exposes the image and video profiles separately so a
  customer cannot select a model outside the deployed profile.

## Ollama + qualified Qwen model

The Ollama image is built on the signed Ubuntu + CUDA base, with Ollama
`v0.40.24` downloaded from the official release and verified by SHA-256
`0c19ca9dd31b1c942442ddbe2eb901a9961ee55d127e3d0828f34cb4beef2245`.
It runs only on container loopback and has no public rig listener.

Signed registry reference:

```text
100.106.202.56:9500/phase3b/ollama@sha256:2146e395126c088b8be21a8522828ec3c21a31cd737b7bc4e5d38e27ef55b8fc
```

Local Docker IDs: Rigs 1–2 containerd
`sha256:2146e395126c088b8be21a8522828ec3c21a31cd737b7bc4e5d38e27ef55b8fc`;
Rigs 3–4 overlay2
`sha256:d8f4e6908cdc7ca692a6dff1417d87d88a343e133a3097cdcca7660558b6f547`.

The qualified model is `qwen2.5:0.5b` (Ollama library, Apache-2.0 per the
Qwen model family release). The guided API and browser catalog expose only
that verified model; customers may use the normal Ollama CLI inside their
isolated terminal but those manually pulled models are not advertised as
qualified catalog options.

## Applications intentionally not enabled

Open WebUI remains unavailable because its current official reverse-proxy
requirements require the application at the root of its own hostname with no
base-path mode. The approved gateway keeps applications on the isolated
`srv1988733.hstgr.cloud:9445` hostname under `/workspace/<path-id>/`; adding
a second root hostname would require a reviewed public DNS/TLS/cookie
boundary and is not done in Phase 3B.

TensorFlow, Whisper, code-server, Kohya_ss and LLaMA-Factory remain disabled
candidates until an immutable signed image and measured host/GPU/model/
resource qualification prove them safe and reliable. Existing Ubuntu,
PyTorch, JupyterLab and vLLM templates remain available.

## Rollout status

The final signed catalog was promoted only after all four images were
distributed and live-qualified. The browser customer journey exercised the new
PyTorch image through the commercial UI, including a two-GPU Site D
deployment, immediate imports, workspace virtual environments, Qwen2.5-7B
inference, lifecycle persistence and termination. No Phase 1 image remains
active in the commercial catalog.
