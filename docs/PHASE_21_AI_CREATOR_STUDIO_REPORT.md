# Phase 21 · AI Creator Studio and multi-scene video

## Rezumat executiv

Creator Studio extinde aplicația Wan 2.2 cu mod simplu și mod de editare pe scene. Testele fizice pe un RTX 4090 au validat rezoluția Portret 672 × 896, exportul vertical 9:16 la 468 × 832 și continuarea a trei scene folosind cadrele finale reale. Filmul rezultat are 179 de cadre, 24 fps și 7,46 secunde. Fișierele au rămas identice după Stop și Start. Coada folosește instanța închiriată, fără taxe separate pentru generare sau export.

## Baseline and scope

The observed production baseline was commercial release `phase20-2-mobile-cc60537`, gateway release `phase5-83c3024-20261220` and fleet agent `0.4.17`. The source baseline was `83761fb6e927af4e43e8cf598cf3ec3d75405315`. Phase 18–20.2 records identify one qualified Wan 2.2 TI2V 5B single RTX 4090 configuration on Rig 2 and the existing FLUX.2 Klein FP8 RTX 5080 scopes. This change uses the same signed Wan image, verified cache revision, 8 vCPU and 20 GiB RAM. The sampled canary received 149 GiB of encrypted workspace. [Phase 20.1](PHASE_20_1_FINAL_AI_COMMERCIAL_ENABLEMENT_REPORT.md) · [Phase 20.2](PHASE_20_2_FINAL_HARDENING_REPORT.md)

The Portrait preset was hard-coded to 672 × 896, while both the HTML input and the Python graph builder capped height at 704. ComfyUI’s Wan latent accepts aligned dimensions and separates the starting image from latent sampling. The original guided clamp was an application constraint. The new server capability contract drives the graph, browser controls and project validation. Creator Studio activates through an agent-written, read-only qualification setting bound to the exact host, GPU family and count, image digest, cache revision and resource package. Native 672 × 896 and 832 × 480 use 49 frames. Native 480 × 832 uses 49 or 81 frames. The vertical preset center-crops six pixels per horizontal edge to produce exact 9:16 at 468 × 832. The other size and crop choices are listed in the [video guide](../web/src/docs/content/video-generation.md).

## Measured physical video acceptance

| Workflow | Output | Frames at 24 fps | Playback | Job wall time | Export validation |
| --- | --- | ---: | ---: | ---: | ---: |
| Clip 1, uploaded image | 468 × 832 MP4 | 49 | 2.042 s | 25.879 s | 0.979 s |
| Clip 2, actual final frame | 468 × 832 MP4 | 49 | 2.042 s | 22.670 s | 0.765 s |
| Clip 3, actual final frame | 468 × 832 MP4 | 81 | 3.375 s | 39.413 s | 2.051 s |
| Manual Portrait, cancelled then retried | 672 × 896 MP4 | 49 | 2.042 s | 39.311 s | 0.601 s |
| Final assembly, straight cuts | 468 × 832 MP4 | 179 | 7.458 s | 1.692 s | 1.686 s |

The signed image supplies FFmpeg through PyAV. The export path uses H.264, YUV420p and a front-positioned MP4 index for preview and seeking. It decodes the final output to verify every frame, the format, the frame rate and the duration before publication. Source clips remain available. Playback costs use the instance’s existing billing record. The queue opens no scheduler allocation and writes no usage ledger. Temporary files, references, metadata and exports use the existing quota-controlled workspace. Studio retains 20% quota headroom for its own operations. The scheduler and storage backend independently enforce host capacity and the physical SSD reserve.

The integrated canary peaked at **23,772 MiB GPU memory**, **3,093,381,120 bytes of container memory** and **65 °C**. Retained Studio data measured **2,530,962 bytes** for the test project. The integrated job observations include preparation, generation and encoding. The native tests separately measured both text and image generation at portrait and vertical sizes. App restarts preserved the project, and the normal control-plane Stop/Start cycle preserved five MP4s byte-for-byte and retained the deployment’s SSH identity. [Native measurements](evidence/phase21/native-resolution.json) · [Integrated canary](evidence/phase21/creator-gpu.json)

The two continuation handoffs used the exact native final PNG as the next image input. The first demonstration uses a stylized alpine river with an amber sun and teal mountains. Adjacent clips retain the composition and palette. Object motion and terrain details drift within clips, especially in the longer final scene. The timeline uses cuts and can expose small changes at a scene boundary. [Contact sheet](evidence/phase21/continuity-contact-sheet.jpg) · [Vertical clip](evidence/phase21/vertical.mp4) · [Assembled video](evidence/phase21/connected.mp4)

## Queue, planning and account boundaries

- A per-instance SQLite queue records immutable job settings and request IDs. It runs one managed job at a time, verifies completion against the ComfyUI prompt ID, and supports cancellation, retries, duplicated settings and reconnects. A worker restart fails interrupted jobs and pauses queued jobs for explicit resume. The gateway revalidates the owning browser session and requires the scoped CSRF pair for Studio mutations.
- A project holds editable scenes, an independently versioned canvas and pinned output dependencies. Reordering or regenerating a predecessor can invalidate downstream references, while successful previous clips remain available. Assembly is independently retryable.
- Reference inputs use bounded safe decoding for PNG, JPEG and WebP, remove embedded metadata and preserve proportions with a crop or fit. FLUX.2 images can move between an owner’s instances through authenticated workspace download and upload. Project data, references and clips have no publicly readable media routes.
- Storyboarding uses a provider-neutral JSON schema and bounded validation retries. The local adapter uses an installed model in the customer’s existing approved Ollama workspace. Validated JSON can be imported, reordered and edited before separately authorizing GPU work. There is no external paid provider or implicit deployment.
- The local Qwen 2.5 Coder 7B canary on a qualified Rig 3 RTX 5080 produced three schema-valid scenes for an original sailboat story. The first Qwen 0.5B probes did not finish inside their bounded deadlines. The release exposes planning only on the tested Coder model. [Storyboard canary](evidence/phase21/storyboard-gpu.json) · [Ollama structured output reference](https://docs.ollama.com/capabilities/structured-outputs)
- The pre-generation review uses the immutable rental price, account spending and current available credit. Estimates come from measured runs at matching settings. The existing credit-exhaustion and lifecycle services retain authority over Stop, Start and termination.

## Release and remaining qualification

The release procedure stages immutable gateway and commercial directories, retains rollback releases and verifies the encrypted, restored and replicated production backup before switching. Agent delivery uses the existing authenticated channel with pinned archive SHA-256 and one idle rig at a time. [Deploy procedure](../scripts/phase21/deploy_studio.py)

The browser test runs the rendered Studio against a fixture using the physical canary’s MP4 files. It exercised keyboard submission, manual Portrait validation, replacement of an image, queue cancellation and retry, storyboard import and reordering, cost review, preview, download and reconnect in desktop Chrome and mobile Chrome emulation. The gateway ownership regression uses actual HTTP routing with isolated sessions. [Browser test evidence](evidence/phase21/browser.json) · [Simple dark](evidence/phase21/studio-simple-dark.jpg) · [Studio light](evidence/phase21/studio-project-light.jpg) · [Mobile light](evidence/phase21/studio-mobile-light.jpg)

The supported scope is one qualified Wan 2.2 device. The native length ceiling is 81 frames on the vertical canvas. This release offers no frame interpolation, crossfade, 1080p generation or multi-GPU inference. A mobile browser emulator verified playback of the same delivered H.264 assets. Physical iOS and Android handset checks remain separate. The 15-, 30- and 60-second checks in the [export verification](evidence/phase21/export-verification.json) repeat the measured source to test concatenation and decoding; only the 7.458-second demo is a new three-scene model generation.
