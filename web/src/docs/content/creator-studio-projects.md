# Video Studio projects and exports

Open [Video Studio](/apps/video) and choose an edition. **Essential** uses one GPU for everyday video creation. **Pro** uses multiple GPUs and supports larger generation models. Both editions share the same project format, editor and export tools.

Choose **Hardware** to see current availability, included storage and price. Expand **Included models and native durations** to check shot lengths. Select **Launch Video Studio** to review your signed quote before confirming.

The signed quote fixes the selected hardware and hourly rate. The meter runs for all READY time, including editing and idle time. Check the stop and storage terms before confirming. The available models and native durations depend on the exact workspace. Existing single-model rentals retain that model. Opening the editor or another project does not start a rental.

## Work in the multitrack editor

The editor is available on selected Founding Beta accounts and new rentals. Existing workspaces may show earlier controls.

1. In **Projects**, start or open a project and give it a name. Wait for **Saved**. Open **Generate**, describe a shot, then check its native size and duration. Under **Advanced settings** you can change the model and save the take as an alternative. If **Variants** is available, only the first take can enter the timeline automatically. Extra takes use more workspace time.
2. Select the main video clip on the timeline and choose **Continue this shot** below the preview. Check the last visible frame, describe what comes next, choose a native duration and select **Generate continuation**. Later video moves to make room. Audio and titles keep their positions. To start fresh, switch **Creation** to **New shot from text**.
3. On either Pro configuration, start with T2V-A14B, continue with I2V-A14B and choose TI2V 5B for a later take. These models load one at a time in the same rental. **Queue** shows the current operation and lets you cancel. The 49-frame landscape continuation takes about 3.06 seconds to play with I2V and 2.04 seconds with TI2V. Generation takes longer. An unavailable model cannot be added by changing a prompt.
4. Drag media to the timeline. Drag the middle of a clip to move it or the edges to trim. Use the ruler to seek, the arrows to step one frame and **S** to split. Choose **Undo** to reverse an edit. On an incoming clip, set **Cross dissolve** in frames. Leave it at zero for a cut. Source media stay in the library.
5. On **Audio**, select an available voice, preview it and generate narration with captions. For music, describe an original instrumental and choose **Generate soundtrack**. Available lengths are 10, 30 and 60 seconds. Matching a shorter project or clip trims the take. For **Generate sound effect**, describe a supported sound such as surf, wind, rain, birds or footsteps. Choose a length from 1 to 60 seconds and an intensity. The local language model directs a synthesizer.
6. Listen in **Assets**. Use **Regenerate** for another take. **Add audio** places a clip on the music or effects track. Use **Add as ambience** for a background effect. Set gain and fades in the inspector. Overlap the end of one sound and the start of the next with opposite fades to crossfade. Use mute and solo to check the mix.
7. Add a title or a caption and set its position, size, timing and opacity. Import an authorized transparent PNG and use **Add logo**. Preview the full sequence with **Space**. Choose **Export MP4**, set the output name, aspect, resolution, frame rate and captions, then **Queue MP4**. Exporting a smaller source at 1080p enlarges it. Download the finished video from **Queue**.

On larger screens, drag a divider to give the preview, inspector or timeline more space. Focus a divider and press an arrow key for a smaller adjustment. On narrow screens, open **Inspector** to edit the selected clip.

Return to **Projects** after a refresh or Stop/Start. A stopped workspace may still incur storage charges. Permanent termination deletes workspace files. Download the finished video and any sources you want to keep. Use the account-bound transfer option where offered.

### Compare and replace part of a clip

Open **Timeline**, select a main video clip and position the playhead. In **Edit with AI**, choose **Retake from playhead** to create a new take from the visible frame. Describe what should happen next. A single reference frame cannot lock the subject or preserve individual objects.

After generation, select the original clip and choose the new take under **Take from Assets**. **Compare source and take** plays both source files from the start. Use **Start at playhead** or enter start and end times relative to the selected clip. **Replace range** keeps the surrounding footage and the original audio. Remove fades and dissolves on the affected clip first. The originals stay in Assets.

### Continue a trimmed shot

Set your trim and playback speed before choosing **Continue this shot**. The frame number shown is the position in the source clip. To use a different picture, choose the first visible frame, a frame at the playhead or **Replace with an image**. Starting from **Assets** uses the entire source take. Use the timeline to respect a cut.

The editor selects an available image-conditioned model. On Pro, a 49-frame Wan I2V continuation runs at 16 fps. If the original is 1280 × 720, **Fit entire frame** adapts a copy to the 832 × 468 picture inside an 832 × 480 native frame. The original stays at its original resolution. Different aspect ratios can add padding. Check the reference and confirm the change before generating. Exporting this sequence at 1080p enlarges the smaller clips.

Choose a motion suggestion and describe a specific change in the scene. The model sees one still frame. Motion direction, timing and lighting can drift. Preview each join before continuing. If you change the source trim during generation, check **Assets** for the finished take. If generation fails, check **Queue**, correct the problem and retry. A continuation always needs a reference.

## Compare qualified Video Studio configurations

Choose one hardware package. Both Pro options include Wan 2.2 T2V-A14B FP8, I2V-A14B FP8 and TI2V 5B. Choose the model for each shot inside the editor. Switching loads the next model on the same GPUs and keeps the project and rate unchanged.

| Tier | Hardware | Native generation | Final-frame continuation | Hourly rate |
| --- | --- | --- | --- | ---: |
| Essential | 1 × RTX 4080 SUPER | TI2V, 49 frames at 24 fps | TI2V | $0.20 |
| Essential | 1 × RTX 5080 | TI2V, 49 or 81 frames at 24 fps | TI2V | $0.27 |
| Essential | 1 × RTX 4090 | TI2V, 49–81 frames on qualified canvases at 24 fps | TI2V | $0.35 |
| Pro | 5 × RTX 5080 | T2V, 49 or 81 frames at 16 fps | I2V or TI2V | $1.35 |
| Pro | 4 × RTX 4090 | T2V, 49–321 frames on qualified canvases at 16 fps | I2V or TI2V | $1.40 |

On Pro, the additional I2V and TI2V models support 49-frame shots at 832 × 480. I2V runs at 16 fps and TI2V at 24 fps. Existing standalone rentals retain their original profiles.

The signed quote confirms the current rate and included resources. Storyboard and voice-over use the existing rental. No additional Ollama workspace or GPU rental is needed.

## Make a single continuous shot

Choose **Continuous shot** for one native generation. Select a camera path or describe the motion yourself. Keep one subject, one direction and one action in the prompt. A forward glide along a shoreline works well as a starting point. Use **Negative prompt** to exclude equipment or lettering. Check landmarks, the horizon and motion before keeping a take. The model can still produce jumps or artifacts.

Choose the aspect before setting **Native duration**. On four RTX 4090s, T2V-A14B offers 49, 81 and 121 frames at 832 × 480. They play for 3.06, 5.06 and 7.56 seconds at 16 fps. The 16:9 output is center-cropped to 832 × 468. The native 1280 × 720 landscape profile supports 49 frames (3.06 seconds). The longer 161–321 frame options require smaller vertical canvases. The controls show only tested durations for the current model, hardware and canvas.

An existing workspace may still show an earlier runtime. Save your work before updating it. For a 7.56-second aerial shot, select **16:9 Landscape** and choose **121 frames** under **Clip duration**. Confirm that the selected time has changed before generating. Choosing **16:9 HD** switches to 49 frames. On five or six RTX 5080s the standard text-to-video canvas offers 49 or 81 frames. A different export resolution leaves that time unchanged.

Each take queues one clip. Extending an existing clip starts a separate generation from its final frame on compatible image-conditioned models. A frame can guide composition but cannot preserve camera velocity or guarantee matching geometry. Looping repeats existing content. Interpolation adds intermediate frames within the existing playback time.

## Plan an original short video

**Guided** lets you edit the storyboard before queuing shots. If your local planner offers **Automatic**, review the time and cost estimate and choose **Render and assemble** to queue the whole storyboard and its MP4. A fallback plan needs manual review. A failed shot prevents automatic assembly. You can keep completed takes and retry the missing shots.

1. Open **AI Director** and enter a project name. Pick an aspect ratio for your destination.
2. Describe a subject, setting and action in **Story idea**. Add recurring clothing, palette and lighting in **Visual direction**.
3. Add feedback and exclusions under the storyboard controls. Select **Generate storyboard**. Watch the current group, elapsed time and number of validated scenes. Cancellation discards the plan after the current request returns. Review each prompt and its exclusions before generating video.
4. Arrange the clips on the timeline and generate a sample scene first. Review its framing and movement before spending instance time on the rest of the sequence.

Use the arrow keys to move through a timeline. Home and End take you to the first and last scenes. Watch the save status before leaving. Returning to a saved project in the same tab restores your scene when browser storage is available.

When **Export selected scenes** is available, add completed scenes to a batch, save your changes and choose that command in the scene controls. It renders a separate silent MP4 in storyboard order, with captions timed to the selected scenes. Your complete film and audio mix stay unchanged.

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

The available choices depend on the native length, timeline space and workspace version. If you have already applied final edits, extend a source clip first. The five-RTX 5080 I2V model offers one continuation at a time. On a single-model T2V rental, image-conditioned generation requires another compatible workspace. Studio never starts that rental for you.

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

When **Transfer project** appears in Studio, you can move a saved project between eligible workspaces on your own account. In the unified editor, open **Storyboard** to find this control. Choose a destination with a compatible native canvas, frame rate and scene lengths. The 24 fps TI2V projects and the 16 fps A14B projects have different canvas requirements. Check both workspaces before relying on this route. An older instance may lack the transfer controls.

1. Save your project. Under **Transfer project**, choose **Prepare project download** and download the `.csproject` file. Keep this private file safe. It contains prompts, settings and media.
2. Open the destination workspace yourself. The transfer never rents hardware. Both running workspaces accrue their own READY time. Stopped storage can still incur charges.
3. Choose **Import from this account**, select the file and review the notices. Choose **Import reviewed project**. A repeat import opens the existing copy. After an interrupted upload, retry with the intact original.
4. Check your timeline, reference frames, narration, captions and transitions. The archive carries timeline sources and edits. Current workspaces also include the latest completed render and available generation settings for linked music and effects. Earlier archives can lack those details. Save a separate copy of the final MP4 and any unused alternatives. Keep the original until you verify the copy.

A 49-frame 832 × 480 landscape scene fits both profiles. The new-scene default can change during import. Existing clips keep their lengths. If a canvas or scene length is incompatible, use a matching workspace. For another take on I2V, supply a reference or use **Extend video** on the imported clip. The model uses the final frame as an image condition. Motion continuity can vary.

Allow space for the uploaded archive in Inputs and the extracted files. Archives support up to 512 MiB of media, subject to your workspace quota. If the controls are unavailable, use the signed-in File Manager to download your own clips, final frames, generation summary, captions and sound files. A generation summary alone cannot restore the timeline.

If the queue loses its connection, wait for the current jobs to reappear before submitting another take. If workspace access has expired, reopen the instance from the dashboard. Closing a tab leaves the instance running.

## Update an existing Studio workspace

Let active jobs finish and save your project. From the instance page, select **Stop** and then **Start** when capacity is available. The next start loads the current Studio tools using the existing workspace. Projects, queued jobs, uploaded reference images, and exports remain in the workspace. Review the existing rental’s storage terms before stopping. Keep the instance if you want to retain its files. Termination deletes the workspace.

## Check a finished video

Open the MP4 after downloading. Inspect the first and last seconds, transitions and horizon, then listen at each audio edit. Keep the original take when regenerating a continuation. A final frame can guide composition but cannot convey the previous camera speed. Use the same movement direction, time of day and lighting in the next prompt.

Looping a ten-second, 640×360 clip with audio at 24 fps produced about 21 MB for one minute, 206 MB for ten minutes and 1.24 GB for an hour in an internal export check. The hour repeats the same source 360 times. File size depends on the chosen source. Allow space for both the original and the export.
