# Coresome security and production acceptance

28 December 2026 · Controlled Founding Beta · [release report](PHASE_24_3_FINAL_COMMERCIAL_ACTIVATION_REPORT.md)

## Authorized credit and account control

Two verified, invited customer identities used separate browser contexts, wallets, SSH keys and encrypted workspaces. The owner completed the normal administrative MFA challenge. The financial operator posted exactly USD 10 to each through the existing administrative adjustment action for “Phase 24.3 internal acceptance — no real payment.” The [redacted audit receipts](evidence/phase24-3/paid/credits.json) and [independent wallet reads](evidence/phase24-3/paid/wallets.json) show one adjustment per account, no preceding USD 3 entry and no promotional posting. The administrator signed out. Do not retry the adjustments. The [final ledger](evidence/phase24-3/paid/meter.json) records customer-role QA usage at signed rates. No payment order was created.

## Production browser evidence

| Journey | Verified result and boundary |
|---|---|
| Identity and billing | [Invitation, verification, invoice lists, admin denial and distinct keys](evidence/phase24-3/ownership-final.json). The original zero balances correctly caused [HTTP 402](evidence/phase24-3/resume/reserve-final.json). The two internal accounts did not redeem a public promotion or buy anything. |
| Deployment | [Signed customer launches](evidence/phase24-3/paid/lifecycle.json) through Apps on desktop and a mobile viewport. Ownership checks returned 404 for foreign detail, metrics, logs, inference management and workspace grants. The quote conflict in a concurrent test never reached READY. |
| API | [Production HTTPS](evidence/phase24-3/paid/inference.json) with two independently signed-in customers. Foreign keys in both directions failed. Discovery, chat, streaming, limits, usage, cancellation, short expiry and revocation were exercised. An explicit dashboard logout invalidated its cookie, leaving the independent deployment key valid until disabled, expired or revoked. [Key audit](evidence/phase24-3/paid/key-audit.json) and [journal pattern check](evidence/phase24-3/paid/log-check.json) cover only the tested keys and indicated logs. |
| Playground | [Conversation restoration](evidence/phase24-3/paid/playground.json) on the three tested Ollama models. A workspace contains its own history. No raw proxy destination comes from the client. A failed stream is never silently resubmitted. |
| Training | Both [guided profiles](evidence/phase24-3/paid/training.json) validated the uploaded data, paused, resumed, evaluated, exported, restarted and retained exact adapter hashes. Cross-account downloads failed. |
| Studio | [Real account-bound archive](evidence/phase24-3/paid/studio.json), [eight matching files](evidence/phase24-3/paid/content.json). A foreign receipt and corrupt media failed before import. An interrupted upload did not enable confirmation. Reimport of the original reused its project. The installed guest never obtained the signing key. |
| GPU Cloud | [Customer journey](evidence/phase24-3/paid/cloud.json) with an accepted quote, terminal, pinned SSH, File Manager and a [verified test file](evidence/phase24-3/paid/file-check.json) before and after restart. |
| Activation | The reviewed production cohort contains two explicitly approved campaign accounts. The [API gate](evidence/phase24-3/paid/beta-api.json) and [transfer gate](evidence/phase24-3/paid/beta-transfer.json) removed the temporary QA grants. Neither gate accepts a wildcard. No real customer's deployment or credentials were used for acceptance. |

## Release controls

The [commercial service](../coresome/inference_profiles.py) and [gateway](../gateway/inference.py) must independently allow the signed-in account and managed model. Keep the two `inference_api.allow_account_ids` and `managed_profiles` lists explicit on both services. The commercial origin must use HTTPS. The gateway must also be enabled. Removing an account or model blocks new requests with existing keys. A new campaign member needs a reviewed change on both services. Keep unrestricted enrollment closed.

For project transfers, both services require `creator_portability.enabled` and an explicit `allow_account_ids` list. On the commercial side, each entry in `profiles` identifies an exact `host`, `model` and `gpu_count`. Only new deployments receive the opt-in. The host checks the signed image, cache revisions, resource limits and distinct GPUs. The gateway reads a private 32-byte `creator_transfer_key_file` owned by the service with mode 0600. Keep it outside the repository and workspaces, back it up securely before use and retain it across releases. Switching it invalidates earlier receipts. Removing the gateway grant stops transfers even for a running opted-in workspace.

## Operating and rollback checks

1. Check active allocations, GPU claims, established gateway connections, protected services, financial state and the latest verified encrypted restore and replica. Defer activation during any other workload.
2. Keep the two access lists synchronized. Confirm the selected release hashes, configuration ownership, private receipt key and signed runtime contracts. Never print the lists or key. Use separate, audited test allocations for future canaries.
3. Require an authenticated owner for management. A key presented to a different instance must fail without revealing its model. Check 401 for a missing credential over TLS, both protected sites, all relays and the public monitor. Verify balance and session boundaries again after any policy change.
4. If checks fail, restore the previous immutable release and service-specific configuration snapshots under the deployment lock. Verify protected state, the restricted API response and monitor health again. Never restore an old billing database as an application rollback.

## Internal security review and external handoff

The [initial release pair](evidence/phase24-3/release.json) preserved service configuration, protected sites and the financial snapshot. Named chat writes use the existing workspace authorization, CSRF, a fixed route and a version check. History is scoped by model and encrypted workspace. The gateway takes no arbitrary destination from a browser. [Regression coverage](evidence/phase24-3/regression.json) includes authorization, billing, sessions, quote and scheduler checks. Browser checks do not prove that every protected route is free of XSS or CSRF defects.

The [scan summary](evidence/phase24-3/scan.json) records zero npm findings and zero HIGH or CRITICAL findings on the **isolated browser image** using cached Trivy data. The static bundle has no package manifest. Its scan cannot establish dependency safety. [GStreamer remediation](PHASE_24_2_ACCEPTANCE_HANDOFF.md#security-review-scope) remains in place. The [legacy Ollama assessment](evidence/phase23-2/ollama-existing-image-reassessment.json) recorded 313 fixable HIGH/CRITICAL header findings. Do not republish that digest. The [signed replacement](evidence/phase21-2/ollama-image-security.json) needs full per-placement compatibility or a reviewed narrower mapping before migration. No blanket exception or production image substitution was made.

Provide the reviewer the [audit package](SECURITY_AUDIT_PACKAGE.md), [independent checklist](INDEPENDENT_SECURITY_AUDIT_CHECKLIST.md), [architecture](ARCHITECTURE.md), [scope ledger](CORESOME_MASTER_REQUIREMENTS_CLOSURE.md) and [redacted evidence](evidence/phase24-3/). Request an independent assessment of MFA and session boundaries, CSRF and rendering, payment and credit integrity, signed images and SBOMs, container isolation, shared kernel and NVIDIA driver trust, device ownership, egress, storage and transfer limits, gateway termination, telemetry redaction, disaster recovery and residual GPU memory. Require written findings, remediation verification and owner risk acceptance before unrestricted launch. No production reset, driver change or VM qualification occurred.

Use the [physical-device checklist](PHASE_24_2_ACCEPTANCE_HANDOFF.md#physical-phone-and-assistive-technology) plus keyboard and spoken feedback for API key reveal, chat switching and training cancellation. Record device, software version, orientation, focus order and announcements on real hardware. Emulation and automated accessibility scans are supplemental.
