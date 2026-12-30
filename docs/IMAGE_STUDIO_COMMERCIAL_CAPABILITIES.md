# Coresome Image Studio

**Create. Edit. Imagine.** Restricted Founding Beta, release image-28.2, 30 December 2026.

Open [Image Generation](https://coresome.eu/apps/image) after normal sign-in. The founder and two currently approved beta accounts have the studio selector. New membership requires authorization. The current [customer guide](../web/src/docs/content/comfyui.md) covers launch through export and recovery. No payment, extra rental or external generation service is triggered by switching tools.

## Signed offers and availability

| One GPU | USD/hour | VRAM class | Observed included vCPU / RAM GiB / SSD GiB | Generator choices |
| --- | ---: | ---: | --- | --- |
| RTX 4080 | 0.18 | 16 GB | 10 / 16 / 327 | Klein, SDXL |
| RTX 4080 SUPER | 0.20 | 16 GB | 10 / 16 / 327 | Klein, SDXL |
| RTX 5080 | 0.27 | 16 GB | 7 / 16 / 173 or 8 / 16 / 217 | Klein, SDXL, Z-Image Turbo, Klein Base |
| RTX 4090 | 0.35 | 24 GB | 8 / 20 / 139 | Klein, SDXL, Z-Image Turbo, Klein Base |

Capacity is a [point-in-time observation](evidence/phase28-1/postcheck.json). The signed review screen is authoritative. Check the Ready rate and stopped storage terms. All Ready time counts, including time spent editing, inspecting the canvas and waiting between jobs. A processing-equivalent amount is part of that total. Closing the tab does not stop the rental. Stop retains the encrypted workspace under the quote's storage terms. Terminate deletes the workspace. Download the project and final files first.

## Choosing a tool

| Goal | Start here | Limits and review |
| --- | --- | --- |
| Quick concept or instruction edit | FLUX.2 Klein 4B FP8, 4 steps | One reference. For text generation the larger presets reach 1536 × 1024, 1024 × 1536, 1536² and 2048². Edits use standard sizes. |
| Variations, local changes or expansion | SDXL Base 1.0, available on all four families | Four presets at 12, 25, 32 and 40 steps. Supported dimensions are capped at 1,048,576 pixels. Prompt, negative prompt, guidance and applicable strength controls. Check the required use restrictions before launching. |
| New photographic composition | Z-Image Turbo, 9 steps, or undistilled FLUX.2 Klein Base, 50 steps | 1024² text only. BF16 on 4090 and FP8 weight conversion on 5080. Base can take longer. Use real text layers for lettering. |
| Cut out a subject | Background → Remove background | BiRefNet Lite followed by editable mask correction. Inspect hair, glass, reflected light and shadows. Add a solid, imported or generated backdrop behind the original subject. |
| Remove an object | Retouch → mark the region → Remove object | A manual selection guides reconstruction. Leave context on both sides. Inspect for color changes and repeated texture. Unselected pixels are preserved at the working size. |
| Expand the canvas | Canvas → set margins → Prepare extension | Four edges, rectangular center, bounded by the working canvas and available context. Distant regions can be invented. |
| Print or web finishing | Enhance → Resolve, then inspect the full PNG in Queue | Preserve, Portrait, Landscape, Product photography, Restoration and Maximum detail are strength profiles. Original-size denoise uses Noise. Optional creative SDXL refinement is separate and can alter content. |
| Edit reliable typography | Layers → Text | Image, shape and text layers, movement groups, masks, blending, locks, transformations, alignment and tone controls. Use the same installed font families on the destination. |
| Batch or reuse | Assets and Queue | Up to eight variations per submission. Jobs run serially. Search, favorites, collections, selected ZIP, batch resizing, cutouts and enhancement. Review failed items individually. |
| Continue on another rig | Projects → Export editable project | Signed archives import only for the owning account. A QA archive cannot be imported by the founder. Import the PNG to create a fresh project under a different account. |
| Animate the result | Download PNG and import it into an authorized Creator Studio Video workspace | Video uses its own terms, dimensions and billing. The verified video used a square crop. An exported still can return through Image Studio import. |

## Resolution, color and privacy

Resolve can enlarge up to 8192 pixels on the long side. Above 4096 pixels the source must be at least one quarter of the target on its long side. For an 8192 square use at least 2048 square, or use at least 1920 × 1080 for 7680 × 4320. The aspect ratio is maintained. Use Queue to open and download the master. The editable canvas remains at source size. High magnification may reveal source blur or enhanced grain.

Standard composition or layer export is 16–4096 pixels per side. PNG and 8-bit TIFF are lossless choices, JPEG is opaque and WebP depends on browser encoding. Only PNG is qualified for the larger master download. Canvas processing uses browser sRGB. Source metadata and arbitrary ICC profiles are not preserved. Keep the camera original separately. Uploads accept still PNG, JPEG and WebP within 16 MiB and 4096 pixels per side. An archive can also retain earlier project media subject to its separate limits and available encrypted storage.

[Hardware measurements](IMAGE_STUDIO_HARDWARE_QUALIFICATION.md) · [Quality evidence](IMAGE_STUDIO_8K_QUALITY_REPORT.md) · [Rights and checkpoint register](IMAGE_STUDIO_MODEL_LICENSE_REGISTER.md)
