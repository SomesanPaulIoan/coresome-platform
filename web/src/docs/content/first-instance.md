# Launch your first GPU instance

An instance is an isolated Linux container with a verified set of physical GPUs, an encrypted workspace and a supported runtime image. This guide shows how to choose one, understand the quote and verify readiness.

## Before you deploy

Confirm that your account is approved, verified and has spendable credit. Review [GPU families](/docs/gpu-families) if you are choosing by memory or model size. A single GPU is the simplest starting point; add more only when the workload is qualified for multi-GPU execution.

The available GPU quantity describes current capacity, not a reservation. Capacity can change before you submit the deployment. Coresome owns the final atomic check.

## Start with an application

1. Open [Apps](/apps) and choose what you want to do.
2. Search by model or task. Open a category for previews, starting rates and qualified setup counts.
3. Choose a model. Compare hourly totals, individual GPU memory and included resources side by side. Occupied setups remain visible. Combined GPU memory is distributed across devices.
4. Select an available setup and **Continue to deployment**. Review the signed quote, available credit and suggested name. You can edit the name. **Launch application** shows the hourly rate.
5. Open the ready application from your instance page. Choose **Open Image Studio**, **Open Creator Studio** or **Open ComfyUI** according to the workspace you deployed.

The runtime estimate considers other active hourly charges, pending usage and eligible grant expirations. It changes with your account activity. An expired quote requires a refresh and review. Provisioning before Ready is free. Billing continues throughout the Ready interval.

If a selected configuration loses capacity before submission, return to its model and choose another available option.

## Start with a GPU

1. Open [GPU Cloud](/gpus).
2. Select a physical offer on one host. A host with multiple GPUs offers supported counts from one up to its qualified maximum.
3. Select the GPU count. The request must fit on one host; separate hosts are never combined into one instance.
4. Select a qualified template or model configuration. The catalog displays only exact image, GPU family, GPU count, topology and driver combinations that have evidence for that host scope.
5. Review the included package and suggested instance name. A personal SSH key is optional for browser access.

The standard package scales with the GPU count. For example, two GPUs include twice the per-GPU vCPU, memory and included SSD. A full-host allocation can use a capacity-balanced CPU/RAM package inside the documented host range; the quote shows the exact values before submission.

## Review the quote

The review panel is authoritative. Check:

- GPU model and number;
- GPU-hour rate and pricing version shown in the accepted quote;
- vCPU, system RAM and total encrypted SSD;
- hourly, daily and 30-day cost estimates;
- storage-only hourly cost after Stop;
- which template qualification and compatibility checks passed.

Daily and monthly figures are arithmetic projections based on continuous use. They are not reservations or discounts. Actual charging follows metered seconds and ledger intervals.

If the quote changes because capacity or pricing changed, review the new values and confirm again. Do not submit a stale quote from another browser tab.

## Deploy and watch readiness

Choose **Deploy**. The backend creates an auditable deployment record, atomically reserves the exact GPU devices and resources, and asks the host to prepare the network and encrypted storage. The host verifies the container profile, CDI device exposure and an authenticated session path before the instance is declared ready.

The dashboard state is meaningful:

| State | Meaning |
| --- | --- |
| Preparing | Storage, network and container preparation are in progress. |
| Starting | The host is validating the runtime and GPU devices. |
| Ready | The session path and security profile passed; billable use can begin. |
| Stopping / Stopped | Shutdown is confirmed; compute resources are released and storage is retained. |
| Terminating / Terminated | The encrypted workspace is being destroyed or has been destroyed. |

A connection that merely opens a TCP socket is not sufficient evidence of readiness. If preparation fails, read the event timeline and error message before retrying. Retrying can request a fresh allocation; it must not duplicate an existing reservation.

## Connect and validate

Open **Web Terminal** after the state is **READY**. Run `pwd`, `ls -la /workspace` and the CUDA validation commands in the [Quickstart](/docs/quickstart). The prompt should be inside the allocated container, and the GPU query should show only the reserved GPUs for that instance.

Use File Manager for the first upload. Keep durable files under `/workspace`; the rest of the container uses a read-only root filesystem.

If you enabled SSH, copy the command from the instance page and compare its displayed host-key fingerprints before accepting the key. Conventional SSH connects to the workload, never to the host's administrative service.

## Release or reuse capacity

Use **Stop** when you want to release the GPUs while preserving the workspace. Confirm that the workload has stopped cleanly before continuing; data already written inside `/workspace` persists. The dashboard then shows storage-only billing. Use **Start** later to request compatible GPUs on the same host.

Use **Terminate** only when you want permanent deletion. After termination, the encrypted workspace cannot be restored from Coresome. Local encrypted SSD is not an automated backup service.

For lifecycle details, see [Instance lifecycle and billing states](/docs/instance-lifecycle). For failed starts or CUDA errors, start with [CUDA and GPU troubleshooting](/docs/cuda-troubleshooting).
