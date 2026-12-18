# Secure JupyterLab Access

JupyterLab runs inside the customer's existing workload container. It retains
authentication and binds only to `127.0.0.1:8888` inside that container. No
direct workload Jupyter port is published to the tailnet, Internet or rig
management network.

For the public Phase 2C.1 website, approved customers reach Jupyter through:

```text
https://srv1988733.hstgr.cloud:9445
```

This is intentionally a distinct trusted public hostname/origin, not a
different port on the `31.97.46.227` dashboard IP. Existing private Tailscale
access remains available for rollback.

## Customer flow

1. Select the signed JupyterLab template.
2. Select a GPU configuration accepted by the exact host qualification rules.
3. Deploy the instance; browser-only deployment needs no personal SSH key.
4. Wait for `READY`.
5. Select **Open JupyterLab** on the instance page.
6. Use notebooks, kernels, files and Jupyter terminals in the isolated public
   browser origin without client Tailscale.

Files and notebooks are rooted at `/workspace`. The template provides Python,
PyTorch with CUDA, NumPy, Pandas, Transformers, Accelerate, Matplotlib, Plotly
and the other libraries from the qualifying Phase 2B.2 PyTorch image. The
related version and compatibility details are in
[`AI_LIBRARY_CATALOG.md`](AI_LIBRARY_CATALOG.md) and
[`TEMPLATE_QUALIFICATION_MATRIX.md`](TEMPLATE_QUALIFICATION_MATRIX.md).

The image includes five example notebooks under
`/opt/coresome/examples`, also collected in the qualification package:

- `cuda-check.ipynb` — CUDA availability, GPU enumeration and GPU matrix
  multiplication;
- `pytorch-training.ipynb` — basic neural-network training;
- `model-download.ipynb` — immutable public model download into `/workspace`;
- `llm-inference.ipynb` — small public Qwen inference;
- `multi-gpu-nccl.ipynb` — distributed all-reduce on a qualified same-NUMA
  allocation.

The examples can be copied into `/workspace/notebooks`; they do not grant
credentials or bypass topology qualification.

## Container-side authentication

The workload image contains the Jupyter server application, but Coresome
starts it under the trusted runtime supervisor only for the JupyterLab
template. The supervisor:

- writes a random per-deployment secret (at least 32 bytes) to a mode-0600
  runtime file;
- writes a generated Jupyter config binding to `127.0.0.1:8888`,
  `allow_remote_access=False`, root `/workspace` and base URL
  `/workspace/<random-path-id>/`;
- loads `CoresomeIdentityProvider`, which disables the standard token URL but
  accepts only an HMAC-compared `X-Coresome-Jupyter-Token` header containing
  that deployment's secret;
- removes the secret and config when Jupyter is not enabled and destroys both
  with the deployment runtime on termination.

The browser does not receive this secret. The gateway strips any browser
`X-Coresome-*`, `Authorization` and proxy headers, then invokes the fixed
`jupyter_bridge.py` helper through the deployment's ephemeral SSH key. That
helper connects to loopback port 8888 and inserts the secret header only after
the browser has passed the gateway's account, deployment, tool and Origin
checks.

Jupyter's configured base URL is derived from a random 32-hex-character
workspace path ID, not from a reusable credential. The path ID is an access
selector, not authentication. Without the gateway's HttpOnly browser session
cookie, requests receive HTTP 401.

## Reverse-proxy behavior

The gateway is an authenticated reverse proxy for:

- Jupyter HTTP APIs and static assets;
- notebook and kernel WebSockets;
- Jupyter terminal WebSockets;
- streamed upload/download bodies and responses;
- long-running kernel executions and server-sent responses.

HTTP bodies and WebSocket frames are forwarded incrementally with bounded
memory. The deployed concurrency semaphore limits simultaneous upstream HTTP
requests. `GET`/`HEAD` requests may retry a transient upstream failure; mutating
requests are never replayed automatically.

The gateway strips the browser `Host`, `Origin` and hop-by-hop headers and
rewrites them for the loopback upstream. It removes `token` query parameters
from request targets and outbound redirects, removes token cookies from
responses, limits upstream response headers to 64 KiB and bounds redirects to
the configured Jupyter origin.

## Origin and cookie isolation

Jupyter uses its own public hostname, port, TLS identity, origin and cookie
path. The customer dashboard remains on the distinct IPv4 product origin
`https://31.97.46.227:8443`. This separates
customer-controlled notebook JavaScript from the privileged account and
administration dashboard:

- the dashboard's session/CSRF cookies are not available to notebooks;
- gateway browser cookies are HttpOnly, Secure, SameSite=Strict and scoped to
  one deployment/tool and exact cookie path;
- Jupyter-origin requests and WebSockets require the exact configured Jupyter
  Origin;
- Coresome authentication headers are removed before reaching Jupyter;
- the per-instance Jupyter credential stays in container-owned runtime files
  and is never placed in a URL, browser response, audit event or log;
- response cookies originating upstream are rewritten to
  `/workspace/<path-id>/` and stripped of a public `Domain` attribute.

The public hostname resolves to the same VPS over IPv4 and IPv6. The separate
systemd public relay binds both families and forwards only to the fixed Caddy
Jupyter listener. Caddy validates the gateway's private Tailscale-issued
certificate before sending traffic to the loopback Jupyter bridge.

The browser therefore cannot use a notebook to read dashboard cookies,
administrative endpoints or another deployment's Jupyter session. The gateway
still accepts no upstream destination from notebook code; all Jupyter traffic
is fixed to loopback 8888 inside the already authorized deployment.

## Lifecycle and revocation

Jupyter browser access exists only while the deployment is `READY` and the
template still has the `jupyterlab` capability. Stop, Restart, Terminate,
logout, account suspension, grant expiry or an authorization-service failure
closes active HTTP/WebSocket processes and revokes the browser session.

Start/Start or Restart after a stop requires a fresh browser grant. The same
workspace, notebooks and Jupyter data directories in `/workspace` persist
across Stop/Start and Restart and are permanently destroyed on Terminate.

Closing a Jupyter tab does not stop the kernel's host deployment, release its
GPUs or change billing. Jupyter kernels and terminals are themselves
container processes subject to the hardened workload profile.

The live acceptance suite verifies authenticated notebook and terminal
WebSocket connections, CUDA execution, assigned GPU visibility, notebook
persistence over Restart, denial of unauthenticated Jupyter requests and
absence of a Jupyter token in the browser URL or browser-visible Authorization
header.
