# Creator Studio audio qualification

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
