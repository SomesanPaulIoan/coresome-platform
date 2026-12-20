# Customer API

## Base and authentication

The Phase 2B base URL is configured at deployment and is not hardcoded in the
frontend:

```text
http://100.119.169.43:8443
```

It is reachable only on the Coresome Tailscale node. The service listens on
`127.0.0.3:29480`; Tailscale Serve forwards only port 8443.

JSON requests use `Content-Type: application/json`. Successful login sets:

- `coresome_session`: HttpOnly, SameSite=Strict session cookie;
- `coresome_csrf`: readable SameSite=Strict CSRF cookie.

Every authenticated mutation sends:

```http
X-CSRF-Token: <coresome_csrf value>
```

Deployment requires:

```http
Idempotency-Key: <8-120 character caller key>
```

Errors use:

```json
{"error": "STABLE_CODE", "message": "Human-readable explanation"}
```

Unexpected backend failures return HTTP 500 with the same shape plus a safe
12-character `request_id` for support correlation. The browser displays that
reference without exposing stack traces, host paths or database details.

The browser never receives a control-plane bearer token.

## Public endpoints

### `GET /healthz`

Process liveness only.

### `GET /api/v1/public/status`

Returns:

- current fleet counts;
- hardware-qualified, standard-package rentable, currently available,
  reserved/rented, and internal-only GPU counts;
- standard-package capacity shortfall when a host cannot guarantee the package
  for every hardware-qualified GPU;
- aggregate available local SSD bytes;
- controller/agent/API health;
- explicit `private-internal-testing` state and launch blockers.

### `GET /api/v1/public/offers`

Returns same-host GPU offers with optional filters:

- `model`;
- `location`;
- `min_gpus`;
- `min_vram_gb`;
- `max_price`;
- `min_ram_gb`;
- `min_storage_gb`;
- `multi_gpu=true`;
- `sort=recommended|price|vram|capacity`.

Offer fields include opaque ID, model, VRAM per GPU, available/qualified/
standard-package rentable/reserved/internal counts, supported GPU counts,
aggregate available VRAM, location label, host CPU/RAM/SSD capacity, included
per-GPU standard package, capacity shortfall, current PCIe links, benchmark
summary, test price, and availability.

Private host IDs and GPU UUIDs are not returned.

### `GET /api/v1/public/pricing`

Returns configurable GPU-hour rates, the versioned standard-package policy
(8 vCPU, RAM equal to nominal VRAM, 20 GiB SSD per GPU by default), the
additional-SSD rate per GiB per 720-hour month, stopped-reservation policy,
and an explicit simulated-test notice. CPU and RAM do not have independent
customer prices.

### `GET /api/v1/public/pricing/quote`

Query:

- `offer_id`;
- `template_id`;
- `gpu_count` (1–6);
- `storage_gb` (total local SSD, including the per-GPU included amount).

Returns the authoritative itemized quote:

- model, pricing version, policy version, and pricing engine version;
- derived vCPU, RAM, included SSD, and additional SSD for the configuration;
- GPU, included CPU, included RAM, included SSD, and additional-SSD components;
- component cost per minute, hour, 24 hours, and 30 days;
- total cost per minute, hour, 24 hours, and 30 days;
- stopped-reservation totals and the explicit stopped policy;
- opaque quote ID derived from the complete pricing state.

Storage below the included package is rejected with `INVALID_STORAGE`.

### `GET /api/v1/public/templates`

Query:

- `offer_id`;
- `gpu_count`.

Returns the catalog evaluated against that exact opaque offer and count. Each
entry includes `compatible`, `disabled_reason`, qualification checks, template
version, CUDA version, signed registry digest, capability list and a public
qualification summary including any same-NUMA requirement. Host IDs and GPU
UUIDs are never returned. The landing-page catalog may omit the query;
deployment selection must include it. A disabled template always carries an
actionable qualification reason.

Each template entry also reports `browser_mode` (`terminal`, `jupyter`,
`guided`, or `none`) so the landing page can distinguish GPU-first developer
stacks from one-click application workspaces.

### `GET /api/v1/public/apps`

Returns the qualified Coresome Apps catalog grouped by application category.
Each entry includes its display summary and action label, reviewed model or
workflow metadata and license, live compatible GPU configurations,
recommendation reason, current simulated starting hourly rate, and a
customer-facing disabled reason when no exact scope has available capacity
or qualification. Private host IDs, GPU UUIDs, image credentials and
infrastructure topology are never exposed.

### `GET /api/v1/public/configuration`

Query:

- `offer_id`;
- `template_id`;
- `gpu_count`.

Returns minimum/maximum CPU/RAM/SSD, suggested values, time-of-check estimate,
included standard package, a sample quote, aggregate VRAM, and a reminder that
the scheduler revalidates atomically. CPU and RAM values are derived and
read-only; only GPU count, template, and total SSD are configurable.

## Authentication endpoints

### `POST /api/v1/auth/register`

Body:

```json
{
  "email": "customer@example.com",
  "display_name": "Customer",
  "password": "<12-128 character password>",
  "invite_code": "inv_..."
}
```

Creates a `PENDING`, unverified account only with a valid one-time invitation.
The response is generic and does not grant infrastructure access.

### `POST /api/v1/auth/login`

Body: `{"email": "...", "password": "..."}`.

Sets session/CSRF cookies. Failed attempts are account-keyed and locked after
the configured threshold.

### `POST /api/v1/auth/logout`

Revokes the current session and expires both cookies.

### `POST /api/v1/auth/forgot-password`

Records a one-hour reset-token hash when the account exists. The response is
identical for unknown accounts.

### `POST /api/v1/auth/reset-password`

Body: `{"token": "...", "new_password": "..."}`.

Consumes a one-time reset token and revokes all existing sessions.

### `POST /api/v1/auth/verify-email`

Body: `{"token": "..."}`.

Consumes a one-time email-verification token.

### `GET /api/v1/auth/session`

Returns `authenticated`, safe user profile, role, approval/verification state,
and simulated balance. It does not return session or CSRF token values.

## Account endpoints

### `GET /api/v1/account/summary`

Current user, SSH key count, and billing summary.

### `GET /api/v1/account/ssh-keys`

Public keys, names, SHA-256 fingerprints, and timestamps. Private keys are
never accepted.

### `POST /api/v1/account/ssh-keys`

Body: `{"name": "...", "public_key": "ssh-ed25519 ..."}`.

Validates an allowlisted OpenSSH public-key prefix, base64 blob, and
per-account uniqueness.

### `DELETE /api/v1/account/ssh-keys/<id>`

Deletes an owned key that is not used by a non-terminal deployment.

### `GET /api/v1/account/security-events`

Returns recent authentication, SSH-key, deployment, and account audit events
visible to the authenticated account.

## Instance endpoints

### `GET /api/v1/instances`

Returns only the authenticated customer's deployments, synchronized from the
control plane.

### `POST /api/v1/instances`

Body:

```json
{
  "name": "training-run-01",
  "offer_id": "off_...",
  "template_id": "pytorch-cuda",
  "gpu_count": 1,
  "storage_gb": 20,
  "ssh_key_id": "key-...",
  "env": {"OMP_NUM_THREADS": "8"},
  "expected_pricing_version": 1,
  "expected_policy_version": 1,
  "expected_hourly_usd": 0.27,
  "confirm_price_change": false
}
```

The backend validates customer-selected vCPU and RAM against the live
capacity-balanced range, then derives included SSD, price, owner, image, host,
GPU UUIDs, availability, and idempotency authority itself. If current pricing
or policy differs from the accepted quote, the response is `409 PRICE_CHANGED`
with `updated_quote`; the caller must obtain user confirmation and resubmit
with `confirm_price_change: true`.

Accepted deployments store an immutable versioned pricing and
standard-package snapshot. Later configuration changes do not alter the
rental.

### `GET /api/v1/instances/<deployment-id>`

Returns safe configuration, lifecycle status, scoped SSH details, estimated
cost, the itemized quote and immutable pricing snapshot, stopped-resource
policy, progress, actual confirmations, and events. Another account receives
`404`. SSH details are shown only after the agent has validated an
authenticated PTY session.

### `POST /api/v1/instances/<deployment-id>/stop`

Requests an idempotent scheduler stop. After the agent confirms application
shutdown, GPU, CPU, RAM and compute-port reservations are released, the
encrypted workspace remains on its original host, and GPU rental stops. The
entire reserved SSD is billed at the storage-only rate until Start or
Termination. File Manager and downloads remain available without a GPU.
Legacy engine-v3 snapshots retain their original stopped terms.

### `POST /api/v1/instances/<deployment-id>/start`

Checks simulated balance, revalidates qualified GPU availability on the
original storage host, and requests scheduler start. If no compatible GPU set
is available, the instance remains stopped, files remain accessible and no
GPU rental begins.

### `POST /api/v1/instances/<deployment-id>/restart`

Creates a single restart job that requests stop, waits for confirmed `STOPPED`,
and then requests start. Duplicate jobs are suppressed per deployment.

### `POST /api/v1/instances/<deployment-id>/terminate`

Body:

```json
{"acknowledge_data_loss": true}
```

Without the acknowledgement the request is rejected. The scheduler performs
container/storage/key cleanup and mining restoration.

### `GET /api/v1/instances/<deployment-id>/metrics`

Returns the last 120 instance metric observations, derived upload/download
rates, and current telemetry only for that deployment's allocated GPUs.
`cpu_percent` is relative to the deployment's vCPU entitlement, while
`cpu_raw_percent` preserves Docker's single-logical-CPU percentage. The
response includes vCPU, RAM and SSD limits, network units, explicit sample
times, and per-GPU utilization quality. An internally inconsistent idle GPU
reading returns `utilization_percent: null` with
`utilization_status: "unreliable"` and retains
`utilization_reported_percent` plus the diagnostic reason.

### `GET /api/v1/instances/<deployment-id>/logs?tail=200`

Fetches bounded, redacted container logs on demand through the existing agent
command path.

### `POST /api/v1/instances/<deployment-id>/workspace/grants`

Body: `{"tool": "terminal" | "files" | "jupyter" | "application"}`.

The `application` tool is accepted only for a `READY` deployment whose
template declares a reviewed guided application (`comfyui-image`,
`comfyui-video`, or `ollama`). The commercial service stores the expected
application kind in the gateway grant; the gateway and authorization endpoint
fail closed if the deployment template and kind do not match.

Creates a one-time, account/deployment/tool-scoped browser grant only while
the caller owns the deployment, the live scheduler state is `READY`, and the
template capability allows the tool. The response contains a short-lived
`connect_url` whose random code is in the URL fragment, not a query string.

The grant does not create a GPU reservation, storage allocation, lifecycle
transition or price record. The gateway must exchange it once before the
tool opens. Stop, Restart, Terminate, logout and account suspension revoke the
underlying browser authorization. A cross-account deployment receives `404`.

## Billing endpoints

All billing responses include `simulated: true`.

### `GET /api/v1/billing/summary`

Returns balance, open estimated usage, available-after-open balance, finalized
usage snapshots, and transaction history.

### `POST /api/v1/billing/topup`

Body: `{"amount_usd": 10|25|50}`.

Adds simulated test credit, bounded to $500 per account per rolling day. No
payment provider or real charge is involved.

## Administration endpoints

All require an administrator role and CSRF-bound session.

These endpoints are available only through the private Tailscale commercial
origin. Public Caddy intentionally returns 404 for `/api/v1/admin*`.

- `GET /api/v1/admin/overview`;
- `POST /api/v1/admin/invites`;
- `POST /api/v1/admin/accounts/<id>/status`;
- `POST /api/v1/admin/accounts/<id>/credit`;
- `PUT /api/v1/admin/pricing/<model>` for the GPU-hour rate;
- `PUT /api/v1/admin/standard-package-policy` for vCPU per GPU, RAM ratio,
  included SSD per GPU, and additional-SSD monthly rate;
- `POST /api/v1/admin/templates/<id>/toggle`;
- `POST /api/v1/admin/instances/<id>/stop|start|terminate`.

Infrastructure-interrupting admin actions require `confirm_instance_id` to
match exactly and create an audit event.

These routes are handled by the commercial service. They are not control-plane
admin routes and do not accept the full infrastructure token.
