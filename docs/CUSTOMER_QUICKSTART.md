# Coresome Compute Quickstart

This guide is for the current approved private-test accounts. Public
registration, real payments and browser-based Jupyter ingress are disabled.

## 1. Start an instance

1. Sign in to the private Coresome dashboard.
2. Open **Deploy**.
3. Select a live GPU offer and the required GPU count.
4. Select an enabled template. Disabled entries show why that exact host,
   GPU family and count is not qualified.
5. Review the included package and use the local SSD control for additional
   storage. The backend updates the authoritative quote.
6. Select an account SSH public key, enter an instance name and add only
   non-secret environment variables.
7. Confirm the reviewed quote and deploy.

Every GPU includes 8 vCPU, RAM equal to nominal GPU VRAM and 20 GiB encrypted
local SSD. For example, two RTX 5080 GPUs include 16 vCPU, 32 GiB RAM and
40 GiB SSD.

## 2. Connect safely

The instance page provides the exact private Tailscale endpoint, SSH/SCP/SFTP
commands and an authoritative SHA-256 SSH host-key fingerprint.

On the first connection, compare the fingerprint shown by OpenSSH with the
dashboard before accepting it. Do not use `StrictHostKeyChecking=no`.

If an old deployment used the same endpoint, OpenSSH must show a changed-host
warning. Verify the new fingerprint through the dashboard and administrative
inspection before removing only the obsolete known-hosts entry. Never copy or
reuse another deployment's private host key.

## 3. Use the environment

Phase 2B.2 developer images provide:

```bash
python --version
pip --version
python3 -m venv --system-site-packages /workspace/ai-env
. /workspace/ai-env/bin/activate
python -m pip install <additional-package>
```

`--system-site-packages` keeps the preinstalled CUDA and PyTorch packages
available without copying multi-gigabyte libraries into the environment.

All durable project files, environments, caches and temporary work should be
under `/workspace`:

| Location | Purpose |
|---|---|
| `/workspace/projects` | source and project files |
| `/workspace/notebooks` | notebooks |
| `/workspace/ai-env` | optional virtual environment |
| `/workspace/.cache/huggingface` | Hugging Face cache |
| `/workspace/.cache/pip` | pip cache |
| `/workspace/.cache/torch` | PyTorch cache |
| `/workspace/.cache/triton` | Triton compiled objects |
| `/workspace/.cache/cuda` | CUDA compilation cache |
| `/workspace/.tmp` | durable temporary files |

The root filesystem, `/root`, base image and `/etc` are read-only. `/workspace`
is the quota-controlled encrypted local filesystem. `/tmp` and framework
fallback caches are bounded tmpfs areas and disappear when a container is
recreated.

Existing Phase 1 instances can create an environment with
`python3 -m venv --without-pip --system-site-packages /workspace/ai-env` and
use the system `python3 -m pip`. This workaround is not needed on the new
developer images.

## 4. Run a GPU workload

Check visibility:

```bash
python -c "import torch; print(torch.__version__, torch.cuda.is_available(), torch.cuda.device_count())"
```

Run the independent per-GPU benchmark:

```bash
cp /opt/coresome/examples/gpu_benchmark.py /workspace/ 2>/dev/null || true
python /workspace/gpu_benchmark.py --size 4096 --repeats 20
```

For a distributed language model example:

```bash
python examples/multigpu_chat.py --model Qwen/Qwen2.5-7B-Instruct
```

The independent benchmark sums separate GPU arithmetic. It is not the same
metric as token throughput from a tensor-parallel distributed model.

## 5. Transfer files

Use the copyable SCP or SFTP commands from the instance page:

```bash
scp -P <port> -i ~/.ssh/<key> ./data.bin root@<host>:/workspace/
sftp -P <port> -i ~/.ssh/<key> root@<host>
```

Download important results before termination.

## 6. Lifecycle and cost

- **Stop** preserves the encrypted workspace and SSH host identity, but GPU,
  CPU, RAM, SSD and the port remain reserved and simulated charges continue.
- **Start** returns the same files, installed environment and host identity.
- **Restart** stops and starts the same deployment and preserves its data.
- **Terminate** is permanent. It destroys the encrypted workspace, host key
  and data. Termination requires explicit data-loss acknowledgement and the
  exact instance name.

Local storage is not backed up or fault-tolerant. Download anything you need
before terminating.
