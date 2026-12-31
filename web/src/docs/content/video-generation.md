# Video generation with Wan

Open [Video Studio](/apps/video). Choose **Video Studio Essential** for Wan 2.2 TI2V 5B on a single RTX 4080 SUPER, RTX 5080 or RTX 4090. Choose **Video Studio Pro** on five RTX 5080s or four RTX 4090s to also use Wan 2.2 T2V-A14B FP8 and I2V-A14B FP8. Both editions include the [multitrack editor](/docs/creator-studio-projects), ACE-Step instrumental music, environmental sound synthesis and narration in five languages. Select hardware, choose **Launch Video Studio**, then review the signed rate and confirm. Only approved accounts can launch.

## Generate a premium landscape clip

In either Pro workspace, open **Generate**, expand **Advanced settings** and choose **Wan 2.2 T2V-A14B FP8**. Describe the shot and select **Generate clip**. The measured preset uses 20 sampling steps and produces 49 frames at 16 fps, for about 3.06 seconds per clip. Choose the 832 × 480 native canvas with **Custom** or use the centered 832 × 468 landscape export.

On the four-RTX 4090 profile, choose **Vertical** for the measured 81-frame preset. It generates natively at 480 × 832 and exports at 468 × 832 for exact 9:16. At 16 fps it plays for about 5.06 seconds. One measured render took 446 seconds including model load and output verification. The same profile offers **Landscape** choices of 49, 81 or 121 frames. These play for 3.06, 5.06 and 7.56 seconds. All three use 832 × 480 native frames and an exact 832 × 468 export. The measured 121-frame job took 823 seconds.

For one long take, choose **Continuous shot** under **Creation** and check **Aspect & native resolution** and **Native duration**. On four RTX 4090s, choose **16:9 Landscape** for 7.56 seconds or **16:9 HD** for 3.06 seconds at native 720p. Look for the frame count before you start. With five RTX 5080s, the text model offers 49 or 81 landscape frames. The I2V model on five RTX 5080s remains at 49 frames per take.

The **9:16 Compact** preset, where offered, fits a longer native clip by using a smaller canvas. It produces 161 native frames at 384 × 672 and exports at 378 × 672. At 16 fps the clip plays for about 10.06 seconds. The measured render and verification took 631 seconds.

The **16:9 HD** preset uses a native 1280 × 720 canvas. Its measured 49-frame render and verification took 770 seconds and produced about 3.06 seconds at 16 fps. Resizing a lower-resolution export is a separate processing option.

Select the clip in the timeline and choose **Continue this shot**. Describe the next action, check the last visible frame and choose **Generate continuation**. On Pro, the editor can switch from T2V to I2V in the same project. On Essential, TI2V handles both text and image references. For sources such as native 720p, review the [reference conversion](/docs/creator-studio-projects#continue-a-trimmed-shot) before confirming **Fit entire frame**. Allow time for loading, sampling and encoding. The [measured T2V-A14B render](/docs/compute-benchmarks#guided-video-generation) took roughly four minutes including application processing.

## Animate a reference with Wan 2.2 I2V-A14B

In **Generate**, choose **Animate image**. Select **Wan 2.2 I2V-A14B FP8** on Pro or a compatible TI2V profile. Drop a PNG, JPEG or WebP up to 16 MiB, choose **Saved images** or select **Use as reference** from **Assets**. With a video selected, you can also use its final visible frame or the playhead. Describe how the subject or camera should move. The model generates 49 landscape frames at 16 fps with 20 sampling steps. Its native canvas is 832 × 480. Older standalone image deployments may also offer a vertical preset.

In Studio, select an image for the first scene and choose **Continue from previous scene** for later scenes. Review the timeline before sending it to the queue. A two-scene sequence produces about 6.13 seconds at the model's native frame rate. For faster iterations and the validated 15–60 second workflows, choose Wan 2.2 TI2V 5B.

## Generate your first MP4

1. Select **Video Studio Essential** or **Pro** in [Video Studio](/apps/video). Review the GPU and included resources, then confirm deployment. In **Instances**, find **Coresome Video Studio**. When ready, choose **Open Video Studio** and select TI2V 5B.
2. In **Generate**, describe the subject, environment and motion. For example, “A slow glide over a teal river toward layered alpine mountains at amber sunrise.”
3. Choose an aspect ratio and a duration. Select **Generate clip**. You can add another request while the first one runs.
4. In the queue, select **Preview** or download the MP4. The preview shows the clip’s dimensions, frame count, frame rate, duration, size, date and settings. The MP4 uses silent H.264 at 24 fps.

## Choose a frame for your destination

| Preset | Native inference canvas | MP4 dimensions | Framing |
| --- | --- | --- | --- |
| Landscape 16:9 | 832 × 480 | 832 × 468 | Center crop |
| Vertical 9:16 | 480 × 832 | 468 × 832 | Center crop |
| Square 1:1 | 832 × 480 | 480 × 480 | Center crop |
| Portrait 4:5 | 480 × 832 | 480 × 600 | Center crop |
| Landscape 4:3 | 832 × 480 | 640 × 480 | Center crop |
| Portrait 3:4 | 672 × 896 | 672 × 896 | Native |
| Cinema ≈2.39:1 | 832 × 480 | 832 × 348 | Center crop |

Choose **Vertical** for YouTube Shorts, Instagram Reels or TikTok. Leave space around the edge of the subject for the export crop. Check the native size list for the selected GPU. **Custom** accepts only the listed canvases. The 672 × 896 profile requires the 4090. Manual 672 × 896 uses the same native canvas as Portrait 3:4.

A 49-frame clip plays for about **2.04 seconds**. On the 5080, landscape and vertical both offer 81 frames or **3.38 seconds**. The 4090 offers 81 frames on its vertical canvas. The 4080 SUPER uses 49 frames in either orientation. Both use the native 24 fps rate. Create longer videos by adding scenes. Studio supports up to 30 scenes per project, subject to your storage and available runtime. Advanced MP4 export can interpolate eligible short clips to 60 fps after generation.

Each model has its own native clip lengths. At 16 fps, a 49-frame A14B clip runs for 3.06 seconds. A sequence of clips can play for much longer than a single generation. Check the timeline for assembled playback duration and the clip settings for native frames and resolution.

## Start from a reference image

Drop a PNG, JPEG or WebP into the reference area, or choose a file. Review the image preview before submitting. Studio accepts still images up to 16 MiB and 4,096 pixels on either side. It may resize a working copy while preserving proportions.

- **Crop to fill** fills the native canvas with a center crop.
- **Fit entire image with padding** preserves the entire image and fills unused space with black.
- The MP4 preset can apply a separate center crop after inference. Check both the native and output dimensions.

To animate an image generated in a separate FLUX.2 instance, download it from that workspace’s **Outputs**, then select it in the video workspace. You can also use images that are already in your video workspace. Your private files remain accessible through authenticated workspace sessions.

## Queue and continuity

A single GPU runs one job at a time. The queue shows preparation, generation and encoding separately. When the runtime reports real denoising steps, the queue shows them. Runtime estimates use matching prior jobs or measured qualification samples. Settings without measurements show no estimate.

Cancel or retry jobs individually. Closing or refreshing the browser leaves the queue running. If the application restarts, interrupted work is marked for retry and unfinished queued work is paused until you select **Resume queue**. Completed outputs remain on encrypted storage through Stop and Start. Terminating the instance deletes its workspace.

Select **Continue video** on a completed clip or choose **Continue from previous scene** in Studio. The next clip receives the last successfully decoded frame of the native clip. Use **Inspect final frame** to see it, or choose an uploaded image in place of it. Final-frame handoffs help preserve composition. Subjects, motion, lighting and camera direction can still drift.

For a continuous shot, describe the camera movement in both prompts. For example, ask for a level horizon and a slow forward glide, then repeat those instructions when you continue. Compare the last and first seconds around the cut. When a new shot is preferable, introduce the change explicitly in the scene prompt.

## Plan, edit and assemble a sequence

1. In **Studio**, add a project title and choose one canvas. Enter scene prompts with the action, subject, lighting and camera direction you want for each shot.
2. Enter a story idea. Choose a story template, aspect ratio and target playback duration. The editor shows how many native clips it will assemble and the resulting duration.
3. Select **Generate storyboard**. New qualified Wan Video Studio deployments include the local Qwen3 0.6B planner, including the five- and six-RTX 5080 T2V-A14B offers. Select **This instance · included CPU** to plan while video generation is idle. The planner uses the same rental. Add optional **Visual direction** to share a character, setting or style across every shot. Older deployments can have been created without the planner cache. Use **Import or export storyboard JSON** or edit scenes manually to keep working in that workspace. A separately rented Ollama workspace is an optional alternate provider.
4. Review the scenes in the timeline before sending them for video generation. You can edit prompts, duplicate or move scenes, change clip duration and choose the reference source. Open **Import or export storyboard JSON** if you want to copy a structured scene list between projects.
5. Give the first scene an original prompt or image. Select **Review & generate** to see estimated runtime, storage and cost before queueing.
6. If you regenerate a scene, later scenes that used its previous frame are marked outdated. Regenerate those scenes to restore the current sequence. Successful older clips remain in Outputs.
7. When all current scenes are complete, choose **Assemble MP4**. Studio joins the clips in timeline order with straight cuts and checks the full export. You can retry assembly using the existing source clips. Final playback duration is the total frame count divided by the project's frame rate. Wan TI2V 5B uses 24 fps and the A14B profiles use 16 fps.

## Cost and model limits

Video Studio uses the existing GPU rental. Encoding, export and included storage have no separate fee. The review shows your selected instance’s hourly rate, available service credit and estimated account runtime. An estimate of 120 seconds at $0.35 per instance-hour is about $0.012 of elapsed compute time. Actual billing uses the entire READY period, including warm-up, queue wait and idle time. Other running instances affect how long your available credit will last.

Stop the instance when you are finished. New included-resource instances have zero current charges while stopped and keep completed files. Older deployments retain the terms of their original quote. See [Credits and hourly pricing](/docs/credits-and-pricing) and [Storage and data persistence](/docs/storage-and-persistence).

Video Studio shows the measured canvas and duration controls for the selected profile. If the workspace shows Wan 2.1 controls, use that application’s supported dimensions and WebM export.
