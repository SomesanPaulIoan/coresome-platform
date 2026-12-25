# JupyterLab Access

## Objective

JupyterLab provides a notebook kernel for an approved customer's READY GPU instance without exposing the Jupyter server directly on a physical host or the dashboard origin.

## Customer flow

1. The account opens a READY JupyterLab instance.
2. The commercial service verifies account ownership, deployment state and template capability.
3. The service creates a one-time deployment/tool grant.
4. The browser opens the separate Jupyter origin with the code in the URL fragment.
5. The gateway consumes the fragment once and exchanges it for a scoped HttpOnly cookie.
6. The gateway verifies the workload host key and connects through a fixed loopback bridge.

Opening Jupyter does not reserve another GPU, add storage, create a delivery record or alter the accepted price. A reconnect uses the existing deployment.

## Origin isolation

The notebook uses a separate public origin from the account dashboard. It therefore does not share dashboard cookies or the same-origin authority granted to the main application.

Jupyter cookies are scoped to the notebook path and deployment context. The dashboard refuses to embed notebook content from a different origin, and notebook JavaScript cannot read the dashboard's HttpOnly session.

## Container-side authentication

Jupyter runs on container loopback with authentication enabled. The per-instance reusable secret:

- is generated per deployment;
- remains inside the container and fixed bridge;
- is not returned as a browser query token;
- is not logged;
- is not copied into screenshots or public documentation.

The gateway strips browser authorization, cookies, referer and internal headers before it connects to the container-side bridge. The bridge accepts only the approved Jupyter path for that deployment.

Token query values and unsafe cookie or redirect parameters are blocked. A malicious notebook cannot use origin or redirect behavior to reach the dashboard API or another deployment.

## Runtime profile

The notebook runs inside the same hardened customer container as the GPU workload.

- The container root and system libraries are read-only.
- Durable notebooks and output belong under `/workspace`.
- The exact allocated GPU UUIDs are enforced by the scheduler and CDI.
- Same-NUMA restrictions apply to qualified multi-GPU notebook configurations.
- CPU, RAM, process and storage limits remain enforced.
- Package environments created under `/workspace` inherit system CUDA/PyTorch libraries through `--system-site-packages`.

## Lifecycle and revocation

Jupyter access is revoked when:

- the user signs out;
- the account is suspended;
- the instance enters Stop, Restart, Terminate or any non-READY state;
- the grant or session expires;
- authorization cannot be verified;
- a service or bridge failure makes scope uncertain.

Stop may preserve File Manager access for the encrypted workspace, but it does not preserve the running notebook kernel. Terminate revokes all access and destroys the workspace.

## Failure behavior

- **Origin or authentication error:** return to the instance page and open Jupyter again. Do not edit cookies or construct a raw token URL.
- **Kernel unavailable:** open a fresh kernel and confirm the instance is READY.
- **CUDA missing:** run the qualifying device check and compare it with the accepted configuration.
- **Connection closes:** inspect lifecycle state before reconnecting. A browser reconnection does not itself restart the workload.
- **Cross-origin warning:** stop and report it; do not bypass browser origin protection.

## Verification

Browser acceptance covers origin separation, fragment consumption, cookie properties, CSRF, query-token blocking, cross-account denial, lifecycle revocation and a real CUDA kernel. The production acceptance on 2026-12-25 opened a Jupyter CUDA kernel on the production path.

These are functional and security-regression results. They do not replace independent security review.

See [ACCESS_GATEWAY.md](ACCESS_GATEWAY.md), [BROWSER_WORKSPACE.md](BROWSER_WORKSPACE.md) and [PHASE_14_FINAL_PRODUCTION_ACCEPTANCE.md](PHASE_14_FINAL_PRODUCTION_ACCEPTANCE.md).
