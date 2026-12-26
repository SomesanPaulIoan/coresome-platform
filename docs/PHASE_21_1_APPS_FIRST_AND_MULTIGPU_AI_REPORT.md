# Phase 21.1 · Apps-first deployment and creative AI qualification

## Rezumat executiv

Coresome oferă un traseu dedicat în Apps. Clientul alege ce vrea să creeze,
selectează modelul și vede configurațiile disponibile, resursele incluse și
prețul pe oră. Confirmarea folosește aceeași ofertă semnată, aceeași rezervare
atomică și aceeași facturare ca GPU Cloud. Creator Studio poate popula
cronologia direct dintr-un storyboard validat, generat într-un spațiu Ollama
deja deschis sub același cont. Clientul poate modifica, reordona sau duplica
scenele și exporta un MP4 vertical. Testul fizic Wan A14B FP8 a produs un videoclip pe patru RTX 4090,
cu distribuirea celor patru componente și cu păstrarea minerului de pe
al cincilea GPU. Exporturile verticale de 15,54, 29,75 și 60,125 secunde au
fost decodate integral și au rămas identice după Stop/Start. Oferta comercială
pentru modele creative mari rămâne condiționată de integrarea și testarea
runtime-ului gestionat. Calificarea fizică a unui model de imagine mai mare
rămâne deschisă.

## Baseline and release scope

The initial production commercial and gateway release was
`phase21-creator-346db95`. The control plane used `phase20-2-cache-8dc1105`,
the four agents reported `0.4.18`, and the repository started at
`417eeac` on `origin/main`. The existing qualified creative products are
FLUX.2 Klein 4B FP8 on one RTX 5080 at $0.27/h and Wan 2.2 TI2V 5B on one
RTX 4090 at $0.35/h. Their measurements and signed image remain the basis
of the customer catalog.
[Phase 20.1](PHASE_20_1_FINAL_AI_COMMERCIAL_ENABLEMENT_REPORT.md) · [Phase 20.2](PHASE_20_2_FINAL_HARDENING_REPORT.md) · [Phase 21](PHASE_21_AI_CREATOR_STUDIO_REPORT.md)

## Apps-first deployment

Apps groups supported workflows into Image Generation, Video Generation, LLM
Inference, AI Fine-Tuning, Audio & Transcription and AI Development. It shows
model variants, browser access, compatible configurations, current availability,
included CPU, RAM and SSD, location, hourly price and exact-scope measurements.
GPU Cloud still starts from hardware and retains its environment selection.
Scientific Computing and Computer Vision have no dedicated verified Apps scope
in this release.

The Apps UI reads the public application and model catalogs, then obtains the
same authoritative signed quote used by GPU Cloud. Both frontends send the same
quote and resource contract to the instance endpoint. The scheduler revalidates
the allocation and exact model configuration in its existing transaction. A
failed reservation refreshes the catalog so the user can choose another available
configuration. Automatic naming, per-second usage, the 20% SSD reserve, credit
exhaustion and lifecycle billing use the existing services.

The backend ranks available exact configurations by measured cost per unit of
work when their benchmark settings match. It reports a fastest measured option
only when the comparison supports that label. In other cases the recommendation
uses current hourly price, with GPU count and stable catalog identity as
tie-breakers. Phase 20.1 measured four RTX 4090 pipeline stages outperforming
five for Qwen 2.5 72B AWQ on the matched request workload. The five-stage run
remains an internal measurement.
[Recommendation implementation](../commercial/model_recommendations.py) · [GPU-first and Apps tutorials](../web/src/docs/content/first-instance.md) · [Qwen benchmark](../web/src/docs/content/compute-benchmarks.md)

The Apps browser suite exercised a qualified option, an unsupported model, a
temporarily unavailable model and a capacity conflict during submission. It
verified that choosing an alternative uses a fresh signed quote and exact
configuration ID. PostgreSQL tests cover the underlying transaction and lease
concurrency. Browser fixtures inject the capacity change and use a fake test
quote. Production evidence checks authoritative public quotes separately.
[Apps browser suite](evidence/phase21-1/apps-browser.json) · [Desktop](evidence/phase21-1/apps-desktop.jpg) · [Review](evidence/phase21-1/apps-review.jpg)

## Creator Studio

Studio accepts a creative concept, a story template, an aspect ratio and a target
duration. It chooses legal 49- or 81-frame clips for the canvas and shows the
estimated assembled length. The seven templates cover product advertising,
cinematic scenes, social media, short stories, education, travel and animation.
The timeline supports editing, duplication, ordering, removal, per-scene lengths,
camera directions, visual consistency and uploaded or previous-frame references.
Advanced JSON exchange remains available.

The planner sends a bounded, structured request to an already-open Ollama
workspace under the same commercial login. The gateway authorizes both READY
deployments, checks the Studio session’s Origin and CSRF pair, opens the fixed
application bridge with the existing short-lived SSH lease, and returns bounded
JSON. Revalidation and revocation cover both sessions. Only connection metadata
is audited. The video workload validates the storyboard against its actual
canvas before replacing the timeline. Long plans are requested in small groups
and a failed group leaves the current timeline available for retry. The planner
uses the existing Ollama rental, with separate allocated GPU memory from the
video workload. Planning opens no reservation and calls no external AI service.

Phase 21 measured three valid scenes in 97.455 seconds using local Qwen 2.5
Coder 7B on one RTX 5080. A new comparison with Mistral 7B on Rig 4 used the
same three-scene prompt and timed out inside the signed runtime’s 100-second
request limit. No quality rank was assigned. The customer flow currently
requires an existing eligible Qwen 2.5 Coder 7B Ollama workspace.
[Qwen hardware result](evidence/phase21/storyboard-gpu.json) · [Planner comparison](evidence/phase21-1/storyboard-provider-comparison.json) · [Consumer video guide](../web/src/docs/content/video-generation.md)

The review includes generation, measured queue estimates when available and
an assembly allowance. It uses the instance’s accepted hourly rate to estimate
elapsed GPU rental cost. The quota planning allowance includes temporary
workspace headroom. The usage ledger charges for the whole READY interval.
Completed scenes remain available after later generation failures and can
be retained through Stop and Start. For a cross-instance reference, download
it from the source application’s authorized Outputs and upload it in Studio.
The transfer uses the existing private workspace routes, including across rigs.

Desktop Chromium, Pixel 7 Chromium emulation and iPhone 13 WebKit emulation
covered playback and downloads using physical RTX 4090 H.264 media. The
Studio browser fixture exercised storyboard editing and reordering, queue
controls, review, assembly and reconnection. Physical iOS and Android validation
still needs authorized handsets and a beta account. The manual check should
select a video model in Apps, finish deployment, enter a story with the device
keyboard, edit and move a scene, play and seek a completed MP4, then download
and reopen it from Files or Downloads.
[Browser checks](evidence/phase21-1/creator-browser.json) · [Studio walkthrough](evidence/phase21-1/creator-studio-demo.webm) · [Android](evidence/phase21-1/studio-mobile-light.jpg) · [iPhone WebKit](evidence/phase21-1/studio-ios-webkit.jpg)

Both emulated mobile engines also played and sought near the end of the actual
60.125-second export and downloaded it as MP4.
[Long export mobile checks](evidence/phase21-1/long-video-mobile.json)

## Candidate admission and security

The candidate matrix records release revisions, checkpoint licenses, target GPU
counts, partitioning limits and the route under test. The RTX 5080 rigs still
require separate cross-NUMA qualification for distributed execution. The
approved experimental WAN FP8 cache is limited to Rig 2. Its scheduler lease
accounts for the 28,841,662,582-byte artifact and staging headroom on the
existing workspace filesystem. The shared UMT5 artifact remains in its verified
TI2V cache. The candidate artifact is retained on Rig 2 for internal
verification and has no automatic fleet-wide import or customer catalog
entry. The test recorded the upstream LFS SHA-256 for each imported file.
[Creative candidate matrix](evidence/phase21-1/creative-candidates.md) · [Manifest verification](evidence/phase21-1/wan-a14b-manifest-verification.json)

The already signed Ubuntu replacement is being retested on additional physical
scopes. Existing deployment snapshots keep their exact image identity. Legacy
advisories remain tracked by image digest and package. Independent external
security assessment and GPU sanitization evidence stay separate from the
functionality and hardware tests in this report.
[Phase 20.2 legacy image inventory](evidence/phase20-2/legacy-image-findings.json)

## Physical longer-video acceptance

The one-GPU Rig 2 canary generated 19 new Wan 2.2 TI2V 5B clips in one queued
project and verified 18 consecutive native-frame handoffs. Three timelines
used the first 5, first 10 and all 19 clips. The 60-second timeline ran through
Studio’s assembly queue. The two shorter timelines used the same checked
encoder on their exact source clips.

| Requested duration | Native clips | Output duration | Decoded frames | Assembly and validation |
| --- | ---: | ---: | ---: | ---: |
| 15 seconds | 5 | 15.542 s | 373 | 4.693 s |
| 30 seconds | 10 | 29.750 s | 714 | 8.426 s |
| 60 seconds | 19 | 60.125 s | 1,443 | 15.921 s |

All exports are H.264 at 468 × 832 and 24 fps, with 49- or 81-frame native
sources. The opening text-to-video clip used 20 denoising steps. The
reference-conditioned clips used 16 steps. The teal water and amber lantern
remain recognizable in the contact sheet. Later scenes change the lantern
geometry and introduce reflective motifs, and the camera direction drifts. The generation queue ran for 738.903 seconds. The GPU peaked at
23,132 MiB and 65 °C. Container memory peaked at 3,137,249,280 bytes, with
zero OOM kills. Clip and assembly work took roughly $0.073 at the measured
$0.35 hourly rate. The estimate excludes customer review time. Studio retained
49,994,349 bytes of outputs and working files. The host retained the same SSH
identity and verified 23 outputs byte-for-byte after Stop and Start. The
first run generated the scenes but the evidence collector failed on a missing
Python import. The retry produced and retained the recorded sample.
[Hardware measurements and checksums](evidence/phase21-1/long-video-gpu.json) · [15-second export](evidence/phase21-1/vertical-15s.mp4) · [30-second export](evidence/phase21-1/vertical-30s.mp4) · [60-second export](evidence/phase21-1/vertical-60s.mp4) · [Continuity contact sheet](evidence/phase21-1/long-video-continuity.jpg)

The commercial Coder entry currently requires an eight-vCPU environment while
its measured Rig 3 single-GPU package offers seven. The published catalog
continues to enforce that floor. The direct Studio integration can use an
existing eligible workspace. Extending the planner to newly deployable
workspaces requires an exact commercial resource profile and reviewed runtime.

## Runtime remediation and automated checks

The signed Ubuntu + CUDA replacement passed single-device CUDA enumeration
and memory copies, developer entry points and encrypted-workspace virtualenv
installation on both Rig 1 GPU models and on Rig 3’s RTX 5080. With Phase 20.2
these are physical checks on all four rigs. The replacement registry digest is
`sha256:4eec69c82c87a59616ad8868d12c6438eae76fb4d37512091654e0d4e537cdf2`.
Rig 1’s containerd reports that digest as the local ID. Rig 3’s classic
overlay store reports
`sha256:8ee60ffda89874f8688b0100a99e49ebdbf81a44896dae46c383da89e28057c2`.
Activation across the complete commercial shape matrix remains a separate
catalog rollout.
[Rig 1 RTX 4080](evidence/phase21-1/ubuntu-rig1-4080.json) · [Rig 1 RTX 4080 SUPER](evidence/phase21-1/ubuntu-rig1-4080-super.json) · [Rig 3 RTX 5080](evidence/phase21-1/ubuntu-rig3-5080.json) · [Signed image scan and SBOM evidence](evidence/phase20-2/ubuntu-runtime-image-security.json)

The final Python suite collected 575 tests with isolated PostgreSQL. Two media tests
skipped on the host and passed in the signed creative image’s 11-test suite.
The final run includes the offline-host catalog regression. TypeScript,
both frontend builds, public documentation validation, Go tests and vet,
the GPU Cloud deployment browser regression and Apps and Studio browser suites
passed. The production npm audit reported zero advisories. Trivy detected
zero secrets and zero HIGH or CRITICAL dependency findings in the scanned
repository targets using its 25 December database. It reported one MEDIUM
Pillow finding and three Go module findings, two MEDIUM and one unclassified.
The repository scan and legacy image scans cover different artifacts.
[Validation results](evidence/phase21-1/validation.json) · [GPU Cloud browser regression](evidence/phase21-1/gpu-cloud-browser.json)

## Physical four-GPU Wan A14B acceptance

The Rig 2 experiment generated a silent 832 × 480 H.264 video with 49
native frames at 16 fps using the scoped Wan 2.2 T2V-A14B scaled-FP8 Comfy
repack at `5df3a4a3ed0628002308022198249dbbbd045d09`. The existing signed
ComfyUI image used the same registry manifest and host-local image
`sha256:d4bd50c5e0caaee46e736fbee1cdc55d5a6f246654bb958f8ed20bdccaff8488`.
The scheduler assigned exactly four RTX 4090s, 32 vCPU, 80 GiB RAM and
576 GiB encrypted SSD. The fifth miner retained its original container.
The probe used a synthetic amber-lantern prompt, seed 27101, 20 Euler steps,
shift 8 and guidance 3.5. The separate low- and high-noise passes used ten
steps each.
[Hardware run](evidence/phase21-1/wan-a14b-gpu.json) · [Generated MP4](evidence/phase21-1/wan-a14b.mp4) · [Independent full decode](evidence/phase21-1/wan-a14b-decode.json)

| Allocated device | Component | CUDA allocated peak | CUDA reserved peak |
| --- | --- | ---: | ---: |
| CUDA 0 | High-noise denoiser | 16.146 GiB | 17.463 GiB |
| CUDA 1 | Low-noise denoiser | 16.151 GiB | 17.482 GiB |
| CUDA 2 | UMT5 text encoder | 6.799 GiB | 6.939 GiB |
| CUDA 3 | VAE | 3.300 GiB | 4.383 GiB |

Each component’s registered parameters remained on its assigned CUDA device
at five checkpoints, from completed load through final decode. Its reported
parameter byte totals are logical tensor sizes. The allocator peaks measure
actual device allocations and the read-only artifacts pin scaled FP8 weights.
GPU peer-access capability reported false between all device pairs. The probe
moved intermediate latents between CUDA devices and did not trace the runtime’s
transfer path. It copied decoded frames to CPU for MP4 encoding. It did not
find CPU or disk parameter placement at the sampled checkpoints. Temporary
loading, host page cache and transient transfers remain distinct from that
measurement. Container memory peaked at 4,194,750,464 bytes and total host
memory use peaked at 10,915,278,848 bytes from 115 samples while the container
was running.
[Host memory samples](evidence/phase21-1/wan-a14b-host-memory.json)

The atomic cache reservation completed in 16 min 45 s, verified three
checkpoint files and released its storage commitment. During the four-GPU
run the workspace filesystem retained 687,371,624,448 available bytes
against a mandatory reserve of 393,034,535,732 bytes. Recorded warm component
load calls summed to 3.19 s. Those calls exclude separate framework startup
and forced materialization. Denoising took 203.33 s, VAE decode took 3.02 s
and MP4 encoding and validation took 1.49 s. Provisioning took 100.581 s.
The complete READY interval closed after 236.684 s, equivalent to $0.0920
at the current four-GPU retail rate. The long-video Stop/Start canary
closed two intervals totaling 796.901 s, equivalent to $0.0775. These are
retail equivalents for internal test usage.
[Cache evidence](evidence/phase21-1/wan-a14b-cache.json) · [Closed intervals](evidence/phase21-1/usage.json)

The A14B sample showed a recognizable hexagonal lantern, its reflection and
the requested basalt arch. The fast vertical baseline used separate clip
lengths, canvas, frame rate and settings. This evidence supports the four-GPU experimental text-to-video configuration.
A quality rank requires matched representative runs. Qualified I2V-A14B, other counts and newly qualified large
image models remain open. The public catalog needs a tested, hardened
managed Studio runtime for the A14B path before deployment can be offered.
[Representative A14B frame](evidence/phase21-1/wan-a14b-frame.jpg)

## Production activation and fleet recovery

Commercial and browser gateway release `phase21-1-apps-8e073f8` activated at
20:02 UTC. The pre-release encrypted PostgreSQL backup passed its integrity,
isolated restore and second-replica checks. The rollout verified the Coresome
site, workspace roles and both protected sites. The protected container
identities, payment and invoice records, credits, invitations and legal state
matched before and after the activation. The managed previous releases are
available for rollback.
[Activation](evidence/phase21-1/production-deployment.json) · [Verified backup](evidence/phase21-1/production-backup.json)

At 20:06 UTC, the follow-up commercial release
`phase21-1-apps-ui-a4c1a79` refined the desktop and mobile category grid and
moved model precision into an expandable section. Its fresh backup passed
restore and replica checks. The gateway retained the 20:02 release.
[Layout rollout](evidence/phase21-1/production-layout-deployment.json) · [Layout backup](evidence/phase21-1/production-layout-backup.json)

The live Apps probe obtained an exact signed FLUX.2 Klein 4B FP8 quote for
one RTX 5080, 7 vCPU, 16 GiB RAM and 190 GiB SSD at $0.27/h. The signed
Wan 2.2 TI2V 5B quote returned one RTX 4090, 8 vCPU, 20 GiB RAM and
144 GiB SSD at $0.35/h. Both quotes returned a zero stopped rate.
The deployed storyboard route returned HTTP 401 without a workspace session.
Desktop Chromium and iPhone WebKit verified the live model flow and that
sign-in preserves the selected signed-quote review destination. The recorded layout uses three columns on
desktop and two on the tested iPhone viewport.
[Public quote checks](evidence/phase21-1/production-apps.json) · [Gateway authorization](evidence/phase21-1/production-storyboard-auth.json) · [Live browser checks](evidence/phase21-1/public-browser.json)

All four rigs reported online and all 20 cards had an accepted share since
their current miner started. The checks found zero new NVIDIA Xid errors,
zero active allocations, zero GPU claims, zero orphan claims and zero open
test usage intervals. All 20 configured power limits remained at 320 W.
The authorized hardware canaries used the production scheduler directly
without customer checkout. A separate approved live account is required for
an authenticated browser-to-READY transaction and provider-session acceptance
with the deployed gateway.
[Fleet recovery](evidence/phase21-1/fleet-final.json)

## Scope remaining

- A14B has one physically measured, experimental four-RTX 4090 component
  layout. Managed Studio dispatch, cancellation, lifecycle, authorization and
  sustained higher-resolution tests are needed for customer admission. Wan
  I2V-A14B, other GPU layouts, and larger image models remain outside the
  qualified catalog.
- The current video walkthrough demonstrates editing and export with synthetic
  browser data and physical Wan video. The owner’s large video demo comes from
  the A14B hardware run. An image generated using a newly qualified large image
  model remains outstanding.
- The in-editor storyboard uses an existing eligible workspace. New Coder
  deployment needs an approved runtime and a physically qualified commercial
  resource package. Cross-instance image references use authenticated
  download and upload.
- Physical handset acceptance and the independent external security assessment
  remain separate prerequisites. [Creative candidate matrix](evidence/phase21-1/creative-candidates.md)
