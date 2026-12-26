# Phase 21.2 · Premium creative AI

## Rezumat executiv

Wan 2.2 T2V-A14B FP8 a produs un MP4 prin coada Creator Studio pe patru RTX 4090. Toate cele 49 de cadre au fost decodate la 16 fps, iar fișierul a rămas disponibil după Stop/Start. Al cincilea GPU a continuat minarea independent. Configurația folosește 32 vCPU, 80 GiB RAM și tariful GPU furnizat de oferta semnată.

Modelul este disponibil comercial în Founding Beta. Oferta verificată în producție a fost de **1,40 USD/oră**, cu 572 GiB SSD incluse în momentul verificării și 0 USD/oră pentru instanța oprită.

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
