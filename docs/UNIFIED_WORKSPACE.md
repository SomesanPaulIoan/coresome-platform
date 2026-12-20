# Unified Customer Workspace

## Theme architecture

The customer theme preference is stored per account in the commercial
database (only `light` or `dark`) and mirrored to browser storage for instant
rendering. A legacy `system` value is normalized to `dark` during migration and
on read; the API rejects new `system` updates. The
`PUT /api/v1/account/preferences` endpoint requires the normal authenticated
session and CSRF pair.

Each public dashboard, workspace bundle, connect page and guided application
loads a small same-origin pre-paint script before CSS. The script is an
external classic asset so the strict `script-src 'self'` CSP remains intact.
It reads
`coresome-theme-preference`, falls back to `dark`, and sets `data-theme` and
`color-scheme` immediately, avoiding a dark-first flash in light mode. Storage
events synchronize same-origin tabs.

Cross-origin application launches carry the preference in the one-time URL
fragment next to the connect code. The fragment never reaches access logs and
is replaced from browser history when consumed. The connect page writes the
preference into its own origin's storage before navigating, so isolated
cookie origins receive visual preference without sharing authentication
cookies. Changing account preferences affects the next launch on a genuinely
separate origin. JupyterLab theme is supported only to the extent its upstream
settings support the selected origin and is not used to weaken origin or
cookie isolation.

Theme controls expose only the current Light/Dark icon; no theme name is shown
as button text. The desktop, authentication and guided-application buttons
toggle directly between Light and Dark.

## Instance workspace

The instance page remains the live authority for status, GPU configuration,
monitoring, cost and lifecycle actions. It now hosts:

- a docked, resizable bottom terminal;
- a collapsible, resizable right-side File Manager panel;
- minimize, expand and browser-fullscreen controls;
- optional **Open in a separate window** actions for compatibility;
- clear connection/loading status and no duplicate session when the same tool
  is already open.

The terminal and File Manager remain served by the gateway's hardened
deployment-scoped session pages inside iframes. The iframe name identifies the
embedded mode so the workspace bundle hides duplicate page chrome. Existing
xterm PTY, reconnect, copy/paste, fit-on-resize and multiple terminal tabs are
retained. Terminal shortcuts include `Ctrl+Shift+T` for a new tab and
`Ctrl+Shift+C/V` for copy/paste.

Only duplicate brand headings are hidden in embedded mode. The real Upload
files, New folder and New terminal actions remain visible in the compact
workspace toolbar. Gateway framing permits only configured Coresome dashboard
origins for these tool documents; application and Jupyter documents retain
their stricter origin and frame policies.

The File Manager panel defaults to about 32% of desktop width, can resize up
to 50%, expands to the viewport and uses a drawer layout on narrow screens.
Uploads retain bounded resumable chunks, simultaneous transfers, progress,
speed, cancel, retry and resume. File operations retain rename, delete,
move/copy, folder creation, search, sorting, breadcrumbs, quota display,
image/video preview and direct download. Multiple selected files use the new
streamed ZIP endpoint.

Closing or minimizing a panel never stops compute or changes billing. Closing
revokes only that deployment/tool's active browser sessions through a narrow
`revoke-authorizations` gateway call. Stop, Start, Restart, Terminate, logout
and account suspension still revoke all applicable sessions fail-closed.

## Creative studio

ComfyUI Image and Video now present a persistent creation area and asset panel
in the same authenticated application workspace:

- workflow, approved model, prompt, negative prompt, aspect ratio and
  collapsed advanced settings;
- expected resolution readout and truthful status/progress while the workflow
  runs;
- inline image/video preview, generation duration, filename and model;
- automatic Outputs refresh after generation;
- Inputs, Outputs and All files tabs sharing the same encrypted workspace;
- drag-and-drop upload, preview, multi-select ZIP, direct download, delete and
  **Use as input** for compatible images.

Generated files remain under `/workspace/ComfyUI/output`; no second storage
copy is created for the application. Shared base weights are mounted from the
host cache at `/opt/coresome/models` and do not count against this workspace
quota.

## Deployment wizard

Application deployment defaults to model-first:

1. choose an application and approved model;
2. review the qualified workload profile and limits;
3. compare live recommended, lowest-cost and higher-performance GPU
   configurations;
4. configure encrypted SSD and see running plus stopped storage-only costs;
5. review and deploy with immutable model and pricing snapshots.

The existing GPU-first configurator remains available from the Apps page and
from the application wizard.

For bare GPU workloads, GPU Cloud and the GPU-first deployment wizard expose
GPU model, location, live maximum GPU count, runtime template, CPU per GPU,
RAM per GPU and total encrypted SSD. The standard package is shown separately
from the capacity-balanced package available for high-occupancy allocations,
and the backend quote supplies the exact combined hourly rate. Rig 1 mixed
RTX 4080 / RTX 4080 SUPER allocations display the exact per-GPU rate
breakdown. No frontend component calculates a price or trusts a browser
capacity claim; the scheduler revalidates the selected UUIDs and resources in
the reservation transaction.

Maximum GPU counts are discovered from the live fleet instead of a fixed
six-GPU or twenty-GPU list. The current production matrix is 1–4 on Rig 1
(including mixed models), 1–5 on Rig 2, 1–6 on Rig 3 and 1–5 on Rig 4.
