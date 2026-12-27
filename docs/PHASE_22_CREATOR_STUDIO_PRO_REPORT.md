# Creator Studio Pro engineering report

## Delivered in the workspace

Creator Studio now stores project versions, creation and modification times, target duration, export settings, reference categories, scene seeds, and past exports in the existing encrypted workspace. The editor supports autosave, duplication, archive and restore, drag-and-drop and keyboard ordering, batch selection, and switching between completed generations. Regenerating a predecessor marks affected downstream clips for review and keeps their existing outputs.

The bounded queue supports pausing after the active job, cancelling waiting jobs as a group, and retrying an interrupted render. The local storyboard provider falls back to a deterministic outline when its model output fails validation. The editor shows the fallback in its status and treats the requested runtime as an assembly target.

The export path uses H.264 and AAC with up to four local tracks. Tracks have trim, timeline offset, fade and volume controls. Background audio attenuates during narration. Scene captions have editable timing and can be previewed, burned in, or exported as SRT and VTT. Vertical, landscape and square presets can resize output to 720p or 1080p and convert it to 24 or 30 fps. Frame-rate conversion repeats or drops frames. It does not generate interpolated motion.

**Extend Video** submits a native final-frame continuation and its dependent assembly as one operation. It uses the current instance on models with qualified image conditioning. The original clips and earlier assemblies remain available. On a silent sequence, the assembly removes at most one nearly identical leading frame per seam. An edited sequence retains its audio and caption alignment. One-frame conditioning is the implemented generation path. Multi-frame and motion-specific conditioning require an additional measured scope.

The upstream Wan 2.2 TI2V and I2V generators each take one image. Passing earlier frames to the existing interface would need a different conditioning implementation. Wan-Animate follows preprocessed human pose and face motion, which does not establish a general camera-motion continuation mode. Wan2.1 VACE supports masked video-to-video input and is an Apache-2.0 candidate for qualifying a short visible motion prefix. That candidate has separate weights, runtime and memory requirements. The Studio exposes first-frame conditioning for the current model profiles. [Wan TI2V implementation](https://github.com/Wan-Video/Wan2.2/blob/main/wan/textimage2video.py) · [Wan I2V implementation](https://github.com/Wan-Video/Wan2.2/blob/main/wan/image2video.py) · [Wan-Animate usage](https://github.com/Wan-Video/Wan2.2#run-wan-animate) · [VACE model and runtime guide](https://github.com/ali-vilab/VACE#models)

**Long-form & Ambient Studio** repeats a completed clip or assembly within the existing quota, with a three-hour playback limit and a 4 GiB file limit. It remuxes H.264 and an optional existing AAC mix at whole-clip cuts. The editor compares the opening and closing frames to flag a likely visible cut. The loop retains the source cut.

## Native Wan 2.2 T2V-A14B qualification

| Native canvas | Native frames / fps | Playback | MP4 canvas | Physical result |
| --- | ---: | ---: | --- | --- |
| 832 × 480 | 49 / 16 | 3.0625 s | 832 × 480 native or 832 × 468 preset | Previously qualified at 226.268 s in the managed runtime |
| 832 × 480 | 121 / 16 | 7.5625 s | 832 × 468 exact 16:9 | New physical result, 823.416 s from worker start through export validation |
| 480 × 832 | 81 / 16 | 5.0625 s | 468 × 832 exact 9:16 | New physical result, 446.306 s from worker start through export validation |

The new case used **four RTX 4090s**, 32 vCPU, 80 GiB RAM and 572 GiB included workspace. Model load took 13.165 s. Denoising took 416.334 s. Peak device memory reported by the driver was **21,538 MiB** and peak GPU temperature was **71 °C**. The high- and low-noise denoisers, text encoder and VAE each retained their assigned GPU at all five placement checks. The output decoded all 81 frames. The fifth miner retained its container ID, configured power limits stayed unchanged, and the scheduler released the test instance.

The live catalog lists this four-GPU offer at **$1.40/h**. The measured 446.306 seconds corresponds to about **$0.174** of elapsed instance time at that rate. Actual usage includes the total READY period. Release `0.4.24-wan-native` admitted the measured 81-frame vertical tuple and retained the original 49-frame landscape preset. [New benchmark and sample](evidence/phase22/wan-native/480x832-81/) · [Prior landscape benchmark](evidence/phase21-2/wan-a14b-managed.json) · [Upstream Wan configurations](https://github.com/Wan-Video/Wan2.2/blob/main/wan/configs/__init__.py)

The measured vertical tuple was released on Rig 2 as agent `0.4.24-wan-native`. All five miner container identities and power limits remained unchanged through the agent rollout. The release was built from the already deployed Rig 2 source and verifies the unchanged Wan worker checksum. The previous agent release is `0.4.20`. [Production agent record](evidence/phase22/wan-native/production-agent.json)

The first 81-frame run completed its workload but failed the host-wide miner identity comparison after it overlapped a second internal canary. Both reservations subsequently reached TERMINATED with released storage. The clean serial run is the qualification record above. Run further Rig 2 canaries under the local qualification lock and admit only configurations with a complete decoded output and unchanged unrelated miners.

The first 121-frame landscape run passed native inference and the four-GPU residency checks. MP4 validation rejected its duration. The muxer's default millisecond movie clock can lose a fractional millisecond in the edit list. The physical rerun used the corrected 48 kHz movie clock and decoded all 121 frames in order at exactly 7.5625 seconds. Model load took 16.313 s and denoising took 783.482 s. The peak reported GPU memory was 23,030 MiB and the peak temperature was 73 °C. All four components stayed on their assigned GPUs. The fifth miner identity and all power limits stayed unchanged through cleanup. At $1.40/h, the measured processing interval corresponds to about $0.320 of instance time. [121-frame benchmark and sample](evidence/phase22/wan-native/832x480-121/)

Agent `0.4.25-wan-native` activated the 121-frame landscape preset and retained the 49-frame landscape and 81-frame vertical presets. The rollout verified the exact exporter and worker hashes, preserved all five miner identities and power limits, and retained `0.4.24-wan-native` for rollback. [121-frame production release](evidence/phase22/wan-native/production-agent-121.json)

## Physical video extension

The Lantern Cove canary ran on one RTX 4090 with 8 vCPU, 20 GiB RAM and 143 GiB included workspace. A local storyboard was generated and reordered. Nine 81-frame clips at 24 fps produced a **30.208-second** 9:16 sequence. The queue confirmed eight exact native frame handoffs and removed four near-duplicate frames. It cancelled an active GPU job, rendered subsequent clips, preserved the earlier cut when regenerating the final extension, and verified 21 saved outputs across Stop/Start. The four unrelated miner identities and power limits stayed unchanged.

The 720 × 1280 narrated export contains 906 decoded frames at 30 fps. The audio track differed from the video track by 8.333 ms. The three caption starts share the timeline offsets used by the licensed English narration, and the original surf ambience was synthesized locally. Individual clip generation took 38.3–50.21 seconds. The 559.036-second canary sequence included storyboard operations, cancellation, regeneration, assembly and export. Those timings are separate from the complete READY billing interval. [Narrated demonstration](evidence/phase22/lantern-cove/flight-captioned.mp4) · [Physical run](evidence/phase22/lantern-cove/gpu.json) · [Playback and caption verification](evidence/phase22/lantern-cove/export-verification.json)

Across the eight cuts, the mean RGB change was 1.298–2.150 on a 0–255 scale at 72 × 128. The horizon and island generally carry through the cuts. The apparent speed varies across clips. Aircraft enter and leave the shot, and the final clip develops unwanted lettering and a darker water palette. This sample demonstrates temporal assembly and visual handoff, with visible motion and content drift over repeated extensions. [Seam contact sheet](evidence/phase22/lantern-cove/seams.jpg) · [Sequence review](evidence/phase22/lantern-cove/sequence-review.jpg)

## Export and narration evidence

The signed creative runtime assembled a **2:59:59.667** MP4 from the prior RTX 4090 three-scene sample. It copied 259,192 video packets into an 891,395,634-byte MP4 and verified playback at the first and final loop boundaries. The test ran with 2 CPU, 1 GiB RAM and no network. A separate shorter test verified that AAC remains synchronized across repeated cuts. [Three-hour media test](evidence/phase22/ambient-three-hours.json)

The 1080p vertical export rescaled a prior RTX 4090 clip from 468 × 832 to 1080 × 1920 and converted playback from 24 to 30 fps. It decoded all 61 output frames. A separate 60 fps FFmpeg motion interpolation experiment retained the original size, decoded all 122 output frames, and took 16.373 seconds on one logical EPYC CPU. The 60 fps filter was evaluated offline and is outside the customer export presets. [1080p export](evidence/phase22/export-1080/) · [60 fps interpolation experiment](evidence/phase22/interpolation/)

The narration evaluation used a pinned Piper 1.7.0 engine release and the retrained English Joe preset with a CC0 source dataset and CC0 base-voice dataset. The engine is GPL-3.0-or-later. The publisher separately documents model and recording rights. Original text was synthesized on CPU and uploaded as a WAV for the export experiment. Hosted voice activation still requires a reviewed voice distribution, notices and a scanned runtime. [Piper licensing](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/LICENSING.md) · [Pinned English voice card](https://huggingface.co/rhasspy/piper-voices/blob/cf910fb59f1d79ab3b625a63993a108751c6c25d/en/en_US/joe/medium/MODEL_CARD)

The isolated CPU test loaded the English model in 368 ms and synthesized 2.194 seconds of 22,050 Hz speech in 155 ms. The reviewed German, Romanian and Spanish preset candidates have CC0 training chains in the publisher's record. French MLS lists a CC BY 4.0 dataset. Only the English preset completed this evaluation. [English sample metrics and artifact checksums](evidence/phase22/piper-english-cpu.json) · [Publisher's voice provenance](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/COMMERCIAL_USE.md)

The signed creative image already supplies the PyAV/FFmpeg and x264 runtime. Further runtime distribution requires preserving its existing license notices and source obligations. The narration and audio editor use authorized input files. No music-generation checkpoint was admitted. [FFmpeg license information](https://www.ffmpeg.org/legal.html)

## Additional creative models

The existing FLUX.2 Klein 4B FP8 and Qwen-Image-2512 FP8 offers remain the measured image scopes. The FLUX.2 Klein 4B model card lists Apache-2.0 weights and multi-reference editing. The same publisher lists separate terms for Klein 9B. Qwen-Image-Edit-2511 lists Apache-2.0 and is a candidate for exact checkpoint, placement and output review. No new image-editing scope was measured here. [FLUX.2 Klein 4B FP8](https://huggingface.co/black-forest-labs/FLUX.2-klein-4b-fp8) · [Qwen-Image-Edit-2511](https://huggingface.co/Qwen/Qwen-Image-Edit-2511)

The production acceptance record tracks deployment, further native durations, the drone-flight demonstration, and customer-session verification. [Production acceptance](PHASE_22_23_PRODUCTION_ACCEPTANCE.md)
