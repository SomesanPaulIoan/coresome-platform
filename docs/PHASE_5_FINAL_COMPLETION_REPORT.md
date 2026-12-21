# Coresome Phase 5 Final Completion Report

Date: 2026-12-21 UTC

## Outcome

Phase 5 is complete to the furthest independently executable point. The
production Revolut merchant key and mandatory webhook are installed and
verified for authentication, currency probes, raw-body signatures, replay
protection and PostgreSQL persistence. The customer catalog now uses nine
freshly rebuilt signed/SBOM-attested images that passed the image policy and
57/57 real workload requalification cases across all four physical rigs. The
commercial release is deployed while payment, checkout, invoicing and open
registration remain fail-closed pending the remaining owner/accountant gates.

No real payment, real credit, real invoice, GPU reset or independent security
review is claimed where one did not occur.

| Major item | Final classification |
|---|---|
| Production Revolut key installed, API authenticated, RON/USD probed | **DEPLOYED / LIVE VERIFIED** |
| Dedicated mandatory production webhook, separate signing secret and 13-event subscription | **DEPLOYED / LIVE VERIFIED** |
| Public HTTPS signature, timestamp, replay and PostgreSQL persistence checks | **LIVE VERIFIED (NON-FINANCIAL)** |
| Restricted per-account production checkout allowlist | **IMPLEMENTED / DEPLOYED / LIVE VERIFIED** |
| Controlled real `$5.00` purchase | **BLOCKED — OWNER ACTION REQUIRED** (fiscal approval and purchase confirmation) |
| SmartBill ZECE LA GRILE / CORE read-only readiness | **LIVE VERIFIED READ-ONLY** |
| Automatic real SmartBill invoicing | **BLOCKED — OWNER ACTION REQUIRED** (fiscal gate, final legal versions, tax policy) |
| Nine customer images rebuilt, scanned, SBOM-attested, signed, distributed and requalified | **IMPLEMENTED / AUTOMATED TESTS PASSED / LIVE VERIFIED / DEPLOYED** |
| Real workload requalification | **57/57 PASSED** across all four rigs and all nine images |
| Rig 1 full-rig-idle GPU sanitization maintenance plan | **PREPARED — OWNER APPROVAL REQUIRED** |
| Physical VRAM sanitization status for 20 GPUs | **UNSUPPORTED — DOCUMENTED LIMITATION** (`qualified_unsanitized`) |
| Python, PostgreSQL 17, Go, frontend and dependency validation | **AUTOMATED TESTS PASSED** |
| Internal security assessment and browser/negative tests | **IMPLEMENTED / AUTOMATED TESTS PASSED** |
| Independent security review and residual Docker/NVIDIA risk acceptance | **BLOCKED — EXTERNAL REVIEW / OWNER ACTION REQUIRED** |
| Owner administrator TOTP enrollment and recovery-code custody | **BLOCKED — OWNER ACTION REQUIRED** |
| Controlled rotation of five Purelymail app passwords | **BLOCKED — OWNER ACTION REQUIRED** |

## Production state

| Component | State |
|---|---|
| Commercial API/UI | `phase5-final-catalog-476ad0b-20261221`; active; health 200 |
| Control plane | `phase52-0058c91-20261220`; active; unchanged |
| Gateway | `phase5-83c3024-20261220`; active; unchanged |
| Public SSH | `phase4-fdaad2e-public-ssh`; active on port 2222; Ed25519 `SHA256:Vbg88RcVOIZkrmitYPiandl5J81QOfz4J90aIQZdtUs` |
| PostgreSQL 17 | Production commercial service migrated to `postgres:007_phase5_customer_image_security`; 0 active instances, 0 GPU claims, 0 orphan claims, 0 real payment orders, 0 real ledger entries, 0 invoices |
| Host agents | 4/4 ONLINE, release `0.4.13` |
| GPUs | 20/20 accounted for; 20/20 independent miners active; 320 W configured limit; 20/20 exact one-UUID visibility |
| Catalog | 12 active phase5s templates; 55 matching qualification rules |
| Public sites | `coresome.eu`, `zecelaexamene.ro`, `zecelainfo.ro` HTTP 200 with valid HTTPS |
| Protected containers | `zle-prod-app-1=27f3c9f251b1`, `zle-prod-caddy-1=66e392389e1f`, `zle-prod-postgres-1=d9ae6154d8f2`, `coresome-postgres=331dcc667b24` unchanged |

Final encrypted backup and restore drill:

- file: `control-plane-20261221T111304Z.tar.gz.gpg`;
- SHA-256: `ef6051f49feabd4fe7c6d1486e18df55fe49613a5c5857055dc4a7f1797664f6`;
- integrity, isolated PostgreSQL restore/live-start and cloned-service reconciliation: `ok`;
- encrypted off-site replicas: 2; second replica checksum verified;
- restored fleet: 4 hosts, 20 GPUs, 0 active claims; simulated balances reconcile.

Evidence: `docs/evidence/phase5_final/final-production-state.json`.

## Revolut production integration

Merchant identity is **ZECE LA GRILE S.R.L., CIF 53193948**. The owner supplied
a dedicated production key and attested that it belongs to this merchant. The
Merchant API does not expose a legal-entity/CIF lookup endpoint, so that
mapping is recorded as owner-attested alongside the official Romanian ANAF
company verification.

The dedicated key was installed through the protected no-echo installer at
`/etc/coresome-commercial/secrets/revolut-secret.key` (mode `0600`, owner
`coresome-commercial`). A separate webhook signing secret is installed at
`/etc/coresome-commercial/secrets/revolut-webhook.key` with the same protections.
No key or signing-secret value is present in Git, workspace files, VPS config,
browser bundles or the commercial journal.

Verified against production `https://merchant.revolut.com` (pinned API version
`2025-12-04`): authentication, order read, pending-order create/cancel for both
**RON and USD**, dispute read (including documented JSON-array parsing), and
webhook list/registration. The dedicated webhook is:

- ID: `4ceb353d-6698-476a-bcb6-e9f97f8f000c`;
- URL: `https://coresome.eu/api/v1/payments/revolut/webhook`;
- events: 13 — the eight order/payment lifecycle events plus all five
  `ORDER_PAYMENT_*` events and the four dispute events.

The existing `zecelainfo.ro` and `cloudgaming.ro` webhooks were read and left
unchanged. Invalid signatures and stale timestamps return `401`; a valid signed
non-financial probe on a cancelled probe order returns `204`; replay returns
`204`; PostgreSQL stores one durable `IGNORED` event with `duplicate_count=1`.
This is transport/signature/database evidence only, not a real payment webhook.

Evidence: `docs/evidence/phase5_final/revolut-production-activation.json`,
`docs/evidence/phase5_final/revolut-webhook-transport-probe.json` and
`docs/evidence/phase5_final/secret-exposure-audit.json`.

### Restricted checkout control

The commercial service now enforces a per-account allowlist:
`payments.checkout_restrict_to_allowlist` plus
`payments.checkout_allowed_user_ids`. When enabled, unlisted accounts receive
`403 CHECKOUT_NOT_ALLOWED`; an empty allowlist is rejected at configuration
validation. The current production configuration keeps the feature disabled,
with an empty list, while `payments.enabled` and `payments.checkout_enabled`
remain false.

## Controlled real purchase proposal

No real purchase was initiated, because the fiscal policy and final legal
document versions are not approved and the owner has not yet confirmed the
controlled test. The proposal is:

| Field | Proposed value |
|---|---|
| Service credits | `5.00 USD` |
| Proposed billing profile | Romanian billing customer |
| Payment currency | `RON` |
| Official BNR rate checked 2026-12-21 | `4.9910 RON/USD`, publication `2026-12-18` |
| Checkout subtotal | `24.96 RON` |
| Taxes | **Blocked** — production tax-policy row is `DRAFT/PENDING_ACCOUNTANT_REVIEW`; no rate or final total is asserted |
| Credits received | Exactly `5.00 USD` after provider-verified completion |
| Fiscal document | **Blocked** — no real invoice until the fiscal gate and CORE wording are approved; if activated, exactly one SmartBill invoice |
| Refund | Only after separate owner approval: MFA-authenticated administrator submits an idempotent full/partial provider refund; USD debit follows confirmed completion |
| Owner action | Manually complete Revolut Hosted Checkout; Coresome never receives card/CVV/banking credentials |

The checkout link is intentionally not generated. Once the owner/accountant
approve the tax policy, final Terms/Privacy versions and exact test account,
the operator can enable restricted checkout with the allowlist, run
`scripts/phase5/check_launch_gates.py`, and provide the checkout link. Evidence:
`docs/evidence/phase5_final/controlled-purchase-proposal.json`.

## SmartBill CORE

The production service is configured for ZECE LA GRILE S.R.L., CIF `53193948`,
provider `smartbill`, series `CORE`. Protected credentials are regular files at
`/etc/coresome-commercial/secrets/smartbill-username` and
`/etc/coresome-commercial/secrets/smartbill-token`, mode `0600`, owner
`coresome-commercial:coresome-commercial`.

Read-only live preflight returned HTTP 200 for
`/series?cif=53193948&type=f` with `CORE`, `GAM`, `ZLB`, `ZLG`, and the
authenticated payment-status probe returned the expected invoice-not-found
result. No invoice was created and no SmartBill mutation occurred.
`invoicing.enabled` and `invoicing.fiscal_gate_approved` remain false. Evidence:
`docs/evidence/phase5_final/smartbill-production-verification.json` and
`docs/evidence/phase5_final/smartbill-preflight.json`.

## Customer image security remediation

Every active customer image (nine images, not the pinned Pearl miner image) was
cleanly rebuilt from the pinned official bases and current Ubuntu repositories:

| Image role | Signed immutable registry digest |
|---|---|
| Ubuntu + CUDA | `100.106.202.56:9500/phase5s/cuda-ubuntu@sha256:221446466acb3e403bc0b08b102a93840cb2880b57d91f81035141e340927c17` |
| PyTorch + CUDA | `100.106.202.56:9500/phase5s/pytorch-cuda@sha256:4e13bfe7565ab1b6190e16b5fe152071e4b96f86b2c5f6aba8e0fef6124bc0dd` |
| JupyterLab | `100.106.202.56:9500/phase5s/jupyterlab@sha256:641da03cbe1460880e85bc963139743cfa94b2b84515a7cc3fb83a0f58bf4802` |
| vLLM | `100.106.202.56:9500/phase5s/vllm-cuda@sha256:07895a895ce19d1124ac276b1ca2c0a3067da4fb4827b022811767feac0b8cdc` |
| ComfyUI | `100.106.202.56:9500/phase5s/comfyui@sha256:04254f31e0b112fee70657a7d6c61667b112685893370ec7a1bda71454c2dfde` |
| Ollama | `100.106.202.56:9500/phase5s/ollama@sha256:d1c83847cc5a1a53ae616cb6cc1d106d590bdc9a30376780eab2132afcaf17bf` |
| Audio transcription | `100.106.202.56:9500/phase5s/audio@sha256:a36bab6341eed47f2c31bfe69c139721941f28c35b468ce6558cffb35b4e43e3` |
| PyTorch fine-tuning | `100.106.202.56:9500/phase5s/pytorch-cuda-finetune@sha256:a355091411dacb45f1ada84689be0fdd9efb97f852199c1e194d5b696ac70040` |
| Jupyter fine-tuning | `100.106.202.56:9500/phase5s/jupyterlab-finetune@sha256:6501a755c30c85f00f85129ac9eb3e9fb73cda4329a0ca9e14825aa2e178be7f` |

Each image has a verified Cosign signature over its manifest digest and a
verified SPDX JSON SBOM attestation. The private registry vulnerability gate
found 0 blocked findings; explicit Trivy secret scans of all nine final images
found 0 secrets. Every rebuilt image has zero OS and Python
package-version differences from its prior qualified image; the 638 raw
HIGH/CRITICAL records per image are the unfixed `linux-libc-dev` package, and
the checked-in content policy proves it consists only of 1,043 header and
documentation files with no ELF, executable, kernel image, module, symlink or
path outside include/documentation. No blanket suppression was used. See
`docs/IMAGE_SECURITY_ASSESSMENT.md`.

### Real workload requalification

The nine freshly signed images were distributed to all four rigs and tested in
57 real cases through the scheduler and exact CDI UUIDs. All 57 passed:

- Ubuntu/CUDA, PyTorch and JupyterLab single-GPU on every GPU family, plus
  same-NUMA multi-GPU and the Rig 1 four-GPU mixed and Rig 2 four-GPU cases;
- vLLM single-GPU, TP2 on Rigs 1/3/4, TP2 and PP4 on Rig 2, and DP2 on Rig 2;
- ComfyUI SDXL on every GPU family and Wan video generation on Rig 2;
- Ollama Qwen 2.5 0.5B on every GPU family;
- Whisper Large v3 audio transcription on every GPU family;
- PyTorch LoRA and QLoRA training and the Jupyter fine-tuning notebook.

Every case verified provider-independent output or inference, exact CUDA/GPU
visibility, clean termination, preservation of unrelated miner container IDs
and 320 W limits. After the run: 0 active instances, 0 GPU claims, 0 orphan
claims and 20/20 independent miners. Evidence:
`docs/evidence/phase5_final/requalification/full-summary.json` and all per-case
JSON records.

The production catalog migration `030_phase5_customer_image_security.sql`
(PostgreSQL `007`) promotes all 12 active templates to these image refs and all
55 active qualification rules to `phase5s`, preserving the recorded per-host
local image IDs. Production verification confirmed the migration is live.

## GPU sanitization status

All 20 GPUs remain `qualified_unsanitized`. The controlled single-GPU Rig 1
canaries established that miners/processes can be stopped cleanly and synthetic
memory tests can run, but default exact-UUID FLR is refused while persistenced
or sibling GPU clients remain active. No hardware reset was performed.

The Rig 1 full-rig-idle maintenance plan is complete in
`docs/RIG1_FULL_IDLE_SANITIZATION_PLAN.md`: exact host/UUID/PCIe/IOMMU/NUMA
topology, quiesce sequence, synthetic test, sequential exact-UUID reset order,
45–90 minute downtime estimate, risk, recovery and rollback. Explicit approval
is requested for Rig 1 only in **2026-12-22 02:00–04:00 UTC**. That plan
explicitly excludes host reboot, bus reset, driver unload and any Rig 2/3/4
change; no approval has been assumed. Sanitization-sensitive workloads remain
prohibited.

## Validation and dependency checks

| Check | Result |
|---|---|
| Full Python suite | **361 tests passed across the combined run** (353 default run + 8 isolated PostgreSQL 17), 0 failed, 0 unrun |
| PostgreSQL runtime | **8/8 passed** in a disposable PostgreSQL 17 container with `max_connections=180`, including 70-GPU scheduler concurrency and concurrent financial flow |
| Go public SSH broker | `go mod verify`, `go test ./...`, `go vet ./...` passed |
| Frontend commercial + workspace builds | passed |
| npm audit (production and full) | 0 vulnerabilities |
| Synthetic billing browser | 20/20 checks passed, zero browser errors, desktop/mobile/light/dark screenshots regenerated |
| Production browser smoke | 17/17 checks passed, zero unexpected browser errors, financial admin correctly denied without MFA |
| Repository Trivy | 0 HIGH/CRITICAL vulnerabilities, 0 secrets |
| Customer image scans | 9 images: 0 secrets, 0 blocked findings; 638 documented header-only records per image |
| Real workload requalification | **57/57 passed** |
| 70-GPU PostgreSQL concurrency benchmark | 70 unique claims, 30 expected no-capacity responses, 0 duplicates/errors; 100/100 concurrent financial events, 0 balance-chain mismatches; p95 allocation 8990.108 ms, p95 financial 340.6 ms |

Evidence: `docs/evidence/phase5_final/validation-gaps.json`,
`docs/evidence/phase5_final/image-remediation-publications.json`,
`docs/evidence/phase5_final/requalification/full-summary.json`,
`docs/evidence/phase5_final/production-browser.json` and
`docs/evidence/phase5_2/billing-browser.json`.

## Security, MFA and secrets

- The owner TOTP MFA enrollment and recovery-code custody remain the owner's
action; financial administration fails closed until enrolled.
- The exact Revolut production key pattern was checked with zero hits in the
workspace, Git history, VPS config, commercial web bundle and commercial
journal. Dedicated secret files are `0600` and outside Git.
- Five Purelymail app-password rotation remains an owner action using the
protected installer; existing live mail must be verified before revoking old
passwords. Educational-platform credentials are untouched.
- Internal ASVS-oriented review and negative tests are complete. Independent
external security review and owner acceptance of the shared-kernel Docker,
rootful daemon and NVIDIA driver TCB remain required. This report is not an
independent security certification.
- All 20 GPUs, 4 host agents and unrelated educational services remain
unchanged and monitored.

## Remaining owner actions and blockers

1. **Fiscal/legal approval:** obtain accountant/owner approval for the tax
   policy matrix, final Terms and Privacy versions, CORE invoice wording,
   refunds/corrections and RO e-Factura applicability. Then record approved
   `tax_policies` and enable SmartBill only through the gated flags.
2. **Controlled real payment:** confirm the `5.00 USD` credit test, billing
   profile/currency, applicable tax and invoice behavior, and the approved
   test account user ID. After fiscal approval, enable the restricted
   allowlist checkout, run the machine launch check, and complete Hosted
   Checkout manually. A real refund requires separate explicit approval.
3. **Owner MFA:** enroll TOTP in the private administration interface and store
   the ten recovery codes offline; do not send them through support or Git.
4. **Rig 1 maintenance:** explicitly approve the full-rig-idle maintenance
   window in `docs/RIG1_FULL_IDLE_SANITIZATION_PLAN.md` if controlled
   per-UUID FLR qualification should proceed. Do not treat mining activity as
   proof that hardware sanitization is impossible.
5. **Independent security review:** appoint a qualified reviewer, provide
   `docs/SECURITY_AUDIT_PACKAGE.md`, and record findings and residual-risk
   acceptance before hostile public multi-tenancy.
6. **Purelymail rotation:** prepare five replacement app passwords, install
   them using the protected scripts on the VPS/Rig 2, verify live delivery and
   IMAP, then revoke the old passwords one at a time.
7. **Restricted beta approval:** keep invitation-only registration and account
   approval until the remaining gates are recorded; financial activation and
   public onboarding remain separate decisions.

Unrestricted real payments, automatic real invoicing, public onboarding and
hostile multi-tenancy are **not enabled**. All launch gates are recorded in
`docs/COMMERCIAL_LAUNCH_GATES.json` and are enforced by
`scripts/phase5/check_launch_gates.py`.
