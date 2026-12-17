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

The browser never receives a control-plane bearer token.

## Public endpoints

### `GET /healthz`

Process liveness only.

### `GET /api/v1/public/status`

Returns:

- current fleet counts;
- hardware-qualified, available, reserved/rented, and internal-only GPU
  counts;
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
reserved/internal counts, supported GPU counts, aggregate available VRAM,
location label, CPU/RAM/SSD capacity, current PCIe links, benchmark summary,
test price, and availability.

Private host IDs and GPU UUIDs are not returned.

### `GET /api/v1/public/pricing`

Returns configurable model and resource prices plus an explicit simulated-test
notice.

### `GET /api/v1/public/templates`

Returns deployable internal templates and explicitly disabled pending entries.
Each entry includes the model compatibility derived from host qualification.

### `GET /api/v1/public/configuration`

Query:

- `offer_id`;
- `template_id`;
- `gpu_count`.

Returns minimum/maximum CPU/RAM/SSD, suggested values, time-of-check estimate,
aggregate VRAM, and a reminder that the scheduler revalidates atomically.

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
  "vcpus": 4,
  "memory_mb": 8192,
  "storage_gb": 20,
  "ssh_key_id": "key-...",
  "env": {"OMP_NUM_THREADS": "8"}
}
```

The backend replaces owner, price, image, host, GPU UUIDs, availability, and
idempotency authority with values it derives itself.

### `GET /api/v1/instances/<deployment-id>`

Returns safe configuration, lifecycle status, scoped SSH details, estimated
cost, progress, actual confirmations, and events. Another account receives
`404`.

### `POST /api/v1/instances/<deployment-id>/stop`

Requests an idempotent scheduler stop. GPU, CPU, RAM, SSD, and SSH port remain
reserved.

### `POST /api/v1/instances/<deployment-id>/start`

Checks simulated balance and requests scheduler start.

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

### `GET /api/v1/instances/<deployment-id>/logs?tail=200`

Fetches bounded, redacted container logs on demand through the existing agent
command path.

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

- `GET /api/v1/admin/overview`;
- `POST /api/v1/admin/invites`;
- `POST /api/v1/admin/accounts/<id>/status`;
- `POST /api/v1/admin/accounts/<id>/credit`;
- `PUT /api/v1/admin/pricing/<model>`;
- `POST /api/v1/admin/templates/<id>/toggle`;
- `POST /api/v1/admin/instances/<id>/stop|start|terminate`.

Infrastructure-interrupting admin actions require `confirm_instance_id` to
match exactly and create an audit event.

These routes are handled by the commercial service. They are not control-plane
admin routes and do not accept the full infrastructure token.
