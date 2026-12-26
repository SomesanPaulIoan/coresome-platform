# Phase 21.2 · Premium creative AI

## Rezumat executiv

Wan 2.2 T2V-A14B FP8 a produs un MP4 prin coada Creator Studio pe patru RTX 4090. Toate cele 49 de cadre au fost decodate la 16 fps, iar fișierul a rămas disponibil după Stop/Start. Al cincilea GPU a continuat minarea independent. Configurația folosește 32 vCPU, 80 GiB RAM și tariful GPU furnizat de oferta semnată.

Modelul este disponibil comercial în Founding Beta. Oferta verificată în producție a fost de **1,40 USD/oră**, cu 572 GiB SSD incluse în momentul verificării și 0 USD/oră pentru instanța oprită.

Instanțele Wan nou create includ generarea de storyboard direct în Studio. Planificarea folosește CPU-ul inclus, fără o alocare GPU separată. Testul integrat a generat trei scene în 43,91 secunde, apoi a randat vertical scena editată.

Qwen-Image-2512 FP8 este disponibil în Apps pe patru RTX 5080, cu o ofertă semnată de **1,08 USD/oră**. Apps are acum pagini distincte pentru alegerea modelului și pentru configurarea recomandată. Oferta completă poate fi consultată înainte de autentificare.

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
