# Creator Studio Pro engineering report

## Delivered in the workspace

Creator Studio now stores project versions, creation and modification times, target duration, export settings, reference categories, scene seeds, and past exports in the existing encrypted workspace. The editor supports autosave, duplication, archive and restore, drag-and-drop and keyboard ordering, batch selection, and switching between completed generations. Regenerating a predecessor marks affected downstream clips for review and keeps their existing outputs.

The bounded queue supports pausing after the active job, cancelling waiting jobs as a group, and retrying an interrupted render. The local storyboard provider falls back to a deterministic outline when its model output fails validation. The editor shows the fallback in its status and treats the requested runtime as an assembly target.

The export path uses H.264 and AAC with up to four local tracks. Tracks have trim, timeline offset, fade and volume controls. Background audio attenuates during narration. Scene captions have editable timing and can be previewed, burned in, or exported as SRT and VTT. Vertical, landscape and square presets can resize output to 720p or 1080p and convert it to 24 or 30 fps. Frame-rate conversion repeats or drops frames. It does not generate interpolated motion.

**Extend Video** submits a native final-frame continuation and its dependent assembly as one operation. It uses the current instance on models with qualified image conditioning. The original clips and earlier assemblies remain available. On a silent sequence, the assembly removes at most one nearly identical leading frame per seam. An edited sequence retains its audio and caption alignment. One-frame conditioning is the implemented generation path. Multi-frame and motion-specific conditioning require an additional measured scope.

**Long-form & Ambient Studio** repeats a completed clip or assembly within the existing quota, with a three-hour playback limit and a 4 GiB file limit. It remuxes H.264 and an optional existing AAC mix at whole-clip cuts. The editor compares the opening and closing frames to flag a likely visible cut. The loop retains the source cut.

## Native Wan 2.2 T2V-A14B qualification

| Native canvas | Native frames / fps | Playback | MP4 canvas | Physical result |
| --- | ---: | ---: | --- | --- |
| 832 × 480 | 49 / 16 | 3.0625 s | 832 × 480 native or 832 × 468 preset | Previously qualified at 226.268 s in the managed runtime |
| 480 × 832 | 81 / 16 | 5.0625 s | 468 × 832 exact 9:16 | New physical result, 446.306 s from worker start through export validation |

The new case used **four RTX 4090s**, 32 vCPU, 80 GiB RAM and 572 GiB included workspace. Model load took 13.165 s. Denoising took 416.334 s. Peak device memory reported by the driver was **21,538 MiB** and peak GPU temperature was **71 °C**. The high- and low-noise denoisers, text encoder and VAE each retained their assigned GPU at all five placement checks. The output decoded all 81 frames. The fifth miner retained its container ID, configured power limits stayed unchanged, and the scheduler released the test instance.

The live catalog lists this four-GPU offer at **$1.40/h**. The measured 446.306 seconds corresponds to about **$0.174** of elapsed instance time at that rate. Actual usage includes the total READY period. The source change enables only this exact vertical native tuple and retains the existing landscape tuple. Other candidate lengths and canvases require the same admission checks. [New benchmark and sample](evidence/phase22/wan-native/480x832-81/) · [Prior landscape benchmark](evidence/phase21-2/wan-a14b-managed.json) · [Upstream Wan configurations](https://github.com/Wan-Video/Wan2.2/blob/main/wan/configs/__init__.py)

The measured vertical tuple was released on Rig 2 as agent `0.4.24-wan-native`. All five miner container identities and power limits remained unchanged through the agent rollout. The release was built from the already deployed Rig 2 source and verifies the unchanged Wan worker checksum. The previous agent release is `0.4.20`. [Production agent record](evidence/phase22/wan-native/production-agent.json)

The first 81-frame run completed its workload but failed the host-wide miner identity comparison after it overlapped a second internal canary. Both reservations subsequently reached TERMINATED with released storage. The clean serial run is the qualification record above. Run further Rig 2 canaries under the local qualification lock and admit only configurations with a complete decoded output and unchanged unrelated miners.

The first 121-frame landscape run passed native inference and the four-GPU residency checks. MP4 validation rejected its duration. The muxer's default millisecond movie clock can lose a fractional millisecond in the edit list, so the candidate export now uses a 48 kHz movie clock. A regression in the signed runtime verifies a decoded 121-frame export at exactly 7.5625 seconds. The production duration table remains gated on a complete physical rerun.

## Export and narration evidence

The signed creative runtime assembled a **2:59:59.667** MP4 from the prior RTX 4090 three-scene sample. It copied 259,192 video packets into an 891,395,634-byte MP4 and verified playback at the first and final loop boundaries. The test ran with 2 CPU, 1 GiB RAM and no network. A separate shorter test verified that AAC remains synchronized across repeated cuts. [Three-hour media test](evidence/phase22/ambient-three-hours.json)

The narration evaluation used a pinned Piper 1.7.0 engine release and the retrained English Joe preset with a CC0 source dataset and CC0 base-voice dataset. The engine is GPL-3.0-or-later. The publisher separately documents model and recording rights. Original text was synthesized on CPU and uploaded as a WAV for the export experiment. Hosted voice activation still requires a reviewed voice distribution, notices and a scanned runtime. [Piper licensing](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/LICENSING.md) · [Pinned English voice card](https://huggingface.co/rhasspy/piper-voices/blob/cf910fb59f1d79ab3b625a63993a108751c6c25d/en/en_US/joe/medium/MODEL_CARD)

The isolated CPU test loaded the English model in 368 ms and synthesized 2.194 seconds of 22,050 Hz speech in 155 ms. The reviewed German, Romanian and Spanish preset candidates have CC0 training chains in the publisher's record. French MLS lists a CC BY 4.0 dataset. Only the English preset completed this evaluation. [English sample metrics and artifact checksums](evidence/phase22/piper-english-cpu.json) · [Publisher's voice provenance](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/COMMERCIAL_USE.md)

The signed creative image already supplies the PyAV/FFmpeg and x264 runtime. Further runtime distribution requires preserving its existing license notices and source obligations. The narration and audio editor use authorized input files. No music-generation checkpoint was admitted. [FFmpeg license information](https://www.ffmpeg.org/legal.html)

## Additional creative models

The existing FLUX.2 Klein 4B FP8 and Qwen-Image-2512 FP8 offers remain the measured image scopes. The FLUX.2 Klein 4B model card lists Apache-2.0 weights and multi-reference editing. The same publisher lists separate terms for Klein 9B. Qwen-Image-Edit-2511 lists Apache-2.0 and is a candidate for exact checkpoint, placement and output review. No new image-editing scope was measured here. [FLUX.2 Klein 4B FP8](https://huggingface.co/black-forest-labs/FLUX.2-klein-4b-fp8) · [Qwen-Image-Edit-2511](https://huggingface.co/Qwen/Qwen-Image-Edit-2511)

The production acceptance record tracks deployment, further native durations, the drone-flight demonstration, and customer-session verification. [Production acceptance](PHASE_22_23_PRODUCTION_ACCEPTANCE.md)
