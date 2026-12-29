# Creator Studio timeline playback

## What changed on 29 December 2026

The previous monitor discarded off-screen players, cleared the canvas and assigned the incoming media URL on the first frame of the cut. While that decoder loaded, the compositor skipped the shot and the timeline and soundtrack advanced. In a saved two-shot project with the second request delayed by 900 ms, the deployed client produced **59 black frames in a 180-frame recording**. The first and last black observations were 966 ms apart. With the same edit and delay, the tested correction showed all 48 source pictures, zero black frames and no buffering.

The [editor](../gateway/static/creator-editor.js) now prepares the next two main-track placements, one overlay and two audio placements alongside active layers. A simple pair of alternating video elements would leave no spare decoder during a dissolve. Separate players also let adjacent trims of the same take seek independently. Each incoming player seeks to its own source offset and must have decoded data before promotion. Where supported, a muted video can prime its playback pipeline at zero rate. Other engines retain a decoded paused frame. Video frame callbacks track the last permitted sample at the outgoing trim.

The monitor checks all active layers before repainting. The existing project clock, framing, fades, authored dissolves and track positions determine what is drawn. Music keeps its own player through video changes. No filler frames, overlaps or edits are inserted. A genuinely empty region renders black. If media falls behind, the preview shows **Buffering preview…**, pauses the media and holds the project clock at the pending edit. It restarts from that position once ready. A failed source shows an error with a retry instruction. Seeking cancels playback, recomputes the window and coalesces still-frame redraws. Eviction removes callbacks and sources and cancels outstanding loads.

## Playback and export evidence

[Measurements](evidence/studio-playback/measurements.json) cover the exact packaged editor, SHA-256 `fc37568ba130be89c28636580fbe080b25e7d2d799913ce7e472802ce762367c`. Tests opened real saved CreatorQueue projects through a loopback workspace fixture using authorized review media. They did not open customer projects or use a production browser session.

| Project or condition | Observed result |
| --- | --- |
| 2, 5 and 30 hard-cut placements | 48, 120 and 360 distinct moving pictures respectively, checked within each shot. The long project used six real Wan takes at 30 trim offsets over 22.5 seconds. |
| 10 mixed placements | Landscape and portrait Wan footage, a MOV through the workspace importer, trims and 0.5×, 1×, 1.5× and 2× playback. No unexpected black, hold or buffer. |
| Edit with overlap | Same-take split, video overlay, eight-frame dissolve, intentional gap at ticks 58–65 and freeze at ticks 66–81. Only the gap rendered black. The freeze retained one image. |
| Enhanced footage | Two trims of an AI-enhanced 3840 × 2160, 60 fps source between generated shots. Eight seconds of playback with no buffering. |
| Native codec switch | H.264 to 1920 × 1080, 25 fps VP9 and back. The raw WebM was attached in the lab for playback only. Normal Studio imports use normalized media for export. |
| Network emulation | 5 Mbit/s down, 1 Mbit/s up and 120 ms latency passed. A separate 900 ms delayed second response also played straight through. |
| Forced starvation | With a 2.3 s delayed response, buffering lasted 732 ms at tick 24. Music stayed paused during the wait. All 48 pictures played. A separate full-editor capture confirmed the visible feedback. |

Chrome 158 ran with GPU acceleration disabled. The browser recorded the real canvas and music bus as VP8/Opus WebM. The test sampled luminance, picture hashes, media state and time at animation callbacks. PyAV separately decoded **4,071 recorded frames** across ten corrected cases. All 30 black frames occurred in the authored half-second gap. The longest observed hold on moving material, adjusted for slow motion, was 83 ms against the 100 ms test threshold. The largest observed music-clock deviation from elapsed time was 13 ms during uninterrupted playback. Across overlapping 250 ms audio comparisons, the minimum normalized match to the original score was 0.9632 and the maximum variation in recorder offset was 0.021 ms. The forced wait was checked separately.

The 30-placement run retained at most three timeline video elements with a source. The overlay and dissolve test peaked at four. This measures source ownership. Browser decoder memory and process RSS can vary. The project clock was 16 fps. The 4K60 test qualifies source playback in the Studio monitor, with no claim of 4K60 display or delivery. The MOV entered through the workspace importer after file staging. Browser upload transport was outside this run.

The unchanged export pipeline produced six H.264/AAC MP4s totaling **914 frames**, with consecutive frame timestamps and exactly eight black frames at the specified gap. The four moving-only, normal-speed projects had no identical adjacent decoded pictures. All six exported scores correlated at least 0.99549 with the reference, with absolute decoded audio end differences up to 19 ms. The timeline documents were unchanged after export.

## Regression and reproduction

All 791 tests in Python discovery passed in 327.360 seconds with isolated PostgreSQL, including eight rollout and rollback tests. TypeScript, both web builds, date and time checks, design token checks, public SSH Go tests and documentation validation passed. Documentation validation covered 41 articles and 62 code blocks.

Chrome 158, Firefox 141 and WebKit 26 passed pause, resume, back-and-forth scrubbing, return to a known frame, single-step and replay. Chrome ran the full recording matrix. Firefox and WebKit ran the transport checks. Existing editor regressions covered four viewport widths from 390 to 1440 pixels. The packaged Chrome client also passed the 187-frame 1080p24 export with real audio, project reopen and unsaved-edit checks. These are browser-engine tests, with no physical mobile or Safari device qualification.

Use the isolated [lab](../scripts/studio_playback/qualify.py) and [browser checks](../web/e2e/studio-playback.mjs) with the internal review library, PyAV, NumPy, Chrome and the repository Playwright dependencies. Keep output directories private and outside the checkout. The film folder contains `scene-01.mp4` through `scene-06.mp4` and `score.wav`. Each run requires a fresh output directory. In a checkout of `bd2bc0f148e8`, set `LAB` to an empty private directory, `FILM`, `MOV`, `UHD` and `VP9` to the corresponding review assets and use the following commands.

```bash
set -eu
umask 077
git archive fc9403e470b4 gateway/static | tar -x -C "$LAB"
python3 scripts/studio_playback/package.py "$LAB/package" bd2bc0f148e8
python3 scripts/studio_playback/qualify.py "$LAB/before" --film "$FILM" --baseline --client "$LAB"
for mode in preview exports
do
  flags=()
  if [ "$mode" = exports ]
  then
    flags+=(--exports)
  fi
  python3 scripts/studio_playback/qualify.py "$LAB/$mode" --client "$LAB/package/client" \
    --film "$FILM" --upload "$MOV" --uhd "$UHD" --webm "$VP9" "${flags[@]}"
done
```

For cross-engine controls, set `STUDIO_BROWSER` to `firefox` or `webkit`, supply its Playwright binary and media dependencies and add `--cases controls` to a preview run. The browser must have a working audio sink. Only aggregate evidence belongs in Git.

## Release controls

The [package](../scripts/studio_playback/package.py) applies the editor diff from `38386061a343` to `bd2bc0f148e8` onto the actual deployed client `fc9403e470b4`. Only `gateway/static/creator-editor.js` changes in the gateway. This keeps unrelated upload and enhancement work out of production. No runtime, catalog, pricing, grant, scheduler, export or GPU configuration change is involved.

The [initial preflight](evidence/studio-playback/preflight.json) verified the installed client, staged digest, offsite restore and replica. One active instance holding four GPU claims prevented activation. At 21:31 UTC a [one-time rollout](../scripts/studio_playback/rollout.py) began waiting for zero active work and no established gateway connections, with a four-hour limit. The preflight records staging only. An activation receipt naming `studio-playback-bd2bc0f148e8` and matching the digest above is required to establish deployment.

When idle, the operator refreshes the backup. Under the deployment lock the [release guard](../scripts/studio_playback/release.py) checks the predecessor, protected state, workload and connection counts, and service and HTTPS responses. It checks again before the gateway switch. After restarting only the gateway, it checks the release, policy files, protected state and HTTP responses. Failure during activation restores the retained `phase254-workspace-fc9403e470b4` gateway and repeats startup checks. Expiry before switching leaves the previous release active. Never interrupt a rental to make the gate pass.
