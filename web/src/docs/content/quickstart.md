# Quickstart

This quickstart takes an invited customer from the dashboard to a verified CUDA command, then releases the GPU without deleting data unexpectedly. Allow roughly 15 minutes for a first deployment; pulling or downloading a larger model can take longer.

## Objective

Create one encrypted GPU instance, verify that CUDA sees exactly the allocated GPU, confirm that billing starts only after readiness, and then either Stop to keep the workspace or Terminate to remove it.

## Prerequisites

- A valid Coresome invitation and an activated customer account.
- A verified email address and a successful sign-in.
- Spendable credit covering the reviewed quote, or an active promotional grant.
- A supported browser. No personal SSH key is required for the browser workflow.

## 1. Sign in and check account readiness

Open [coresome.eu](/) and choose **Sign in**. Before deploying, confirm that the dashboard shows the correct email address and verified compute status. Review **Security** to see active sessions and SSH keys.

A valid invitation activates a new account immediately. Complete email verification to enable deployment controls; no additional administrator approval is needed. Older accounts can review the public catalog, documentation and pricing while approval is pending.

## 2. Fund usable credits

Open **Usage & billing** and choose **Add credits**. Select the credit amount, a saved billing profile or new billing details, and review the final amount before continuing to Revolut Hosted Checkout.

For a Romanian profile, credits are denominated in USD while payment and invoice are in RON using the exchange-rate snapshot shown in the review. For a profile outside Romania, payment and invoice are in USD. A browser return page does not add credit: the balance changes only after Coresome verifies the payment on the server.

:::warning Verify the checkout review
Check the billing profile, currency, total and exchange-rate snapshot before continuing to the payment provider. Do not start a second checkout while an earlier payment is still pending.
:::end

Promotional credit appears separately when it has been granted through an eligible invitation. It expires according to the grant terms, is consumed before paid credit and cannot be converted to cash or paid credit.

## 3. Choose a GPU and environment

Open **GPU Cloud** and choose a live offer with enough capacity for the number of GPUs you need. All requested GPUs must be on the same physical host.

For the first exercise, select one GPU and an Ubuntu/CUDA or PyTorch environment. Keep the balanced CPU allocation or choose a different total at review. Available choices depend on host capacity and the selected workload. Review the exact CPU, system RAM and SSD allocation for your configuration.

Read the compatibility notice. The scheduler accepts a request only when the exact host, GPU family, GPU count, topology and image qualification match. On RTX 5080 hosts, qualified PyTorch, JupyterLab and vLLM configurations require same-NUMA placement.

## 4. Review and deploy

Review the itemized quote before submitting it. Confirm the number of GPUs, included resources, storage amount, and hourly GPU rate. If capacity or pricing changed while the page was open, Coresome returns the updated quote and asks you to confirm it again.

Choose **Deploy**. Provisioning is not charged. The state moves through preparation and validation and becomes **READY** only after the environment has passed its host-side checks.

## 5. Open a workspace and verify CUDA

Open the instance page and select **Web Terminal**. Wait for the prompt inside `/workspace`, then run:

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

Expected output includes the allocated GPU model, `cuda available: True`, `device count: 1` for a single-GPU allocation, the device name and `sum: 6.0`. The exact software versions and available memory depend on the selected image and GPU.

To verify from Python, set `CUDA_VISIBLE_DEVICES` only when your workload needs a stable logical device list. The container is already limited to the GPUs in its reservation; selecting a device that was not allocated cannot reveal another customer's GPU.

## 6. Use files and optional SSH

Store durable work under `/workspace`. The root filesystem and `/etc` are read-only. Use **File Manager** for uploads and downloads in the browser. If you prefer conventional access, add a public SSH key in the dashboard, copy the generated command and verify the host-key fingerprints shown on the instance page before accepting them.

## 7. Understand the bill while the instance runs

Usage charges begin when the instance becomes billable as READY. The billing page shows current hourly spending, pending usage, available credit and an estimated remaining runtime when hourly spending is greater than zero. An idle account with no billable resources does not receive a low-balance warning simply because its balance is small.

The current [pricing table](/docs/pricing-calculator) is generated from Coresome's public pricing endpoint. Check the instance page for the accepted quote that applies to your reservation.

## 8. Stop, restart or terminate safely

- **Stop** confirms workload shutdown, releases the GPU, CPU, RAM and compute port, and keeps the encrypted workspace on the same host. GPU rental stops. Included-resources deployments have zero ongoing charges after Stop. Earlier quotes retain their accepted storage terms.
- **Start** checks that compatible GPUs are available on the storage host, reacquires them and restores compute access.
- **Restart** restarts the container while preserving the workspace and its GPU allocation when possible.
- **Terminate** permanently destroys the encrypted workspace and ends storage billing. Treat it as irreversible.

For the first exercise, open **Stop** and confirm that the instance state changes to **STOPPED**, current GPU spending becomes zero and File Manager remains available if supported. Use **Terminate** only when you no longer need the files.

## Cleanup and cost considerations

After verifying the workspace, terminate a disposable test instance. If you want to resume later, stop it instead and account for retained storage. A stopped instance retains its reserved workspace without ongoing charges under current quotes. Earlier quotes keep their original terms.

If a command fails, capture the error text, instance state and timestamp, then follow [CUDA and GPU troubleshooting](/docs/cuda-troubleshooting). Never paste private keys or payment details into support messages.

## Check the destination before launch

Choose **Apps** to start with a model and compare hardware. An unavailable row remains visible so you can check its configuration without reserving it. Use **GPU Cloud** to start with hardware. Confirm the application, included CPU, system memory, local SSD and signed total before launching. Recheck a changed quote. A separate instance creates a separate rental.

After an interrupted launch, open **Instances** before trying again. Reopen the existing workspace once it is ready. Save downloads before terminating. Check **Usage & billing** for compute intervals and any continuing storage charge.
