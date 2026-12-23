# Coresome Compute Customer Quickstart

This guide is for invitation-approved customer accounts. The public website is
available at `https://coresome.eu`; no Tailscale, VPN or client software
is required. Public registration, real payments and hostile-multi-tenant
workloads remain disabled.

## Start from an application

Open **Apps** or the homepage section **Your favorite AI tools. Ready to run.**
to see the currently qualified application catalog. Choose an application,
then use the application-first wizard:

1. accept or choose one of the live qualified GPU recommendations;
2. review the model or workflow;
3. choose the total encrypted local SSD (the package includes 20 GiB per
   GPU);
4. review the exact simulated price and deploy.

Browser-only access needs no personal SSH key. When the application health
check passes, the instance page shows a template-specific action such as
**Open ComfyUI**, **Open Ollama**, or **Open JupyterLab**. Models downloaded
by a customer into `/workspace` count against the encrypted workspace quota.
Approved catalog models are mounted read-only from the verified host cache and
do not consume the customer's SSD quota. Opening or reconnecting the app does
not create another GPU reservation.

## 1. Launch an instance

1. Open `https://coresome.eu` and sign in with your approved account.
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
6. Choose either **Browser workspace only (no personal SSH key)** or one of
   your approved public SSH keys. A personal key is optional; it is required
   only if you also want conventional SSH, SCP or SFTP. Name the instance and
   add only non-secret environment values.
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

On multi-NUMA RTX 5080 hosts, PyTorch, JupyterLab and tensor/pipeline vLLM
configurations remain limited to measured same-NUMA scopes. Independent vLLM
data-parallel replicas are offered for the exact counts that passed live
qualification only. The model-first wizard always shows the exact qualified
GPU count, parallelism, context and price; unavailable combinations show a
reason and are never selected automatically.

## 2. Open the browser workspace

When the deployment is `READY`, the instance page shows a **Browser workspace**
section:

- **Open Terminal** provides a real PTY shell in `/workspace`;
- **File Manager** uploads, downloads and organizes files in the encrypted
  workspace;
- **Open JupyterLab** appears only for the JupyterLab template;
- **Connect via SSH** appears only when a personal SSH public key was attached.

Opening the tools does not create another GPU reservation or charge. Closing a
terminal, File Manager or JupyterLab tab does not stop the instance. Only
**Stop**, **Restart** or **Terminate** changes the deployment lifecycle.

The browser tools use the trusted public TLS gateway. Do not disable
certificate validation or copy a workspace launch link into a public location;
each link contains a one-time authorization code and expires quickly.

### Web Terminal

The terminal starts in `/workspace`. Use **New terminal** for additional tabs,
**Fullscreen** for the whole screen, `Ctrl+Shift+C` for copy and
`Ctrl+Shift+V` for paste. `Ctrl+C`, `Ctrl+D` and `Ctrl+Z` pass normally to the
shell. A disconnected tab can reconnect to the same deployment.

The Web Terminal does not record commands or output. Treat pasted credentials
and private model data as you would in any local terminal.

### File Manager

Use the upload button or drag files into the page. Uploads are sent in chunks;
an interrupted chunk resumes from the offset confirmed by the server. The
bridge checks SHA-256 on finalization and returns the verified digest. Do not
close the browser while a transfer is in progress unless you intend to resume
it later.

The usage bar shows the encrypted filesystem total, used and remaining bytes.
Temporary upload data consumes the same quota. Cancel a transfer to remove its
partial data, and always download important results before termination.

### JupyterLab

Choose the JupyterLab template, deploy it, wait for `READY`, then select
**Open JupyterLab**. Jupyter runs inside the workload container on loopback and
is reached through the authenticated gateway; no token URL is required. The
public JupyterLab origin is `https://jupyter.coresome.eu`, intentionally
separate from the IPv4 dashboard origin for cookie isolation.

Notebooks and files are saved under `/workspace`. The example notebooks under
`/opt/coresome/examples` cover CUDA checks, GPU matrix multiplication, PyTorch
training, model download, LLM inference and qualified multi-GPU NCCL.

## 3. Connect with conventional public SSH

Public SSH is available directly over the Internet at
`coresome.eu:2222`; no Tailscale or VPN client is required. Generate an
Ed25519 key on your computer and paste only the `.pub` file into
**Account → SSH Keys**:

```bash
ssh-keygen -t ed25519 -f ~/.ssh/coresome_customer
cat ~/.ssh/coresome_customer.pub
```

When the deployment is **READY**, the instance page displays its actual
single-deployment route and command:

```bash
ssh -p 2222 -i ~/.ssh/coresome_customer cs-0123456789abcdef0123@coresome.eu
```

The real `cs-...` username is unique to your deployment and is never reused or
chosen by the client. Compare the ingress host-key fingerprint with
`SHA256:Vbg88RcVOIZkrmitYPiandl5J81QOfz4J90aIQZdtUs` before accepting a new
host key. Never use `StrictHostKeyChecking=no`.

The ingress verifies the deployment's separate persisted ED25519 workload
host key; the instance page displays that fingerprint too. Each deployment
keeps its workload key across Stop/Start and Restart and destroys it on
permanent termination. Browser-only deployments do not require a personal
key. Adding a key later makes it usable on the next connection without
recreating the instance.

Revoking a key closes its active SSH sessions but does not log out a browser.
Logout, suspension, Stop, Restart, failure and termination revoke the relevant
access scopes independently. See [`DEVELOPER_QUICKSTART.md`](DEVELOPER_QUICKSTART.md)
and [`PUBLIC_SSH_ARCHITECTURE.md`](PUBLIC_SSH_ARCHITECTURE.md).

## 4. Immediate development environment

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

## 5. Run GPU workloads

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
server. Model-first deployments mount the exact approved shared-cache
revision read-only and show the tested precision, context, GPU count and
parallelism. Example for a qualified Qwen3 14B AWQ single-GPU configuration:

```bash
vllm serve /opt/coresome/models/qwen3-14b-awq \
  --served-model-name qwen3-14b-awq \
  --host 127.0.0.1 --port 8000 \
  --api-key "$(python3 -c 'import secrets; print(secrets.token_hex(24))')" \
  --dtype float16 --max-model-len 4096 --max-num-seqs 8
```

Do not bind an unauthenticated vLLM API to all interfaces. vLLM is not exposed
through the browser gateway; reach it only from the workload shell. Jupyter is
loopback-only inside the container and is reached only through its
authenticated, isolated Coresome gateway origin.

For multi-GPU vLLM, start from the exact command family and options in the
model-first qualification details. The container defaults to bounded CPU
thread pools (`OMP_NUM_THREADS=8`, `MKL_NUM_THREADS=8`) so multiple worker
processes remain within the 512-PID security limit. A customer may explicitly
override those variables inside the workload, but that may reduce stability.

### ComfyUI, Ollama, audio and fine-tuning

- **ComfyUI Image / Video:** use quality presets, drag-and-drop inputs,
  shareable encrypted workspace files and direct browser downloads. Advanced
  FLUX.2 and Wan 2.2 configurations appear only where qualified.
- **Ollama:** choose from reviewed pre-cached models (Qwen, Qwen Coder,
  DeepSeek R1 Distill and Mistral). The guided app does not download model
  weights into your workspace.
- **Audio Transcription:** upload an audio file and download timestamped TXT,
  SRT and VTT output in Romanian, English or auto-detected language.
- **Training & Fine-Tuning:** PyTorch and JupyterLab images include
  `/opt/coresome/examples/finetune_lora.py` and the matching notebook. Run LoRA
  or QLoRA, save checkpoints under `/workspace/finetune`, and resume from them.
  Base weights stay read-only in the shared cache.

## 6. Transfer files

Use File Manager for browser uploads and downloads. For automation or
command-line transfers, attach a personal SSH key and use the dashboard's
exact public SCP/SFTP commands. The ingress port is `2222` and the route is
the deployment-specific `cs-...` username:

```bash
scp -P 2222 -i ~/.ssh/coresome_customer ./data.bin cs-0123456789abcdef0123@coresome.eu:/workspace/
sftp -P 2222 -i ~/.ssh/coresome_customer cs-0123456789abcdef0123@coresome.eu
```

The File Manager also supports folders, rename, move, copy, delete,
multi-selection, bounded search and transfer cancellation. It remains rooted
at `/workspace` and rejects paths that escape or follow symbolic links.

Download important models, outputs and customer files before termination.

## 7. Lifecycle and cost

- **Stop** preserves `/workspace` and the SSH host identity, removes compute,
  releases GPU/CPU/RAM and the compute port, restores eligible mining, and
  bills only the entire reserved SSD. File Manager and downloads remain
  available without a GPU.
- **Start** revalidates compatible capacity on the original host and returns
  the same workspace, Python environments, custom model files and SSH host
  identity. The newly selected GPU UUIDs can differ from the previous run.
- **Restart** stops and starts the same deployment without destroying its
  workspace.
- **Terminate** permanently destroys the container runtime, deployment host
  key, encrypted workspace and local data. It requires explicit data-loss
  acknowledgement and the exact instance name.

Provisioning is not billed before the instance becomes `READY`. Termination
ends future billing under the existing storage policy. Local workspace
storage is not backed up or fault-tolerant.

## 8. Dashboard, billing and support

After sign-in, the application shell separates Compute, Account, and Help.
Overview summarizes actual running/reserved resources, paid and promotional
service credit,
current reserved hourly rate, estimated remaining runtime, recent instances,
recent activity, and real notifications.

GPU Cloud uses city-level locations: Bistrița, Romania for Rigs 1–3 and
Năsăud, Romania for Rig 4. Availability excludes unhealthy, internal-only, and
standard-package capacity-shortfall GPUs; the UI explains those exclusions.

Use **Usage & Billing** for paid and promotional service credit, current rates, per-minute/hour/
24-hour/720-hour estimates, additional SSD prices, instance usage, and
transactions. Stopping releases compute and keeps only storage billing. If
spendable service credit reaches zero, running compute stops, GPUs are released after
safe shutdown, and files remain downloadable until you add credit, start again
or terminate. Grandfathered rentals retain their original snapshot terms.

Use **Support** to create an owner-scoped ticket, optionally attach one of your
instances, and continue a conversation. Administrator replies appear in the
notification bell. Email notifications are not configured. Never paste
passwords, access tokens, or private keys into a ticket.

Personal SSH keys are optional for browser-only deployments. The OpenSSH
compatibility shim, browser session controls, File Manager, and JupyterLab
remain the qualified public customer paths.
