# ComfyUI Image Generation Quickstart

ComfyUI Image Generation is a browser workspace for creating and editing
images on a dedicated Coresome GPU. You do not need Linux, Docker, a terminal
or a personal SSH key.

## Deploy

1. Sign in at the Coresome website and open **Apps**.
2. Select **ComfyUI — Image Generation** and click **Deploy**.
3. Accept the recommended GPU or choose another qualified configuration. One
   RTX 4080, RTX 4080 SUPER, RTX 4090 or RTX 5080 is sufficient for this
   profile; the catalog checks live capacity and the exact host scope.
4. Keep or increase the encrypted local SSD. Each GPU includes 20 GiB; the SD
   1.5 checkpoint is 4.27 GB and outputs also count against the quota.
5. Name the instance and click **Deploy application**. No SSH key is needed.

When the application health check passes, the instance page shows **Open
ComfyUI**. Opening this tab does not create another GPU reservation.

## Generate the first image

1. Open the **Models** section and select **Download model** for Stable
   Diffusion 1.5. The bar shows actual downloaded and verified bytes.
2. In **Generate**, leave the workflow on **Generate image**, enter a prompt
   and run the workflow. A 256 × 256 image is useful for a quick check;
   supported dimensions are 256–1024 in 64-pixel steps.
3. The result appears in the workspace preview. Use **Download result** or
   open **Outputs** and select the file's **Download** button.

For image-to-image, upload a source image in **Image-to-image** or upload it
under **Inputs** and use **Use in workflow**. For upscaling, choose **Upscale**
and upload a source image; upscale uses Lanczos 2× and does not require a
downloaded diffusion checkpoint.

## Inputs and outputs

The **Inputs** tab supports drag-and-drop and a standard multi-file picker.
Up to three files upload at once in resumable chunks, with measured speed and
progress. Cancel removes the transfer; **Resume** or **Retry** asks the
container for its confirmed offset and continues. The storage card shows used
and available capacity for the encrypted workspace.

The **Outputs** tab shows image thumbnails and playable video previews.
Select one or more results and use **Download ZIP** for a direct streamed
download, or use the one-click **Download** button on each card. All files are
under `/workspace/ComfyUI/` and are also visible in the instance's normal
**File Manager**.

## Qualification and limits

The same signed ComfyUI image passed real one-GPU tests on all five Coresome
host/GPU scopes: RTX 4080 and RTX 4080 SUPER on Rig 1, RTX 4090 on Rig 2, and
RTX 5080 on Rigs 3 and 4. Tests covered SD 1.5 download and SHA-256
verification, text-to-image, image-to-image, upscaling, thumbnails, direct
download, ZIP integrity and termination cleanup. The RTX 4080 qualification
run also verified that the installed model and workspace survived Stop/Start.

Only reviewed guided workflows are exposed. Third-party ComfyUI custom nodes,
partner nodes and external API nodes are disabled. A single requested GPU
provides its own physical VRAM; aggregate memory across separate GPUs is not
presented as one automatically unified pool. The checkpoint is CreativeML
OpenRAIL-M; review its model card and acceptable-use terms before using it.

ComfyUI's upstream source is GPL-3.0. The application image is qualified for
controlled Coresome operation, but external distribution and commercial
offering obligations still require legal review before unrestricted public
launch.

Model files and outputs persist across Stop/Start and Restart and are destroyed
on permanent Terminate. Local SSD is not a backup service.
