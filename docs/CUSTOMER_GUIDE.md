# Coresome Internal Test Customer Guide

## Access

Phase 2B is private internal testing. Open:

```text
http://100.119.169.43:8443
```

while connected to the approved Tailscale tailnet. The URL is not reachable
from the public Internet. A future `coresome.ai` domain changes deployment
configuration, not the application architecture.

Use the account email, password, and invitation issued to you through a secure
private channel. Never send passwords, private SSH keys, or customer data to
support.

## Account setup

New registrations require an invitation and remain `PENDING` until approved.
After approval:

1. sign in;
2. open **Usage & billing** and add simulated test credit if needed;
3. open **SSH keys** and add an OpenSSH public key;
4. browse live GPU offers.

Only a public key belongs in Coresome. The private key stays on your computer
with mode `0600`.

## Choose an offer

Every advertised offer is one GPU model on one physical host. Coresome does not
combine GPUs from separate hosts.

Read the availability distinctions:

- **Available**: online, qualified, healthy, unclaimed capacity;
- **Reserved/rented**: held by an allocation;
- **Internal-only**: installed hardware excluded from customer placement.

The offer shows VRAM per GPU, aggregate available VRAM, supported same-host
quantities, location label, CPU/RAM/local SSD capacity, PCIe links, measured
benchmark summaries, and current test price.

Aggregate VRAM is physically distributed. Multi-GPU software must be
compatibility-aware.

## Configure and deploy

The wizard:

1. selects the offer and GPU quantity;
2. selects an internally qualified container template;
3. reads CPU, RAM, and local SSD limits from the current scheduler snapshot;
4. accepts a name, SSH key, and optional non-secret environment variables;
5. shows the current test hourly/daily estimate;
6. submits an idempotent request.

The scheduler revalidates everything atomically. If availability or fair-share
limits changed, refresh and try again.

Do not put passwords, API tokens, or private keys in environment variables.
Phase 2B environment values are non-secret configuration.

## Container templates

Current internal templates are:

- Ubuntu + CUDA;
- PyTorch + CUDA;
- JupyterLab;
- vLLM.

ComfyUI and custom images are disabled until qualification. Internal templates
are not yet commercially supply-chain qualified with enforced registry
signatures, SBOM admission, and vulnerability gates.

## Connect

The instance page provides:

- `ssh`;
- `scp`;
- `sftp`.

Replace `<private-key-file>` with the local private key matching the public key
selected for the deployment.

SSH terminates inside the workload container. Public SSH is disabled. Keep
high-volume transfers on the private per-rig Tailscale data path; they do not
route through the shared Hostinger VPS.

## Storage

The writable path is `/workspace` inside an encrypted LUKS2/ext4 volume local
to the host. The filesystem capacity is the hard quota. The container root is
read-only.

Storage is ephemeral and local:

- survives normal stop/start and temporary container restart;
- is not replicated to another rig;
- is not a backup service;
- is permanently destroyed on termination.

## Lifecycle

### Stop

Stops the workload and closes usage billing. GPU, CPU, RAM, SSD, and SSH port
remain reserved. Data remains available after start.

### Start

Starts the preserved container and storage, verifies the security profile and
exact GPU set, and opens a new usage interval when ready.

### Restart

Requests a confirmed scheduler stop and then a start. Recovery is idempotent
and does not affect other customers or unrelated GPUs.

### Terminate

Permanent termination requires:

- acknowledging that all instance data will be deleted;
- typing the exact instance name.

The orchestrator removes only that workload, destroys the storage key and
backing file, releases resources, and restores eligible mining independently.

## Monitoring

The Monitoring tab shows actual available telemetry:

- GPU utilization, used VRAM, temperature, and power for allocated GPUs only;
- container CPU, memory, SSD usage, and network rates;
- runtime and lifecycle events;
- bounded logs fetched on demand.

The page refreshes at a low fixed interval. It does not expose host-wide GPU or
mining telemetry.

## Test billing

Balances, top-ups, costs, usage history, and transactions are simulated.
No real payment occurs.

Usage begins only after `READY` and closes when the workload stops. If
simulated balance is exhausted, Coresome requests a stop while preserving
resources and data. Add test credit and start again.

## Current limitations

- not a public commercial service;
- trusted internal workloads only;
- no public SSH or public browser ingress;
- no persistent cloud storage or NAS;
- no custom image ingestion;
- no real payments, invoices, or tax;
- no guarantee against hardware failure;
- sanitization-sensitive workloads are prohibited.
