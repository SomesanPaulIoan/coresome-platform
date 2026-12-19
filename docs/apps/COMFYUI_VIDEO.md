# ComfyUI Video Generation Quickstart

ComfyUI Video Generation creates short videos from text prompts using a
bounded native Wan 2.1 T2V 1.3B workflow on a dedicated Coresome GPU.

## Deploy

1. Open **Apps** and select **ComfyUI — Video Generation**.
2. Choose a compatible live GPU. One qualified RTX 4080, RTX 4080 SUPER, RTX
   4090 or RTX 5080 is supported; no SSH key is required.
3. Plan for approximately 9.15 GiB of model files in addition to outputs and
   temporary files. The included 20 GiB is sufficient for the first run;
   increase encrypted SSD for multiple models or longer projects.
4. Review the exact simulated hourly price and deploy.

## Generate a first clip

1. Open the application and download **Wan 2.1 T2V 1.3B**. The three pinned
   files total 9,828,025,775 bytes and are verified by SHA-256 before use.
2. In **Generate**, choose **Generate a short video**, enter a prompt and use
   a lightweight first run such as 320 × 256, 9 frames, 4 steps.
3. The quantified parameters are 240–832 × 240–480 in 16-pixel steps,
   lengths of 9/17/25/33 frames, and 4–40 steps.
4. Preview the resulting WebM under **Outputs**, download it with one click,
   or select it for a streamed ZIP download.

## Qualification and limits

Live one-GPU qualification passed on all five host/GPU scopes: RTX 4080,
RTX 4080 SUPER, RTX 4090 and both RTX 5080 hosts. The bounded 9-frame test
generated valid WebM files in about 13–19 seconds depending on GPU, with
`nvidia-smi` showing a single in-container Python process using approximately
9.7–9.9 GiB. Wan 2.1 is Apache-2.0; model-specific licensing and acceptable-use
terms still apply. ComfyUI's upstream source is GPL-3.0, so external
distribution and commercial-offering obligations require legal review before
unrestricted public launch.

The guided workflow is intentionally bounded so it fits the smallest
qualified 16 GiB GPU. It does not advertise the larger Wan 14B variants,
long-form video, cross-NUMA execution or combined multi-GPU memory. ComfyUI
custom/partner/API nodes remain disabled.

Uploads in **Inputs** use resumable chunks with speed/progress, cancel and
retry controls and a visible encrypted-storage quota. Inputs and generated
videos remain under `/workspace/ComfyUI/`, are available in File Manager,
persist across Stop/Start/Restart, and are removed on Terminate.
