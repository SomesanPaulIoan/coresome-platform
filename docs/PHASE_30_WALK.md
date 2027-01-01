# Shoreline • fifteen-second comparison

The review stops during the walk. The founder shortened the target to 15 seconds after reviewing the opening. The turn, departure and empty shore are outside this cut. The [approved opening, exact model pins and temporal conditioning](PHASE_30_MASTERPIECE.md) remain frozen. The [faster model study](PHASE_30_SHORTS.md) has its own receipts.

## What the two native 4090 files show

Both came from a single LongCat-Video 13.6B trajectory. Two guidance branches ran on four 4090s, each branch split at the 24th of 48 transformer layers. The first generation produced the approved opening. The second session loaded its verified latent state and continued it twice. It kept the original conditioning cell and three previous motion cells. Each new window received 50 guided flow Euler steps. Seeds were 31100, 31101 and 31102. The decoded trajectory excludes the initial conditioning frame. Native 1920 × 1088 samples are displayed with a four-row crop at the top and bottom, without resizing.

* `rig2-walk/native-1080.mp4` contains 228 pictures at 15 fps. The last three provide extra time beyond the requested cut.
* `rig2-walk/native-15.mp4` preserves the first 225 decoded pictures exactly. Direct packet trim failed the presentation-order check because a B-frame depended on a later picture. The archive uses a lossless H.264 encode. Every decoded YUV hash matches the corresponding full-source picture.
* `rig2-walk/view-15.mp4` is the H.264 High viewing copy of those same 225 pictures. Its mean absolute luma change is 0.243 levels, with a worst frame of 0.355. A second isolated encode reproduced the same file byte for byte.
* `playback-symmetric-30.mp4` uses each original picture at an even display tick. It predicts 225 new odd ticks with both temporal directions of RIFE 4.26 in FP32 on CPU. The last midpoint has a real right neighbor at native index 225. No spatial enhancement or retiming enters this path.

### Measured 4090 execution

| Work | Sampling, s | Ready, s | Peak per board, MiB | Mean driver utilization, % | Peak, °C | Internal equivalent |
| --- | ---: | ---: | --- | --- | --- | ---: |
| Original opening | 9,702.40 | 10,868.63 | 19,613 / 19,233 / 19,233 / 19,613 | 42.82 / 45.78 / 40.24 / 43.86 | 72 / 73 / 66 / 77 | $4.226689 |
| Two continuations | 22,972.67 | 24,242.29 | 21,877 / 19,357 / 21,873 / 19,361 | 44.91 / 47.85 / 47.06 / 42.30 | 72 / 75 / 73 / 66 | $9.427557 |

The cumulative 35,110.92 Ready seconds equal 9 h 45 min 11 s. Only 6 h 44 min 02 s of this was new rental time after the approved opening. These are two separate reservations with intervening review time excluded. The GPU measurements come from each session's own slot order. Utilization is the raw driver reading. It includes periods spent waiting for transfers or other layers. Peak cgroup memory reached approximately 80 GiB. Memory pressure was recorded without an OOM kill. The prior opening reached 77 °C, over the normal target but below emergency shutdown. The continuations peaked at 75 °C. Both sessions closed with mining and storage recovery confirmed.

### Native 4090 creative review

The [frame record](evidence/phase30/rig2-walk.json) covers all 228 pictures. There were three body detections and three face detections on every picture, and the expected green, white and burgundy clothing order throughout the cut. These observations cannot authenticate identity. The original source latent is preserved. The joint decode and encode changed some displayed opening pixels near the first continuation. Median per-frame luma error over the first 76 pictures was zero, peaking at 5.36 levels on frame 75.

| Time | Observation |
| --- | --- |
| 0–5 s | The women approach, exchanging glances as the dresses lift and settle. Face shape and dress colors remain recognizable. Some steps land together. |
| 5–10 s | The blonde turns and raises her hand to her hair. The prompt assigned that gesture to the redhead. The hand passes in front of the hair without an obvious hard cut. |
| 10–15 s | The hand lowers and palms slide into the background. The framing briefly leaves little headroom. The requested left-third composition and stronger turn toward the water are weak. Sand on lifted feet develops a regular granular pattern and toes soften at contact. |

Native frames 76 and 152 had mean luma changes of 1.17 and 0.98 times their local comparison values respectively. Review of the consecutive pictures found no abrupt change in wardrobe or subject count. Ankle correlations of 0.63 to 0.95 across the three intervals confirm that independent pacing still needs attention. The result remains a creative candidate pending the founder's full-motion judgment.

### Interpolated 4090 review

The [midpoint record](evidence/phase30/rig2-walk-midpoints.json) includes all 225 inserted pictures and both neighbors of each. The 450 output pictures are distinct. The entire CPU interpolation and encode took 1,605.36 s after the rental. At original timestamps the final encode had 49.91 dB luma PSNR and a worst single-picture mean absolute luma change of 0.578 levels. This measures compression at preserved times only.

I inspected contact sheets of all 225 odd ticks, then enlarged the central face and the three foot regions around ticks 149–153 and 301–305. No obvious new person or jump appeared at either handoff. The hand beside the hair at the second seam remained readable, though the feet on the wet sand still look soft. The sand texture on raised soles is already suspect in the native pictures. The detection and midpoint checks cannot rule out every small facial or finger artifact in motion. Keep the approved five-second reference independently of this longer candidate.

### Offline screening

The [4090 screening archive record](evidence/phase30/walk-room.json) covers the single completed film, its [playback receipt](evidence/phase30/rig2-walk-playback.json), native material, the approved opening and synchronized comparisons. Unpack Shore-15.zip and open index.html. The lossless 15 fps archive is a download. The browser comparison uses the verified H.264 High viewing copy. All 22 extracted hashes matched, with playback, randomized comparison, seek, vote export and local file-link checks in Chrome, Firefox and WebKit. The room made no network requests. There is no 15 s 5080 claim in this package.
