# Coresome Customer Quickstart

This is the internal checklist behind the public quickstart at [coresome.eu/docs/quickstart](https://coresome.eu/docs/quickstart).

## Choose a workflow

**Apps** starts with a model. Compare configurations and included resources, review the signed rate and launch. **GPU Cloud** starts with hardware. Each new launch reserves separate resources. Stop preserves encrypted storage under your signed storage terms. Termination permanently removes the workspace.

- For chat, choose an Ollama Playground profile. Save conversations per model. If the stream is interrupted, check saved history before sending again.
- For programmatic inference, use a [supported managed vLLM deployment](INSTANCE_INFERENCE_API.md). An eligible account sees **API Access** on the instance. Save the secret at creation. Revoke a lost key and create a replacement.
- For guided fine-tuning, choose Qwen3 0.6B in Training Studio. Check the dataset preview and split, then follow measured steps and validation loss. Resume from a saved checkpoint only when the target step is greater. Download the adapter before terminating.
- For video, choose a canvas before choosing duration. Text-to-video produces an independent take. [Move a compatible project](PRODUCT_QUALIFICATION.md#portability-boundaries) to a supported image-conditioned workspace for **Extend video**. Review the join, then export. Voiceover, music and captions are optional.

## Prerequisites

- valid invitation;
- verified email;
- administrator-approved account;
- enough paid or active promotional credit;
- compatible modern browser.

No personal SSH key is required for the browser workflow.

## 1. Sign in

Open `https://coresome.eu` and sign in. Confirm:

- account status is approved;
- email is verified;
- session and security events look correct;
- billing profile is ready if credit must be purchased.

## 2. Fund credits when needed

A declined launch shows the minimum runtime reserve for the configuration and the spendable credit on your account. Check **Usage & billing** for posted credit, current usage and expired promotions. If you already have a receipt, check its status before trying again. A decline at the reserve check creates no instance or READY charge.

Open **Usage & billing**, select an amount, create or choose a billing profile, and review:

- USD service credit;
- RON or USD payment and invoice currency;
- tax treatment;
- BNR rate where applicable;
- total and checkout terms.

Continue to Revolut Hosted Checkout. Do not open a duplicate checkout while a payment is pending. Credit appears only after server verification.

## 3. Select a qualified configuration

Choose a live offer or qualified app. Review:

- GPU model and count;
- template or model configuration;
- included and additional encrypted SSD;
- standard package;
- topology restrictions;
- current hourly and stopped rate.

Start with one RTX 4080, RTX 4080 SUPER, RTX 4090 or RTX 5080 and a one-GPU Ubuntu/CUDA or PyTorch template unless the intended workload requires more.

## 4. Deploy

Confirm the itemized quote and deploy. If capacity, price or qualification changed, review the refreshed quote and confirm again.

Wait for READY. Preparation is not billable. Readiness requires exact GPU exposure, runtime security checks and a real authenticated session probe.

## 5. Verify CUDA

Open **Web Terminal** and run:

~~~bash
nvidia-smi --query-gpu=name,memory.total --format=csv,noheader
python3 - <<'PY'
import torch
print("torch:", torch.__version__)
print("cuda available:", torch.cuda.is_available())
print("device count:", torch.cuda.device_count())
print("device:", torch.cuda.get_device_name(0))
x = torch.tensor([1.0, 2.0, 3.0], device="cuda")
print("sum:", x.sum().item())
PY
~~~

For a single-GPU allocation, expect one device and a sum of 6.0. Do not attempt to select a host device index outside the container allocation.

## 6. Work and persist files

Save durable work under `/workspace`. Use File Manager for browser files or add an SSH public key for OpenSSH, SCP or SFTP.

Verify the displayed host-key fingerprints before accepting a new key. Do not disable host-key checking.

## 7. Release safely

- Use **Stop** to release compute while preserving files.
- Use **Start** later to reacquire compatible GPUs on the same host.
- Use **Restart** to restore the runtime while keeping the workspace.
- Use **Terminate** only after downloading required files; termination is permanent.

Stopping ends GPU billing but retains the full reserved SSD at the storage-only rate. A stopped instance does not vanish or silently change terms.

## Expected validation

Record:

- instance state READY;
- one exact GPU for a single-GPU allocation;
- successful CUDA/PyTorch computation;
- file visible through File Manager or SSH;
- lifecycle state and billing interval consistent with the accepted quote.

Never put credentials, private keys or customer data in screenshots or a support request.
