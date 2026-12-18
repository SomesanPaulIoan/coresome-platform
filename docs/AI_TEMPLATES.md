# Coresome AI Templates

Date: 2026-12-18 UTC

## Catalog model

Coresome templates are versioned environments, not arbitrary base images.
Each deployment stores the template ID, template version, image identity and
accepted qualification contract. The scheduler and host agent revalidate that
contract before a container can run.

The current public platform remains private internal testing. A template
marked `internal-qualified` is not a public hostile-tenant or supply-chain
approval.

## Ubuntu + CUDA developer base

The Phase 2B.2 definition is `containers/base/Dockerfile`. It is built from a
digest-pinned NVIDIA Ubuntu 22.04 CUDA image and includes:

- Ubuntu 22.04, CUDA 12.4.1 development tools and the matching compiler
  toolchain;
- Python 3.10 with working `python`, `python3`, `pip`, `pip3`,
  `python3 -m venv`, `ensurepip`, setuptools and wheel;
- Git, Git LFS, OpenSSH client/server, SCP/SFTP, bash, tmux, nano/vim,
  curl, wget, rsync, tar, zip/unzip and jq;
- GCC, G++, make, CMake, Ninja, pkg-config and common build headers;
- networking and diagnostic utilities (`ip`, ping, traceroute, DNS tools,
  nc, less, file and logs through Docker).

The image creates `/usr/local/bin/coresome-new-env`. It only creates
environments below `/workspace`, using `--system-site-packages` so a customer
does not duplicate the preinstalled CUDA libraries.

The locally validated build has image ID:

```text
sha256:d86bb2ccc1b044b7c478ae0e45778765c07c6489f472fdd7099464933073b8ca
```

The image was tested with a read-only root, tmpfs `/tmp`, tmpfs `/workspace`,
`python`, both pip commands, `ensurepip`, compilers, CMake, Ninja and virtual
environment creation. It is not yet loaded onto all rigs.

## PyTorch + CUDA AI developer

The Phase 2B.2 definition is `containers/pytorch/Dockerfile`. It keeps the
validated PyTorch/CUDA combination:

- PyTorch 2.9.1;
- TorchVision 0.24.1;
- TorchAudio 2.9.1;
- CUDA 12.8 wheel runtime and NCCL supplied by the validated PyTorch stack.

The normal image adds the requested developer libraries:

- NumPy, SciPy, Pandas, scikit-learn, Matplotlib, Seaborn, Pillow and OpenCV
  headless;
- Transformers, Accelerate, Hugging Face Hub, Datasets, Tokenizers,
  Safetensors, SentencePiece, Sentence Transformers, PEFT, TRL, einops and
  tiktoken;
- TensorBoard, tqdm, psutil, PyYAML, requests and httpx;
- JupyterLab, Notebook, IPython, ipykernel and ipywidgets.

Direct dependencies are pinned in `containers/pytorch/requirements.txt`. The
build executes import and virtual-environment checks. A full transitive
lockfile and vulnerability/SBOM publication remain required before public
commercial use.

The locally built Phase 2B.2 image has image ID
`sha256:6469be93a64eebb75006d15ae8d8a4932c7f4c41761bba6d68e2e1388f09963b`
and Docker image-list size `27.9 GB`. A read-only, network-disabled container
imported the requested libraries, reported PyTorch `2.9.1+cu128`, created a
workspace virtual environment that inherited system packages, and passed
`python -m pip check`.

Optional acceleration packages (`bitsandbytes`, FlashAttention, xFormers,
DeepSpeed and custom Triton extensions) are intentionally not installed.
They require separate architecture, wheel-source, CUDA and vulnerability
qualification for both Ada and Blackwell GPUs. A package passing a basic
import is not sufficient to enable it.

## JupyterLab

The Jupyter template builds on the qualified PyTorch environment and adds an
example CUDA notebook. Jupyter is configured to bind only to `127.0.0.1`,
disable remote access and use its normal token mechanism.

There is no browser ingress. SSH port forwarding is disabled by the hardened
SSH profile, and no Jupyter listener is published. The image is therefore a
Jupyter development environment operated from the terminal, not a browser
service. Browser access stays disabled until an authenticated private ingress
is designed and approved.

The locally built Jupyter image has image ID
`sha256:d35c35414181f0d7d3d5e616c57354aeecce87fd8febb42b44eb67aeb84d63f9`.

## vLLM inference

The existing vLLM template is based on
`vllm/vllm-openai@sha256:d825baf9ce4b1b6bfc5ecc7b79880c7e6748c65a72d697ce3d47607aafa84c6e`.
The derived internal image digest recorded by the prior live test is
`sha256:532ac6c770d0c5fb12333dfc3e04094e58175ddeaaa6217a829246903c06a4d0`.

That image reported vLLM 0.33.0, PyTorch 2.14.0+cu130 and CUDA 13.0. Single
RTX 4090 and two-GPU RTX 4090 tensor-parallel generation passed in the prior
qualification. It has not yet been qualified on RTX 5080.

The template starts an SSH environment, not a public model server. A customer
may start a loopback-bound vLLM server with an API key, but no unauthenticated
serving port is exposed. The same-host multi-GPU qualification is limited to
the recorded Rig 2 RTX 4090 pair.

## Experimental entries

TensorFlow, Ollama, Open WebUI, ComfyUI and Blender are planned experimental
catalog entries. ComfyUI remains `pending` with no image. No experimental
entry is enabled merely because a definition exists. Promotion requires an
immutable image digest, measured host/GPU/count compatibility, security
testing and supply-chain artifacts.

## Phase 2B.2 rollout status

The image definitions and build script are in the repository. The base image
has been built and tested locally. The existing fleet still uses the qualified
Phase 1 image tags until the new images pass an architecture-specific live
matrix, are copied or pulled through the approved private path, and their
immutable IDs are entered into qualification records.
