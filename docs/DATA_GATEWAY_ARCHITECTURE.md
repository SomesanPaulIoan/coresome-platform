# High-Bandwidth Data Transfer Architecture

## Current deployed path

Existing customer transfer capability is preserved without introducing a NAS
or exposing raw rigs:

- integrated File Manager streams within the per-instance encrypted
  `/workspace`, enforces ownership and quota, uses fd-relative/no-follow
  operations and rejects traversal/symlinks/reserved paths;
- browser downloads use bounded streaming rather than loading an entire file
  into VPS memory;
- uploads are chunked/resumable with authorization and quota enforcement;
- public SSH at `31.97.46.227:2222` supports SCP/SFTP and BCP through the
  hardened gateway with ownership checks, no forwarding and short leases;
- applications such as JupyterLab, vLLM, Ollama and ComfyUI use the existing
  authenticated workspace/origin model;
- the private registry remains private, TLS/authenticated and digest-pinned.

No management endpoint, Docker socket, PostgreSQL service or unrestricted
public rig listener is exposed by this path.

## Current bottleneck

The Hostinger VPS has one vCPU and no separate data-plane failure domain. TLS
termination, gateway authorization, browser workspace sessions, public SSH
proxying and HTTP streaming can compete with the control plane and
commercial API. The VPS is useful for control and small interactive transfers
but is not approved as the permanent bulk-transfer path for a 70-GPU fleet.

Local encrypted workspaces remain on each rig. This avoids a cross-host
storage dependency but means a rig SSD failure is still a local data-loss
event; neither the control VPS nor its backups contain customer files.

## Recommended authenticated data gateway

For large models, datasets, checkpoints and generated video, add a dedicated
data-plane service in a separate failure domain or private network segment:

```text
customer browser / SSH client
  |  HTTPS or SSH, authenticated customer session
  v
public authenticated data ingress (TLS, WAF/rate limits, streaming proxy)
  |  short-lived, deployment-bound transfer grant
  v
private per-rig data agent / workspace bridge
  |  local encrypted workspace, quota and streaming only
  v
rig-local NVMe/SSD
```

The gateway must not accept an arbitrary target IP, hostname, port, container
ID or upstream URL from the customer. The authoritative deployment record
selects the rig and workspace. Grants must be time-limited, bound to account,
deployment, operation and source context, revocable on logout/suspension/Stop/
Restart/Terminate, and audited without recording file contents.

Required properties:

- stream uploads/downloads and ZIP generation with bounded memory;
- resumable upload chunks and consistent quota accounting;
- per-customer and aggregate bandwidth/connection limits;
- rate limiting and abuse detection that never silently releases ownership;
- strict traversal/symlink/archive handling inside the encrypted workspace;
- no raw public rig endpoint, NAS, management API or container escape;
- private control-to-rig authentication and encryption;
- separate monitoring, metrics and alerting for data-plane availability;
- explicit retention/deletion semantics and customer-visible quota state.

## Capacity recommendation

Before public bulk-data scaling, measure the current VPS with controlled
private/loopback transfers and then qualify the separate gateway at target
concurrency. Size a minimum data-plane node independently from the control
VPS: at least 2 vCPU, 4-8 GiB RAM, NVMe/temp capacity sized for streaming
bursts, and an uplink sufficient for the advertised aggregate transfer rate.
Cost depends on the provider's bandwidth allowance; no additional paid
infrastructure was purchased in Phase 4.1.

## Disposition

The current secure streaming/SSH/File Manager workflows remain operational.
The dedicated authenticated data gateway is documented as the next scaling
step and is not claimed as deployed. Exposing raw rig endpoints or migrating
to a NAS is prohibited by the Phase 4 architecture decision.
