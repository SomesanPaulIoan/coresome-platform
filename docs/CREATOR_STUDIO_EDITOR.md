# Creator Studio guide

[Current hardware, model limits and transfer instructions](CREATOR_STUDIO_FINAL_CAPABILITIES.md)

The two workspace choices are live at [Video Generation](https://coresome.eu/apps/video). The multitrack controls below apply to the unified editor when supplied by your workspace. If you see the earlier Studio interface, use the [current project guide](https://coresome.eu/docs/creator-studio-projects). A running workspace keeps its installed tools.

## Choose a workspace

**Creator Studio Essential** is the starting point for a short clip, animating an image or continuing a scene with Wan 2.2 TI2V 5B. **Creator Studio Pro** offers the larger Wan models for cinematic shots. Choose T2V to start with text. Choose I2V to start with a picture. Check the models listed on the selected row before renting. Two configurations can have the same number of GPUs and different models.

Choose the hardware row, read the included resources and native lengths, then select **Review signed quote**. Check the package, hourly price and storage terms. **Launch workspace** accepts the quote. A disabled choice is currently unavailable. Where several comparable measurements exist, Recommended weighs time and price for that model. Lowest hourly price can take longer. Fastest measured compares the same workload.

The account pays for READY time including loading, generation, editing and idle time. The running estimate applies to the current interval. Check Billing for actual charges. A model change inside the available list keeps the rental and its rate. If the required model is absent, Studio cannot switch to it. Starting a different workspace requires a separate signed confirmation.

## Start a project and generate

Open Creator Studio on the ready instance. Use **Projects** to find a saved project or start a new one. Give the project a name. Wait for **Saved** before closing the tab. Duplicate a project to try a different edit. Archive a finished project before confirming permanent deletion.

1. In **Generate**, choose a model, creation type and native duration. Type a short description of the subject, environment, lighting and motion. For a continuous take choose one camera direction. A direction is a suggestion to the model.
2. For image animation, upload a reference or choose **Use as reference** in **Media**. Use an image that you are allowed to animate. Check the crop.
3. Insert the result into the main track or keep it as an alternative. Check **Queue** for progress and cancellation. Generation uses paid workspace time.
4. Choose **Generate next scene** in the monitor, a clip's inspector or its media card. Check the suggested compatible model, handoff image and duration. Describe the next action. Use continuous movement to preserve a shot, a new angle for a cut, or story continuation to keep the setting. Independent scene starts without the reference. Review the join for motion and identity changes.
5. For a sequence, use **Storyboard** to draft a plan with the included CPU. Edit the prompts and durations. Review the generation estimate before approving scenes. A multi-scene plan combines separate takes.

## Continue a shot

Select the last clip in the preview, inspector or Media and choose **Generate next scene**. For continuous movement, choose an image-conditioned model, check the last-frame thumbnail and describe how the camera and subject should move. The first frame can serve as an alternate reference. The reference comes from the source take. Trimming a clip changes the edit, so check the thumbnail before spending generation time.

On a workspace that lists all three models, start with Wan T2V-A14B, continue with I2V-A14B and choose TI2V 5B for a later shot. The engines work one at a time. Monitor **Queue** for preparation, weight loading, denoising and encoding. Cancel there if needed. Keep the tab open for preview or return to the same project later. Source clips remain available in **Media**. Each scene is a separate generation. A long edit may contain many short scenes.

## Edit, mix and deliver

Drag a video onto the timeline or select **Add to timeline**. Click the ruler to seek. Drag clip edges to trim. Drag the middle to move a clip. Hold Alt to bypass snapping. Use the inspector for exact start, duration and source offset. Set a cross dissolve on the incoming clip for a gradual blend. With no overlap, the cut is immediate. Ripple delete closes space on the affected track. Removing a timeline item keeps the source.

| Action | Key outside input fields |
|---|---|
| Play or pause | Space |
| Step one frame | Left or right arrow |
| Split the selected clip | S |
| Remove an item | Delete |
| Undo and redo | Ctrl or Command + Z, then Shift with the same keys to redo |
| Cut, copy, paste | Ctrl or Command + X, C, V |

Import authorized files through **Media** or browse workspace inputs. MP4 import reads the video track. Add sound separately. Use **Add logo** on a transparent PNG, then set the position, scale and opacity. Check the **Safe area** guide. Add a title or a caption and adjust timing, size, color, position and fades.

In **Audio**, select an available narration voice and language, preview the voice, enter the narration and request captions if needed. If **Generate soundtrack** is available, describe an original instrumental, choose mood, genre, energy and length, and optionally set a seed. Find the generated WAV in **Media**. Matching a shorter selection trims the available track. It does not extend it. Otherwise import a licensed recording. Use separate tracks for music, narration, ambience and effects. Adjust gain, trim, fades, solo and mute. Enable looping only when repetition is intended. Listen to the finished mix as well as the preview.

For a separate effect, open **Audio** and choose **Generate sound effect** where offered. Describe the sound, set intensity and choose 1 to 60 seconds. Try “gentle ocean surf rolling onto warm sand.” The local language model directs a synthesizer with the sound families listed in the panel. It cannot reproduce arbitrary recordings. Preview the WAV in **Media**. Choose **Add as ambience** for a continuous bed or **Add audio** for a spot effect. Generate another take with a different seed to compare alternatives.

To crossfade, overlap two audio clips and set a fade-out on the earlier clip and a matching fade-in on the later one. Set **Clip gain** before increasing the whole track. Use the waveform to find the start of speech. Leave headroom for peaks when mixing several sources. For video, select the incoming clip and enter the cross dissolve length in timeline frames. Zero gives a cut.

Choose **Export MP4**. Name the file, choose the aspect, output size, quality, frame rate and caption burn-in. Larger output dimensions resize the source. Increasing playback fps adds no generated action. Queue the export and check the completed MP4 and any separate SRT or VTT files. Check the start, every join, the final words and the last frame before delivery.

A browser refresh reconnects to the saved queue. If an interrupted job fails, check capacity and retry. Stop keeps the encrypted workspace under the quote's storage terms and releases compute when shutdown completes. Start depends on available compatible hardware. Terminate removes workspace storage. Download the finished files and, where offered, export the project to keep a separate copy before terminating. Keep original archives when upgrading. A newer timeline may require a newer Studio reader. Portable projects are account-bound.
