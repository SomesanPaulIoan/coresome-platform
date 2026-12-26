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
