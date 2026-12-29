# Creator Studio video delivery guide

**Availability on 29 December 2026** · The existing editor and standard MP4 export remain available under existing access rules. These instructions describe the tested candidate. No production rental currently includes these new enhancement profiles. Do not start a rental on the expectation that it will offer them.

## Start with a file or a generated shot

Open **Media** in the project. Drop a file on the upload area or choose a file. You do not need to generate a Wan shot first. Watch transfer progress and use Cancel to stop a transfer. After upload, import the video track. The original remains in workspace storage. Studio checks the recording, prepares a playable copy and extracts supported sound to a stereo audio track. Check the listed size, rate, aspect, duration, codec and sound before editing.

Use MP4 or MOV with H.264, or WebM with VP8 or VP9. The candidate accepts one square-pixel, even-sized 8-bit 4:2:0 SDR video track at constant 16, 24, 25 or 30 fps. Use at most one mono or stereo AAC, Opus, Vorbis or signed 16-bit little-endian PCM track in a compatible container. The import ceiling is 128 MiB, 120 seconds and 1,920 pixels on the longest side. Enhancement has tighter limits. Convert variable rate, rotated or HDR material to a correctly oriented, constant-rate SDR copy before import. Keep your original.

## Preview a result

Choose **Enhance clip** on an original in Media or on the timeline. The controls follow the current workspace profile. Select a larger size for **AI Super Resolution**, a higher rate for **AI Frame Interpolation**, or both. Where enabled, use **AI noise reduction** on noisy recordings only. Check hair, water and fabric before keeping it. Noise reduction can remove fine texture.

Select **Advanced settings** to set a preview start in seconds, fit the picture with padded edges or fill the frame by cropping. Select **Preview 2 s** on a longer clip. The sample ends early if it reaches the end of the source. It uses the same workspace and consumes paid Ready time. Select the comparison for that sample. Step through a moving object with the arrows, move the divider or switch views, then zoom and pan to inspect matching details. Check at normal speed as well. Rapid traffic and time-lapses can cause doubled or misplaced objects. Leave interpolation off if the sample shows artifacts. A sample cannot replace a full clip.

Run the full clip when satisfied. Download the result, add it as a new take or replace the selected timeline reference. Restore the original or use Undo to reverse the edit. The original and the derivative remain separate. Restore original takes before applying enhancement to the whole edit.

## Export and recover

Open **Export timeline** to choose project size or an available delivery size, frame rate and quality. Keep the project aspect ratio unless you want a different canvas. HD, Full HD, QHD and UHD denote 720, 1080, 1440 and 2160 pixels on the short side of a 16:9 or 9:16 frame. The candidate also supports square framing. Use the timeline rate to retain the edit clock. 30 and 60 fps are possible enhancement targets on compatible profiles. Wan's native 16 or 24 fps and its original generation dimensions remain part of the source record. A larger delivered picture or smoother motion does not change how it was generated.

Fast uses stronger compression, Balanced is the default when available and Maximum Quality favors detail at a higher bitrate ceiling. These are encoding choices. There is no promise that a higher bitrate repairs a bad source. Queue an H.264 MP4 with active sound mixed as stereo AAC. Captions can be burned in. Titles and overlays are composed at delivery size after picture processing. Standard export uses conventional resizing and sampling.

The hourly Ready charge includes idle time, samples and full processing. There is no separate enhancement fee. A time range requires comparable finished jobs. Estimates are incremental and do not include the rest of the rental. Check the output size allowance, available storage and credit before starting. The candidate limits full enhancement to at most 30 seconds and 921,600 input pixels per picture. An individual profile may allow less. These are validation limits, not qualified commercial maxima.

Follow the job in **Queue**. Reopening the running workspace retrieves the saved status. Cancel an unwanted render there. Keep a portable project and download important results before permanent termination. Recheck storage and the source after a failed job. Restart an interrupted render from the beginning. No frame-level resume or indefinite retention is promised.
