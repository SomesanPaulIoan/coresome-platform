# Creator Studio capabilities for approved accounts

28 December 2026 UTC · [Customer guide](https://coresome.eu/docs/creator-studio-projects) · [Device measurements](CREATOR_STUDIO_HARDWARE_BENCHMARKS.md) · [Acceptance decisions](CREATOR_STUDIO_FINAL_ACCEPTANCE_MATRIX.md)

## Choose and launch

Open [Video Generation](https://coresome.eu/apps/video) after signing in. Use the recommended configuration or select a different row, review its signed quote and select **Launch workspace**. A busy configuration cannot be ordered. The quote fixes the exact hardware, resources and rate. A changed offer needs a fresh review.

Essential and Pro use the same editor. The following limits apply to **new eligible rentals**. Look for the list of models and the multitrack editor before accepting the quote. An existing or standalone rental keeps its own contract. Other accounts may see a smaller selection.

| Tier | GPUs | USD per READY hour | Best use |
| --- | --- | ---: | --- |
| Essential | 1 × 4080 SUPER | 0.20 | Short, low-cost cuts and 49-frame continuations |
| Essential | 1 × 5080 | 0.27 | Landscape and vertical shots up to 81 frames |
| Essential | 1 × 4090 | 0.35 | Fastest of the three comparable 49-frame text trials, plus 3∶4 portrait |
| Pro | 5 × 5080 | 1.35 | Lowest hourly rate for the three-engine Pro library |
| Pro | 4 × 4090 | 1.40 | Faster measured A14B scenes and more native canvas choices |

READY includes editing, loading and idle time. Storage may remain billable after Stop. The account ledger is authoritative. Changing the engine in **Generate** uses the current allocation, keeps prior takes and creates no separate rental. Each job runs in order. **Queue** shows measured steps where the engine reports them. The elapsed clock continues when there is no percentage. If a browser loses a response, reopen Queue and check for the original job before retrying.

## Native sources and delivery

| Starting configuration | Native generation canvas in pixels | Allowed frames and cadence |
| --- | --- | --- |
| Essential 4080 SUPER | 832 × 480 or 480 × 832 | 49 at 24 fps, 2.04 s, 20 steps |
| Essential 5080 | 832 × 480 or 480 × 832 | 49 or 81 at 24 fps, 2.04 or 3.38 s |
| Essential 4090 | 832 × 480 or 672 × 896 | 49 at 24 fps |
| Essential 4090 | 480 × 832 | 49 or 81 at 24 fps |
| Pro 4090, T2V-A14B FP8 | 832 × 480 | 49, 81 or 121 at 16 fps |
| Pro 4090, T2V-A14B FP8 | 1280 × 720 or 480 × 832 | 49 at 720p or 81 vertically, 16 fps |
| Pro 4090, T2V-A14B FP8 | 384 × 672 or 288 × 512 | 161 or 193 on the larger canvas, 241 or 321 on the smaller one, 16 fps |
| Pro 5080, T2V-A14B FP8 | 832 × 480 | 49 or 81 at 16 fps |
| Both Pro libraries, I2V-A14B FP8 | 832 × 480 | 49 at 16 fps, 3.06 s |
| Both Pro libraries, TI2V 5B | 832 × 480 | 49 at 24 fps, 2.04 s |

All Essential rows run Wan 2.2 TI2V 5B. Each Pro row starts with Wan 2.2 T2V-A14B FP8. **Continue this shot** uses an image-conditioned engine and the last visible frame of a selected main-track clip by default. A mismatched canvas requires explicit **Fit entire frame** consent. A reference guides composition. It cannot guarantee motion, identity or perfect joins. Use the preview to check the selected frame. Choosing a different timeline length cannot extend a model's native frame limit. A 16∶9 crop of 832 × 480 produces 832 × 468. Smaller footage exported at 1920 × 1080 is upscaled. Converting a 16 fps timeline to 24 fps does not establish a native 24 fps source.

Standalone options include the previously qualified five-device image profile and six-device text profile. Neither is an additional tier. No paired 16 GiB selection is advertised for this workload.

## Edit, mix and take the project with you

- Give the project a name under **Projects**. Generate a shot, select a take in **Media**, then drag to the desired time. Use **Storyboard** for the included CPU planner. Approve the desired scenes before starting generation.
- Use the ruler and zoom slider to navigate. Space toggles playback, arrows step the playhead, S splits at the playhead. Drag edges to trim and the center to move. The inspector sets speed, transform, gain, fades and incoming dissolve length. Undo and redo operate on the edit. The original source stays intact. A multitrack sequence supports up to 240 clips and five minutes.
- **Audio** offers local ACE-Step instrumental takes of 10, 30 or 60 seconds. Use **Regenerate** for another take. The effect tool uses a local language model to direct synthesis of supported sounds for 1–60 seconds. English, Romanian, German, Spanish and French voice previews use the included narration runtime. Check timing before burning captions. Use separate tracks and solo each one before setting final levels.
- Add a title, timed caption or authorized PNG logo. Preview the ending and any fades. Use **Export MP4** and download the completed H.264/AAC render from Queue. Both review films were verified at 1080p24. Higher-resolution short-clip processing and interpolation have separate limits in the customer guide.
- Wait for **Saved**. Stop keeps the workspace under its storage terms. Termination removes its files. Save a private copy before terminating. In **Storyboard → Transfer project**, prepare and download the signed project and import it into another eligible workspace on the **same account**. Review the destination canvas, frame counts and available disk space. Confirm the import and inspect the new copy. No instance is started by the transfer itself.
- The archive is limited to 512 MiB of linked media and a 512 KiB manifest. Keep unused alternatives separately. Earlier archives can lack a final timeline render and generated audio recipes. Current writers include the latest completed render when present and supported generation settings for linked music and effects. Download the MP4 separately for convenient playback. Keep originals until the imported edit and sources have been checked.

[Exact runtime registry](../coresome/creator_capabilities.py) · [Transfer checks](../coresome/creator_portability.py) · [Editor controls](../gateway/static/creator-editor.js)
