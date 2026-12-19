# Coresome Customer Guide

## Access

Open the public Coresome website from any Internet connection:

```text
https://31.97.46.227:8443
```

No Tailscale, VPN or local software is required. The private Tailscale route
remains available only for internal infrastructure administration and rollback.

Use the account email, password, and invitation issued to you through a secure
private channel. Never send passwords, private SSH keys, or customer data to
support.

## Account setup

New registrations require an invitation and remain `PENDING` until approved.
After approval:

1. sign in;
2. open **Usage & billing** and add simulated test credit if needed;
3. optionally open **SSH keys** and add an OpenSSH public key for the retained
   private infrastructure path; a browser-only deployment needs no personal key;
4. browse live GPU offers.

Only a public key belongs in Coresome. The private key stays on your computer
with mode `0600` and is never uploaded.

## Choose an offer

Every advertised offer is one GPU model on one physical host. Coresome does not
combine GPUs from separate hosts.

Read the availability distinctions:

- **Available**: online, qualified, healthy, unclaimed capacity;
- **Reserved/rented**: held by an allocation;
- **Internal-only**: installed hardware excluded from customer placement.

The offer shows VRAM per GPU, aggregate available VRAM, supported same-host
quantities, location label, the included standard package (8 vCPU, RAM equal
to nominal VRAM, and 20 GiB local SSD per GPU), available additional SSD,
PCIe links, measured benchmark summaries, and current test price.

Aggregate VRAM is physically distributed. Multi-GPU software must be
compatibility-aware.

Standard-package rentable capacity can be lower than hardware-qualified
capacity when a host cannot guarantee the complete package for every GPU
concurrently while preserving infrastructure safety reserves.

## Configure and deploy

The wizard:

1. selects the offer and GPU quantity;
2. loads the catalog for that exact offer and count, keeps qualified entries
   enabled and shows a clear reason on unavailable entries;
3. reads included CPU/RAM/SSD and the maximum additional SSD from the current
   scheduler snapshot;
4. accepts an instance name, an optional personal SSH public key (or the
   browser-workspace-only option), and optional non-secret environment
   variables;
5. shows an itemized backend quote for GPU rental, included CPU/RAM/SSD,
   additional SSD, and totals per minute, hour, 24 hours, and 30 days;
6. submits an idempotent request with the accepted quote versions.

There are no customer CPU or RAM selectors. Coresome derives and reserves the
standard package automatically from the GPU model and quantity.

The scheduler revalidates everything atomically. If availability or the
additional-storage limit changed, refresh and try again. If pricing or the
standard-package policy changed, the application shows the updated quote and
requires explicit confirmation before deployment.

Do not put passwords, API tokens, or private keys in environment variables.
Phase 2B environment values are non-secret configuration.

## Container templates

Current internal templates are:

- Ubuntu + CUDA;
- PyTorch + CUDA;
- JupyterLab;
- vLLM.

ComfyUI and custom images are disabled until qualification. Internal templates
now use signed private-registry manifests, verified SPDX attestations and
vulnerability gates. They remain trusted-internal rather than independently
reviewed public commercial images.

PyTorch, JupyterLab and vLLM on the multi-NUMA RTX 5080 hosts are limited to
verified same-NUMA sets: Rig 3 supports up to 3 PyTorch/Jupyter GPUs and 2
vLLM GPUs; Rig 4 supports 2 PyTorch/Jupyter/vLLM GPUs. Unsupported selections
are shown disabled with the exact reason.

The current exact compatibility matrix is in
[`TEMPLATE_QUALIFICATION_MATRIX.md`](TEMPLATE_QUALIFICATION_MATRIX.md).
Product-level environment details are in [`AI_TEMPLATES.md`](AI_TEMPLATES.md).

## Connect

For an approved customer, the public `READY` instance page provides
browser access to the existing deployment:

- **Open Terminal** — a real PTY shell in `/workspace`;
- **File Manager** — graphical upload, download and workspace organization;
- **Open JupyterLab** — when the selected template is JupyterLab.

No personal SSH key is required. Closing a browser tool tab does not stop the
deployment or change its price. See
[`BROWSER_WORKSPACE.md`](BROWSER_WORKSPACE.md).

Conventional SSH currently remains on the internal private infrastructure
path and is not exposed to ordinary Internet clients. A public SSH/SCP/SFTP
gateway is not yet qualified. When a personal key is attached, the page
provides:

- `ssh`;
- `scp`;
- `sftp`;
- the authoritative deployment SSH host-key SHA-256 fingerprint.

Compare the fingerprint shown by OpenSSH with the dashboard before accepting a
new host key. See [`SSH_ACCESS.md`](SSH_ACCESS.md).

Replace `<private-key-file>` with the local private key matching the public key
selected for the deployment.

The generated interactive command has this form:

```bash
ssh -p <allocated-port> -i ~/.ssh/<private-key-file> \
  root@<rig-tailscale-address>
```

An interactive `ssh` session allocates a PTY; add `-tt` when you want to force
PTY allocation for a remote command test. Remote commands, SCP, and SFTP are
supported.

SSH terminates inside the workload container. Public SSH is disabled. SSH
port forwarding, agent forwarding, X11 forwarding, and tunnel devices are
intentionally disabled. Conventional SSH/SCP/SFTP use the direct private
per-rig Tailscale data path and must not be used as the ordinary public client
flow. Browser File Manager transfers traverse the public VPS gateway; a
separate bulk-data gateway is required before public commercial scale.

## Storage

The writable path is `/workspace` inside an encrypted LUKS2/ext4 volume local
to the host. The filesystem capacity is the hard quota. The container root is
read-only.

Each rented GPU includes 20 GiB of local SSD. Additional capacity is selected
in the deployment wizard within the scheduler-defined maximum, with no
storage overcommitment.

Storage is ephemeral and local:

- survives normal stop/start and temporary container restart;
- is not replicated to another rig;
- is not a backup service;
- is permanently destroyed on termination.

## Lifecycle

### Stop

Confirms workload shutdown and releases the GPU, CPU, RAM and compute port.
The encrypted workspace stays on the original host, GPU rental stops, and the
entire reserved SSD is billed at the storage-only rate. File Manager and
downloads remain available without a GPU. Provisioning before `READY` is not
charged. See [STORAGE_LIFECYCLE.md](STORAGE_LIFECYCLE.md).

### Start

Revalidates the exact model/runtime/topology and compatible GPU availability
on the original host, reserves fresh GPU UUIDs, reopens the retained encrypted
workspace, verifies the container and authenticated session, and opens a new
compute interval when ready. If no compatible GPU is free, the instance stays
stopped and files remain accessible. The original pricing snapshot remains in
force for a same-model restart.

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

Usage begins only after `READY`. The GPU package and additional SSD are
itemized in the quote; included CPU, RAM, and SSD have no separate charge.
If simulated balance is exhausted, Coresome requests Stop. Storage-only
instances release compute and GPUs after confirmed shutdown, keep files
accessible, and continue only full-reserved-SSD billing. No automatic
deletion occurs; add simulated credit, start again, download files or
permanently terminate.

## Current limitations

- not a public commercial service;
- trusted internal workloads only;
- no public SSH or public browser ingress; approved accounts can use the
  private tailnet browser workspace;
- no SSH port or agent forwarding;
- no persistent cloud storage or NAS;
- no custom image ingestion;
- no real payments, invoices, or tax;
- no guarantee against hardware failure;
- sanitization-sensitive workloads are prohibited.
