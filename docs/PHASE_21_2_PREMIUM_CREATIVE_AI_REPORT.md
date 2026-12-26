# Phase 21.2 · Premium creative AI

## Rezumat executiv

Fluxul Apps pornește de la categorie și alegerea modelului. Coresome recomandă configurația compatibilă disponibilă, iar oferta semnată afișează prețul și resursele incluse înainte de lansare. GPU Cloud păstrează selecția directă a plăcilor video.

În Founding Beta sunt disponibile comercial **Wan T2V-A14B** pe patru RTX 4090 la **1,40 USD/oră**, **Wan I2V-A14B** pe cinci RTX 5080 la **1,35 USD/oră** și **Qwen-Image-2512** pe patru RTX 5080 la **1,08 USD/oră**, conform ofertelor verificate.

Creator Studio generează storyboard-uri pe CPU-ul inclus în instanțele Wan noi. Testul I2V a verificat continuarea între scene, decodarea exportului vertical și păstrarea fișierelor după Stop/Start. Înlocuirea imaginii Ubuntu + CUDA a fost verificată pe toate cele patru riguri.

Acceptanța finală pentru conturile de client și administrator necesită sesiuni autorizate, inclusiv MFA. Testarea pe telefoane fizice și auditul extern independent rămân de efectuat.

## Implemented, physically qualified and live

The internal canary used the production scheduler, the signed ComfyUI image, the agent-provisioned guided application, its managed queue and its MP4 endpoint. It cancelled one active render before starting another, checked idempotent submission and byte-range playback, decoded the complete output and verified the same file hash and SSH host identity after Stop/Start. The deployment was terminated.

| Property | Measured configuration |
| --- | --- |
| Model | Wan 2.2 T2V-A14B scaled FP8 |
| Checkpoint | Comfy repack `5df3a4a3ed0628002308022198249dbbbd045d09` |
| License | Apache-2.0 |
| Physical scope | Rig 2, four RTX 4090s, 24 GiB VRAM per GPU |
| Image manifest and Rig 2 local image ID | `sha256:d4bd50c5e0caaee46e736fbee1cdc55d5a6f246654bb958f8ed20bdccaff8488` |
| Allocated CPU, RAM and encrypted SSD | 32 vCPU, 80 GiB and 568 GiB at qualification |
| Native output | 832 × 480, 49 frames, 16 fps, 3.0625 s |
| Sampler | Euler, 20 steps, two ten-step stages |
| Component load and CUDA materialization | 10.77 s |
| Denoising / VAE decode / native encode | 203.29 s / 3.01 s / 0.54 s |
| Total Creator Studio job through verified MP4 | 226.27 s |
| Peak container memory | 4,053,929,984 bytes |
| CUDA reserved peak by role | 17.46 GiB high-noise, 17.48 GiB low-noise, 6.94 GiB text encoder, 4.38 GiB VAE |

Registered parameters were on the assigned CUDA devices at five checkpoints. The worker copied decoded frames to CPU for encoding. Transient loading and the transfer implementation between GPUs were outside the placement check. The managed profile supports landscape text-to-video and assembly of independently prompted scenes. The separate TI2V profile supports image conditioning and frame-based continuation.

[Managed qualification](evidence/phase21-2/wan-a14b-managed.json) · [Generated MP4](evidence/phase21-2/wan-a14b-managed.mp4) · [Representative frame](evidence/phase21-2/wan-a14b-managed-frame.jpg) · [Checkpoint license](https://huggingface.co/Wan-AI/Wan2.2-T2V-A14B/blob/main/LICENSE.txt)

The fresh image scan reported 369 kernel findings mapped to the development-header package. The Coresome image policy inspected the package payload and found only headers and documentation, with zero publication blockers. The pinned registry signature and SPDX 2.3 attestation both verified.

[Raw scan](evidence/phase21-2/comfy-image-trivy.json.gz) · [Image assessment](evidence/phase21-2/comfy-image-assessment.json) · [Signature and SBOM evidence](evidence/phase21-2/comfy-signature-sbom.json)

## Safety and verification

The Rig 2 agent rollout retained all five miner identities, unchanged power limits and all 15 verified cache revisions. After the canary, all 20 cards had accepted shares in their current mining sessions, with zero new Xids, orphan claims or open test usage intervals.

[Restore-verified pre-agent backup](evidence/phase21-2/backup.json) · [Rig 2 agent rollout](evidence/phase21-2/rig2-agent.json) · [Fleet recovery](evidence/phase21-2/wan-managed-fleet.json)

The Apps browser fixture exercised premium hardware recommendations and the existing signed-quote request and capacity-conflict flows on desktop Chromium, a Pixel 7 Chromium viewport and an iPhone 13 WebKit viewport. These were browser fixtures.

[Browser checks](evidence/phase21-2/apps-browser.json) · [Desktop](evidence/phase21-2/apps-premium-desktop.jpg) · [Android-compatible browser](evidence/phase21-2/apps-premium-android-chromium.jpg) · [iOS-compatible browser](evidence/phase21-2/apps-premium-ios-webkit.jpg)

The commercial service and workspace gateway activated `phase21-2-creative-30635bb730` at 20:42 UTC. The preceding encrypted backup passed verification, an isolated restore and second-replica validation. The release verified the A14B recommendation and signed price in production, gateway roles, the public Apps and video guide, protected sites and unchanged financial state. The rollback targets are commercial `phase21-1-apps-ui-a4c1a79` and gateway `phase21-1-apps-8e073f8`. The catalog activation procedure can disable the three linked A14B rows in one transaction.

[Production release and signed quote](evidence/phase21-2/production-release.json) · [Verified release backup](evidence/phase21-2/production-backup.json)

## Direct storyboarding

The local Qwen3 0.6B planner uses the current instance’s included CPU with a four-thread limit. The workspace verifies the read-only pinned model cache. Storyboarding and video rendering share an execution lock. The editor validates each plan, accepts prompt edits, ordering and duplication, and applies the project’s shared visual direction when rendering. Ollama remains an alternate provider.

The CPU-only trial on Rig 4 used revision `c1899de289a04d12100db370d81485cdf75e47ca`. It generated three validated scenes in 38.32 seconds after a 3.41-second load, using 3,533,799,424 bytes of peak container memory. The managed Rig 2 canary generated three scenes in 43.91 seconds, saved the edited order and shared visual direction, then rendered a vertical 468 × 832 MP4 from the revised project.

[CPU-only trial](evidence/phase21-2/storyboard-cpu.json) · [Managed storyboard qualification](evidence/phase21-2/local-storyboard-managed.json)

Release `phase21-2-creative-af37085eda` made local storyboarding available by default for new Wan TI2V 5B and T2V-A14B deployments. The existing model scopes now include the Qwen cache revision in their signed deployment contract. The rollout verified live signed GPU rates of $0.35/h and $1.40/h, respectively. Existing deployment snapshots retain their pinned cache revisions. The editor’s advanced provider still supports ready Ollama workspaces authorized by the same account.

[Production storyboard release](evidence/phase21-2/storyboard-release.json) · [Verified backup](evidence/phase21-2/storyboard-backup.json) · [Creator Studio browser checks](evidence/phase21-2/creator-browser.json) · [Studio walkthrough with real vertical MP4 footage](evidence/phase21-2/creator-studio-demo.webm)

## Qwen-Image-2512 FP8

The managed image profile generated and verified a 1024 × 1024 PNG through Creator Studio on four physical RTX 5080s on Rig 4. The immutable Comfy checkpoint is `1f12b17be14c89b026c51a91d67c32f84bb047bc`, derived from Apache-2.0 Qwen-Image-2512. The signed runtime uses the qualified ComfyUI registry manifest `sha256:d4bd50c5e0caaee46e736fbee1cdc55d5a6f246654bb958f8ed20bdccaff8488` and Rig 4 local image ID `sha256:ae219d61034c5c35b328a6a801dc923356b4412c7920ee31ff675aa17d09998d`.

The transformer’s two contiguous block groups use separate GPUs. The text encoder and VAE each have a dedicated device. Registered parameters were GPU-resident after load, sampling and decode. The transformer initially loads through CPU memory before the device split. The measured managed job took **67.02 seconds**, including **10.83 seconds** of model load and **48.76 seconds** for text encoding and 28 denoising steps. It retained the PNG through Stop/Start. The fifth RTX 5080 kept its miner.

The same synthetic brief, seed and output size produced a separate FLUX.2 Klein 4B image on one RTX 5080 using its four-step fast preset. The fast render took **8.53 seconds** end to end. Both rendered cobalt glass and water droplets. Qwen showed the requested blue window reflections and unobstructed “BLUE HOUR” lettering. FLUX framed the bottle in front of part of the lettering. These are sample outputs at different model settings.

[Raw physical Qwen test](evidence/phase21-2/qwen-image-2512-fp8.json) · [Managed Qwen test with per-GPU memory](evidence/phase21-2/qwen-image-2512-fp8-managed.json) · [Managed Qwen PNG](evidence/phase21-2/qwen-image-2512-managed.png) · [Matched-prompt FLUX PNG](evidence/phase21-2/flux-klein-blue-hour.png) · [Matched-prompt FLUX benchmark](evidence/phase21-2/flux-klein-blue-hour.json) · [Upstream license](https://huggingface.co/Qwen/Qwen-Image-2512)

## Model-first Apps navigation

Opening an application category now leads to its own model selection page. Cards identify tested examples, measured performance, availability and starting rates. Selecting a model opens its recommended qualified setup, with alternate hardware when supported. Review shows the signed quote and included resources before sign-in or deployment. Invite and login controls still protect instance creation. Existing Apps bookmarks open the corresponding model or category, and GPU Cloud retains its hardware-first deployment route.

Release `phase21-2-creative-4a1b840329` activated the dedicated Apps navigation and Qwen-Image-2512 FP8 on Rig 4. The live signed quote showed four RTX 5080s, 32 vCPU, 64 GiB RAM and 912 GiB included SSD at $1.08 per hour. Stopped usage priced at $0 per hour. The rollout verified the production services and preserved the protected sites and financial records.

[Production Apps and Qwen activation](evidence/phase21-2/apps-qwen-release.json) · [Verified release backup](evidence/phase21-2/apps-qwen-backup.json)

Public browser acceptance began at the real Coresome homepage. Desktop Chromium, Pixel 7 Chromium emulation and iPhone 13 WebKit emulation passed in light and dark themes. The test selected Video Generation, reached model selection before hardware, opened the signed review, and verified the login return path. It also checked the public model catalog links, Qwen and Wan I2V setup pages, and the separate GPU Cloud hardware path. Axe reported zero WCAG A/AA violations on the tested model selection surfaces. Signed-in capacity and conflict handling were exercised in isolated browser fixtures.

A short internal canary held two RTX 4090s on Rig 2. Apps showed **Temporarily out of capacity** for the four-GPU Wan T2V-A14B configuration, hid the deployment action and offered available video models. A request using the previously available configuration returned HTTP 409 with `OFFER_CHANGED`. The other three miners kept their identities. The signed quote returned after the canary terminated and released its claims.

[Six production browser and theme checks](evidence/phase21-2/live-model-first.json) · [Desktop model catalog](evidence/phase21-2/live-models-desktop-chromium-light.jpg) · [Android setup in dark theme](evidence/phase21-2/live-setup-android-chromium-dark.jpg) · [iPhone WebKit model catalog](evidence/phase21-2/live-models-ios-webkit-light.jpg) · [Live capacity empty state](evidence/phase21-2/live-temporarily-out-of-capacity.jpg) · [Capacity rejection and recovery evidence](evidence/phase21-2/live-apps-capacity.json)

## Physical Wan I2V and RTX 5080 matrix

The Wan 2.2 I2V-A14B scaled-FP8 candidate uses the Apache-2.0 Comfy repack at revision `5df3a4a3ed0628002308022198249dbbbd045d09`. The first four-GPU Rig 3 run used one RTX 5080 per denoiser and ran out of CUDA memory on the first denoiser. The device had 25.25 MiB free when the FP8 operation requested another 106 MiB. This rules out that specific placement at the tested settings.

The successful five-GPU Rig 3 run split each 40-layer denoiser across two RTX 5080s. The fifth device held the text encoder and VAE. It generated landscape 832 × 480 and portrait 480 × 832 clips, each 49 frames at 16 fps, and assembled a 468 × 832 vertical video from two clips totaling 6.125 seconds. The second clip used the decoded final frame of the first. The sixth RTX 5080 remained in its original mining container.

| Model and physical scope | Result |
| --- | --- |
| Wan T2V-A14B FP8, Rig 2 4 × RTX 4090 | Managed Creator Studio and commercial signed quote |
| Wan I2V-A14B FP8, Rig 3 4 × RTX 5080 | One-denoiser-per-device placement exhausted memory |
| Wan I2V-A14B FP8, Rig 3 5 × RTX 5080 | Managed Creator Studio continued from an uploaded reference, assembled and decoded a vertical MP4, and retained files through Stop/Start. A separate physical run verified landscape output. |
| Qwen-Image-2512 FP8, Rig 4 4 × RTX 5080 | Managed Creator Studio and commercial signed quote |

The five-GPU run measured **10.78, 10.28, 10.78, 10.28 and 10.68 GiB** of peak CUDA reservations. Container memory peaked at **3,107,241,984 bytes**. Denoising took **266.71–267.06 seconds per clip**. The first model load and device placement took **9.56 seconds**. Parameter placement was checked after loading and after both denoising stages and decode for each clip. The sharding implementation temporarily stages weights on CPU during load and transfers intermediate tensors between GPU devices during inference. The CUDA transfer implementation and transient weight movement were outside this measurement.

[Four-GPU memory limit](evidence/phase21-2/wan-i2v-four-gpu-capacity.json) · [Five-GPU physical test](evidence/phase21-2/wan2.2-i2v-a14b-fp8.json) · [Vertical continuation demo](evidence/phase21-2/wan-i2v-physical-vertical.mp4) · [Landscape demo](evidence/phase21-2/wan-i2v-physical-landscape.mp4) · [Upstream model and license](https://huggingface.co/Wan-AI/Wan2.2-I2V-A14B)

The managed Creator Studio acceptance used the same five GPU scope and the signed ComfyUI manifest `sha256:d4bd50c5e0caaee46e736fbee1cdc55d5a6f246654bb958f8ed20bdccaff8488`. Both queued clips took **264.80–264.81 seconds** of denoising and **290.34–290.39 seconds** through application job completion. The first load took **9.64 seconds**, and the final assembly took **0.95 seconds** to encode. It decoded all 98 frames and verified the second scene received the exact prepared pixels from the first scene’s final frame. The project retained three verified outputs across Stop/Start. The application peaked at **2.82 GiB** of container memory and the host peaked at **9.64 GiB** of used memory. The five allocated GPUs peaked at **11,639, 11,119, 11,637, 11,119 and 11,535 MiB** in device telemetry. Parameter placement was checked after load, each denoiser stage and decode for both clips.

[Managed I2V evidence and per-GPU placement](evidence/phase21-2/wan2.2-i2v-a14b-fp8-managed.json) · [Host memory samples](evidence/phase21-2/wan-i2v-host-memory.json) · [Managed vertical MP4](evidence/phase21-2/wan-i2v-managed-vertical.mp4) · [Full decode and checksums for the demo assets](evidence/phase21-2/final-media-validation.json)

The current approved commercial configurations use exact host, image, checkpoint, GPU count and resource contracts. No qualification is asserted for five RTX 4090s or six RTX 5080s on these models. GPU weight placement does not combine the cards into a single memory address space.

## Ubuntu image remediation

The already signed Ubuntu + CUDA replacement passed maximum-count independent CUDA tests on all four hosts: four mixed RTX 4080-series cards, five RTX 4090s, six RTX 5080s and five RTX 5080s. The replacement keeps CUDA 12.8.1 and the existing isolation profile. The fresh scan recorded 369 kernel advisories mapped to a header-only package. The content inspection found no executable kernel payload and zero image publication blockers.

[Rig 1](evidence/phase21-2/ubuntu-full-rig1.json) · [Rig 2](evidence/phase21-2/ubuntu-full-rig2.json) · [Rig 3](evidence/phase21-2/ubuntu-full-rig3.json) · [Rig 4](evidence/phase21-2/ubuntu-full-rig4.json) · [Fresh vulnerability assessment](evidence/phase21-2/ubuntu-image-assessment.json) · [Published signature and SBOM evidence](evidence/phase20-2/ubuntu-runtime-image-security.json)

The rebuilt Ollama candidate passed both image and SBOM vulnerability gates and was signed. Its guided request timed out after 60 seconds on an RTX 4090 and after 90 seconds on an RTX 4080 SUPER. The second probe confirmed that Ollama 0.40.24 had one loaded model runner. The scheduler released both allocations. The current commercial image remains in service. The signed replacement and the other legacy images still require runtime remediation or qualification.

[Ollama digest, signature, SBOM and scan evidence](evidence/phase21-2/ollama-image-security.json) · [Runtime qualification results](evidence/phase21-2/ollama-runtime-attempts.json)

## Regression and scope notes

- The PostgreSQL-enabled backend suite ran **580 tests** with two media-dependent skips. The signed ComfyUI image passed all **16 Creator Studio tests**, including media encoding and full frame decoding. TypeScript, both frontend production builds, the documentation bundle and examples passed. The npm production dependency and pinned PostgreSQL Python dependency audits each reported zero vulnerabilities. [Regression summary](evidence/phase21-2/regression-summary.json) · [Isolated browser acceptance](evidence/phase21-2/apps-final-fixture.json)
- The previous 15.54, 29.75 and 60.125-second vertical TI2V assemblies remain the measured long-form acceptance. Their full frame decoding and Stop/Start results are retained. The premium I2V test above is a representative two-scene probe. Native I2V duration is 3.0625 seconds per 49-frame clip at 16 fps. [Phase 21.1 long-form results](PHASE_21_1_APPS_FIRST_AND_MULTIGPU_AI_REPORT.md#physical-longer-video-acceptance)
- Black Forest Labs publishes FLUX.2 Klein 9B and FLUX.2 Dev weights under non-commercial terms. Managed hosting requires separate applicable rights. Qwen-Image-Edit, HunyuanVideo and LTX remain outside the newly qualified commercial scopes. [Klein 9B terms](https://huggingface.co/black-forest-labs/FLUX.2-klein-9B/blob/main/LICENSE.md) · [FLUX.2 Dev terms](https://huggingface.co/black-forest-labs/FLUX.2-dev/blob/main/LICENSE.md)
- Customer and administrator production acceptance requires an authorized signed-in customer session with existing approved credit and an owner session with MFA. Confirm one Apps deployment, Open Creator Studio, generation, MP4 download, Stop/Start, Terminate and read-only billing reconciliation. Review invoices, account controls and ownership with authorized fixtures.
- On an authorized iPhone in Safari and Android phone in Chrome, open Apps from the homepage, choose Video Generation and verify that the model cards appear before hardware and quote review. In a ready owned workspace, upload a PNG and inspect the preview. In Studio, generate a storyboard, edit and move a scene, and check that the keyboard leaves timeline actions reachable. Check the queue and play, seek and download an existing vertical MP4. Open the saved file in the device viewer. The browser results above used emulation.
- The independent external security assessment remains required before unrestricted public launch.

## Production handover

Release `phase21-2-creative-ee0be7e7f8` made Wan I2V-A14B available through **Apps → Video Generation → Wan 2.2 I2V-A14B FP8 → Review deployment → Creator Studio**. The signed quote was **$1.35/h** with five RTX 5080s, 35 vCPU, 80 GiB RAM and 920 GiB included SSD. The two measured jobs and their assembly represent about **$0.218** at that hourly rate. The actual bill includes all elapsed ready time. The release also switched new Ubuntu + CUDA deployments to the qualified replacement and verified signed maximum-count quotes on all four rigs. The fleet had no active claims when the rollout began.

The offsite backup service retries only against the final TCP-ready PostgreSQL process. Its new release verified integrity, a restore drill and the second encrypted replica immediately before activation. The rollback targets for commercial and gateway are `phase21-2-creative-4a1b840329`. Catalog rollback disables the I2V entries and restores the previous Ubuntu digest while retaining deployment snapshots and customer workspaces.

[Final production release and signed quotes](evidence/phase21-2/final-production-release.json) · [Verified encrypted backup](evidence/phase21-2/final-backup.json) · [Backup service release and rollback target](evidence/phase21-2/backup-readiness-release.json) · [Isolated PostgreSQL catalog activation and rollback](evidence/phase21-2/catalog-sql-validation.txt)

Release `phase21-2-creative-3d5ad80c20` added the Fast and High Quality labels inside the managed workspace. Production served the same Apps frontend asset tested in all six browser and theme combinations. Deployed gateway assets matched the Creator Studio browser fixture, including the premium vertical preview, required reference, and download path. The previous gateway and commercial release is `phase21-2-creative-ee0be7e7f8`.

[Workspace release](evidence/phase21-2/tier-production-release.json) · [Verified workspace release backup](evidence/phase21-2/tier-backup.json) · [Deployed gateway file checksums](evidence/phase21-2/installed-gateway.sha256) · [Creator Studio browser acceptance](evidence/phase21-2/creator-final-browser.json) · [I2V vertical preview](evidence/phase21-2/studio-i2v.jpg)

After the final capacity canary, all 20 cards had accepted shares in their current mining sessions. The four hosts reported zero new NVIDIA Xid errors, zero remaining GPU claims, zero unreleased test storage allocations and zero open or overlapping test usage intervals. All cards reported the configured 320 W power limit.

[Final fleet and usage reconciliation](evidence/phase21-2/final-fleet.json) · [Scheduler allocation history with hashed GPU identities](evidence/phase21-2/creative-allocation-history.json)

| Disposition | Scope |
| --- | --- |
| Qualified and commercially live | Model-first Apps, three advanced image and video profiles, local storyboarding for new Wan Creator Studio instances, and the signed Ubuntu + CUDA replacement |
| Implemented and awaiting runtime qualification | Signed patched Ollama candidate. Guided inference timed out on two physical GPU families. |
| Technically unsupported at tested settings | Four-RTX 5080 I2V test with one denoiser per device. The FP8 denoiser failed with a CUDA out-of-memory error. |
| Outside the measured commercial scope | Other large-model GPU counts and hosts, advanced image editing, and additional legacy image replacements |
| External acceptance remaining | Signed-in customer and administrator production checks, physical iOS and Android devices, and independent external security assessment |
