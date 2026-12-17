# Internal APIs (Phase 1 + Phase 2A)

## Authentication and exposure

The host API is HTTPS on `100.119.169.43:9443` through Tailscale Serve,
forwarded to `127.0.0.2:29443` on the VPS. It requires a registered client
certificate for every route except enrollment.

The admin API is HTTPS on `127.0.0.2:29444` and requires:

```http
Authorization: Bearer <admin-token>
```

The token is read from `/etc/coresome/admin.token`, mode `0600`. It is not
mapped by Tailscale Serve or bound on the public interface.
The internal dashboard at `/` does not return control-plane data without that
token. Neither listener is a public endpoint.

Responses are JSON except the dashboard HTML and agent release archive.
Errors use `{"error": "..."}`.

Every authenticated agent POST must include:

```http
X-Coresome-Nonce: <32-128 lowercase hex characters>
X-Coresome-Timestamp: <Unix seconds>
```

A nonce is single-use per host. The default timestamp window is 300 seconds.

## Agent routes

### Enroll

`POST /api/v1/enroll`

```json
{
  "host_id": "rig1",
  "token": "<one-time-enrollment-token>",
  "csr_pem": "<PEM certificate request>"
}
```

Returns the signed client certificate, CA certificate, and fingerprint. The
token is consumed atomically.

### Heartbeat

`POST /api/v1/agent/heartbeat`

The certificate identifies the host. The body contains non-secret inventory:
CPU/RAM/disk, storage accounting, networking, topology, GPU telemetry/health,
and instance metrics. The response supplies heartbeat and poll intervals.

### Claim a command

`POST /api/v1/agent/commands/claim`

Long-polls until a pending command or timeout. Returns `204` when none exists,
otherwise a command with ID, kind, instance/allocation IDs, fence token,
payload, and attempt number.

### Report a command result

`POST /api/v1/agent/commands/<command-id>/result`

```json
{"success": true, "result": {}, "error": null}
```

Completed/failed results are idempotent.

### Rotate the host certificate

`POST /api/v1/agent/certificate/rotate`

```json
{"csr_pem": "<PEM certificate request for the same host_id>"}
```

The current or still-valid overlap certificate authenticates the request. The
response contains a new certificate and fingerprint. The previous fingerprint
remains accepted only for the configured overlap period.

### Authenticated ping

`POST /api/v1/agent/ping`

Returns `ok`, authenticated `host_id`, and server time. It is used after
certificate installation without claiming a workload command.

### Download a staged release

`GET /api/v1/agent/releases/<version>`

Returns the release archive only for an authenticated host.

## Admin read routes

| Method | Path | Purpose |
|---|---|---|
| GET | `/healthz` | Unauthenticated loopback liveness |
| GET | `/` | Internal loopback dashboard |
| GET | `/api/v1/overview` | Fleet summary, hosts, GPUs, groups, instances, events |
| GET | `/api/v1/hosts` | Host inventory, topology, and storage accounting |
| GET | `/api/v1/gpus` | GPU state, qualification, health, telemetry, topology |
| GET | `/api/v1/instances` | Instance summaries and usage |
| GET | `/api/v1/instances/<id>` | One instance, GPU UUIDs, billing exposure |
| GET | `/api/v1/instances/<id>/metrics?` | Recent container/storage metrics |
| GET | `/api/v1/instances/<id>/logs?tail=200` | Bounded, redacted container logs |
| GET | `/api/v1/commands/<id>` | Command delivery state and result |
| GET | `/api/v1/events` | Recent system audit events |
| GET | `/api/v1/gpu-events` | Recent GPU state transitions |
| GET | `/api/v1/usage` | Usage intervals and billable GPU seconds |
| GET | `/api/v1/database-health` | Authenticated local SQLite `quick_check`, counts, and sizes |

Storage fields are byte integers. PCIe widths/generations are integers.
Aggregate VRAM is explicitly marked as physically distributed.

## Admin mutation routes

### Create an instance

`POST /api/v1/instances`

Recommended headers:

```http
Content-Type: application/json
Idempotency-Key: <caller-generated-key>
```

Example body:

```json
{
  "name": "internal-cuda-test",
  "image": "coresome/cuda-ubuntu:phase1",
  "gpu_count": 2,
  "gpu_uuids": [
    "GPU-11111111-...",
    "GPU-22222222-..."
  ],
  "vcpus": 8,
  "memory_mb": 16384,
  "storage_gb": 80,
  "ssh_public_key": "ssh-ed25519 AAAA...",
  "env": {"MY_EXPERIMENT": "phase1"},
  "preferred_host": "rig2",
  "owner": "internal"
}
```

`gpu_uuids` is optional. If present its length must equal `gpu_count` and all
UUIDs must be eligible on one host. `CORESOME_AGENT*` and
`NVIDIA_VISIBLE_DEVICES` environment names are reserved and rejected.

### Instance transitions

- `POST /api/v1/instances/<id>/stop`
- `POST /api/v1/instances/<id>/start`
- `POST /api/v1/instances/<id>/terminate`

These return `202` with the accepted state and enqueue an idempotent host
command. Poll `GET /api/v1/instances/<id>` for the resulting state.
The instance representation exposes `reservation_expires_at` and
`provisioning_deadline_at`; a deadline that has not been acknowledged by an
agent does not authorize immediate release of CPU, RAM, storage, port, or GPU.

### Enrollment and agent maintenance

- `POST /api/v1/enrollment-tokens`
- `POST /api/v1/hosts/<id>/config`
- `POST /api/v1/hosts/<id>/update`
- `POST /api/v1/hosts/<id>/revoke-certificate`

Enrollment is normally performed with the root-only CLI, which writes the
one-time token to an operator-selected mode-0600 file.

## Operator CLI

`coresome-ctl` calls the admin API using the protected configuration and token:

```bash
sudo coresome-ctl overview
sudo coresome-ctl hosts
sudo coresome-ctl gpus
sudo coresome-ctl instances
sudo coresome-ctl usage
sudo coresome-ctl events
sudo coresome-ctl status <instance-id>

sudo coresome-ctl create \
  --name internal-canary \
  --image coresome/cuda-ubuntu:phase1 \
  --gpu-count 1 \
  --gpu-uuid GPU-... \
  --vcpus 4 --memory-mb 8192 --storage-gb 20 \
  --ssh-key-file canary.pub \
  --preferred-host rig2 --wait ready

sudo coresome-ctl stop <instance-id> --wait
sudo coresome-ctl start <instance-id> --wait
sudo coresome-ctl terminate <instance-id> --wait

sudo coresome-ctl quarantine --gpu-uuid GPU-... --reason "..."
sudo coresome-ctl quarantine --gpu-uuid GPU-... --reason "reviewed" --clear
sudo coresome-ctl revoke-host-certificate --host-id rig2
```

The output's SSH command deliberately shows `<private-key-file>` rather than
printing or storing the customer's private key.
