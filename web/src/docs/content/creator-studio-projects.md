# Creator Studio projects and exports

Open [Video Generation](/apps/video). Choose **Creator Studio Essential** for short clips, image animation and connected scenes with TI2V. Choose **Creator Studio Pro** for larger A14B models. Both tiers include the editor. Check the model in the hardware selector before you rent. T2V starts with text. I2V needs an image for its first shot.

Select a configuration, review its signed quote, then launch the workspace. An occupied setup stays visible until capacity returns. **Recommended** compares measured value for the same workload. **Fastest measured** compares speed. **Lowest hourly price** compares the available rates for that model. When measurements cannot be compared, speed and value labels are omitted.

The signed quote fixes the selected hardware and hourly rate. The meter runs for all READY time, including editing and idle time. Check the stop and storage terms before confirming. The available models and native durations depend on the exact workspace. Existing single-model rentals retain that model. Opening the editor or another project does not start a rental.

## Compare qualified Creator Studio video configurations

All five configurations share the project editor, included CPU storyboard and voice-over, timeline, audio and caption editing, synchronized MP4 export and long-form loop assembly. The native video settings and available image conditioning depend on the configuration.

| Model | GPU configuration | Native generation | Final-frame continuation | Hourly rate |
| --- | --- | --- | --- | ---: |
| Wan 2.2 TI2V 5B | 1 × RTX 4090 | 24 fps and 49–81 frames on qualified canvases | Available | $0.35 |
| Wan 2.2 T2V-A14B FP8 | 4 × RTX 4090 | 16 fps and 49–321 frames on qualified canvases | Text prompts | $1.40 |
| Wan 2.2 T2V-A14B FP8 | 5 × RTX 5080 | 832 × 480, 49 or 81 frames at 16 fps | Text prompts | $1.35 |
| Wan 2.2 T2V-A14B FP8 | 6 × RTX 5080 | 832 × 480, 49 or 81 frames at 16 fps | Text prompts | $1.62 |
| Wan 2.2 I2V-A14B FP8 | 5 × RTX 5080 | 832 × 480 or 480 × 832, 49 frames at 16 fps | Available, first clip needs an image | $1.35 |

The signed quote confirms the current rate and included resources. Storyboard and voice-over use the existing rental. No additional Ollama workspace or GPU rental is needed.

## Make a single continuous shot

Choose **Continuous shot** for one native generation. Select a camera path or describe the motion yourself. Keep one subject, one direction and one action in the prompt. A forward glide along a shoreline works well as a starting point. Use **Negative prompt** to exclude equipment or lettering. Check landmarks, the horizon and motion before keeping a take. The model can still produce jumps or artifacts.

Choose the aspect before setting **Clip duration**. On four RTX 4090s, T2V-A14B offers 49, 81 and 121 frames at 832 × 480. They play for 3.06, 5.06 and 7.56 seconds at 16 fps. The 16:9 output is center-cropped to 832 × 468. The native 1280 × 720 landscape profile supports 49 frames (3.06 seconds). The longer 161–321 frame options require smaller vertical canvases. The controls show only tested durations for the current model, hardware and canvas.

An existing workspace may still show an earlier runtime. Save your work before updating it. For a 7.56-second aerial shot, select **16:9 Landscape** and choose **121 frames** under **Clip duration**. Confirm that the selected time has changed before generating. Choosing **16:9 HD** switches to 49 frames. On five or six RTX 5080s the standard text-to-video canvas offers 49 or 81 frames. A different export resolution leaves that time unchanged.

Each submission queues one clip. Extending an existing clip starts a separate generation from its final frame on compatible image-conditioned models. A frame can guide composition but cannot preserve camera velocity or guarantee matching geometry. Looping repeats existing content. Interpolation adds intermediate frames within the existing playback time.

## Plan an original short video

1. Open **Studio** and enter a project name. Pick an aspect ratio for your destination.
2. Describe a subject, setting and action in **Story idea**. Add recurring clothing, palette and lighting in **Visual direction**.
3. Add feedback and exclusions under the storyboard controls. Select **Generate storyboard**. Watch the current group, elapsed time and number of validated scenes. Cancellation discards the plan after the current request returns. Review each prompt and its exclusions before generating video.
4. Arrange the clips on the timeline and generate a sample scene first. Review its framing and movement before spending instance time on the rest of the sequence.

Use the arrow keys to move through a timeline. Home and End take you to the first and last scenes. Watch the save status before leaving. Returning to a saved project in the same tab restores your scene when browser storage is available.

**Generate missing scenes** leaves completed clips in place. Review replacements before generating all scenes. The queue runs in order. Pause between jobs, cancel a job, or retry failed scenes. A native step counter appears only when the worker reports steps. The project counter tracks completed scenes separately. Estimates use comparable timings where available. Your bill covers all Ready time, including editing and waiting.

Choose **Vertical** for TikTok, Reels and Shorts. Keep key subjects near the center so the 9:16 crop retains them. The clip settings show the model canvas and native frame rate. A social export can crop or resize the output after generation.

On the four-RTX 4090 Wan T2V-A14B profile, **Vertical Compact** includes a 193-frame preset at 16 fps, just over 12 seconds per native clip. **Vertical Long** offers 241 or 321 frames at 288 × 512 and 16 fps, approximately 15 or 20 seconds per clip. For longer videos, assemble multiple scenes. **Extend video** uses a model with an image-conditioned workflow in the current instance.

## Extend a shot using its final frame

On a workspace that shows **Extend video**, open a completed video and select a qualified continuation length. Leave the prompt blank for automatic continuation, or describe the next action. Follow the same camera direction and apparent speed if the clip should feel like one shot. Review the estimate and choose **Extend and append**.

On new **Wan 2.2 TI2V 5B** workspaces, choose **One clip** or a target under **Additional duration**. Each new clip starts from the previous native final frame. The closest whole number of qualified clips determines the actual duration. For a 49-frame landscape clip at 24 fps, these are the measured results.

| Additional duration target | New clips | Before joins | Added in the test |
| --- | ---: | ---: | ---: |
| About 5 s | 2 | 4.08 s | 4.08 s |
| About 10 s | 5 | 10.21 s | 10.13 s |
| About 15 s | 7 | 14.29 s | 14.21 s |

Studio can trim a matching frame at a join. It keeps the original and writes a separate MP4. **Regenerate extension** replaces the last extension in a new export. Each generation uses time on the running instance. Review the clip count, expected playback and instance rate before starting. Check the first short extension for changes in speed, lighting and subject detail.

The available choices depend on the native length, timeline space and workspace version. If you have already applied final edits, extend a source clip first. The five-RTX 5080 I2V model offers one continuation at a time. Text-only T2V needs a separate compatible image-to-video workspace. Studio never starts that rental for you.

## Find media and measure a project

Open **Media library** to search recent clips, exports and loops, preview images or listen to workspace audio. Filter by type to narrow the results. On an image-conditioned model, select a saved reference to use it in the current scene. You can reopen another project on the same instance and reuse that reference there. Add eligible workspace audio to a project without uploading another copy. Use File Manager for file operations. Removing or renaming a file in use can break the project that references it.

Open **Project insights** to check how many scenes have generated clips and how long they play. Select **Download generation summary** for model, configuration, seed, native size, output size and available job timings. The computation estimate covers the takes on the timeline and uses the current instance rate. Replaced takes, planning, editing and export can add billable time. Check instance usage for the full rental.

## Prepare captions and audio

Enter captions for each scene and check their timing against the preview. Separate SRT and VTT files let you upload captions to the destination platform. Burned captions become part of the picture.

Upload narration or background audio you have rights to use. Review start offsets, trims and fades under **Audio & export**. Narration can lower the background tracks in the mix. Preview the export to check spoken timing and subtitle placement.

For a silent film, leave narration and captions empty and omit background tracks. Under **Voice-over**, choose English, Romanian, German, Spanish or French and select **Preview voice**. Enter narration for a scene, set the speaking rate, then select **Generate scene narration** or **Generate project narration**. Keep **Use timed speech as scene captions** selected to use the generated timing. Review the audio tracks and captions before exporting your MP4. Voice-over uses the included CPU on the same rental.

Advanced export options upscale vertical and landscape projects up to 30 seconds to 4K at up to 30 fps. Short supported 480p source clips can also be exported up to 720p with 60 fps motion interpolation. These export options apply to the generated clips after rendering.

## Create a long-form loop

Under **Create long-form loop**, select a completed MP4 and choose a target of roughly 5, 10 or 30 minutes or 1, 2 or 3 hours. You can also enter a custom repeat count. The available targets depend on the source length and size. Preview the cut first. A sequence with a similar opening and closing composition is more suitable for repetition. A source with a well-timed audio mix keeps that mix in each repeat. Playback time and estimated size appear before you submit.

The long-form export limit is three hours and 4 GiB, subject to your workspace quota. In a one-hour test, looping a 30-second source with its existing audio mix 120 times produced an MP4 with synchronized audio and video. Downloads use the authenticated workspace. See [video generation](/docs/video-generation) for model-specific lengths and [hourly pricing](/docs/credits-and-pricing) for instance time and included resources.

## Keep your work when changing instances

When **Transfer project** appears in Studio, you can move a saved project between eligible workspaces on your own account. The Founding Beta route uses Wan 2.2 T2V-A14B FP8 on four RTX 4090s and Wan 2.2 I2V-A14B FP8 on five RTX 5080s. Check both workspaces before relying on this route. An older instance may lack the transfer controls.

1. Save your project. Under **Transfer project**, choose **Prepare project download** and download the `.csproject` file. Keep this private file safe. It contains prompts, settings and media.
2. Open the destination workspace yourself. The transfer never rents hardware. Both running workspaces accrue their own READY time. Stopped storage can still incur charges.
3. Choose **Import from this account**, select the file and review the notices. Choose **Import reviewed project**. A repeat import opens the existing copy. After an interrupted upload, retry with the intact original.
4. Check your timeline, references, narration, captions and the latest saved MP4 in export history. Only the current timeline and latest delivery travel with the project. Save other variants separately. Keep the original until you verify the copy.

A 49-frame 832 × 480 landscape scene fits both profiles. The new-scene default can change during import. Existing clips keep their lengths. If a canvas or scene length is incompatible, use a matching workspace. For another take on I2V, supply a reference or use **Extend video** on the imported clip. The model uses the final frame as an image condition. Motion continuity can vary.

Allow space for the uploaded archive in Inputs and the extracted files. Archives support up to 512 MiB of media, subject to your workspace quota. If the controls are unavailable, use the signed-in File Manager to download your own clips, final frames, generation summary, captions and sound files. A generation summary alone cannot restore the timeline.

If the queue loses its connection, wait for the current jobs to reappear before submitting another take. If workspace access has expired, reopen the instance from the dashboard. Closing a tab leaves the instance running.

## Update an existing Studio workspace

Let active jobs finish and save your project. From the instance page, select **Stop** and then **Start** when capacity is available. The next start loads the current Studio tools using the existing workspace. Projects, queued jobs, uploaded reference images, and exports remain in the workspace. Review the existing rental’s storage terms before stopping. Keep the instance if you want to retain its files. Termination deletes the workspace.

## Check a finished video

Open the MP4 after downloading. Inspect the first and last seconds, transitions and horizon, then listen at each audio edit. Keep the original take when regenerating a continuation. A final frame can guide composition but cannot convey the previous camera speed. Use the same movement direction, time of day and lighting in the next prompt.

Looping a ten-second, 640×360 clip with audio at 24 fps produced about 21 MB for one minute, 206 MB for ten minutes and 1.24 GB for an hour in an internal export check. The hour repeats the same source 360 times. File size depends on the chosen source. Allow space for both the original and the export.
