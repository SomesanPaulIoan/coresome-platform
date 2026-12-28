# Creator Studio audio qualification

## December 28, 2026 verification update

This update covers the signed, account-restricted acceptance deployment. Earlier measurements and release decisions below remain a record of the preceding build. See the [current requirements and release decision](PHASE_25_1_ACCEPTANCE.md).

### Local generation and rights

The protected, versioned [ACE-Step manifest](../models/candidates/ace-step-1.5-turbo.json) points to the [Comfy-Org checkpoint](https://huggingface.co/Comfy-Org/ACE-Step-1.5/tree/371bb1680f8c88d8c1083f6ffb6330d3d55bff76). The installation checks the pinned revision, file size and SHA-256 against the publisher's LFS metadata before requesting a cache reservation. The scheduler accounts for local disk, and the workspace sees an approved read-only mount. No credentials or external generation service are used. The checkpoint contains the turbo diffusion model, audio VAE and Qwen-derived text and language components. The [ACE model](https://huggingface.co/ACE-Music/Ace-Step1.5) and [implementation](https://github.com/ACE-Music/ACE-Step-1.5/blob/main/LICENSE) specify MIT terms. The packaged distribution declares Apache-2.0. The independent [Qwen3 0.6B planner](https://huggingface.co/Qwen/Qwen3-0.6B) also specifies Apache-2.0. These licenses permit commercial hosted use subject to the applicable notice and attribution conditions. Preserve applicable copyright, license, change and NOTICE information for redistribution. No rights in a particular generated track are guaranteed.

[Effect generation](../coresome/creator_effects.py) is local AI-directed procedural synthesis. It uses a constrained CPU language model to interpret descriptions, then computes an original stereo waveform from oscillators, noise, envelopes and filters. It covers surf, wind, rain, birds, footsteps, thunder, whooshes and impacts. It does not use a recorded sample library. The first planner could choose a whoosh for an ocean request. A correction constrained clearly named families before acoustic planning. The repeated surf tests used this version. No general-purpose neural waveform generator for arbitrary sounds is advertised.

[Voice engine notices](../containers/creator-narration/NOTICES.md) cover Piper 1.7.0, the pinned voice presets and third-party notices. The runtime verifies the read-only bundle and only offers approved voices. No new voice models, imitation or cloning permissions were introduced.

### Physical evidence

[1 × 4090](evidence/phase25-1/high1/review.json), [1 × 4080 SUPER](evidence/phase25-1/super3/review.json), [1 × 5080](evidence/phase25-1/bw1/review.json), [4 × 4090](evidence/phase25-1/proada1/review.json) and [5 × 5080](evidence/phase25-1/probw2/review.json) produced 10, 30 and 60 second instrumentals. All three durations are native generations in the measured music workflow. Review decoded the files, checked sample counts, distinct stereo channels, peak and RMS. These are engineering checks. They do not establish aesthetic or rights clearance for external distribution. See [times and limits](PHASE_25_CREATIVE_WORKSPACE_MATRIX.md).

## Previous release record

**Release decision, 28 December 2026** — Two private music generations completed on Coresome hardware. No commercial music or sound-effect profile is active. The current product retains audio imports, subtitles, mixing and the voices authorized on each runtime.

## Rights and deployment

The upstream [ACE-Step 1.5 model card](https://huggingface.co/ACE-Music/Ace-Step1.5) identifies MIT licensing and discusses commercial output use. The [upstream implementation license](https://github.com/ACE-Music/ACE-Step-1.5/blob/main/LICENSE) permits commercial use subject to keeping the copyright and permission notice. The actual input was the [Comfy-Org checkpoint at revision 371bb168](https://huggingface.co/Comfy-Org/ACE-Step-1.5/tree/371bb1680f8c88d8c1083f6ffb6330d3d55bff76), whose repository metadata declares Apache-2.0. The [ComfyUI workflow](https://docs.comfy.org/tutorials/audio/ace-step/ace-step-v1-5) describes local execution.

These are permissive terms for hosted use. A repack label alone cannot relicense someone else's components. Before distributing a cache or image, preserve the upstream notices and the Apache license, attribution, applicable NOTICE contents and changes. Verify the bundled encoder, language model and decoder provenance and notices against the exact repack. No weights are included in Git or the review package. Model permissions give no assurance that any specific generation is free of third-party rights. Only original, descriptive instrumental prompts were tested. There was no external generation service, reference recording or customer music in these probes.

## Checkpoint and worker

[Candidate manifest](../models/candidates/ace-step-1.5-turbo.json) records 10,025,478,736 bytes and SHA-256 `67b0f43aa5c51c840bd0228e6a935d8ff416ec87e5df2fc0637da17a561252bc`. The [worker](../coresome/creator_music.py) verifies the bytes before deserialization, imports the installed ComfyUI components, generates an instrumental and checks finite stereo samples, rate and duration. The application requires an authorized read-only cache and exact deployment scope. A private QA transfer into a temporary encrypted volume never authorizes a customer cache.

| Run | Allocation | Weight load | Render including load | Worker wall time | Peak allocated CUDA bytes | RMS |
|---|---|---:|---:|---:|---:|---:|
| [Standalone](evidence/phase25/ace-4090.json) | 1 × 4090 | 4.220 s | 11.645 s | 30.033 s | 12,150,825,984 | 0.07780 |
| [After Wan](evidence/phase25/wan-4090.json) | 4 × 4090, one used | 5.530 s | 14.328 s | 41.800 s | 12,152,267,776 | 0.11407 |

Both outputs contain 1,440,000 samples per channel, 48 kHz stereo, 30 seconds. The first transfer took 24.105 s, billed only as part of the one internal READY interval. The second worker ran after the Wan queue closed in the same four-card allocation. These calls measured the model worker. Neither used the customer soundtrack button. Technical sample checks and peak analysis passed. Human listening, rights clearance for any public demo, normal cache deployment, browser regeneration and cancellation, and a second hardware family remain outstanding.

## Effects and voice

[OpenMOSS SoundEffect v2.0](https://huggingface.co/OpenMOSS-Team/MOSS-SoundEffect-v2.0/tree/517659da401f2702565ddafda9379efc7ccfc6ab) declares Apache-2.0. The candidate requires an additional inference pipeline and contains a .pth component. There is no qualified, pinned loader in the deployed signed runtime. No remote model code was executed. There is no SFX generator claim or substitute ambience file. The editor supports imported effects and ambient tracks independently of that gate.

The existing [narration bundle](../coresome/creator_narration.py) exposes English, Romanian, German, Spanish and French on a compatible signed image. Voice preview, cue timing and subtitle insertion reuse the existing restrictions. A voice present on one image is not automatically licensed or installed in another. No voice cloning or third-party speech service was added.

## Signed-in acceptance results

The [production browser report](evidence/phase25-1/production-browser.json) covers the three gated configurations. The approved Essential customer generated independent 10-second music and surf, added them to separate tracks, then chose **Regenerate** for each. The two alternate files had distinct seeds and SHA-256 values. The previous takes remained in the library. Five narration presets returned playable previews. The English narration and timing text appeared as independent tracks in the [editor](evidence/phase25-1/browser/voice.png).

For First Light, 60 seconds of music took 35.652 seconds and 34 seconds of surf took 9.023 seconds. The downloaded film includes both after gain adjustment, offset, fades, mixing and AAC encoding. The [record](evidence/phase25-1/first-light.json) includes the correlation, sample peak and exact source hashes. Subjective listening was unavailable in this session. No voice or output is licensed for impersonation by this test.
