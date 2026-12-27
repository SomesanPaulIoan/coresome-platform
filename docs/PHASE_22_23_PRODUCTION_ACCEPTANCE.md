# Creator Studio Pro and Advanced AI production acceptance

## Release controls

Phase 21.2 was the production baseline at source commit `cb16909`. The commercial service and workspace gateway reported `phase21-2-creative-3d5ad80c20`. The initial inventory found 20 GPUs on four online hosts, including four in a production rental at the time of the sanitized baseline. [Baseline inventory](evidence/phase22/fleet-baseline.json) · [GPU topology](evidence/phase22/fleet-topology.json) · [Phase 21.2 production evidence](PHASE_21_2_PREMIUM_CREATIVE_AI_REPORT.md)

The sprint used disposable scheduler-owned canaries. It preserved existing compute and workspace ownership and did not add real funding, invoice or promotional-credit operations. Admission for a new customer profile still requires an exact signed image, approved model revisions, host/GPU/topology checks and live capacity. Founding Beta remains invitation-only.

Agent `0.4.29-creator-studio` carries forward the 81-frame vertical, 121-frame landscape, 161-frame compact vertical and 49-frame native 720p T2V-A14B presets from `0.4.26-wan-native`. The original 49-frame landscape preset remains available. A fresh four-RTX 4090 allocation returned the exact qualified duration matrix after the agent update and kept the fifth miner running. [Native preset activation](evidence/phase22/wan-native/production-agent-extended.json) · [Live duration matrix verification](evidence/phase22/production-wan-native-profiles.json)

The public documentation frontend first published as `creator-training-docs-433727d`, then `creator-training-docs-5edf0db`. The deployment verified a fresh encrypted backup and its restore drill and offsite replica. It preserved workload state, financial records and both protected sites. Both guides and their sitemap entries were verified. [Documentation release evidence](evidence/phase22/production-documentation-720.json)

Commercial release `apps-compatibility-2fcc391` adds the full model setup selector. The rollout verified live signed quotes for image generation, inference and fine-tuning, and preserved workload claims, payments, promotional grants, invoice records and protected services. The Phase 22 catalog additionally activates FLUX.2 Klein FP8 on one RTX 4080 at $0.18/hour and one RTX 4080 SUPER at $0.20/hour. [Apps release evidence](evidence/phase22/apps-compatibility/production.json) · [Ada catalog activation](evidence/phase22/cross-architecture/flux-ada-production.json)

Release `apps-compatibility-41d8562` published the updated benchmark and inference guides and removed concrete GPU identifiers from public pricing and configuration responses. Exact internal qualification and signed-quote checks were preserved. The live browser walked the real Apps catalog and received a signed $0.18/h RTX 4080 quote on desktop, laptop, tablet and mobile emulation. [Production release](evidence/phase22/apps-compatibility/production-private-quotes.json) · [Public response verification](evidence/phase22/apps-compatibility/public-device-privacy.json) · [Live browser evidence](evidence/phase22/apps-compatibility/live-browser.json)

Gateway release `creator-studio-pro-99a1607` installed the new workspace browser assets after its existing workspace connections drained. Agent `0.4.29-creator-studio` activated the measured Creator Studio Pro workflow for the Wan TI2V 5B single RTX 4090 profile. All five miner identities and power limits stayed unchanged during activation. A subsequent scheduler allocation exercised the service on its actual deployed route and verified a generated clip, a 98-frame extension assembly, and a 294-frame ambient loop. [Gateway](evidence/phase22/production-creator-gateway.json) · [Agent release](evidence/phase22/production-creator-pro-agent.json) · [Deployed GPU smoke](evidence/phase22/deployed-creator-pro-smoke/gpu.json)

The signed remediated PyTorch image now backs two new terminal fine-tuning configurations. Apps returned signed quotes for Qwen3 0.6B QLoRA on one RTX 4080 SUPER at $0.20/hour and LoRA on one RTX 5080 at $0.27/hour. The catalog change required no service restart. [Fine-tuning production evidence](evidence/phase23/cross-architecture/training-profiles-production.json)

Static release `creator-training-docs-304e343` published the measured terminal training workflows with refreshed search and sitemap metadata. Live browser verification opened the RTX 4080 SUPER and RTX 5080 profiles, checked their measured progress figures and obtained the signed Ada training quote. [Documentation release](evidence/phase22/production-documentation-final.json) · [Live training configuration screenshot](evidence/phase23/live-terminal-training.jpg)

## Baseline catalog

| Existing model | Live catalog GPU scope | Hourly USD |
| --- | --- | ---: |
| FLUX.2 Klein 4B FP8 | 1 × RTX 5080 | $0.27 |
| Wan 2.2 TI2V 5B | 1 × RTX 4090 | $0.35 |
| Wan 2.2 T2V-A14B FP8 | 4 × RTX 4090 | $1.40 |
| Wan 2.2 I2V-A14B FP8 | 5 × RTX 5080 | $1.35 |
| Qwen-Image-2512 FP8 | 4 × RTX 5080 | $1.08 |

The one- and four-RTX 4090 offers did not have the same availability while a workload held four RTX 4090s. A price remains distinct from an available signed quote.

A separate read-only verification received all five signed quotes at the rates above, each with a zero hourly stopped total. The quote and the availability snapshot were read independently while internal qualification was active. [Signed quote checks](evidence/phase22/live-catalog-quotes.json)

## What physical acceptance covers

- Four RTX 4090s produced 81 native 480 × 832 frames at 16 fps on the pinned A14B FP8 worker. Every exported frame decoded. The fifth miner kept its container identity in the successful serial run.
- A second four-RTX 4090 qualification produced and decoded 121 native 832 × 480 frames at 16 fps. The exact 16:9 export played for 7.5625 seconds.
- The compact four-RTX 4090 case generated 161 native 384 × 672 frames at 16 fps. All frames decoded and the 9:16 export played for 10.0625 seconds. [Physical benchmark](evidence/phase22/wan-native/384x672-161/)
- The native 1280 × 720 landscape case generated and decoded 49 frames at 16 fps on four RTX 4090s. [Physical benchmark](evidence/phase22/wan-native/1280x720-49/)
- Five and six RTX 5080s both ran the exact 49-frame Wan T2V-A14B FP8 layer-sharded probe. Every frame decoded, GPU parameters stayed resident after staging, and the two MP4 files had identical SHA-256 digests. Both are internal qualification profiles pending managed workspace acceptance. [Matched GPU benchmarks](CROSS_ARCHITECTURE_MODEL_COMPATIBILITY.md)
- The four-RTX 4090 193-frame run reached cleanup after the worker returned. A real customer lease changed miner occupancy and the strict cleanup comparison timed out. The fixture terminated, but its output and qualified benchmark were not retained, so the 193-frame preset remains outside the commercial release. [Acceptance record](evidence/phase22/wan-native/attempts/384x672-193-1798371184115384043.json)
- One RTX 4090 produced the Lantern Cove video through eight successive extensions. The 30.208-second assembly preserved earlier clips after regeneration and passed cancellation and Stop/Start. The local narrated, captioned export was decoded and measured. [Demonstration](evidence/phase22/lantern-cove/flight-captioned.mp4) · [Physical run](evidence/phase22/lantern-cove/gpu.json)
- One RTX 5080 validated an original text dataset and ran Qwen3 0.6B LoRA. The job checkpointed, stopped, resumed, exported a safetensors adapter and compared base and adapter outputs. A separate process loaded the saved CLI adapter.
- The signed Ollama replacement completed a cold managed stream on a physical RTX 4080 SUPER and a physical RTX 5080 using Qwen 2.5 0.5B with a 1,024-token context. Existing production image selection is retained pending coverage of its supported profiles.
- Qwen3 14B and Qwen3 32B AWQ streamed on two same-NUMA RTX 5080s and two same-NUMA RTX 4080 SUPERs respectively. Both used TP2, verified authenticated inference and released their exact claims. [Cross-architecture matrix](CROSS_ARCHITECTURE_MODEL_COMPATIBILITY.md)
- The signed creative runtime passed isolated media tests for resized H.264, AAC mixing, subtitle escaping, exact export timing and bounded long-form remuxing. Browser evidence uses fixtures with measured project media and metrics. Mobile results are emulation.

## Regression evidence

The full backend suite passed 591 tests with isolated PostgreSQL and the pinned PyAV version, including scheduler, billing, storage, media and workspace authentication. The signed creative image separately passed 25 workflow and media tests, including the exact 121-frame MP4 duration regression. The frontend type check and production build passed. Documentation validation covered 41 articles, 314 headed sections, 85 sitemap URLs and 59 code examples.

Creator Studio browser checks covered Chromium and WebKit. Both Studios passed Chromium layout and Axe checks at 1440, 1140, 820 and 390 pixels in each of light and dark themes. The guided training checks caught a light-theme contrast issue in artifact links, which was corrected and retested. [Creator Studio browser record](evidence/phase22/creator-browser.json) · [Training Studio browser record](evidence/phase23/training-browser.json)

Production dependency audits reported zero vulnerabilities in the npm runtime dependencies and the three pinned Python dependency packages. The separate training image and SPDX inventory scans are recorded in the training report.

The public video guide and training dataset guide were also opened and captured from the live deployment. The small-screen viewport is browser emulation. [Live video guide](evidence/phase22/public-video-guide.jpg) · [Live training guide](evidence/phase23/public-datasets-guide.jpg)

## Fleet and billing reconciliation

The final fleet check found four online hosts, 20 healthy mining GPUs, zero GPU claims, zero orphan claims and zero remaining test storage allocations. The audited scopes covered 48 test instances, including 47 terminated instances and one failed instance with released storage. There were 52 closed test usage intervals with zero open, overlapping or duplicate intervals. Each running miner matched the authoritative scheduler placement and had an accepted share. Power limits matched the physical baseline, all hosts preserved the mandatory storage reserve, and the kernels reported zero new NVIDIA Xid errors in the audit window. [Final fleet record](evidence/phase22/fleet-final.json)

## Remaining release gates

The browser inference-key service, broader managed streaming qualification, full larger-model matrix, and any newly enabled TTS voices need separate verified acceptance. Candidate features must be admitted by exact scope. Owner/customer browser acceptance requiring a fresh MFA session remains a manual item if a valid authenticated session is unavailable. The independent shared-kernel and NVIDIA security review remains outstanding.

[Creator Studio report](PHASE_22_CREATOR_STUDIO_PRO_REPORT.md) · [Training Studio report](PHASE_23_ADVANCED_AI_TRAINING_REPORT.md) · [Creative evidence](evidence/phase22/) · [Training evidence](evidence/phase23/)
