# Video editor acceptance

## December 28 production follow-up

The [new acceptance matrix](PHASE_25_1_ACCEPTANCE.md) supersedes the earlier limits below. A verified QA customer used the [production browser journey](../web/e2e/phase251-production.mjs) and [visible editor controls](../web/e2e/phase251-workflow.mjs) to produce First Light. The 15 source videos, 60-second music take, 34-second surf effect and [1080p result](evidence/phase25-1/first-light.json) were downloaded from the same signed Pro workspace. The test read the saved edit and verified the retained MP4 after restart in a [fresh owner session](../web/e2e/phase251-recovery.mjs). No external media assembly was used.

| Current interface | Evidence |
|---|---|
| Signed-in offers | [Desktop](evidence/phase25-1/browser/studio-1440-5.png) · [Phone width](evidence/phase25-1/browser/studio-390-4.png) |
| Production editor | [Next scene](evidence/phase25-1/browser/next-1.png) · [Composition](evidence/phase25-1/browser/composition.png) · [Voice and captions](evidence/phase25-1/browser/voice.png) · [Export](evidence/phase25-1/browser/delivery.png) · [Recovery](evidence/phase25-1/browser/restored.png) |
| Local viewport regression | [Desktop](evidence/phase25-1/browser/editor-1440.png) · [Laptop](evidence/phase25-1/browser/editor-1280.png) · [Tablet](evidence/phase25-1/browser/editor-820.png) · [Phone](evidence/phase25-1/browser/editor-390.png) |

The two-product page keeps disabled setups visible. Only a signed-in, eligible customer sees the additional models for that configuration. The [approved account](evidence/phase25-1/quotes-approved.json) and [public](evidence/phase25-1/quotes-guest.json) tests reviewed all five packages at both widths. Browser viewport emulation does not establish physical touch support.

## Original Phase 25 release record

**The founder workflow remains open.** No production session has generated, edited, scored, exported and restored the whole film on a single Pro rental. The two browser tests below use the real local composition and encoding path with existing test media. They cannot establish production activation or demonstrate the generation controls end to end.

## Interface evidence

| Surface | Desktop | Narrow screen |
|---|---|---|
| Before, model-first catalog | [1440](evidence/phase25/catalog/before-1440.png) | [390](evidence/phase25/catalog/before-390.png) |
| Candidate during a live four-card allocation | [1440](evidence/phase25/catalog/after-1440.png) | [390](evidence/phase25/catalog/after-390.png) |
| Production after rollout | [1440](evidence/phase25/catalog/live-1440.png) | [390](evidence/phase25/catalog/live-390.png) |
| Earlier Studio | [Prior signed-in controls](evidence/phase24-3/paid/ui-src-continuous.png) | [Earlier Apps](evidence/phase24-3/paid/apps-live-390.jpg) |
| Candidate, local editor | [1440 dark](evidence/phase25/editor/editor-1440.png) · [1280 light](evidence/phase25/editor/editor-1280.png) | [820 light](evidence/phase25/editor/editor-820.png) · [390 dark](evidence/phase25/editor/editor-390.png) |
| Editing | [Long timeline](evidence/phase25/editor/long-edit.png) | [Logo and title test](evidence/phase25/editor/logo-review.png) |

Desktop browser viewports simulate a laptop, tablet and mobile phone. Mobile hardware, touchscreen gestures and assistive technology still need direct testing. The local harness supplies a model descriptor and isolated workspace file list. The rate is deliberately unavailable in this fixture. It refuses to generate or access production workspaces.

## Live customer path

The [production test](../web/e2e/phase25-production.mjs) used a dedicated verified Founding Beta test account. It signed in through the public login page, selected Essential and required the same signed quote on the launch request, one RTX 4090, Wan 2.2 TI2V 5B and $0.35/hour. It saved a project, generated a new clip, verified a decoded video, stopped, started, opened Studio afresh, located the saved project and downloaded the retained MP4 through the authorized media route. It terminated only its own new test instance and verified zero open usage. [Attempt receipts](evidence/phase25/customer-essential.json) include 83 s provisioning wait, 44 s generation wait, 21 s Stop and 90 s Start. These are elapsed browser waits. The retained clip and project were checked separately on the existing runtime. The multitrack editor was absent from that workspace.

Two earlier attempts were closed. The host fenced provisioning when the temporary regression PostgreSQL container was stopped during the lifecycle check. The observed container ID matched Docker's stop event. The reservation failed before READY, storage was released and there was no usage. The next attempt saved the project but submitted the next action before save feedback had settled. The harness timed out waiting for a generation response. The final test waits for the save control to re-enable. No lifecycle guard was changed.

## Browser-driven composition

[Harness](../scripts/phase25/editor_test.py) imports the original clips through a real CreatorQueue in temporary storage. [Playwright](../web/e2e/phase25-editor.mjs) opens the editor, drags the first video, steps 12 frames, splits, undoes and redoes the edit, adds two more shots and sets a ten-frame dissolve. It selects a music file and adjusts the trim, gain and fades. A title is inserted, playback starts and pauses, the editor reloads the project, and the script selects 1080p and queues the render through the export dialog. No command-line tool assembles the movie. The validation process copies the completed MP4 out of the media library and decodes each timestamp.

| Test | Video | Audio | Scope |
|---|---|---|---|
| [Edit and scroll](evidence/phase25/editor/validation.json) | 212 frames, 24 fps, 8.8333 s | 8.8533 s, peak 0.648 | Three five-5080 clips, single-4090 soundtrack. Separate internal runs. |
| [Branded edit](evidence/phase25/editor/branded-qa.json) | 187 frames, 24 fps, 7.7917 s | 7.8080 s, peak 0.577 | Three four-4090 clips and the score generated in that same private rental. Closing title and official transparent logo timed through the inspector. |

Both are 1920×1080 H.264 with AAC, enlarged from 832×468 crops of 832×480 generation. Exact frame indices, zero audio start, finite peaks and decoded duration differences below 30 ms passed. The difference is consistent with final AAC packet padding. Frame 155 was reviewed with the closing title and logo visible. No native 1080p, optical-flow interpolation, listening acceptance or single-session commercial demonstration is claimed.

The long case repeated a real clip and measured 15.00, 30.41 and 184.58 seconds on the project clock. After 57 insertions, the scroller retained a 10,596 px offset on reselection and mounted eight clip buttons. This tests UI scaling with repeated media. A long render with hundreds of distinct source files remains unverified.

## Boundaries still under test

* The bounded editor accepts five minutes, 240 clips, up to 12 concurrent audio clips and up to 64 audio events in a render. H.264 MP4 import normalizes video only. Use separate input audio. Embedded audio extraction, linked A/V edits, selection-range regeneration and native sound effects are incomplete.
* Visual tracks reject implicit overlaps. Dissolves require a matching overlap. The compositor blends video, graphics, titles and captions, then encodes a synchronized mix. Font metrics, normalization, narration ducking and export resizing can differ in the browser preview. A frame-by-frame preview comparison and long mix listening pass are outstanding.
* The existing CPU planner remains editable. Unrendered scenes are managed in the storyboard. Automatic timed placeholders, more complete media management, independent panel resizing, a full font picker, richer duration estimates and complete job cancellation tests remain open. The new compositor stops at 1080p and 30 fps. Existing qualified post-processing routes are retained separately.
* A real owner-sealed portable timeline transfer, cross-account refusal and Stop/Start on the new helper still need production evidence. Unit tests cover the archive round trip and invalid paths. The review package contains edit decisions, without a fabricated account receipt.
