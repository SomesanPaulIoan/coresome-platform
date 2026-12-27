# Phase 22.3 Creator Studio feature parity

## Commercial profiles

| Profile | Model | GPUs | USD per hour | Native canvases and frame counts |
| --- | --- | --- | ---: | --- |
| TI2V 4090 | Wan 2.2 TI2V 5B | 1 × RTX 4090 | 0.35 | 832 × 480 at 49 frames, 480 × 832 at 49/81, and 672 × 896 at 49. All at 24 fps. |
| T2V 4090 | Wan 2.2 T2V-A14B FP8 | 4 × RTX 4090 | 1.40 | 832 × 480 at 49/121 frames, 480 × 832 at 81, 384 × 672 at 161/193, 288 × 512 at 241/321, and 1280 × 720 at 49. All at 16 fps. |
| T2V 5080 ×5 | Wan 2.2 T2V-A14B FP8 | 5 × RTX 5080 | 1.35 | 832 × 480 at 49 frames and 16 fps. |
| T2V 5080 ×6 | Wan 2.2 T2V-A14B FP8 | 6 × RTX 5080 | 1.62 | 832 × 480 at 49 frames and 16 fps. |
| I2V 5080 ×5 | Wan 2.2 I2V-A14B FP8 | 5 × RTX 5080 | 1.35 | 832 × 480 or 480 × 832 at 49 frames and 16 fps. The first shot requires an image. |

The five offers span three model entries in the production catalog. Wan 2.1 T2V 1.3B remains a separate guided ComfyUI workload. The quoted GPU-hour rate includes the CPU and RAM package and its associated SSD entitlement. Storyboard and speech use that instance and add no separate rental or usage price.

## Feature matrix

**Shared** identifies functionality supplied by the common application. **Native** identifies measured model behavior. The physical results and browser evidence below establish the acceptance scope for each label.

| Creator Studio feature | TI2V 4090 | T2V 4090 | T2V 5080 ×5 | T2V 5080 ×6 | I2V 5080 ×5 |
| --- | --- | --- | --- | --- | --- |
| English narration and preview | Shared | Shared | Shared | Shared | Shared |
| Romanian narration and preview | Shared | Shared | Shared | Shared | Shared |
| German narration and preview | Shared | Shared | Shared | Shared | Shared |
| Spanish narration and preview | Shared | Shared | Shared | Shared | Shared |
| French narration and preview | Shared | Shared | Shared | Shared | Shared |
| Per-scene and project narration, regeneration and speaking rate | Shared | Shared | Shared | Shared | Shared |
| Editable CPU storyboard | Shared | Shared | Shared | Shared | Shared |
| Projects, timeline editing, scene ordering and variants | Shared | Shared | Shared | Shared | Shared |
| Persistent generation queue and workspace | Shared | Shared | Shared | Shared | Shared |
| Text-to-video scene generation | Native | Native | Native | Native | Uses a reference image |
| Reference input and final-frame continuation | Native | Text-to-video only | Text-to-video only | Text-to-video only | Native |
| Opening and final frame previews | Shared | Shared | Shared | Shared | Shared |
| Authorized background audio, trim, mix, volume, fades and ducking | Shared | Shared | Shared | Shared | Shared |
| Separate sound generation inside Studio | Unavailable | Unavailable | Unavailable | Unavailable | Unavailable |
| Speech-timed subtitles and editable captions | Shared | Shared | Shared | Shared | Shared |
| SRT, VTT and captioned MP4 with synchronized audio | Shared | Shared | Shared | Shared | Shared |
| Multi-scene assembly and bounded ambient loops | Shared | Shared | Shared | Shared | Shared |
| Qualified export upscaling and interpolation | Shared | Shared | Shared | Shared | Shared |
| Project, media and queue retention through Stop/Start | Shared | Shared | Shared | Shared | Shared |

For short, eligible sources the common export engine can produce upscales up to 4K at up to 30 fps. Eligible 480p sources can use motion interpolation up to 720p at 60 fps. The in-app limits depend on input dimensions and duration. Long-form repetition keeps the soundtrack of the source MP4 and supports a maximum three-hour duration and 4 GiB output, subject to the workspace reserve. The previous hour-long synchronized export remains the duration evidence. [One-hour export verification](evidence/phase22-1/ambient-one-hour.json)

## Runtime reconciliation and workspace upgrade

The RTX 4090 host's former agent routed A14B to older Creator handlers. The RTX 5080 host's previous release predated the narration routes, and only the single-RTX 4090 rendering image carried the five voices. The gateway already sent the current Studio bundle with a no-store cache policy. The common backend now advertises the same editing tools in all scopes. The authoritative renderer registry keeps measured input sizes, frame counts, reference support and sampling constraints profile-specific.

Both serving hosts verified the signature and SPDX attestation of the narration image, then compared the extracted package content hashes. The host agent exposes the same immutable package to qualified rentals through the existing read-only runtime mount. It verifies the already-qualified renderer images through their own signed identities and exact local image IDs. The two rigs without qualified Creator Studio video configurations retain their existing agents. The voice license and source notices remain part of the signed package. [Narration notices](../containers/creator-narration/NOTICES.md) · [Supply-chain evidence](evidence/phase22-3/supply-chain.json)

For an existing workspace, let current work finish and use the normal **Stop**, then **Start** action when capacity is available. The retained encrypted workspace and rental contract stay with that instance. Start recreates or refreshes the runtime layer, so the customer gets the current Studio without copying projects or media to a new rental. Both serving hosts were idle when the rollout installed the new agents. The previous-release fixture reopened projects and pending work from both former agent versions and compared the retained MP4 by hash. [Legacy workspace verification](evidence/phase22-3/legacy-workspaces.json)

The production inventory found zero retained or active customer Creator Studio instances during the release. All current offers include the planner cache pin. An existing workspace retains its accepted cache contract during the upgrade.

## Acceptance and release evidence

Physical qualification uses dedicated internal instances through the live scheduler and the signed managed runtime. It compares exact GPU assignment, included resources, generated scenes and voice samples, both frame previews, synchronized audio and subtitles, 720p/60 fps post-processing, decoded loops, and retained project state and media at Stop/Start.

| Physical profile | H.264 frames decoded | A/V drift | Processing seconds | Media retained after Stop/Start |
| --- | ---: | ---: | ---: | ---: |
| [TI2V 4090](evidence/phase22-3/ti2v-4090.json) | 98 | 0.00 ms | 150.46 | 7 |
| [T2V 4090](evidence/phase22-3/t2v-4090-4.json) | 49 | 0.00 ms | 323.91 | 7 |
| [T2V 5080 ×5](evidence/phase22-3/t2v-5080-5.json) | 49 | 0.00 ms | 368.79 | 7 |
| [T2V 5080 ×6](evidence/phase22-3/t2v-5080-6.json) | 49 | 0.00 ms | 371.07 | 7 |
| [I2V 5080 ×5](evidence/phase22-3/i2v-5080-5.json) | 98 | 0.00 ms | 701.02 | 7 |

The operator can repeat the test with the qualification script and the exact scope name recorded in each result. The script waits for the full included-resource offer, provisions an isolated rental, and releases only that rental after testing. The production timings include local storyboard, voice and media work in addition to video generation. The dedicated qualification instances kept their usage intervals separate from customer charges. [Qualification script](../scripts/phase22_3/qualify_studio.py)

Browser acceptance exercises the current Studio assets with desktop and mobile emulation, both themes, and automated accessibility checks. The production signed-quote check uses the customer-facing public endpoint. A Founding Beta customer session and a physical mobile device were unavailable for this run. An authorized customer can verify the public login-to-Studio flow by selecting the required video offer, reviewing the signed quote, launching the ready workspace, generating a storyboard and narration, exporting a captioned MP4, and reopening it after Stop/Start. A physical phone can repeat the storyboard, voice preview, caption edit and download steps in portrait and landscape in both themes.

The backend and PostgreSQL suite passed 601 tests with zero skips. Chromium and WebKit covered the browser fixtures. The eight accessibility scans returned zero violations. The production bundles, documentation, search index and sitemap builds passed. [Regression summary](evidence/phase22-3/regression.json) · [Browser fixture results](evidence/phase22-3/browser.json) · [Production gateway asset verification](evidence/phase22-3/gateway-assets.json)

Both exact OCI images passed a fresh vulnerability scan and the package content assessment. On each image the 369 high or critical findings map to header and documentation files. The assessed package contains no ELF executables or kernel artifacts and the scan returned zero publication blockers or secrets. Both hosting agents verified the narration signature and SPDX attestation. [Supply-chain evidence](evidence/phase22-3/supply-chain.json)

The first Ada rollout exposed a missing helper in the read-only workspace runtime. The corrected rollout verifies imports from the exact mounted helper set, and both Ada hardware configurations then completed acceptance. The initial Blackwell harness also needed a project refresh after export advanced the revision. The rerun verified the normal versioned project contract. [Ada correction](evidence/phase22-3/agent-rig2-final.json) · [Blackwell rollout](evidence/phase22-3/agent-rig3.json)

The production catalog published the shared capability flags and measured native profiles on the exact accepted offers. The five live signed quotes matched their previous tariffs and resource entitlements. [Catalog publication and signed quotes](evidence/phase22-3/catalog-release.json)

The public documentation release preserved the prior rollback target and required no service restart. Production reconciliation found zero open test usage intervals, zero test or orphan GPU claims and zero unreleased test workspaces. All 20 GPUs were mining with accepted shares, their previous power limits and no new NVIDIA Xid errors. Each rig remained above the mandatory SSD reserve. The seven qualification records generated no customer deployments or charges. [Documentation release](evidence/phase22-3/documentation-release.json) · [Fleet recovery](evidence/phase22-3/fleet-final.json) · [Billing isolation](evidence/phase22-3/billing-isolation.json)

The public browser opened all three managed video model entries and the published five-offer guide. The guide passed desktop and mobile emulation in both themes. TLS checks passed on Coresome and both protected sites. The live catalog retains 25 qualified models and 75 qualified configurations. [Public production smoke check](evidence/phase22-3/public-production.json)

[Phase 24 engineering handoff](PHASE_24_HANDOFF.md)
