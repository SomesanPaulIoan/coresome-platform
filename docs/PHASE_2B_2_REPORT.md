# Coresome.ai Phase 2B.2 Final Report

Date: 2026-12-18 UTC

## Executive result

Phase 2B.2 is complete for the internal, approved-account product. The
commercial catalog no longer points to Phase 1 images. Ubuntu + CUDA,
PyTorch + CUDA, JupyterLab and vLLM now use signed, SBOM-attested,
vulnerability-gated Phase 2B.2 images that were distributed to and
live-qualified on all four production rigs.

The final browser customer journey passed on a two-RTX-5080 Site D deployment:
Site D PyTorch became selectable at two GPUs, five-GPU PyTorch failed closed
with a clear topology/count reason, immediate Python/pip/venv/library checks
passed, Qwen2.5-7B ran in BF16 across both GPUs, pricing matched
$0.5425/hour, telemetry was entitlement-relative, Stop/Start and Restart
preserved files, environments, model cache and SSH identity, and termination
removed the deployment.

This is not a public-launch declaration. Shared-kernel native Docker, GPU
sanitization, independent security review, supply-chain ACLs, PostgreSQL/HA,
real payments, browser ingress and external paging remain launch blockers.

## Commits and deployed state

Implementation commits in this closure:

- `c7e9b16` — build hardened developer images and publication vulnerability
  gate;
- `44a5309` — enforce signed image qualification contracts;
- `c43ad32` — remediate vLLM runtime dependencies;
- `63b5e2e` — extend signed-image verification timeout;
- `b3b6faf` — harden live qualification cleanup/restoration checks;
- `b600a1f` — retain the qualified NCCL stack with PyTorch 2.10;
- `1e246cf` — serialize signed image publication scans;
- `09c8b0b` — enforce NUMA-safe template qualification;
- `3a55743` — validate interrupted model download recovery;
- `153db4a` — expand live NUMA and Jupyter qualification;
- `8229975` — separate vLLM cold-start and warmed inference;
- `ac15213` — keep Transformers loading image-local;
- `32f35cd` — promote the signed Phase 2B.2 commercial catalog.

The final documentation commit is the commit containing this report.

Deployed state:

- VPS control plane: `/opt/coresome/releases/phase2b2-32f35cd`;
- VPS commercial service:
  `/opt/coresome-commercial/releases/phase2b2-32f35cd`;
- all four agents: `0.2.14`;
- commercial catalog: `phase2b2` signed images;
- fleet after all tests: 4/4 hosts online, 20/20 GPUs mining, zero active
  instances, zero GPU claims and no active allocation ports.

The VPS release installer snapshotted both SQLite databases before each
deployment, verified health, and confirmed the non-Coresome Docker container
identity set was unchanged. `zecelaexamene.ro` remained HTTP 200.

## Infrastructure access restoration

Direct rig SSH was initially attempted as `root`. The documented working
configuration uses the rig-specific system users:

- Rig 1: `paul-ioan-somesan-rig-ai-1@100.121.132.6`;
- Rig 2: local workstation with `sudo`;
- Rig 3: `paul-ioan-somesan-rig-ai-3@100.123.210.104`;
- Rig 4: `paul-ioan-somesan-rig-ai-4@100.80.13.40`;
- audit identity: `~/.ssh/pcg-rig-audit-ed25519`;
- VPS identity: `~/.ssh/pcg-hostinger-edge-ed25519`.

No credential was regenerated, no SSH trust was bypassed and StrictHostKeyChecking remained enabled.

## Supply-chain publication

The private registry remained TLS/authentication protected with tag deletion
disabled. Every final image was:

1. scanned for HIGH/CRITICAL findings;
2. blocked on every fixable or non-header finding;
3. pushed by immutable digest;
4. signed with the Coresome local Cosign key;
5. attested with an SPDX JSON SBOM;
6. verified again at publication and again by each agent before deployment.

| Image | Signed registry manifest | Docker list size |
|---|---|---:|
| Ubuntu + CUDA | `phase2b2/cuda-ubuntu@sha256:460aa13f0c7a0d0f45b5dcfc16f60cea8f2a41e626ec94d743a3f01c522a1e66` | 15.8 GB |
| PyTorch + CUDA | `phase2b2/pytorch-cuda@sha256:7da3a5426adccea0607f0b8f360e066cab44aa18cfc7b25047b64cd3ba46fd70` | 29.3 GB |
| JupyterLab | `phase2b2/jupyterlab@sha256:5c672f53c5b5a4acdd575f0d4ec640cd7c9203e53f1df4fafc19d65a61b1488d` | 29.3 GB |
| vLLM | `phase2b2/vllm-cuda@sha256:344e2e2e7f68c13c34ca6639b94a60eb5c17053afa2365ef0e202916ee9d1929` | 37.1 GB |

All four scans had 586 HIGH/CRITICAL raw findings mapped exclusively to
unfixed kernel advisories on Ubuntu's `linux-libc-dev` package. The
checked-in content policy proved that the package contained only 1,043 header
and documentation files, no executable/ELF content and no kernel/module
artifact. The raw scan and assessment remain beside each signed artifact.
All fixable and application findings blocked publication.

The first rebuilt vLLM candidate was correctly blocked on six fixable Python
findings and an embedded pip SBOM false-positive problem. The final image
upgraded `dnspython`, aligned NCCL with PyTorch's requirement, removed two
unused inconsistent OpenTelemetry beta distributions, and returned pip to the
reviewed `25.1.1` release. The final policy result was zero blocked findings
and `pip check` passed.

Publication jobs now take a shared lock and allow a 20-minute scan timeout;
concurrent scanner-cache contention can no longer misclassify a valid image.

## Image distribution

Cold pull measurements through the private Tailscale registry:

| Image | Rig 1 | Rig 2 | Rig 3 | Rig 4 |
|---|---:|---:|---:|---:|
| Ubuntu | 377.4 s | source/cached | 87.0 s | 355.0 s |
| PyTorch | 424.2 s | source/cached | 365.0 s | 366.3 s |
| JupyterLab | 26.0 s | source/cached | 19.2 s | 19.9 s |
| vLLM | 660.9 s | source/cached | 822.4 s | 832.5 s |

Jupyter reused local layers already present from PyTorch. The old Phase 1
images remain on the rigs and in the registry for rollback.

## Qualification mechanism and root causes

The owner's Site D failure was a qualification-scope bug, not GPU
incompatibility. The old frontend inferred RTX 5080 support from Rig 3 and
allowed PyTorch before checking the exact Site D host. The final evaluator
matches:

- physical host;
- exact GPU model and count;
- shared-PCIe and shared-IOMMU allowances;
- required same-NUMA placement;
- current host state and guaranteed CPU/RAM/SSD capacity;
- driver range;
- CUDA and template version;
- signed registry manifest digest;
- per-host resolved Docker image ID;
- signature and SBOM requirements.

The catalog, compatibility API, quote service, deploy transaction, scheduler
and agent use the same rule set. Stale selection/quote changes require
reconfirmation, and the UI disables unavailable templates with a concrete
reason.

### Registry digest versus local image ID

Rigs 1–2 use Docker's containerd image store and report the manifest/index
digest as `.Id`; Rigs 3–4 use classic overlay2 and report the image config
digest. The contract now carries both:

- one fleet-wide signed registry manifest digest;
- one measured host-local `.Id` per qualification scope.

The agent verifies the signature and SBOM against the registry manifest, pulls
by that exact digest and then verifies the resolved local ID and container
image.

### NUMA/NCCL finding

PyTorch `2.11.0` with NCCL `2.28.9` failed on Rig 3's cross-NUMA RTX 5080
pair. Investigation showed NVIDIA RM allocation failure and a `libcuda` crash
during `all_reduce`; the legacy PyTorch `2.9.1` image reproduced the same
failure on the same cross-NUMA pair. PyTorch `2.10.0` was selected because it
retains the security fix while returning to NCCL `2.27.5`.

Same-NUMA RTX 5080 sets pass:

- Rig 3: 2 and 3 GPUs on NUMA 2, including the shared-IOMMU pair;
- Rig 4: the NUMA 2 pair;
- Rigs 1 and 2: maximum qualified package counts.

The catalog therefore enforces `require_same_numa=1` for PyTorch, Jupyter and
vLLM on Rigs 3 and 4. Cross-NUMA and oversized requests are rejected in the
UI, quote path, scheduler and agent. Full details are in
`docs/TEMPLATE_QUALIFICATION_MATRIX.md`.

## Live qualification results

The final run executed 48 controlled allocations through the real control API:

- 14 Ubuntu cases;
- 13 final PyTorch cases;
- 12 JupyterLab cases;
- 9 vLLM cases.

Each case verified exact GPU count/model/driver/UUID allocation, required
software behavior, then termination. Direct host inspection confirmed selected
miners stopped, unrelated mining-container IDs remained byte-for-byte
unchanged, and 320 W power limits were unchanged. After termination, the
selected GPU returned to mining with a new container ID while unrelated IDs
remained unchanged.

Results by template:

- Ubuntu: Python/pip/ensurepip, direct `python -m venv`, workspace package
  install, required CLI tools, CUDA memcpy and single/dual/maximum allocations
  passed on every marketed GPU family.
- PyTorch `2.10.0`: all required imports, exact versions, `pip check`,
  workspace `--system-site-packages` venv, additional package install,
  FP16/BF16 matrix multiplication and NCCL passed. Maximum qualified counts:
  Rig 1 1×4080 or 3×4080 SUPER, Rig 2 4×4090, Rig 3 3×5080 same-NUMA, Rig 4
  2×5080 same-NUMA.
- JupyterLab: notebook execution, Jupyter/library imports, `pip check` and
  multi-GPU NCCL passed on the same scopes.
- vLLM: actual Qwen inference, HTTP 401 rejection without the API key,
  loopback-only binding and NCCL TP2 passed for RTX 4080, 4080 SUPER, 4090
  and 5080.

Detailed arithmetic, NCCL, memory, inference and image-transfer numbers are in
`docs/GPU_BENCHMARKS.md`.

## Developer environment and model workloads

The final PyTorch image provides immediately:

```text
python --version        Python 3.12.3
python3 --version       Python 3.12.3
pip --version           pip 25.1.1
python -m pip check     No broken requirements found.
torch                   2.10.0+cu128
torchvision             0.25.0+cu128
torchaudio              2.10.0+cu128
transformers            5.27.1
accelerate              1.16.0
numpy                   2.5.5
```

The full installed package catalog is in `docs/AI_LIBRARY_CATALOG.md`. A
workspace virtual environment using `--system-site-packages` inherited the
CUDA stack and successfully installed and imported `cowsay==6.1`.

Runtime `USE_HUB_KERNELS=NO` keeps Transformers on the reviewed image
implementations; it cannot be overridden by customer environment variables.

### Qwen2.5-7B-Instruct

On two same-NUMA Rig 4 RTX 5080 GPUs in a fresh workspace:

- model revision:
  `a09a35458c702b33eeacc393d103063234e8bc28`;
- 15,242,807,270 bytes (14.20 GiB) downloaded in 122.28 s at 118.88 MiB/s;
- BF16 allocated 7,271.94 MiB on GPU 0 and 7,271.95 MiB on GPU 1;
- 45 generated tokens in 2.305 s, 19.52 tokens/s, 0.690 s time to first
  token.

An interrupted Qwen2.5-0.5B download left 23,013,855 bytes in the workspace
cache and resumed to 10 verified files totaling 999,604,126 bytes in 10.796 s.
HTTPS verification stayed enabled and no token was required.

Storage enforcement was tested live on a 20 GiB encrypted workspace: the
mounted ext4 filesystem exposed 20,940,668,928 bytes total (about 19.50 GiB
after filesystem metadata), and a 21 GiB `fallocate` failed with
`No space left on device`. Termination removed the LUKS mapping, host key and
workspace.

### vLLM

The final vLLM image passed single-GPU and TP2/NCCL serving on all four GPU
families:

- authenticated `/v1/chat/completions` returned generated tokens;
- unauthenticated requests returned HTTP 401;
- warmed throughput was approximately 71–73 tokens/s single-GPU and
  53.6–58.1 tokens/s TP2 for Qwen2.5-0.5B-Instruct;
- RTX 5080 incurs one-time kernel compilation of about 42 seconds on its
  first request; warmed throughput is normal.

Quantized serving remains unqualified and is not advertised.

## Pricing

The authoritative backend quote remained unchanged:

- 2 × RTX 5080 at $0.27/GPU-hour = $0.54/hour;
- included package: 16 vCPU, 32 GiB RAM, 40 GiB SSD;
- 60 GiB additional SSD at $0.03/GiB-month = $1.80/720-hour month;
- total: $0.5425/hour;
- per minute: $0.00904167;
- per 24 hours: $13.02;
- continuous 720-hour equivalent: $390.60.

The browser journey asserted every value through the commercial pricing API.
Stop retains resources and simulated charges; provisioning before `READY` and
post-termination time are not billed. Real money remains disabled.

## Browser customer journey

`web/e2e/phase2b2-journey.mjs` passed against the live commercial service.
The journey verified:

- Site D five-GPU PyTorch disabled with the exact-scope reason;
- Site D two-GPU PyTorch enabled with `phase2b2`;
- exact price/resource quote;
- real provisioning, dashboard host-key fingerprint equal to `ssh-keyscan`;
- immediate `python`, `python3`, pip, `pip check`, required imports and exact
  versions;
- a workspace venv installing and importing an additional package;
- interactive SSH and non-interactive commands;
- SCP and SFTP checksum round trips;
- two-GPU active telemetry and entitlement-relative CPU percentage;
- Qwen2.5-7B BF16 inference using both GPUs;
- SSH host-key and workspace/venv/model-cache persistence across Stop/Start
  and Restart;
- explicit destructive confirmation and termination.

Observed browser metrics:

- CPU: two busy cores on 16 vCPU reported 12.500625%;
- RAM/SSD limits: 32,768 MiB and 100 GiB;
- active GPUs: 100% / 97%, 448 / 713 MiB VRAM, 320.00 / 319.77 W,
  64 / 69 °C;
- Qwen: 24 tokens, BF16, 15.26 tokens/s, about 7.27 GiB allocated per GPU;
- host key:
  `SHA256:z1FkIdsOaCtFHYf1X8viuucUaDXTcre9h6bk+7tWG5s`.

The idle sample on this run reported 0% driver utilization and low power.
Earlier Phase 2B.2 sampling observed the known contradictory 100% idle value;
the agent continues to mark contradictory readings unavailable rather than
rewriting them.

## Automated validation

- `python3 -m unittest discover -v`: 92 tests passed;
- strict TypeScript (`tsc -b`) and Vite production build passed;
- browser journey passed as described above;
- image publication policy, signed contract, scheduler, agent, pricing,
  lifecycle, concurrency, model-cache, NUMA and vulnerability-policy
  regression tests are included.

## Remaining limitations and launch blockers

- Native shared-kernel Docker remains a trusted-internal security boundary;
  it is not a hostile multi-tenant launch platform.
- NVIDIA hardware sanitization/reset remains unqualified on production mining
  hardware.
- Independent security review, explicit owner risk acceptance, PostgreSQL/HA,
  real payment/tax/refund reconciliation and external paging remain required.
- Jupyter has no browser ingress; it remains loopback-only with SSH forwarding
  disabled.
- The shared public model-cache design remains unimplemented on hosts; no
  large shared cache was downloaded.
- Quantized vLLM serving and vLLM TP above two GPUs are not qualified.
- Cross-NUMA RTX 5080 PyTorch/Jupyter/vLLM is not qualified and is rejected.
- Certificate-signed SSH host identities remain a future design; customers
  continue to verify dashboard fingerprints.
