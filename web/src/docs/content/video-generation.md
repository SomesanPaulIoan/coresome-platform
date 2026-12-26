# Video generation with Wan

Coresome exposes reviewed Wan video workflows through the ComfyUI Video application. The workflow is bounded to qualified GPUs and model revisions; larger Wan variants and long-form output are not presented as supported when they have not passed that qualification.

## Objective

Generate a short text-to-video WebM clip with the qualified Wan 2.1 profile, inspect and download the output, and understand when the advanced Wan 2.2 text/image-to-video profile is available.

## Prerequisites

- An approved account with enough credit for a complete generation.
- A READY **ComfyUI — Video Generation** instance.
- Enough encrypted workspace for the model if it is customer-downloaded, temporary files and output.
- A source image if using the qualified Wan 2.2 image-to-video workflow.

## Recommended configuration

Start with one compatible GPU in the live application catalog. Wan 2.1 T2V 1.3B is a bounded 16 GB-class workflow qualified on the marketed GPU families. The pinned model set is roughly 9.8 GB, so 20 GiB of workspace is enough for the first run but leaves limited room for outputs and temporary files. Check the included quota before keeping multiple projects or models.

The advanced Wan 2.2 TI2V 5B workflow appears only where the live model catalog lists the exact GPU configuration; the RTX 4090 scope is one such measured profile. Do not deploy it on a different GPU and assume the control is equivalent.

## Supported GPU requirements

Use one GPU only for the guided Wan 2.1 workflow. The benchmark and qualification evidence does not support claiming transparent memory pooling across multiple GPUs, a 14B Wan rollout, 720p output or many-minute clips.

The reviewed Wan 2.1 control ranges are:

- width: 240–832 pixels in 16-pixel steps;
- height: 240–480 pixels in 16-pixel steps;
- frame count: 9, 17, 25 or 33;
- sampling steps: 4–40.

Wan 2.2 exposes the reviewed controls attached to that catalog entry. Use those values rather than copying a larger format from a model card.

## Step-by-step instructions

### 1. Deploy the video application

Open **Apps**, choose **ComfyUI — Video Generation**, select a compatible GPU and deploy. Once the state is **READY**, open the guided workspace.

### 2. Verify the model

Choose **Wan 2.1 T2V 1.3B** for the bounded text-to-video smoke test. Confirm that the card shows the model files ready. If the guided profile downloads them, wait for the reported byte count and verification to complete; do not start a second download in parallel.

### 3. Generate a first clip

Use a small first run such as 320 × 256, 9 frames and 4 steps. Enter a simple prompt, submit the workflow and watch the progress state. Model loading, prompt encoding and VAE decoding are distinct parts of the run; a first execution can take longer than a warm run.

For **Wan 2.2 TI2V 5B**, start in the [model catalog](/docs/model-catalog) and choose the tested single RTX 4090 configuration. Review the included 8 vCPU, 20 GiB system RAM and current SSD quota. Once READY, open the video application and start with **832 × 480, 49 frames and 20 steps** for text-to-video. A sample prompt is “A red tram rolls slowly along wet cobblestones at blue hour, fixed camera.” For image-to-video, upload a starting image under **Inputs** and use 16 steps at the same resolution and frame count. The reviewed checkpoint is provided by the read-only host cache. Outputs persist in the workspace across Stop and Start.

### 4. Inspect and download the result

Open **Outputs**. The qualified video result is a WebM file that the workspace can preview and download. Use **Download** for one clip or select multiple outputs for a streamed ZIP. Outputs are under `/workspace/ComfyUI/` and appear in File Manager.

### 5. Verify the file

From Web Terminal, list the generated file and bytes:

~~~bash
find /workspace/ComfyUI -type f \( -name '*.webm' -o -name '*.mp4' \) -printf '%p %s bytes\n'
nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv
~~~

Open or download the WebM and confirm that it decodes and contains the expected number of frames. A non-zero file size alone is not a complete quality check.

## Expected output

A successful first run produces a small, decodable WebM clip in the output folder. The qualification evidence records a meaningful range of run times for the 9-frame Wan 2.1 probe on the tested GPUs, but duration varies with resolution, frames, steps, cache state and GPU. Treat measured values as evidence for a tested configuration, not as a guaranteed runtime.

## Troubleshooting

- **Generation exceeds memory:** lower width, height, frame count or steps within the reviewed controls; do not combine GPUs and assume the model shards automatically.
- **Model download stalls:** check free workspace and network status, then retry the guided download. Do not start duplicate downloads.
- **Output will not decode:** inspect the task status and logs before retrying; verify that it is the intended WebM profile.
- **Wan 2.2 absent:** the current host/GPU/cache profile is not qualified for it. Use the available Wan 2.1 entry or choose a catalog configuration that explicitly lists Wan 2.2.
- **Custom workflow needed:** custom ComfyUI nodes and API nodes are disabled. Start from a reviewed profile; do not treat an unavailable custom workflow as a hidden feature.

## Cleanup

Download the clips you want to keep. Use **Stop** to keep the workspace without GPU billing, or **Terminate** to permanently remove the encrypted workspace. Closing the browser while a generation is running does not stop the instance.

## Cost considerations

The instance is billable while READY, including model load and idle time between short clips. If a long project has idle gaps, download intermediate results and Stop the instance. Starting again requires compatible capacity on the same host. Current included-resource quotes charge zero while stopped. Older instances keep their quoted SSD terms. See [Credits and hourly pricing](/docs/credits-and-pricing) and [Storage and data persistence](/docs/storage-and-persistence).
