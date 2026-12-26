# Phase 20.2 final hardening

## Rezumat executiv

Invitațiile Founding Beta se folosesc o singură dată, în timpul înregistrării. Formularul din Usage & Billing a fost eliminat, iar API-ul vechi respinge cererile de revendicare. Aprobarea automată, creditul promoțional de $10 și istoricul financiar au fost păstrate.

Schedulerul rezervă acum spațiul pentru importurile de modele împreună cu spațiul pentru instanțe. Pe Rig 4, importul automat și verificarea celor 12,45 GB pentru FLUX.2 au durat 309,6 secunde de la rezervare. Rezervarea a fost eliberată după confirmarea agentului și verificarea spațiului disponibil. La verificarea ulterioară, 87,2% din filesystem era disponibil.

## Implemented and live

### Founding Beta registration

- Removed the duplicate billing form and obsolete admission guidance. Signed-in navigation to registration returns to the dashboard. The legacy promotion redemption route returns HTTP 410, and a valid signed-in registration request returns 409. Anonymous invited registration keeps its original atomic invitation, approval and grant transaction. [Browser fixture](evidence/phase20-2/invitation-browser-fixture.json) · [Deployment and historical record checks](evidence/phase20-2/invitation-deployment.json)
- The promotion ledger, expiry semantics, administrator invitation management and historical grants remain available. Neither production financial activity nor an artificial balance was needed for browser acceptance. [Validation](evidence/phase20-2/invitation-validation.json)

### Scheduler-coordinated model cache

The PostgreSQL reservation and the associated agent command are created in the same serialized admission transaction that protects workspace storage. The reservation binds the exact host filesystem, artifact identity, upstream revision, canonical manifest hash, artifact bytes and staging overhead. The controller deduplicates identical requests and admits one writer per host. The agent validates checksums, publishes verified files by rename and exposes the immutable revision to a workload in a read-only mount. A claimed import stays fenced through retries and process failure. Completion releases the reservation only after a fresh sample of the same workspace filesystem. [Architecture and operations](MODEL_CACHE_OPERATIONS.md) · [Controller rollout](evidence/phase20-2/cache-control-deployment.json)

| Storage measurement | Result |
| --- | ---: |
| Rig 4 FLUX.2 artifact bytes | 12,451,817,860 |
| Import reservation, including staging overhead | 12,518,926,724 bytes |
| Reservation to successful worker verification | 309.585 s |
| Reservation to confirmed release | 315.246 s |
| Rig 4 filesystem available after import | 1,755,180,335,104 of 2,013,991,550,976 bytes |
| Disposable ext4 lowest free space | 22,212,608 bytes |
| Disposable ext4 required 20% reserve | 21,167,309 bytes |

The real import retried its command delivery once and produced a single completed reservation. The disposable acceptance ran on all four hosts with an interrupted HTTP fixture, resumed at the exact recorded offset, verified SHA-256, and rejected eviction of a referenced artifact. It used a private 112 MiB ext4 loop image per host. Directory publication, reservation release and available-space accounting were verified independently. [Rig 4 production import](evidence/phase20-2/cache-rig4-import.json) · [Per-host disposable filesystems](evidence/phase20-2/cache-pressure-all-hosts.json)

Agent `0.4.17` is deployed on all four hosts. Each controlled upgrade preserved the host's running miner container IDs, configured 320 W power limits, existing ready cache revisions and the 20% SSD reserve. After the Rig 4 canary, all 20 miners had an accepted share in their current session. No new NVIDIA Xid, orphan claim or open test billing interval appeared in that check. [Rig 1](evidence/phase20-2/cache-agent-rig1.json) · [Rig 2](evidence/phase20-2/cache-agent-rig2.json) · [Rig 3](evidence/phase20-2/cache-agent-rig3.json) · [Rig 4](evidence/phase20-2/cache-agent-rig4.json) · [Canary cleanup](evidence/phase20-2/cleanup.json)

The canary then deployed the cached FLUX.2 revision under its exact Rig 4 allocation of one RTX 5080, 8 vCPU, 16 GiB RAM and 233 GiB SSD. Readiness from deployment took 77.69 s with the cache already present. The first 1024 × 1024 four-step job completed in 5.52 s. The same process completed a second four-step job with a new seed in 2.51 s. The first time includes any lazy weight initialization during the request. Peak sampled GPU memory was 14,844 MiB, peak container memory was 2,269,343,744 bytes, and five output files survived Stop/Start. The customer container could not open the shared weights for writing and copied zero model bytes into its workspace. The text encoder and VAE reported CPU offload devices, with no measured offloaded weight byte count. This scope remains internal evidence. [Physical acceptance](evidence/phase20-2/rig4-flux-cache-generation.json) · [Generated image preview](evidence/phase20-2/rig4-flux-cache-generation.jpg)

Warm admission reused approved revisions on all four hosts without enqueueing a new download. The cached artifact sets were 12.45 GB for FLUX.2, 18.14 GB for Wan 2.2 and 41.61 GB for Qwen 2.5 72B. After the SSH connection was established, individual cache checks took 42–44 ms including transport. These figures measure cache lookup and available weights, separately from application initialization and workload execution. The only fresh full-size download timed in this phase was FLUX.2. [Warm reuse checks](evidence/phase20-2/cache-warm-reuse.json)

The admin cache view shows free filesystem capacity, reserved import storage, per-revision progress and errors. The mobile layout exposes all fields and controls without horizontal scrolling. The wider tables and existing role boundaries remain in use. [Before at 390 px](evidence/phase20-2/screenshots/cache-before-390-dark.png) · [After at 390 px](evidence/phase20-2/screenshots/cache-after-390-dark.png) · [After at 1440 px](evidence/phase20-2/screenshots/cache-after-1440-light.png)

### Existing commercial creative and LLM profiles

| Live profile | Hardware | Immutable model revision | Qualified workload evidence |
| --- | --- | --- | --- |
| FLUX.2 Klein 4B FP8 | 1 × RTX 5080, 7 vCPU, 16 GiB RAM | `5b4408e59397a4a37ccb46afe426d8ed86379441` | 1024 × 1024, 4 steps, 6.02 s, $0.27/h |
| Wan 2.2 TI2V 5B | 1 × RTX 4090, 8 vCPU, 20 GiB RAM | `5df3a4a3ed0628002308022198249dbbbd045d09` | 832 × 480, 31.06 s, all 49 frames decoded, $0.35/h |
| Qwen 2.5 72B AWQ | 4 × RTX 4090 recommended; qualified five-GPU alternative | `698703eae6604af048a3d2f509995dc302088217` | 22.30 output tokens/s in the Phase 20.1 four-GPU request |

The creative profiles use signed image digest `sha256:d4bd50c5e0caaee46e736fbee1cdc55d5a6f246654bb958f8ed20bdccaff8488`. The Phase 20.1 samples and measurements remain the basis of the live benchmark claims. This release verified that both creative cards retain their exact GPU, price and deployment handoff. [Model licensing](evidence/phase20-1/model-licensing.json) · [FLUX.2 benchmark output](evidence/phase20-1/flux.jpg) · [Live catalog browser checks](evidence/phase20-2/public-creative-browser.json)

A fresh Wan acceptance on the upgraded Rig 2 reached READY in 89.75 s using the already cached revision. The first 832 × 480, 20-step text-to-video request took 31.06 s, and the same process took 29.06 s with a different seed. An independent decode read all 49 frames of the resulting VP9 video. Peak sampled GPU memory was 23,100 MiB and peak container memory was 2,725,748,736 bytes. No weights were copied into the workspace. The text encoder and VAE report CPU offload devices, with no measured offloaded weight byte count. [Physical acceptance](evidence/phase20-2/rig2-wan-cache-generation.json) · [Generated video](evidence/phase20-2/rig2-wan-cache-generation.webm) · [Independent decode](evidence/phase20-2/rig2-wan-decode.json)

## Image remediation and remaining production acceptance

The legacy inventory identifies nine immutable digests across 12 templates and records the matched package, installed and fixed versions, CVE, scanner and runtime surface. An advisory listed in the SPDX inventory requires per-image runtime evaluation. The report retains individual findings. [Legacy image inventory](evidence/phase20-2/legacy-image-findings.json)

The Ubuntu + CUDA replacement `sha256:4eec69c82c87a59616ad8868d12c6438eae76fb4d37512091654e0d4e537cdf2` uses the reviewed patched Git LFS toolchain, updated Ubuntu headers and the existing Python 3.12 toolchain. It removes the redundant vulnerable distribution-owned Python packaging tools. Python, pip, dependency and virtual-environment checks passed. The image scan found 369 unfixed kernel advisories mapped to `linux-libc-dev`. The publication gate verified that the package contains only headers and documentation, without executable or kernel artifacts. The supplementary SPDX scan reported zero HIGH or CRITICAL findings. The private registry verified the image signature and signed SPDX attestation. On Rig 2 and Rig 4, a physical RTX 4090 and RTX 5080 passed CUDA device enumeration and memory copies, developer-tool checks, and installation into a workspace virtual environment. The live Ubuntu + CUDA digest retains its existing scope pending replacement acceptance across the commercial hardware matrix. [Reproducible build](../scripts/phase20_2/build-ubuntu-runtime.sh) · [Signature and scan evidence](evidence/phase20-2/ubuntu-runtime-image-security.json) · [RTX 4090 acceptance](evidence/phase20-2/rig2-ubuntu-runtime-qualification.json) · [RTX 5080 acceptance](evidence/phase20-2/rig4-ubuntu-runtime-qualification.json)

Further legacy actions are to requalify the signed Ubuntu replacement, rebuild other images with their exact dependency contracts, and validate vLLM with an upstream-supported Transformers and JSON-runtime combination. The vLLM inventory includes a HIGH `orjson` advisory with no fixed version listed at the time of this scan. Existing running and stopped workloads retain their recorded image identity.

No authorized live customer session or freshly authenticated owner session was available here. The isolated fixtures cover invited registration, verification, credit visibility and initial deployment, checkout presentation, billing, feedback, legal views and administrator navigation. The production acceptance still needs an approved live customer session and a current owner session with MFA for administrative actions. Confirm the full invited journey using the approved test mechanism and review existing billing, invoice, access and account records without financial mutations. Independent shared-kernel security assessment remains required before unrestricted public launch.

## Technically unsupported configurations

- Upstream FLUX.2 Dev weights are under non-commercial terms. Hosted commercial use requires separate authorization from the publisher. [Checkpoint terms](https://huggingface.co/black-forest-labs/FLUX.2-dev/blob/main/LICENSE.md)
- Qwen-Image-2512 cannot split 24 heads evenly across five ranks. Wan 2.2 T2V-A14B cannot split 40 heads across six ranks in its upstream Ulysses configuration. Other distribution strategies require a pinned runtime, actual generation and per-GPU and host-memory measurements. Full GPU weight residency for a larger creative model remains unmeasured. [Model and topology review](evidence/phase20-2/creative-multi-gpu.md)

## Validation and release evidence

- 558 Python tests passed with PostgreSQL enabled. Targeted cache checks also passed after the publication-deadline guard change. Go tests and vet, TypeScript, both frontend builds, public documentation and the legal package passed. The pinned PostgreSQL Python dependencies and the production npm dependency audit had zero reported advisories. The release tree secret scan had zero detections.
- 56 automated axe checks across public desktop and mobile routes in both themes yielded zero findings. The production theme toggle passed keyboard, reload and navigation checks. Cache administration was exercised against an isolated fixture at six widths. These checks do not establish comprehensive WCAG compliance. [Public accessibility](evidence/phase20-2/public-accessibility.json) · [Theme acceptance](evidence/phase20-2/theme-production.json)
- The live control and commercial rollout verified four online hosts, 20 mining GPUs and zero outstanding GPU claims at activation. Both release backups passed integrity verification, an isolated restore and second-replica verification. The previous managed service releases remain available for rollback. Rolling back to a controller without the cache reservation schema requires all claimed cache imports to reconcile first. [Control backup](evidence/phase20-2/cache-backup.json) · [Commercial backup](evidence/phase20-2/mobile-release-backup.json) · [Final commercial deployment](evidence/phase20-2/cache-mobile-deployment.json)
- The final scheduler inventory reported 20 mining GPUs, four healthy agents, zero GPU claims, zero orphan agent claims, zero concurrent cache storage commitments and zero open usage intervals. Actual available workspace space remained above the reserve on each rig. All four test instances terminated and released their storage. Every miner recorded an accepted share in its current session, power limits remained at 320 W, and the kernel check found zero new NVIDIA Xid errors. [Final fleet inventory](evidence/phase20-2/final-fleet.json) · [Physical cleanup and mining](evidence/phase20-2/final-cleanup.json) · [Automated validation](evidence/phase20-2/validation-summary.json)
