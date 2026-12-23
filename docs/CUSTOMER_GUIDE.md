# Coresome Customer Guide

## Access

Open the public Coresome website from any Internet connection:

```text
https://coresome.eu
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
2. open **Usage & billing** to review paid service credits and any active
   promotional grant; if checkout is unavailable, the page states that credit
   purchases are paused;
3. optionally open **SSH Keys** and add an OpenSSH public key for public SSH,
   SCP, SFTP and VS Code Remote SSH; a browser-only deployment needs no
   personal key;
4. browse live GPU offers.

Only a public key belongs in Coresome. The private key stays on your computer
with mode `0600` and is never uploaded.

## Choose an offer

Every advertised offer maps to one physical host. Most offers contain one GPU
model. Rig 1 is presented as one **RTX 4080 Series** offer covering its one
RTX 4080 and three RTX 4080 SUPER GPUs, so customers can rent one through four
GPUs without seeing three overlapping catalog rows. Coresome never combines
GPUs from separate hosts.

The exact physical models remain distinct behind that series row. Generic
Ubuntu may combine them only through its explicit mixed-hardware qualification;
application runtimes use their measured concrete-model rules and only receive
a homogeneous RTX 4080 or RTX 4080 SUPER set unless a mixed rule was qualified.
The configuration review shows the exact allocated model breakdown and total
hourly price, using $0.18/h for RTX 4080 and $0.20/h for RTX 4080 SUPER.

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

Current qualified application templates are:

- Ubuntu + CUDA;
- PyTorch + CUDA and JupyterLab for general development, plus dedicated
  PyTorch Fine-Tuning and JupyterLab Fine-Tuning profiles with LoRA/QLoRA
  examples and `bitsandbytes`;
- vLLM, with exact single-GPU, tensor, pipeline and independent-replica
  configurations listed by the model-first wizard;
- ComfyUI Image and ComfyUI Video;
- Ollama, with a reviewed and pre-cached model selection;
- Audio Transcription with Whisper Large v3.

Internal templates use signed private-registry manifests, verified SPDX attestations and
vulnerability gates. They remain trusted-internal rather than independently
reviewed public commercial images.

On the multi-NUMA RTX 5080 hosts, PyTorch and JupyterLab remain limited to
verified same-NUMA sets. vLLM advertises only the exact parallelization that
passed on the selected host: tensor/pipeline configurations stay on measured
same-NUMA sets, while multi-GPU data-parallel configurations use independent
replicas only where that exact count was measured. Unsupported selections are
shown disabled with the exact reason.

The current exact compatibility matrix is in
[`TEMPLATE_QUALIFICATION_MATRIX.md`](TEMPLATE_QUALIFICATION_MATRIX.md).
Product-level environment details are in [`AI_TEMPLATES.md`](AI_TEMPLATES.md).

## Connect

For an approved customer, the public `READY` instance page provides
browser access to the existing deployment:

- **Open Terminal** — a real PTY shell in `/workspace`;
- **File Manager** — graphical upload, download and workspace organization;
- **Open JupyterLab** — when the selected template is JupyterLab;
- **Open ComfyUI / Ollama / Audio** — for the corresponding guided apps;
- **SSH** — public-key access to the isolated workload.

No personal SSH key is required. Closing a browser tool tab does not stop the
deployment or change its price. See
[`BROWSER_WORKSPACE.md`](BROWSER_WORKSPACE.md).

Conventional public SSH is available at `coresome.eu:2222` without a VPN or
Tailscale. Generate an Ed25519 key locally, paste only its `.pub` file into
**Account → SSH Keys**, and wait for the instance to reach **READY**. The
instance page then provides the actual route and command:

```bash
ssh -p 2222 -i ~/.ssh/coresome_customer cs-0123456789abcdef0123@coresome.eu
```

The real `cs-...` username is unique to one deployment and is shown on the
page. The same section displays SCP/SFTP examples and a VS Code SSH config
snippet. The public ingress host-key fingerprint is
`SHA256:Vbg88RcVOIZkrmitYPiandl5J81QOfz4J90aIQZdtUs`.

Compare the fingerprint shown by OpenSSH with the dashboard before accepting a
new host key. Never disable host-key checking. See
[`PUBLIC_SSH_ARCHITECTURE.md`](PUBLIC_SSH_ARCHITECTURE.md) and
[`DEVELOPER_QUICKSTART.md`](DEVELOPER_QUICKSTART.md).

Public SSH terminates at the isolated ingress and routes only to the owned
READY workload through the server-side gateway broker. Port forwarding,
reverse tunnels, agent forwarding, X11 forwarding and arbitrary destinations
are intentionally disabled. The workload host key is verified separately by
the ingress; you can see both fingerprints on the instance page.

Active sessions close when a key is revoked, the account is suspended, or the
instance is stopped, restarted or terminated. Adding an SSH key after a
browser-only deployment makes it usable on the next successful connection
without recreating the instance.

## Storage

The writable path is `/workspace` inside an encrypted LUKS2/ext4 volume local
to the host. The filesystem capacity is the hard quota. The container root is
read-only.

Approved shared-cache models are mounted read-only and do not consume the
customer SSD quota or create repeated downloads. Customer-authored adapters,
datasets, generated outputs and custom models under `/workspace` do consume
their reserved quota and are destroyed on termination.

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

## Service credits and billing

Only verified paid credits and active promotional grants can fund compute.
Paid and promotional credit use separate append-only ledgers. A new account
starts with zero paid and zero promotional credit unless it redeems an approved
promotional invitation. Checkout and new deployments remain disabled while
their launch gates are closed.

Usage begins only after `READY`. The GPU package and additional SSD are
itemized in the quote; included CPU, RAM, and SSD have no separate charge.
If spendable credit is exhausted, Coresome requests Stop. Storage-only
instances release compute and GPUs after confirmed shutdown, keep files
accessible, and continue only full-reserved-SSD billing. No automatic
deletion occurs; add approved credit, start again, download files or
permanently terminate.

## Current limitations

- invitation-only, approved internal launch; not approved for unrestricted
  hostile multi-tenant workloads;
- shared host kernel and NVIDIA/driver TCB still require independent security
  review and GPU sanitization/reset work before that broader claim;
- no SSH port or agent forwarding;
- public SSH is an authenticated workload ingress, not a route to host or
  private management networks;
- no persistent cloud storage or NAS;
- no custom image ingestion;
- no real payments, invoices, or tax;
- no guarantee against hardware failure;
- sanitization-sensitive workloads are prohibited.
