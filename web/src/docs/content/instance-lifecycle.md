# Instance lifecycle and billing states

An instance follows an audited lifecycle. The dashboard reflects the latest authoritative state rather than predicting progress from a countdown. Authenticated live updates push committed state transitions to open instance views immediately; if the live connection is interrupted, the page reconnects automatically and falls back to bounded polling until the stream returns.

## Follow provisioning and metrics

Watch the current stage and elapsed time on the instance page. When Ready appears, open the application or use the browser tools. Add a key if you need SSH. Monitoring waits for fresh samples from the current allocation. Missing readings do not mean zero load. Check the timestamp before interpreting a graph. If the live connection drops, the page checks again automatically.

## States

| State | What is happening | GPU allocation | Billing behavior |
| --- | --- | --- | --- |
| Preparing | Storage, network and container setup are underway | Fenced for this request | No running GPU charge before readiness |
| Starting | Host checks runtime, CDI devices and session path | Held by this instance | Not chargeable until readiness is confirmed |
| Ready | Customer session path and security profile passed | Explicitly allocated | GPU and applicable ongoing resource usage can accrue |
| Stopping | Stop requested; workload shutdown is being confirmed | Still held until shutdown is confirmed | Stops charging at the confirmed boundary |
| Stopped | Workload is down; encrypted workspace remains on the original host | GPUs released back to eligible automatic mining | GPU billing stops and included workspaces are free to retain under the current policy. Earlier quotes keep their accepted terms |
| Restarting | Workspace and compute are being restarted | Existing or newly reconciled allocation | Usage follows the confirmed running interval, not the request time |
| Restart failed | Restart could not restore a valid ready state | Fenced until cleanup or recovery completes | Do not bill an unready interval as running compute |
| Terminating | Workload and encrypted workspace are being cleaned up | Held until cleanup is acknowledged | Billing ends at the recorded termination boundary |
| Terminated | Cleanup completed | No claim remains | No further charges; workspace data is gone |

![Instance lifecycle and billing transitions](/docs/diagrams/instance-lifecycle.svg)

Provisioning is not charged. Readiness requires more than a listening port: the host must validate the container security profile, exact GPU exposure and an authenticated interactive session through the actual customer path. The progress view shows confirmed backend stages—reserving GPU resources, preparing the environment, starting the instance, connecting the workspace and instance ready—without invented percentages or completion times. When readiness is confirmed, connection details, SSH, workspace tools, application endpoints, billing state and lifecycle actions update without a page refresh.

## Stop and Start

Stop pauses work while retaining files. Once Coresome confirms that the workload has shut down, it releases the GPU, CPU, RAM and compute port. The encrypted local SSD stays attached to the original host. Current included-resource quotes charge zero in the stopped state. Any storage charge under an older quote follows the terms you accepted.

The File Manager can remain available while stopped when the template supports GPU-less file access. That access does not restart compute or restore GPU billing.

Starting tries to reacquire compatible GPUs on the same host. The host must still have enough CPU, RAM, storage margin and a qualified topology, and the account must still pass authorization and credit checks. If capacity has disappeared, Start fails safely while keeping the workspace retained. Retry later, or terminate after downloading the files you need.

Stopping and starting the same file set does not promise that the same physical GPU is returned. The workspace stays on the same host, while the exact GPU selection is revalidated at Start.

## Restart

Restart is appropriate when the container process is unhealthy but the workspace should be preserved. It does not change the accepted storage reservation or erase files. A restart can be blocked if the original GPU set is no longer safely available. If restarts repeat, inspect instance events and logs before opening a support ticket; do not keep terminating and recreating an instance as a substitute for diagnosis.

## Terminate

Terminate permanently destroys the encrypted workspace, releases reservations and ends storage billing. It does not preserve a hidden copy for later recovery. The service does not provide automated user-workspace backup, cross-host replication or disaster recovery for instance files.

Before terminating:

1. Save essential data with File Manager, SCP, SFTP or a direct download.
2. Verify a downloaded checksum or open the file to confirm the transfer completed.
3. Confirm that you do not need snapshots, model checkpoints or notebooks from `/workspace`.
4. Use **Stop** instead when you want to retain files without paying for GPU time.

## Failure and recovery

A failed preparation never becomes a customer-visible running instance. The dashboard reports the reason and records an auditable event. Some failures can be retried safely; repeated failures usually indicate capacity, image or host qualification drift and should be reported.

During a network interruption, do not submit multiple conflicting Start or Terminate actions. Refresh the instance page first. The control plane reconciles the host's acknowledged state and keeps uncertain resources fenced until cleanup is confirmed. A temporary loss of the browser connection does not by itself stop a workload.

If a host becomes unavailable, the instance and its files may be temporarily unreachable. Coresome distinguishes an unavailable host from a deleted workspace and does not treat storage as recovered until the authoritative host state is known. No automated cross-host file recovery is promised.

## Billing boundaries

Billable Kubernetes-like estimates are not used. Coresome records actual state intervals, usage samples and ledger entries. A client clock or browser timer never determines a charge. For the ledger concepts, see [Credits and hourly pricing](/docs/credits-and-pricing); for file behavior, see [Storage and data persistence](/docs/storage-and-persistence).
