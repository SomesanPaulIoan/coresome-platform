# Founding Beta acceptance handoff

The customer-facing launch decision is pending. This checklist covers the independent and authenticated work that a local fixture or scheduler-owned GPU workload cannot establish. Keep the existing Founding Beta boundary and the independent review gates.

## Accounts, devices and evidence

Use two separate, verified test identities and two independent browser contexts on production HTTPS. An administrator with fresh MFA must issue the supported promotion or apply an audited internal adjustment. Record the test purpose, opening balance, currency, rate, READY intervals, stopped storage, ledger delta and closing balance separately for each test. Promotions and adjustments are outside revenue. Reconcile against the remaining phase allowance before deploying. Do not make a payment or use another account's credit.

Preserve aggregate results, timestamps, status codes, package digests and redacted screenshots only. Keep keys, account identifiers, workspace links, one-time codes, sign-in state, prompts from customer workspaces, request bodies and terminal transcripts out of evidence. Disable request tracing during key creation and use a test-only client with no credential persistence. End both test sessions and revoke test keys after the run.

For the selector check, run `node web/e2e/phase24-2-signed-studio.mjs --operator` in an attended graphical session. Use the normal login flow and open the dedicated test deployment. The check reads its manifest, exercises selections and closes the temporary browser. It sends no generation request and does not stop the rental. Review the submitted job separately using the signed-in procedure below.

## Signed-in journeys

1. Register from each invitation, verify the mailbox, check single-use promotion redemption and inspect billing history, invoice access and the administrator audit view. Check expiry and replay with the dedicated invitations.
2. Start from Apps and from GPU Cloud. Check signed rate and resources, changed-quote confirmation, insufficient capacity, duplicate submission protection and reservation ownership. Exercise File Manager, pinned SSH host key, persistence across Stop and Start, and termination. Both identities must see only their own records, files, usage and invoices.
3. On the four-4090 T2V-A14B workspace open **Continuous shot**. Select **16:9 Landscape**. Compare every visible choice with the current 832×480 row in the authorized metadata. Select **121 frames** and check 7.56 seconds. Change to **16:9 HD** and verify just 49 frames and 3.06 seconds. Switch back, choose 121 again and submit once. Verify the saved job and decoded MP4. Repeat the selector check with each available configured scope, including the 49-frame-only I2V renderer on five 5080s. Verify the fifth miner on Rig 2 and unrelated miners via the existing operations checks.
4. Save a 49-frame landscape project with one reference where supported, audio, captions and generated media. Test same-owner export, transfer via File Manager and import between compatible workspaces. Reject the other account's receipt, interrupted input, changed media and incompatible lengths. Confirm duplicate import reopens one copy. Check reserves and restore from the retained original. Keep portability disabled outside acceptance until the whole path passes.
5. On conditioned profiles review the handoff, direction, seams, regenerated extension and cancellation. On a new TI2V workspace check all three Additional duration estimates against native clips. Verify that only one series is submitted and the original remains available. Check narrative and silent exports, both subtitle files, native and converted cadence, and downloads. Refresh or reconnect once during generation and once during encoding. Verify resumed feedback and no duplicate job.
6. On each eligible training profile upload a small authorized dataset, validate, train, record actual step/loss, checkpoint, stop, resume, compare with the base and download adapters. Verify the other account cannot retrieve any artifact. In Playground check model selection, streaming and cancellation, context overflow, chat recovery, history and Stop/Start.
7. Run the [inference candidate checks](INSTANCE_INFERENCE_API.md#release-gate) with the two accounts. Verify active endpoint ownership, session expiry, revocation, concurrency, error handling and stopped/terminated denial before activating any customer scope. Keep independent launch review separate.
8. Terminate only the test allocations. Reconcile charges and accounts. Verify claims, accepted mining shares, miner identities outside each reservation, temperature and power limits, new Xid count, protected services and offsite restore evidence.

## Physical phone and assistive technology

Use an actual iPhone with Safari and VoiceOver, an Android phone with Chrome and TalkBack, and a desktop screen reader with keyboard navigation. Record device, OS, browser and assistive software versions with the outcome. Browser emulation does not close these checks.

- Test both themes, portrait and landscape, large text and zoom. Tab or swipe to the separate preview controls, pause and leave the viewport. Confirm the image card stays still and reduced motion or data saving prevents unsolicited video loading.
- Select an aspect ratio and a duration by its accessible name. Listen for selected duration and available choices after changing the canvas. Check that the submit control stays reachable with the keyboard open.
- Navigate to the end of a 30-scene timeline, reorder a scene, edit narration and return focus from the media and export dialogs. Confirm no outer-page horizontal scrolling or focus loss.
- Verify activity announcements on start, reconnect, failure, cancellation and completion. Listen for duplicate or continuous announcements. Download an MP4 and a subtitle file, then reopen the project.

## Security review scope

The test-only browser uses a pinned Ubuntu 26.04 base and pinned Playwright WebKit and Node builds. Noble compatibility libraries remain package-managed. Patched GStreamer packages replace both previously reported 1.24.2-1ubuntu4 installations. See the [Ubuntu advisory](https://ubuntu.com/security/CVE-2025-3887) and [GStreamer security notice](https://gstreamer.freedesktop.org/security/sa-2025-0001.html). Parsing untrusted media could reach affected codec code, so the rebuilt image stays network-isolated and restricted to reviewed fixtures. The [scan record](evidence/phase24-2/security.json) identifies the scanned image, database, package versions and SPDX digest. The host Chrome installation mounted read-only for Chromium checks is outside that image scan. No test image was published to the commercial registry.

External review must cover the shared kernel and NVIDIA driver, GPU sanitization limits, CDI isolation, per-GPU mining transitions, network boundaries, signed image verification, owner-scoped media, receipt key management, API routing and revocation, SSH and restoration. See the [independent review checklist](INDEPENDENT_SECURITY_AUDIT_CHECKLIST.md). Internal testing gives no external audit assurance.
