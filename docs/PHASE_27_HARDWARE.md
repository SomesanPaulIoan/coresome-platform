# Phase 27 hardware and release assessment

29 December 2026 UTC · Engineering evaluation · **No commercial activation**

The [private comparison](PHASE_27_REVIEW.md) and [model review](PHASE_27_MODELS.md) document the source edit, three tested spatial checkpoints, interpolation and visual findings. See [measurements and ledger reconciliation](evidence/phase27/qualification.json) for per-card samples, exact timing, costs and hashes. The [editor guide](PHASE_27_STUDIO.md) describes the candidate workflow. The [marketing handoff](PHASE_27_HANDOFF.md) records the release boundary.

## What actually ran

The existing authenticated production site issued signed Studio quotes to two dedicated QA accounts. Chrome opened each authorized rental, entered its existing Studio, transferred a digest-checked private kit through the workspace and started a one-use engineering worker through that rental's unrecorded protected shell. The implementation uses the same inference, timeline and MP4 code as the candidate editor. Files remained inside the quota-controlled rental until the owner downloaded the result for verification. No external model endpoint, global packages, extra GPU attachment or shared model mounts were added. The production Studio UI has **no Phase 27 Export action**. These measurements do not certify customer-facing operation through that dialog.

The comparison source was the corrected 18.25-second Light over the Ridge edit. All five configurations rendered the six original Wan shots, seven edit entries and two saved audio stems. The 832 × 480 native 16 fps canvas has an 832 × 468 visible picture. RIFE 4.26 generated 998 intermediate pictures. NomosUni SPAN 4× generated 3328 × 1872 layers with a 320 pixel core and 24 pixel overlap on each side. The compositor fitted the result to 3840 × 2160. It held permitted endpoint frames and preserved edit boundaries. The delivery is H.264 High, 4:2:0, veryfast, CRF 19, 32 Mbps ceiling and 48 kHz AAC stereo at 160 kbps. This is a fixed research recipe, separate from the editor presets.

## Physical matrix

One warm film render on each configuration. Every row produced 1,095 correctly ordered 60 fps pictures at UHD. **No row has a qualified maximum or an activated preset**. A regular RTX 4080 did not have a matching standalone Studio grant. The 4080 SUPER result does not authorize that SKU. No additional Studio host was enrolled.

| Allocation | First model pair load, s | 5 s mark | 15 s mark | Complete, s | Output frames/s | Bytes | Rate, USD/h | Render USD | QA debit USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 × 4080 SUPER | 0.251 | 97.6 | 296.5 | 372.06 | 2.94 | 22,364,893 | 0.20 | 0.02067018 | 0.02455196 |
| 1 × 5080 | 0.255 | 108.5 | 328.6 | 410.39 | 2.67 | 22,342,139 | 0.27 | 0.03077932 | 0.03523335 |
| 1 × 4090 | 0.245 | 97.0 | 294.3 | 369.78 | 2.96 | 22,382,331 | 0.35 | 0.03595046 | 0.04240340 |
| 4 × 4090 | 0.285 | 110.5 | 337.2 | 422.02 | 2.59 | 22,368,440 | 1.40 | 0.16412057 | 0.19127990 |
| 5 × 5080 | 0.245 | 108.9 | 329.2 | 407.97 | 2.68 | 22,341,464 | 1.35 | 0.15298880 | 0.20777450 |

The 5 and 15 second columns give elapsed seconds at 300 and 900 frames of each continuous render. They omit finalization and validation. No standalone short-export billing estimate is inferred. Complete time starts after model setup, tile checks and warm-up. It includes composition, mixing, encoding and validation. Render cost is complete seconds × signed hourly rate ÷ 3,600. QA debits include all READY time including transfers, research setup and cleanup latency. One sample per configuration cannot establish a dependable customer estimate. The original film record was $0.99343108. Adding just the 4080 SUPER render interval gives $1.01410126 in historical and render-equivalent cost. The two actual usage records for the original project and this entire QA rental total $1.01798304. These figures do not represent a new project price.

| Allocation | Peak worker RSS MiB | Peak sampled VRAM MiB by GPU | Highest board mean busy % | Peak °C | Peak W |
| --- | ---: | --- | ---: | ---: | ---: |
| 1 × 4080 SUPER | 2,081 | 1,791 | 7.9 | 50 | 82.06 |
| 1 × 5080 | 2,242 | 1,823 | 7.5 | 65 | 91.69 |
| 1 × 4090 | 2,081 | 2,105 | 6.6 | 53 | 117.64 |
| 4 × 4090 | 2,672 | 2,110 / 1,375 / 1,375 / 1,375 | 5.1 | 59 | 125.52 |
| 5 × 5080 | 3,086 | 1,837 / 1,113 / 1,113 / 1,113 / 1,103 | 7.0 | 61 | 113.60 |

Sampled approximately every two seconds over model setup, tile tests, inference and encoding. Hardware utilization is the raw in-container driver signal and can miss short bursts. Peak reserved PyTorch memory was 1,234 MiB on the busiest device, distinct from total used VRAM. RSS is the worker high-water mark, excluding other workspace processes. No full host RAM or filesystem high-water measurement. The first kit occupied 39,146,922 bytes and the endurance kit 39,149,322 bytes. Unpacked checkpoints and original media occupied 39,057,967 bytes, plus a single streamed output inode, small progress records and filesystem overhead. No uncompressed frame sequence. The production quota, host margins and power policies remained in force.

Pro loaded a separate model pair per visible GPU. In the first five renders one lane processed the film on ordinal zero. The isolated 32-frame inference benchmark on four 4090s took 2.458 seconds serial and 0.887 seconds parallel. The 40-frame benchmark on five 5080s took 3.259 seconds serial and 0.849 seconds parallel. Both omit the frame reader, CPU composition and encoder. Low average device utilization and the measured wall time argue against promising linear scaling. Local 1, 4 and 5 lane checks produced identical output order and picture hashes on a 30-frame motion fixture.

## Independent validation

All five originals and downloads were checked against their receipts. A separate decode verified every output timestamp, H.264 and AAC streams, zero start, 18.25-second common presentation end, MP4 provenance and frame count. AAC decoded tail padding was 11.33 ms. The decoded stereo mix correlation with the reference was 0.999677. Maximum per-frame mean absolute error against the CPU combined file was under 0.21 levels on 160 × 90 luma thumbnails. Tiled and untiled GPU inference on the first frame differed by at most one 8-bit level. These checks detect ordering and gross signal defects. They cannot establish perceptual superiority or identity preservation. [Chrome playback](evidence/phase27/physical-playback.json) of the physical 4080 SUPER file reached the end without a reported drop. The browser playback counter includes frames decoded before the initial seek.

The founder review file has SHA-256 `5862fdb4b613050a440ce4fe81db542dc9b2e6e9a2f1dfc7a380998e8624eb1e`. It is a private engineering candidate. The original delivery remains unchanged. The review package excludes credentials, rental identifiers, raw logs, source archives and model weights.

## Four-device endurance result

A fresh four-4090 allocation ran all four inference lanes, with one outstanding picture per lane. For this bounded workload only, the first 11.75 seconds of pictures followed the original 18.25-second edit. The original stems ended at their saved time. The 30-second test was excluded from the founder delivery. The film and the extended cut are different workloads.

* 300, 900, 1,095 and 1,800 frames were submitted by 26.23, 76.84, 94.15 and 151.85 seconds. The complete file took 166.85 seconds including validation, or 10.79 delivered frames per second. The earlier one-lane run on the same GPU count reached 1,095 frames at 411.93 seconds. This measures a useful acceleration in the common prefix across two runs, with different scheduling and CPU contention. It is not a scaling guarantee.
* RIFE synthesized 1,638 intermediates. Each lane applied SPAN after its own independently timed motion samples. With multiple lanes a held frame may be computed more than once. The repeated prefix was checked against the CPU reference. Independent decode found all 1,800 ordered presentations, the same zero start and 30-second endpoint on both tracks and 16 ms decoded audio padding. Maximum per-frame mean luma difference was 0.494 levels or less. Output size was 36,057,977 bytes.
* Device loads took 0.253, 0.220, 0.223 and 0.216 seconds. Peak worker RSS was 3,230 MiB. Peak sampled GPU memory was 2,099 / 1,381 / 1,381 / 1,381 MiB. Highest mean driver busy signal was 5.7%, highest temperature 55°C and highest power sample 125.27 W. Render-equivalent cost was $0.064887 at $1.40 per hour. Actual QA usage cost $0.09639145. No longer duration or five-device full parallel encode was certified.

## Funding, failures and operations

The user authorized internal qualification spending. This round used a self-imposed $5 ceiling and a preflight balance of $13.71647178. The two approved account balances and closed usage intervals reconcile to **$0.59763456 used**, **$13.11883722 remaining**, with $4.40236544 left under the round ceiling. No top-up, payment, real customer funds, plan change, price override or enhancement fee. The ledger contains six terminated rentals and three failures before READY. No failed trial has a usage interval. Each successful trial has exactly one closed compute interval and a closed zero-cost storage interval. Both accounts logged out with zero open usage and zero billable reservations.

1. The first Essential 4090 attempt was fenced when the isolated regression database stopped during provisioning. The unrelated-container check caught the change. All five miners were back before retry. The full database suite was moved outside the remaining rental window.
2. The Pro 5080 browser lost cleanup confirmation after the download. An independent authenticated owner session verified the exact QA deployment, requested termination, and reconciled the response, logout and final debit with closed usage. Trial 4 retains this recovery marker. No launch was replayed on an ambiguous response.
3. The next 5080 provisioning attempt encountered a GPU thermal hold. A concurrent four-4090 request received HTTP 409. Neither reached READY. The 30-second trial proceeded only after confirming the preceding rental closed, no claims, all 20 miners and sufficient eligible 4090s. No power, cooling, scheduler or allocation guard changed.

The grant window followed the completed Phase 26.2 release. The existing exclusive commercial release lock protected the two temporary account grants and their restoration. A replicated, verified backup was recorded at 14:37:03 UTC. The prior gateway remained `phase254-workspace-fc9403e470b4`. Restoration at 15:36:02 UTC verified the original configuration bytes, zero temporary grants, an inactive grant-expiry timer, nine serving units active and private API rejection. The public home, Studio selection, GPU Cloud, Showcase, Early Access and protected website each returned HTTP 200. Anonymous admin thermal and private Studio model requests returned HTTP 401. No production Phase 27 deployment, migration, signed image change or new public listener.

The four-4090 and single-4080 SUPER snapshot preserved all 15 other miner container IDs, including Rig 2's fifth miner. A separate simultaneous one- and five-5080 pair on one host preserved all 14 other miners. Each worker saw only its requested GPU count and family. These checks complement the existing CDI and scheduler UUID controls. They do not independently prove denial of every unassigned device or constitute an independent security audit. At the closing snapshot all 20 independent miners reported hashrate and share counters with no allocation or orphan claims. Eighteen boards were eligible and two were verifying sustained thermal recovery. Eligibility is distinct from mining. Kernel journals on all four hosts showed no NVIDIA Xid, fallen-off-bus or uncorrected error match during the measured window. No inference about unobserved hardware faults is made.

## Release decision

Keep the allowlist empty. Interpolation performed well on Ridge and had weaker cases on the coast. Super resolution softened texture and failed the controlled reconstruction comparison. The exact deployed dependency and codec review, stage-specific account bounds, additional skin, face, occlusion and fast-motion review, and authenticated acceptance of the new dialog and lifecycle are outstanding. HEVC, restoration, arbitrary VFR, additional rates and untested device combinations remain disabled. No demonstration is approved for publication. Redeploying a previous gateway file alone cannot undo a runtime upgrade. An eventual release must verify current signed images and mounts, server and agent versions, prior configurations and rollback bundles, perform an idle canary and revalidate the protected services. No such upgrade was attempted.

## Combined validation and source integration

The Phase 27 worktree incorporated Phase 26.2 through `96f610f`. The [final run](evidence/phase27/regression.json) at source revision `98ae78a` passed **749 tests in 319.869 seconds** with disposable, loopback-only PostgreSQL after the QA window closed. The database container was removed. The 35 focused Studio, hardware and admission tests are included in that count. The suite covers the existing billing, MFA, workspace authorization, gateway, scheduler, thermal, portable-project, editor and continuation paths. The enhancement cases include actual MP4 frame decoding, audio timing, VFR rejection, memory and disk failure, interrupted queues, cancellation, model and encoder failure, parallel ordering, account and device grant rejection, and billing reconciliation. Simulated faults and calibration clips do not constitute a physical interruption or independent security review.

An earlier combined run exposed an unconditional dependency in isolated generation-only workers. The import is now deferred and the full suite passed on rerun. The main and workspace web builds, 41-article validation, UTC handling and brand/theme tests passed. Real CPU inference, the browser exercises and the live signed trials are tracked separately from the automated test count. The final evidence and package manifest updates add no production code. The latest public web release remains `refinement-web-92f1ee3f008c`. No new Phase 27 production release ID exists.
