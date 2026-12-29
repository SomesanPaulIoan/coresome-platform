# Creator Studio delivery and clip versions

**Engineering preview, 29 December 2026.** No customer enhancement profile is active. Continue using standard Export MP4 on released workspaces. This guide describes the candidate editor and the conditions for its release. Plans, hourly rates and access rules are unchanged.

## Using the candidate editor

Open **Export MP4** in the project editor. Compare the source readout with the delivery readout. A 16 fps take generated on an 832 × 480 canvas can have an 832 × 468 visible picture. A 3840 × 2160 file at 60 fps describes the delivered movie. Wan generated the original picture and cadence.

* Standard export keeps the existing timeline size and frame sampling controls through 1080p and 30 fps. It does not generate detail or motion. Existing projects keep their media.
* AI Super Resolution learns a 4× image from the original picture and fits it to the composition. At UHD a small source can require a further resize. Inspect fine texture, eyes, fabric, straight lines and the same area on successive frames. Detail inferred by the network can be wrong.
* AI Frame Interpolation estimates movement between two frames of the same shot. Choose a higher rate than the source. It holds the last allowed picture where the next frame would cross a cut. This preserves trims and playback speed. An especially short or static edit may have no useful intervals.
* Enabling both runs interpolation before super resolution. The editor then applies framing, dissolves, overlays, titles and captions. This keeps graphic elements out of the neural networks. Choose the project aspect ratio to keep the current framing. Other shapes use the existing contain or cover behavior.
* The candidate Fast, Balanced and High Quality settings change compression. They use H.264 CRF 24, 19 and 16 and video bitrate ceilings of 16, 26 and 32 Mbps respectively. A higher quality setting can take longer and make a larger file. It does not add another neural model. Only presets allowed by a qualified profile may appear. No restoration or HEVC option has been approved.
* Advanced settings include the file title, aspect and caption handling. The encoder writes H.264 4:2:0 and mixes active timeline audio into 48 kHz stereo AAC. Use dedicated audio tracks. Studio's MP4 importer normalizes video only and does not import the file's embedded soundtrack.

## Enhancing a take

Use **Enhance clip** on a selected timeline video or library original. The derivative covers the whole take. For long clips, inspect the first two seconds before committing to the full run. Both preview and full processing use READY rental time. No additional rental or independent enhancement fee is created.

**Compare** shows the actual source and processed video. Play them together, scrub or advance by output frame. Choose side by side or split screen. Move the divider, zoom to 2× or 4× and point at a detail to move both views together. The clips play muted for inspection. You can download the derivative or add it as media. With the original selected, use **Use enhanced clip** to swap that reference. **Restore original**, Undo and Redo preserve the underlying media. Restore original takes before enhancing an entire edit to avoid reprocessing a compressed derivative. A preview is for inspection.

## Limits, costs and recovery

The candidate accepts constant-rate 16, 24, 25 and 30 fps H.264 sources up to 921,600 pixels per frame and 120 seconds per source, with a 30-second delivery ceiling. An uploaded file may be accepted by Studio and still exceed an enhancement profile. Convert variable-rate footage to constant frame rate before import. Size choices depend on aspect and qualification, with a maximum of 3840 pixels per edge and 8,294,400 pixels per frame. Portrait UHD is 2160 × 3840. No commercial duration or size promise follows from these limits.

The dialog shows the workspace rate when available and a storage allowance based on the bitrate ceiling. Two or more matching successful workspace exports provide a rough time range scaled by frame count. Processing cost comes from the existing authorized budget endpoint. Time estimates exclude generation and earlier editing. Complexity, transitions, load and encoder behavior can change the total. If space or credit is low, shorten the project, reduce output size or download and remove unwanted versions. Each MP4 must fit the 128 MiB delivery limit and workspace quota.

Use Queue for stage, processed frames and measured throughput. Reconnect in the same workspace after refresh. Cancel through Queue. On interruption, review failed jobs and restart from the beginning. Waiting work can be paused on restart. There is no verified segment resume. Stop retains the encrypted workspace under the rental's terms. Terminate destroys its files. Save the original media and a portable project first. A linked derivative used in the timeline travels with its original. Unused library versions are not all included.
