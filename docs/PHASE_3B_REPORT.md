# Coresome.ai Phase 3B Report

Date: 2026-12-19 UTC

## Result

Phase 3B extends the Phase 3A customer workspace with Coresome Apps while
keeping the existing visual identity, scheduler, ownership model, billing
authority and hardened workload runtime. The final public catalog exposes
seven deployable entries: ComfyUI Image, ComfyUI Video, Ollama, PyTorch +
CUDA, JupyterLab, Ubuntu + CUDA and vLLM.

ComfyUI Image, ComfyUI Video and Ollama were deployed and exercised on all
five qualified host/GPU scopes. The final ComfyUI Image and Video workflows
were also accepted end to end through public HTTPS on production, including
drag-and-drop upload, resumable multi-file transfer, image and video preview,
direct browser download, streamed ZIP download, File Manager visibility,
telemetry and complete cleanup.

The release adds no third-party GPU providers, commissions, payouts, NAS,
shared customer storage, real payments or unrestricted registration.

The sanitized machine-readable evidence is in
[phase3b-live-summary.json](evidence/phase3b-live-summary.json).

## Production release

| Component | Release |
| --- | --- |
| Control plane | `phase3b-20af297` |
| Commercial service and Python API | `phase3b-e02bd5b` |
| Browser gateway | `phase3b-cbafd68` |
| Host agents | `0.2.23` on all four rigs |
| Public website | `https://31.97.46.227:8443` |

The control plane, commercial service and gateway were rolled out with
consistent SQLite backups before mutation:

- `/var/backups/coresome-control/phase3b-20af297-before.db`;
- `/var/backups/coresome-commercial/phase3b-cbafd68-before.db`;
- `/var/backups/coresome-commercial/phase3b-e02bd5b-before.db`;
- `/var/backups/coresome-phase3b-cbafd68.w56y7D/`.

Final migrations are control `012_workspace_application_access`, commercial
`012_phase3b_qualified_catalog` and gateway `002_application_workspace`.
All three databases returned `ok` from `PRAGMA integrity_check`.

## Customer experience

The homepage keeps the existing hero illustration, logo, typography and
blue/black/white identity. Its old notebook configurator is replaced by the
application discovery section **Your favorite AI tools. Ready to run.**,
backed by qualified catalog records rather than static promises.

The dedicated **Apps** page groups deployable records by use case. Each card
shows the application, qualified GPU scopes, starting simulated price and
source license where known. The application-first wizard selects a compatible
GPU recommendation, model or workflow, encrypted SSD capacity and authoritative
quote before using the existing idempotent deployment API. The GPU-first
wizard remains available.

The authenticated instance page exposes context-aware actions such as **Open
ComfyUI** and **Open Ollama**. Application-level health must pass before an
action is enabled. Opening or reconnecting opens only a deployment-scoped
browser grant; it creates no additional GPU reservation, storage claim or
price record.

The existing customer shell, Overview, Instances, GPU Cloud, billing,
security, SSH keys and support experiences from Phase 3A remain unchanged in
concept and are documented in [PHASE_3A_REPORT.md](PHASE_3A_REPORT.md) and
[CUSTOMER_EXPERIENCE.md](CUSTOMER_EXPERIENCE.md).

## Qualified applications

### ComfyUI Image Generation

`comfyui-image` runs the signed ComfyUI image on one RTX 4080, RTX 4080 SUPER,
RTX 4090 or RTX 5080. The guided profile supports:

- Stable Diffusion 1.5 text-to-image at bounded dimensions and steps;
- image-to-image with a customer-selected source image and dimensions;
- Lanczos 2x upscaling without requiring a diffusion checkpoint download;
- direct image preview, one-click download and multi-file ZIP download;
- dedicated Inputs and Outputs views shared with File Manager.

The checkpoint is pinned to repository revision
`451f4fe16113bff5a5d2269ed5ad43b0592e9a14`, exact size 4,265,146,304 bytes and
SHA-256 `6ce0161689b3853acaa03779ec93eafe75a02f4ced659bee03f50797806fa2fa`.

### ComfyUI Video Generation

`comfyui-video` uses the same signed ComfyUI image with a separate allowlisted
Wan 2.1 T2V 1.3B profile. The qualified workflow is bounded to 240–832 ×
240–480, 9/17/25/33 frames and 4–40 steps so it fits the smallest qualified
16 GiB GPU. The three model files total 9,828,025,775 bytes and are pinned by
revision, exact length and SHA-256.

All five one-GPU scopes generated a valid WebM clip, exposed a playable
preview and passed direct and ZIP download. The workflow does not advertise
Wan 14B, long-form video, combined multi-GPU memory or cross-NUMA execution.

### Ollama

`ollama` runs Ollama `v0.40.24` on container loopback using the signed Ubuntu +
CUDA base. The guided browser and API catalog permits only `qwen2.5:0.5b`
(397,827,427 bytes). All five GPU scopes confirmed the model on disk,
`100% GPU` in `ollama ps`, a real generated response and termination cleanup.
The normal Ollama CLI remains usable in the isolated terminal, while other
manually managed models are not presented as qualified catalog options.

Open WebUI remains disabled. Its upstream reverse-proxy requirements call for
the application at the root of a dedicated hostname without base-path mode.
Adding another public origin would change the reviewed DNS/TLS/cookie boundary.

### Existing templates

The final live regression on RTX 4090 confirmed Ubuntu + CUDA, PyTorch + CUDA,
JupyterLab and vLLM reach `READY`, expose one expected GPU and terminate
cleanly. Their existing qualification, topology limits and signed-image
contracts are unchanged.

TensorFlow, Whisper, code-server, Kohya_ss and LLaMA-Factory remain disabled
candidates until immutable signed images and measured host, GPU, model and
resource qualification exist.

## Measured qualification results

The following numbers are bounded acceptance runs, not marketing benchmarks.
Model download time varies with Internet transit; small Ollama response lengths
and cold model loads are not comparable throughput claims.

### ComfyUI Image

Each run downloaded and SHA-256 verified SD 1.5, generated a 256 × 256 image,
created a 512 × 512 image-to-image result and produced a 512 × 512 upscale.
One GPU process was observed in every container.

| GPU scope | Model download | Text-to-image | Process VRAM | Included resources |
| --- | ---: | ---: | ---: | --- |
| RTX 4080 | 275.7 s | 6.4 s | 352 MiB | 8 vCPU, 16 GiB RAM, 20 GiB SSD |
| RTX 4080 SUPER | 62.0 s | 6.4 s | 366 MiB | 8 vCPU, 16 GiB RAM, 20 GiB SSD |
| RTX 4090 | 57.0 s | 9.8 s | 526 MiB | 8 vCPU, 24 GiB RAM, 20 GiB SSD |
| RTX 5080, Rig 3 | 92.2 s | 9.5 s | 426 MiB | 8 vCPU, 16 GiB RAM, 20 GiB SSD |
| RTX 5080, Rig 4 | 43.9 s | 8.5 s | 434 MiB | 8 vCPU, 16 GiB RAM, 20 GiB SSD |

The RTX 4080 run also verified that the installed model and encrypted
workspace survived Stop/Start.

### ComfyUI Video

Each run generated a 320 × 256, 9-frame, 4-step WebM. The 4090 run used 20 GiB
additional SSD in addition to the 20 GiB included package.

| GPU scope | Model download | Generation | In-container GPU process VRAM |
| --- | ---: | ---: | ---: |
| RTX 4080 | 192.8 s | 13.4 s | 9,764 MiB |
| RTX 4080 SUPER | 134.4 s | 13.4 s | 9,778 MiB |
| RTX 4090 | 105.3 s | 12.9 s | 9,938 MiB |
| RTX 5080, Rig 3 | 218.4 s | 19.4 s | 9,868 MiB |
| RTX 5080, Rig 4 | 109.3 s | 18.4 s | 9,876 MiB |

The RTX 4090 video run with 1 GPU, 8 vCPU, 24 GiB RAM and 40 GiB total SSD
quoted `$0.35083333/hour`, `$0.00584722/minute`, `$8.42/24 hours` at the
configured rate and `$252.60` for a continuous 720-hour month.

### Ollama

Every run installed `qwen2.5:0.5b`, showed `100% GPU` in `ollama ps` and
returned a generated text response. Small prompts ranged from 35 to 78 output
tokens.

| GPU scope | Model download | Model load | Observed inference flow | Output | Process VRAM |
| --- | ---: | ---: | ---: | --- | ---: |
| RTX 4080 | 10.7 s | 39.299 s | 96.9 s | 38 tokens, 4.14 tok/s | 730 MiB |
| RTX 4080 SUPER | 10.7 s | 39.344 s | 96.4 s | 64 tokens, 7.00 tok/s | 744 MiB |
| RTX 4090 | 8.7 s | 42.894 s | 102.4 s | 42 tokens, 4.55 tok/s | 1,326 MiB |
| RTX 5080, Rig 3 | 8.7 s | 45.186 s | 117.0 s | 35 tokens, 3.98 tok/s | 756 MiB |
| RTX 5080, Rig 4 | 8.7 s | 44.993 s | 116.5 s | 78 tokens, 8.78 tok/s | 758 MiB |

## Creative browser file transfers

The gateway static application client and fixed workspace bridge provide a
browser-only transfer flow for non-technical customers:

- drag-and-drop and a standard multi-file picker;
- up to three simultaneous uploads per browser;
- bounded 4 MiB chunks, confirmed server offsets, measured speed and visible
  per-file progress;
- cancel, retry and resume without restarting a confirmed partial upload;
- encrypted workspace usage, free capacity and quota display;
- image thumbnails, native WebM previews and **Use in workflow** for Inputs;
- one-click streamed downloads and multi-file server-streamed ZIP archives;
- ZIP tokens bound to the browser session, single-use and expiring after two
  minutes;
- active streams recheck authorization every two seconds and close on logout,
  suspension, Stop, Restart, failed health or Termination.

Inputs and Outputs are allowlisted only under `/ComfyUI/input` and
`/ComfyUI/output`. Generated files remain under `/workspace/ComfyUI/output`
and are therefore visible in the normal File Manager. Files are never staged
on the control-plane VPS, and gateway downloads stream bounded 64 KiB output
chunks rather than loading complete files or ZIP archives into memory.

Production acceptance on RTX 4090 verified:

- ComfyUI Image: `55.5 s` model download, `8.7 s` bounded generation,
  326,389-byte direct upscale download, 677,010-byte two-file ZIP, matching
  SHA-256 checksums, ZIP extraction/CRC, image thumbnail, drag-and-drop and
  forced interrupted-upload resume;
- ComfyUI Video: `118.4 s` model download, `11.9 s` generation,
  27,570-byte direct WebM download, 27,736-byte ZIP, matching checksums,
  native preview, drag-and-drop and interrupted-upload resume;
- both production runs showed identical files in File Manager, removed
  temporary test inputs, revoked access after termination and left zero
  customer containers.

## Security, lifecycle and isolation

Applications remain loopback-only inside the existing hardened container.
The browser reaches only the fixed gateway origin and deployment path. The
application bridge removes gateway cookies and internal headers, accepts no
arbitrary destination, command, host path or model URL, and enforces the
deployment's expected application kind.

ComfyUI custom, partner and external API nodes are disabled. Model downloads
accept only pinned repository revisions, sizes and hashes; interrupted ranges
resume only from a confirmed offset. Third-party plugin installation is not
exposed. Ollama binds to `127.0.0.1:11434` and the fixed application API binds
to `127.0.0.1:8899`; neither is published on a rig interface.

A two-account production test deployed image and Ollama workloads
concurrently. Cross-account application, file, grant and instance requests
returned 404 or were denied by the browser origin. A same-GPU race produced
one `202`, one `409`, and the duplicate idempotency request returned the same
deployment. Both accounts terminated cleanly with zero remaining containers.

## Supply chain and licensing

Both application images were built on immutable signed bases, scanned, signed
with the Coresome registry key, and attested with SPDX SBOMs before
distribution to all four rigs.

- ComfyUI: registry
  `100.106.202.56:9500/phase3b/comfyui@sha256:f299db4b504433b4ebb4d4a703f6b251b561d5afb7402fb00bfde477738ec792`;
  ComfyUI source commit `3345662d7ab15b79fad722a618152b8d3d4dc7a7`.
- Ollama: registry
  `100.106.202.56:9500/phase3b/ollama@sha256:2146e395126c088b8be21a8522828ec3c21a31cd737b7bc4e5d38e27ef55b8fc`;
  Ollama `v0.40.24`.

The raw vulnerability scans and checked-in assessment policy were preserved
with the signed artifacts. The ComfyUI assessment classified 638 raw
HIGH/CRITICAL records as the known header-only `linux-libc-dev` package after
verifying that the final image contained no executable, kernel image or
kernel module from that package. No blocked finding remained. Signature,
SBOM and manifest-digest verification passed before catalog activation.

ComfyUI upstream source is GPL-3.0. Internal qualification and private image
operation do not resolve obligations that may apply to external commercial
distribution; legal review remains required before unrestricted public
launch. Stable Diffusion 1.5 is CreativeML OpenRAIL-M, Wan 2.1 is Apache-2.0,
Ollama is MIT and the qualified Qwen 2.5 0.5B model is Apache-2.0 according to
its model-family distribution notes. Model-specific acceptable-use terms
remain applicable.

## Automated verification

- `python3 -m unittest discover -v`: **149 tests passed**.
- `npm run build`: strict TypeScript and both commercial and workspace Vite
  production builds passed.
- `npm run test:phase3a-ui`: 9 routes, 3 viewport widths and both themes passed
  with no horizontal document overflow.
- `node --check gateway/static/application.js` and the screenshot automation
  passed syntax validation.

The suite covers application authorization, loopback bridge restrictions,
model manifest pinning, ComfyUI workflow bounds, Ollama allowlists, streaming
ZIP integrity, resumable uploads, path confinement, CSRF cookie isolation,
revocation, support ownership, billing regression, scheduler concurrency and
mining recovery invariants.

## Production and fleet verification

| Check | Final measured state |
| --- | --- |
| Control, commercial and gateway services | active |
| Host agents | 4 online, version `0.2.23` |
| Physical GPUs | 20 total; 19 commercially qualified, 1 hardware-qualified false and still mining |
| Mining | 20/20 independent containers, all GPU power limits 320 W |
| Customer containers | 0 |
| GPU claims and allocation ports | 0 and 0 |
| Active allocations, deployments or browser sessions | 0 |
| Public catalog | 7 deployable apps; 5 GPU offers totaling 17 advertised GPUs |
| Physical locations | Bistrița and Năsăud, Romania |

All control-plane allocations are `RELEASED`; all workspace and gateway
sessions are revoked. The two physical locations still map to four separate
host identities, which remain authoritative to the scheduler. Nineteen GPUs
are commercially qualified; 17 are advertised after reserving the required
standard-package capacity margin. The quarantined GPU remains excluded while
its own miner continues independently.

The unrelated `zle-prod` containers retained their exact identities:

- `27f3c9f251b1 zle-prod-app-1`;
- `66e392389e1f zle-prod-caddy-1`;
- `d9ae6154d8f2 zle-prod-postgres-1`.

`https://zecelaexamene.ro/` returned HTTP 200 after every production step. No
Docker prune, daemon restart, driver or kernel change, rig reboot, shared
reverse-proxy rewrite or unrelated service restart was performed.

## Public HTTPS

An ordinary external connection from Rig 2 verified the production endpoint
with certificate validation enabled:

- OpenSSL verification result `0 (ok)` for the Let's Encrypt YE1 chain;
- certificate SAN is critical `IP Address:31.97.46.227`;
- validity is 2026-12-18 18:30:45 UTC through 2026-12-25 10:30:44 UTC;
- `https://31.97.46.227:8443/` and the bundled File Manager WebP returned
  HTTP 200;
- `coresome-public-monitor.service` completed with `Result=success`, and its
  latest check reported both Coresome HTTPS endpoints and
  `zecelaexamene.ro` healthy.

The previously reported cloud-browser `ERR_CERT_COMMON_NAME_INVALID` was not
reproduced from the ordinary WAN route. The evidence limits any remaining
uncertainty to that browser or its outbound proxy/SNI path. No shared Caddy,
DNS, certificate or `zle-prod` configuration was changed.

## Screenshots

The repository contains 50 WebP captures under
[screenshots/phase3b](../screenshots/phase3b), produced from the public
production release and isolated approved test accounts:

- [Homepage light](../screenshots/phase3b/homepage-light-1440.webp),
  [dark](../screenshots/phase3b/homepage-dark-1440.webp),
  [mobile light](../screenshots/phase3b/homepage-mobile-light-390.webp) and
  [mobile dark](../screenshots/phase3b/homepage-mobile-dark-390.webp);
- [Apps catalog light](../screenshots/phase3b/apps-catalog-light-1440.webp),
  [dark](../screenshots/phase3b/apps-catalog-dark-1440.webp),
  [mobile light](../screenshots/phase3b/apps-catalog-mobile-light-390.webp)
  and [mobile dark](../screenshots/phase3b/apps-catalog-mobile-dark-390.webp);
- application-first deployment on GPU, model, storage and review steps;
- [dashboard overview](../screenshots/phase3b/dashboard-overview-light-1440.webp),
  [instances](../screenshots/phase3b/instances-light-1440.webp),
  [GPU Cloud](../screenshots/phase3b/gpu-cloud-light-1440.webp),
  [billing](../screenshots/phase3b/billing-light-1440.webp),
  [security activity](../screenshots/phase3b/security-light-1440.webp),
  [SSH keys](../screenshots/phase3b/ssh-keys-light-1440.webp),
  [support list](../screenshots/phase3b/support-list-light-1440.webp) and
  [support conversation](../screenshots/phase3b/support-conversation-light-1440.webp);
- live ComfyUI Image generation in light, dark and mobile layouts;
- live ComfyUI Video generation and output preview;
- [ComfyUI Inputs light](../screenshots/phase3b/comfyui-image-inputs-light-1440.webp),
  [ComfyUI Inputs dark](../screenshots/phase3b/comfyui-image-inputs-dark-1440.webp),
  [ComfyUI Outputs light](../screenshots/phase3b/comfyui-image-outputs-light-1440.webp)
  and [ComfyUI Outputs dark](../screenshots/phase3b/comfyui-image-outputs-dark-1440.webp);
- live Ollama inference in light, dark and mobile layouts.

The homepage capture was repeated after forcing eager image load/decode; the
actual File Manager workspace proof is visible in the committed final image.

## Remaining limitations

Phase 3A and 3B do not close the production launch blockers: shared-kernel
NVIDIA trust boundary, GPU reset/sanitization, independent security review,
PostgreSQL/HA, a separated public bulk-transfer data gateway, external
paging, completed registry ACL work and real payment/tax/reconciliation
implementation. Real payments, general public registration, public
conventional SSH and unrestricted commercial onboarding remain disabled.

Open WebUI and the additional candidate applications remain disabled with
their documented blockers. ComfyUI GPL-3.0 external distribution obligations
require legal review. Browser uploads and downloads are streamed and bounded,
but the one-vCPU control-plane VPS is not accepted as the permanent public
bulk-data scale endpoint.
