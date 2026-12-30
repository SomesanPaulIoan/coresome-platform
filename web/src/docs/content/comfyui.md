# ComfyUI and image generation

ComfyUI is available through reviewed Coresome application profiles for image generation. The guided workspace exposes only approved models, bounded workflows and file-management actions; third-party, custom and external API nodes are disabled.

## Objective

Generate a small image from a reviewed workflow, optionally run image-to-image, save the result under `/workspace` and understand the limits of the current qualification.

## Prerequisites

- An approved account and enough credit for the planned run.
- One compatible GPU selected from the **ComfyUI — Image Generation** application.
- A READY instance and a source image if you plan to run image-to-image.

## Recommended configuration

One RTX 4080, RTX 4080 SUPER, RTX 4090 or RTX 5080 is sufficient for the qualified image profiles where listed. Check the quoted SSD capacity against checkpoint sizes and expected outputs.

The catalog distinguishes shared-cache models from customer-downloaded checkpoints. Shared weights are read-only. Your inputs, outputs, temporary files and any customer-downloaded model count against the instance quota.

## Supported GPU requirements

The image application has passed one-GPU qualification on its marketed scopes. Advanced profiles such as FLUX.2 Klein 4B FP8 are shown only on the exact GPU/host combination recorded in the live [model catalog](/docs/model-catalog). Do not assume the same model fits a 16 GB GPU because it fits a 24 GB GPU.

## Coresome Image Studio

Image Studio is a restricted workspace. If your account has access, [Image Generation](/apps/image) shows a hardware selector above the individual models. Existing single-model rentals keep their original tools. The instructions below cover the controls available for each rental. A missing control means the corresponding workflow is unavailable.

### Choose hardware and start

Pick a listed GPU and check its memory, included vCPUs, RAM and SSD. Use **Compare packages** to check locations, included models and resources. Choose **Review rental**. If the offer changes, review the updated terms before launching. **Specialist model workspaces** open separately and can have different hardware and tools. Each offer belongs to a specific host. Compare the signed hourly total and the stopped rate before launch. The original 4080 and the 4080 SUPER have separate offers. Access to one model on a GPU does not imply access to the full editor there.

Read the linked SDXL license and its use restrictions before confirming the rental. Open the image application from the dashboard when it reaches **Ready**. All Ready time counts, including time spent reviewing, editing and waiting between jobs. The processing cost beside a job is an estimate based on its duration. It is part of the rental, never an extra charge.

### Generate and switch models

Under **Generate**, describe your subject, lighting, framing and background. Choose a starting point or write your own prompt. Check the exact dimensions and try one image first. FLUX.2 Klein 4B FP8 runs four steps. For SDXL Base 1.0, Fast, Balanced, High Quality and Maximum Quality run 12, 25, 32 and 40 steps respectively on the current editor. Earlier versions omit High Quality. More steps take longer and may change details. Use **Advanced settings** to specify a seed. Leaving it blank chooses one at random.

Where the large Klein presets appear, **Quality** changes native dimensions at four sampling steps. Maximum Quality uses a 2048 × 2048 square. Start with a smaller draft to check composition. The camera angle or subject count can change at a larger size. Where listed, Z-Image Turbo and undistilled FLUX.2 Klein Base generate a single 1024 × 1024 canvas per job at 9 and 50 steps respectively. Use Klein 4B or SDXL for image editing. Check generated signs closely and use a text layer for exact spelling.

Open **Explore included models** to search by model name or use. Select another included model in the same inspector. The next job releases the previous model before loading the new one. Your composition stays open. Model changes do not create another instance. The first job after switching can take longer. For comparable results, keep dimensions and prompt fixed. The same seed need not reproduce the same picture across models or hardware.

Set **Images** for up to eight variations. Enter optional prompt variations on separate lines. The queue runs one image at a time. Open **Queue** to cancel, retry or compare a completed image. Successful results are kept in **Assets**. The first result opens on an empty canvas. Later results wait in the filmstrip while you keep editing.

### Select the image you want to work on

Click a thumbnail in the filmstrip or in **Assets**. The highlight identifies the active composition. Outside a field, Left and Right browse the filmstrip. In Assets, check the selected name, dimensions, source and available seed and prompt information. Checkboxes select stored files for batch actions without changing the open composition.

Each image keeps its layers, transformations and masks when you switch. Undo and Redo follow that image within the current session. Wait for **Saved** before refreshing. To remove an unused image, open another one, check the unused item and choose **Remove checked**. The editor protects active images and dependencies.

### Edit a photograph or product

Import an authorized still PNG, JPEG or WebP up to 16 MiB and 4096 pixels per side. Under **Edit with AI**, the current composition supplies one reference. For a different source, choose **As reference** in Assets. For a property, try **Architecture study**. A request for another angle may leave the viewpoint almost unchanged or invent unseen features. Check the roof, facade and pool against your source before using a result. Describe a single change. Match the source aspect ratio to avoid a centered crop. With SDXL, lower Strength to keep more of the composition. Check lettering, faces and product details at actual size.

For product photography, keep the original photograph on its own layer. Where available, open **Background → Remove background** for automatic subject selection. Review the transparent result in Queue. **Use cutout** adds the result to your project. To correct the mask, use **Refine last selection** while the source is unchanged. For plain backgrounds you can also select a connected backdrop by color. Check the pink selection closely around glass, hair, shadows and fine edges. Correct it using the eraser or brush. Grow, shrink or feather it before **Apply as layer cutout**. The cutout mask remains editable. Add a solid backdrop or generate a setting, choose its thumbnail and select **As backdrop**. Adjust the product layer’s position and shadow.

Under **Retouch**, paint the region at any zoom. Where masked generation is enabled, describe what should replace the selection. Compare the output, then use or discard it. Leave room around the subject and soften the boundary. If the result clips an object or introduces a seam, keep the original. Where **Remove object** appears, use it after painting the unwanted object. Include cast shadows and review the edges for traces of the old subject. A large object may require another attempt.

For **Generative expansion**, start with a small copy. Under **Canvas**, set padding in 64-pixel steps on one or more sides. For example, add 128 pixels left and right to a 768 × 768 image. Keep the final canvas within 1,048,576 pixels and 512 to 1536 pixels on each edge. Select **Prepare extension**, describe the surroundings and select **Extend image**. Check perspective and lighting where the images meet.

### Layers, inspection and restoration

Use **Layers** for images, text and shapes. Set a font, size, weight, alignment and color for exact text. Drag a layer or use its position fields. Hold Shift with an arrow to move ten pixels. Use the same move group to reposition several layers together. Hide, duplicate, lock or reorder layers as needed. Under **Canvas**, change crop offsets and dimensions. In **Enhance**, use the tone curve to adjust quarter tones, midtones and three-quarter tones separately. **Scale all** also resizes the content.

Use **Enhance** for non-destructive exposure, contrast, temperature, noise and sharpness controls. Start with small adjustments. On eligible rentals, use **Reduce mild noise** at original size for photographs up to 1536 pixels per side. Detail scaling accepts sources up to 1024 pixels per side. Check texture, eyes, edges, shadows and text before accepting an enhancement. It cannot recover evidence of details absent from the source.

On rentals with **Resolve**, choose **Preserve original** first. The model performs successive neural 2× passes and fits the result to the requested dimensions. Use **Product photography** for restrained edges, **Landscape** or **Maximum detail** for stronger texture and **Portrait** or **Restoration** to reduce noise. Keep a copy and compare fine text, hair, glass and skin at 100%, 200% and 400%. Extra sharpening can exaggerate grain. The restoration controls cannot prove what a missing feature originally looked like. At original size only the noise model runs.

On earlier rentals with **Method**, choose **Preserve** for a gentler learned correction or **Detail** for stronger texture and edge contrast. Adjust **Strength** and check the exact output dimensions and megapixels. These settings use Coresome Detail with optional Noise reduction. The original source stays in Assets. Under **Creative refinement**, setting up a separate SDXL variation can change faces, text, textures and product details. Describe your change, tune the strength and compare the variation before enlarging it.

**AI scale** keeps the original aspect ratio. A 16:9 image at a long edge of 3840 becomes 3840 × 2160. Square at 4096 becomes 4096 × 4096. Available targets depend on the rental and source size. If the 8K target appears, start with at least 2048 pixels square or a 1920 × 1080 source for widescreen. The corresponding outputs are 8192 × 8192 and 7680 × 4320. Portrait orientation is retained. For outputs above 4096 pixels, click the thumbnail to inspect the master. Fit uses a preview. Choose **100%** for original pixels, then **Download full PNG**. You can also use **Queue**. The editable layers stay at source size. Keep the tab open until the download finishes. If it fails, reopen Queue and retry the download before terminating. Changing dimensions under Export is conventional resizing. Only Generate creates a native image. More pixels cannot prove more faithful detail.

Choose **Compare** for a split view, side by side or a single version. Drag the divider to examine the same area. Use **1:1** for actual pixels, hold Space to pan and press 0 to fit. Use Ctrl or Command with Z to undo and Shift with the same shortcut to redo.

### Keep the project and deliver files

Use **Projects** to reopen a composition or save a copy. Wait for **Saved** before closing the tab or stopping. Ctrl or Command with S saves now. Undo history is local to your editing session. If a second tab saves first, make a copy of your changes. **Stop** releases compute and keeps encrypted local storage under your quoted terms. **Terminate** permanently removes the workspace. Closing the tab leaves the rental running.

Choose **Export** for the full composition, a selected layer or a normalized source PNG. Choose PNG for transparency, JPEG for opaque photography or WebP where supported. TIFF exports the browser composition losslessly at 8 bits per channel where listed. For JPEG and WebP adjust the quality slider before saving. Confirm the pixel dimensions. Keep your original file separately if you need camera metadata or the original color profile. Use **Assets** to search by prompt, mark favorites, organize collections and download a selection as a ZIP. ZIP files contain stored images. Choose **Export** for a composition with its layers rendered together.

If **Export editable project** is available, download the signed project before terminating. In another eligible workspace on the same account, select the archive under Projects, inspect the title and confirm import. Keep the original archive until you check the imported media. A missing asset, mismatched account or damaged archive requires the original media or a fresh export.

To use an image in Creator Studio Video, download a PNG. In an existing compatible video workspace, upload the PNG as a first frame, still or overlay. For a return trip, import a downloaded still into Image Studio. Each rental has its own files and billing.

### Recover from an interruption

Check Queue before resubmitting. A restart can interrupt processing. Reopen the project and retry failed jobs individually. For a memory error, reduce dimensions and retry once the engine is idle. For storage errors, download the project and remove only files you know are expendable. If a cache or model is unavailable, choose another listed model or contact support. No automatic substitution occurs.

## Step-by-step instructions

### 1. Deploy and open the workspace

Open **Apps**, choose **ComfyUI — Image Generation**, select a compatible GPU and deploy. When the state is **READY**, open the guided workspace. The application runs inside the workload container; opening it does not create a second reservation.

### 2. Choose a reviewed model and workflow

Open the **Models** or workflow panel and select a qualified entry. For a first smoke test, use a small image size and the simplest text-to-image workflow. The supported dimensions and parameters are shown before execution; do not send dimensions outside the listed controls.

### 3. Generate an image

Enter a prompt that describes the subject, composition and style. Start with a modest resolution and the lowest useful step count, generate one image and inspect the output. A first checkpoint load can take longer than the actual denoising run.

For image-to-image, upload a source image under **Inputs** or in the workflow's input area. The guided form accepts the approved format and reports the transfer before the worker starts. The result is written under `/workspace/ComfyUI/` so it is available to both the application and File Manager.

### 4. Download or reuse the result

Use **Download** on the result card or select one or more files under **Outputs** for a streamed ZIP. You can also browse `/workspace/ComfyUI/` in **File Manager**. The download is the actual generated file; no second copy is staged on the web server.

### 5. Run FLUX.2 Klein where offered

Open [Models](/docs/model-catalog), choose **FLUX.2 Klein 4B FP8**, and select the tested single RTX 5080 configuration. Review the included 7 vCPU, 16 GiB system RAM and current SSD quota before deploying. Once the instance is READY, open the image application and use **Fast** to generate one 1024 × 1024 image in four steps. Try a prompt such as “A glass observatory above a snowy valley at dawn, wide-angle photograph.” For an edit, open the image under **Inputs**, select image-to-image, and ask for one specific change such as a copper-green roof. Outputs persist in the workspace across Stop and Start. The reviewed checkpoint is already provided by the host cache.

### 6. Inspect GPU behavior

Open **Web Terminal** and run:

~~~bash
nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv
find /workspace/ComfyUI -maxdepth 3 -type f -printf '%p %s bytes\n' | head
~~~

The output should show the image worker using an allocated GPU process and indicate the saved files. The exact process names and memory readings are runtime diagnostics, not a performance guarantee.

## Expected output

The guided workspace shows a completed preview and measured run time, and the output file appears in `/workspace/ComfyUI/`. An image-to-image run produces a new file based on the uploaded source. If the model is not present, the guided card reports the actual download or verification state rather than claiming it is ready.

## Troubleshooting

- **Model cannot be selected:** it is not qualified for the current host/GPU or is disabled pending review. Select an available workflow or a larger qualified GPU.
- **Out of memory:** lower resolution or step count within the allowed range, use a smaller model, or move to a GPU with more VRAM and a matching qualification.
- **Upload fails:** check available SSD quota and retry the resumable transfer; confirm the file is not larger than the displayed limit.
- **Output is missing:** check the run status and `/workspace/ComfyUI/`; do not retry repeatedly if the worker is still busy.
- **Custom nodes unavailable:** custom, partner and API nodes are intentionally disabled for the guided product. Use a maintained qualified workflow or bring your own software through a terminal image only when you accept the compatibility work.

## Cleanup

Download the outputs you want to keep, then use **Stop** to release the GPU while keeping the workspace or **Terminate** to destroy it. Current included-resource quotes charge zero while the instance is stopped. Older instances keep the terms on their accepted quote. A READY instance still bills if you close the browser.

## Cost considerations

The GPU-hour charge covers the running instance, including model load, image generation and idle time. The current rate depends on the selected GPU and accepted quote. See [Storage and data persistence](/docs/storage-and-persistence) for retaining outputs and [Benchmark methodology](/docs/benchmark-methodology) for how measured generation times are recorded without turning them into guarantees.
