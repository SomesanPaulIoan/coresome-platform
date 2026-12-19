# Coresome Developer Quickstart

This guide covers an approved Coresome account using either the browser
workspace or conventional SSH. No Tailscale or VPN client is required.

## 1. Create an account and register a key

Accounts remain invitation-only and administrator-approved. After you receive
an invitation and sign in at `https://31.97.46.227:8443`, open **Account → SSH
Keys** and add your public key.

Generate an Ed25519 key pair locally. The private key stays on your computer;
only the `.pub` file is pasted into Coresome.

macOS or Linux:

```bash
ssh-keygen -t ed25519 -C "coresome" -f ~/.ssh/coresome_customer
cat ~/.ssh/coresome_customer.pub
```

Windows PowerShell:

```powershell
ssh-keygen -t ed25519 -C "coresome" -f "$HOME\.ssh\coresome_customer"
Get-Content "$HOME\.ssh\coresome_customer.pub"
```

Use a passphrase for your private key when prompted. The Coresome page shows
the key name and SHA-256 fingerprint and lets you revoke it. Revocation closes
active SSH sessions that used the key. Browser access remains independent and
can be used without registering a personal key at all.

## 2. Deploy a workload

Choose a model in **Coresome Apps** for an exact, qualified configuration, or
use the GPU-first deployment page for a generic Ubuntu, PyTorch, JupyterLab or
vLLM environment. Catalog entries show the qualified GPU model, GPU count,
CPU/RAM package, encrypted local storage, location, measured performance and
hourly price before you deploy.

Network and GPU allocation are same-host only. An instance receives only the
GPU UUIDs reserved for it. Generic Ubuntu + CUDA is not restricted to Coresome
catalog models; you may install and run your own software inside the allocated
environment.

## 3. Connect over public SSH

After the instance reaches **READY**, open **Instance → Connect**. The page
shows the real route and command; copy that command rather than inventing a
username or port. A command has this form:

```bash
ssh -p 2222 -i ~/.ssh/coresome_customer cs-0123456789abcdef0123@31.97.46.227
```

The real `cs-...` route is unique to your deployment. The public ingress host
key is:

```text
SHA256:Vbg88RcVOIZkrmitYPiandl5J81QOfz4J90aIQZdtUs
```

Verify the fingerprint against the value displayed on your deployment page
before accepting a new host key. OpenSSH normally displays it on the first
connection. Never disable host-key verification or blindly remove a warning.

The first command opens an interactive shell inside the isolated workload.
Run a quick check:

```bash
nvidia-smi
python3 -c 'import torch; print(torch.cuda.device_count(), torch.cuda.get_device_name(0))'
```

Your durable files belong in `/workspace`. The container root and system
configuration are read-only; package installations and generated files should
go into a virtual environment or workspace directory.

### Browser-only access

**Browser Terminal**, **File Manager**, **JupyterLab**, ComfyUI Image/Video,
Ollama and Audio Transcription open in the unified workspace without personal
SSH keys. Add a key later if you want SCP, SFTP or VS Code; you do not need to
recreate the instance.

## 4. SCP and SFTP

Upload one file:

```bash
scp -P 2222 -i ~/.ssh/coresome_customer ./model-notes.txt cs-0123456789abcdef0123@31.97.46.227:/workspace/
```

Download one file:

```bash
scp -P 2222 -i ~/.ssh/coresome_customer cs-0123456789abcdef0123@31.97.46.227:/workspace/result.json .
```

Copy a directory recursively:

```bash
scp -r -P 2222 -i ~/.ssh/coresome_customer ./dataset-notes cs-0123456789abcdef0123@31.97.46.227:/workspace/
```

SFTP:

```bash
sftp -P 2222 -i ~/.ssh/coresome_customer cs-0123456789abcdef0123@31.97.46.227
```

Use `put`, `get`, `mkdir`, `ls` and `bye` inside SFTP. Windows PowerShell uses
the same commands with `$HOME\.ssh\coresome_customer` as the key path. Verify
important transfers with `sha256sum`/`shasum -a 256`; Coresome File Manager also
shows checksums and supports direct browser downloads and ZIP archives.

SCP/SFTP transfers consume the instance's local encrypted SSD quota. Shared
model-cache artifacts are read-only host mounts and do not consume your SSD
quota.

## 5. VS Code Remote SSH

Add an entry to your local SSH config, using the exact values from the
dashboard:

```sshconfig
Host coresome-workload
  HostName 31.97.46.227
  Port 2222
  User cs-0123456789abcdef0123
  IdentityFile ~/.ssh/coresome_customer
  IdentitiesOnly yes
  StrictHostKeyChecking yes
  ForwardAgent no
```

Select **Remote-SSH: Connect to Host → coresome-workload** in VS Code and open
`/workspace`. The remote server is installed inside the workload container and
uses the container's approved HTTPS egress. Editing, saving, a remote terminal
and Python/CUDA commands work, and edits persist after reconnect.

Port forwarding, reverse tunnels, agent forwarding and arbitrary network
destinations are intentionally disabled. To use JupyterLab, vLLM or another
browser application, use the Coresome workspace URL; do not try to tunnel it
through SSH.

## 6. Run an AI workload

### vLLM

Model-first vLLM deployments mount the selected approved cache read-only. For
example, with a qualified Qwen3 14B AWQ configuration:

```bash
vllm serve /opt/coresome/models/qwen3-14b-awq \
  --served-model-name qwen3-14b-awq \
  --host 127.0.0.1 --port 8000 \
  --api-key "$(python3 -c 'import secrets; print(secrets.token_hex(24))')" \
  --dtype float16 --max-model-len 4096 --max-num-seqs 8
```

Use the exact runtime, precision, context length and parallelism from the
qualified model configuration shown on the deployment page. A model is still
loading after its cached weights are mounted; wait for vLLM's `/health` to
return 200 before sending inference traffic. Keep the API bound to loopback
unless you deliberately operate your own authenticated service inside the
container. There is no public vLLM port.

### Ollama

The guided Ollama workspace exposes only reviewed, pre-cached models,
including Qwen 2.5 0.5B, Qwen3 8B, Qwen 2.5 Coder 7B, DeepSeek R1 Distill 7B
and Mistral 7B. Models are read-only shared-cache objects and are not copied
into your workspace. Use the guided browser form or the loopback API from an
SSH session:

```bash
curl http://127.0.0.1:11434/api/tags
```

### ComfyUI Image and Video

Open the guided workspace from an instance whose template is **ComfyUI Image**
or **ComfyUI Video**. Advanced shared-cache workflows include FLUX.2 Klein 4B
and Wan 2.2 TI2V 5B where the exact host and GPU configuration is listed in
[`ADVANCED_MODEL_CATALOG.md`](ADVANCED_MODEL_CATALOG.md). Drag and drop inputs,
choose a quality preset, inspect live progress and download generated files
directly in the browser. Generated files remain in the encrypted workspace.

### Audio transcription

The Audio & Transcription workspace uses the shared `faster-whisper-large-v3`
cache. Upload WAV, MP3, M4A, FLAC, OGG, Opus, WebM or MP4, choose automatic
language detection or a language such as Romanian (`ro`), and download TXT,
SRT and VTT outputs with timestamps.

### Fine-tuning

The PyTorch and JupyterLab Phase 3D images include working LoRA/QLoRA examples
and the pinned `bitsandbytes` runtime. From a PyTorch instance:

```bash
python3 /opt/coresome/examples/finetune_lora.py \
  --mode qlora \
  --model-path /opt/coresome/models/qwen3-0.6b \
  --output-dir /workspace/finetune/qwen3-qlora \
  --max-steps 8 --save-steps 4
```

Resume with `--max-steps 12 --resume latest`. Base weights remain read-only;
adapter weights, optimizer state and checkpoints are customer artifacts under
`/workspace` and are removed permanently when the instance is terminated.

## 7. Lifecycle checklist

- **Stop** closes SSH and browser compute sessions, releases GPU/CPU/RAM and
  preserves encrypted workspace storage for a storage-only Stop. File Manager
  remains available when the policy enables it.
- **Start** revalidates ownership, capacity and model cache readiness. SSH and
  browser tools become available again only after the instance is ready.
- **Restart** closes old sessions and creates fresh access leases; stale
  connections cannot reach the restarted workload.
- **Revoke SSH key** ends sessions using that key. Add or restore an active
  account key and reconnect; the deployment itself remains unchanged.
- **Terminate** destroys the local encrypted workspace and all routes/leases.
  This is permanent.

## 8. Troubleshooting

| Symptom | Check |
|---|---|
| `Permission denied (publickey)` | Confirm the key is active in **SSH Keys**, the public half was pasted, and you use `-i` plus `IdentitiesOnly=yes`. |
| Host-key warning | Compare the displayed fingerprint with the exact value on the instance page. Do not disable checking. |
| Connection works after Start | Wait for **READY**, then run the command shown on the refreshed instance page; old leases are intentionally closed. |
| CUDA device count is wrong | Use the qualified instance; the container exposes only its assigned UUIDs. |
| Shared model missing | The model is not ready on that host's cache. Choose a host showing **Cached and ready** or let an operator complete cache preparation. |
| Custom software needs packages | Create a venv under `/workspace` with `--system-site-packages`, or install into `/workspace/...`; system paths are read-only. |

For model and hardware details, see [`ADVANCED_MODEL_CATALOG.md`](ADVANCED_MODEL_CATALOG.md),
[`MULTI_GPU_BENCHMARKS.md`](MULTI_GPU_BENCHMARKS.md) and
[`PUBLIC_SSH_ARCHITECTURE.md`](PUBLIC_SSH_ARCHITECTURE.md).
