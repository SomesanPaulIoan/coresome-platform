# Coresome Compute Customer Quickstart

This guide is for approved private-test accounts. Public registration, real
payments and browser-based Jupyter ingress remain disabled.

## 1. Launch an instance

1. Sign in to the private Coresome dashboard.
2. Open **Deploy**.
3. Choose a live GPU model/site and quantity. Available templates are
   recalculated for that exact host, GPU family, quantity and topology.
4. Choose an enabled template. Disabled templates show why the selected scope
   is not qualified.
5. Review the included package and choose total local encrypted SSD. CPU and
   RAM are included automatically:
   - 8 vCPU per GPU;
   - RAM equal to the GPU's nominal VRAM per GPU;
   - 20 GiB encrypted local SSD per GPU.
6. Select one of your approved SSH public keys, name the instance and add only
   non-secret environment values.
7. Review the backend-generated quote and deploy.

For two RTX 5080 GPUs at $0.27/GPU-hour with 100 GiB total SSD:

- included: 16 vCPU, 32 GiB RAM and 40 GiB encrypted SSD;
- additional SSD: 60 GiB at $0.03/GiB per 720-hour month = $1.80/month;
- GPU cost: $0.54/hour;
- total: $0.5425/hour, $0.00904167/minute, $13.02/24 hours and $390.60 per
  continuous 720-hour month.

The 30-day amount is a continuous 720-hour usage equivalent, not a prepaid
monthly bill.

### Topology restrictions

On multi-NUMA RTX 5080 hosts, distributed software must remain on one NUMA
node. The commercial catalog selects only qualified combinations:

- Site C (Rig 3): PyTorch, Jupyter and vLLM are qualified for 1–3, 1–3 and
  1–2 GPUs respectively on NUMA 2.
- Site D (Rig 4): PyTorch, Jupyter and vLLM are qualified for 1–2 GPUs on
  NUMA 2.
- Ubuntu + CUDA remains available through the full five-GPU package.

Cross-NUMA PyTorch/NCCL combinations are intentionally disabled; the
scheduler will not silently select them.

## 2. Connect safely

The instance page shows the exact Tailscale endpoint, SSH port and an
authoritative SHA-256 host-key fingerprint. Copy one of the generated
commands:

```bash
ssh -p PORT -i ~/.ssh/KEY root@HOST
scp -P PORT -i ~/.ssh/KEY ./file.bin root@HOST:/workspace/
sftp -P PORT -i ~/.ssh/KEY root@HOST
```

Compare the fingerprint before accepting the host key. Never use
`StrictHostKeyChecking=no`.

Each deployment has its own ED25519 host key. It remains unchanged across
Stop/Start and Restart and is destroyed on permanent termination. If a new
deployment reuses an old IP and port, OpenSSH has a new host identity. Verify
the new fingerprint in the dashboard, confirm the old deployment is
terminated, then remove only the old `[HOST]:PORT` known-hosts entry.

See `docs/SSH_ACCESS.md` for verification and host-certificate plans.

## 3. Immediate development environment

The signed Phase 2B.2 PyTorch image provides working commands immediately:

```bash
python --version
python3 --version
pip --version
python -m pip check
python -c "import torch, numpy, transformers, accelerate"
```

Phase 2B.2 versions include:

- Python `3.12.3`, pip `25.1.1`;
- PyTorch `2.10.0+cu128`, TorchVision `0.25.0+cu128`,
  TorchAudio `2.10.0+cu128`;
- NumPy `2.5.5`, Transformers `5.27.1`, Accelerate `1.16.0`;
- the complete catalog in `docs/AI_LIBRARY_CATALOG.md`.

Create a workspace environment that inherits the preinstalled CUDA stack:

```bash
python -m venv --system-site-packages /workspace/ai-env
. /workspace/ai-env/bin/activate
python -m pip install <additional-package>
```

The equivalent helper is:

```bash
coresome-new-env /workspace/ai-env
```

Use `--system-site-packages` to avoid duplicating multi-gigabyte CUDA/PyTorch
libraries. Installed packages persist with `/workspace` across Stop/Start and
Restart.

The root filesystem, `/root`, `/etc` and the base image are read-only.
Host-level package installation and `apt install` are intentionally not
available. Create a virtual environment under `/workspace` instead; do not
expect modifications outside `/workspace` to persist.

### Writable locations

All durable customer-writable paths are inside the encrypted,
quota-controlled workspace:

| Location | Purpose |
|---|---|
| `/workspace/projects` | project source and libraries |
| `/workspace/notebooks` | notebooks and output |
| `/workspace/ai-env` | optional preinitialized Python environment |
| `/workspace/.cache/pip` | pip cache |
| `/workspace/.cache/huggingface` | Hugging Face models and metadata |
| `/workspace/.cache/torch` | PyTorch cache |
| `/workspace/.cache/torch_extensions` | compiled PyTorch extensions |
| `/workspace/.cache/triton` | Triton artifacts |
| `/workspace/.cache/torchinductor` | TorchInductor cache |
| `/workspace/.cache/cuda` | CUDA compilation cache |
| `/workspace/.cache/vllm` | vLLM cache |
| `/workspace/.tmp` | durable temporary work |

Small framework fallback paths such as `/tmp`, `/root/.cache` and
`/root/.triton` are bounded tmpfs and disappear when a container is recreated.
See `examples/` in the image for the reusable benchmark and chatbot scripts.

## 4. Run GPU workloads

Check visibility:

```bash
python -c "import torch; print(torch.__version__, torch.cuda.is_available(), torch.cuda.device_count())"
```

Run the independent per-GPU benchmark:

```bash
python /opt/coresome/examples/gpu_benchmark.py --size 4096 --repeats 20 --dtype float16
```

The benchmark sums independent per-GPU arithmetic. That result is not the
same metric as distributed training or model-serving throughput.

Run a minimal two-GPU chatbot using the public ungated Qwen model:

```bash
python /opt/coresome/examples/multigpu_chat.py \
  --model Qwen/Qwen2.5-7B-Instruct \
  --max-new-tokens 48
```

The model is downloaded over verified HTTPS into
`/workspace/.cache/huggingface`; no Hugging Face token is required for this
public model. An interrupted download can be resumed by running the same
command again. Model files and credentials stay inside the customer's own
encrypted workspace.

The runtime disables remote Transformers kernel downloads
(`USE_HUB_KERNELS=NO`) so model loading uses the reviewed PyTorch
implementations already present in the image.

### vLLM

The vLLM template provides a terminal environment, not an exposed model
server. Start any local server bound to `127.0.0.1` with `--api-key`, for
example:

```bash
vllm serve /workspace/models/MODEL \
  --host 127.0.0.1 --port 8000 --api-key "$LOCAL_API_KEY" \
  --tensor-parallel-size 2
```

Do not bind an unauthenticated vLLM API to all interfaces. Jupyter is also
loopback-only because browser ingress and SSH forwarding are intentionally
disabled in this phase.

## 5. Transfer files

Use the dashboard's exact SCP/SFTP commands:

```bash
scp -P PORT -i ~/.ssh/KEY ./data.bin root@HOST:/workspace/
sftp -P PORT -i ~/.ssh/KEY root@HOST
```

Download important models, outputs and customer files before termination.

## 6. Lifecycle and cost

- **Stop** preserves `/workspace` and the SSH identity. GPU, CPU, RAM, SSD and
  port remain reserved, and simulated reservation charges continue.
- **Start** returns the same workspace, Python environments, model cache,
  allocation and SSH host identity.
- **Restart** stops and starts the same deployment without destroying its
  workspace.
- **Terminate** permanently destroys the container runtime, deployment host
  key, encrypted workspace and local data. It requires explicit data-loss
  acknowledgement and the exact instance name.

Provisioning is not billed before the instance becomes `READY`. Termination
ends future billing under the existing simulated policy. Local workspace
storage is not backed up or fault-tolerant.
