# Coresome Phase 5 Final Completion Report

Date: 2026-12-20

## Outcome

Phase 5 implementation, validation, production preparation and evidence are
complete to the furthest independently executable point. The final commercial
release is deployed, the mandatory webhook path and refund-order semantics are
implemented and tested, SmartBill CORE access is revalidated, all PostgreSQL
and Go test gaps are closed, and the twenty-GPU hardware procedure has been
executed as far as the production host driver safely permits.

Real Revolut payment processing is **not activated**. The owner-created or
owner-approved dedicated production API credential has not been installed,
and the dedicated Coresome webhook cannot be registered without it. The
accountant/owner fiscal gate is also closed, so no customer checkout, real
charge, real credit or real invoice was initiated. No result below represents
those actions as complete.

| Deliverable | Final classification |
|---|---|
| Production release and protected infrastructure preservation | **DEPLOYED / LIVE VERIFIED** |
| Revolut order, signed quote, webhook, refund, dispute and admin visibility | **IMPLEMENTED / AUTOMATED TESTS PASSED / DEPLOYED** |
| Production Revolut entity/key/webhook activation | **BLOCKED — OWNER ACTION REQUIRED** |
| Controlled real `$5` purchase | **BLOCKED — OWNER ACTION REQUIRED** |
| SmartBill CIF/CORE credential and series readiness | **LIVE READ-ONLY VERIFIED** |
| Fiscal policy approval and live SmartBill invoicing | **BLOCKED — OWNER ACTION REQUIRED** |
| Customer Add Credits and billing UI | **DEPLOYED / LIVE BROWSER VERIFIED** |
| PostgreSQL, Python and Go validation | **AUTOMATED TESTS PASSED** |
| Controlled GPU canary assessment | **LIVE VERIFIED WITH DOCUMENTED DRIVER LIMITATION** |
| Physical VRAM sanitization qualification for 20 GPUs | **UNSUPPORTED — DOCUMENTED LIMITATION** |
| Internal ASVS-oriented security review | **IMPLEMENTED** |
| Independent external security review | **BLOCKED — EXTERNAL REVIEW REQUIRED** |
| Owner MFA enrollment and risk acceptance | **BLOCKED — OWNER ACTION REQUIRED** |
| Customer image patch/requalification | **BLOCKED — OWNER ACTION REQUIRED** |

## Production state

| Component | State |
|---|---|
| Commercial API/UI | `phase5-final-ebae460-20261220`; active; health 200 |
| Control plane | `phase52-0058c91-20261220`; active; health 200; no control restart in the final commercial rollout |
| Gateway | active; unchanged |
| Public SSH | active on 2222; IPv4/IPv6 fingerprint `SHA256:Vbg88RcVOIZkrmitYPiandl5J81QOfz4J90aIQZdtUs` |
| PostgreSQL 17 | healthy; 0 GPU claims, 0 active instances, 0 payment orders, 0 real ledger entries, 0 invoices, 0 webhook rows |
| Host agents | 4/4 active, release `0.4.13` |
| GPUs | 20/20 accounted for, 20/20 independent mining containers active, 20/20 exact one-UUID visibility, 20/20 320 W limits |
| Public sites | `coresome.eu`, `zecelaexamene.ro`, `zecelainfo.ro` HTTP 200 with valid TLS |
| Protected containers | `zle-prod-app-1=27f3c9f251b1`, `zle-prod-caddy-1=66e392389e1f`, `zle-prod-postgres-1=d9ae6154d8f2`, `coresome-postgres=331dcc667b24` unchanged |

Final post-deployment backup:

- file: `control-plane-20261220T203323Z.tar.gz.gpg`;
- SHA-256: `2aa3cf8c0e9232c8cf570da6082417f11c5c8d7df8074e3d4f91e326230c2a28`;
- integrity and isolated restore/live-start: `ok`;
- encrypted off-site replicas: 2;
- second replica checksum verified.

Evidence: `docs/evidence/phase5_3/final-production-state.json`,
`docs/evidence/phase5_3/final-backup.json` and
`docs/evidence/phase5_3/final-gpu-state.json`.

## Revolut production readiness

The read-only inspection of the authorized `zecelainfo-vps` established:

- the main business environment uses production `merchant.revolut.com`, API
  `2025-12-04`, SmartBill CIF `53193948`, and existing educational/legacy
  webhooks for `zecelainfo.ro` and `cloudgaming.ro`;
- the meditations environment uses CIF `53408044`, separate credentials and
  the separate `ZLI` configuration and is excluded from Coresome;
- no Coresome API key or Coresome webhook exists;
- the Merchant API cannot create API keys and does not expose a legal-entity,
  CIF or complete supported-currency read endpoint.

No existing credential, webhook or educational configuration was modified,
copied or revoked. Evidence:
`docs/evidence/phase5_3/revolut-upstream-discovery.json`.

The Coresome implementation now provides:

- server-side orders, hosted checkout and pinned `2025-12-04` version;
- environment/origin validation (`production` must use
  `https://merchant.revolut.com`);
- signed immutable quotes with exact user/profile/credit/tax/FX/expiry binding;
- one order per quote token, pending-order expiration and parallel-creation
  claim;
- raw-body HMAC signature verification, five-minute timestamp tolerance,
  constant-time comparison, unique event fingerprints and duplicate telemetry;
- exact provider retrieval and type/order/reference/amount/currency checks
  before any purchase credit;
- signed refund-order processing through `related_order_id`: completed refunds
  debit exactly once, failed refunds do not debit, and original-order aggregate
  lag is handled from a verified completed refund record;
- dispute reconciliation and idempotent chargeback/won-dispute reversal;
- private MFA-admin webhook delivery, retry, duplicate and payment lifecycle
  inspection;
- a production webhook endpoint that fails closed with HTTP 503 when secrets
  are not installed and stores no event for an unsigned callback;
- an interactive protected credential installer and dedicated webhook
  registration/rotation script that preserve all existing webhooks.

Dedicated production activation remains blocked by owner action:

1. Confirm in Revolut Business that the merchant/settlement account is ZECE LA
   GRILE S.R.L., CIF `53193948`, and confirm whether RON and USD are enabled.
2. Create a dedicated production Secret key with only the minimum scopes:
   `merchant-orders:read`, `merchant-orders:write`, `merchant-disputes:read`,
   `merchant-webhooks:read`, `merchant-webhooks:write`; or explicitly approve
   reuse of the existing ZECE LA GRILE main key after confirming no educational
   interference. Do not use the meditation key.
3. Run the installed interactive installer and then the dedicated webhook
   registration script:

   ```bash
   sudo /opt/coresome-commercial/current/scripts/phase5/install_revolut_credentials.py
   sudo /opt/coresome-commercial/current/scripts/phase5/configure_revolut_webhook.py --check-only
   sudo /opt/coresome-commercial/current/scripts/phase5/configure_revolut_webhook.py
   ```

No owner card data, CVV or banking credentials are required or should be sent
through Coresome.

## Controlled real payment proposal

No real charge was initiated. Once credentials, webhook registration, legal
documents and the applicable fiscal policy are approved, the proposed
controlled test is:

| Field | Proposed value |
|---|---|
| Service credits | `5.00 USD` |
| Romanian RON payment | At BNR publication `2026-12-18`, rate `4.9910 RON/USD`; quote result `24.96 RON` using exact half-up minor-unit rounding |
| Non-Romanian USD payment | `5.00 USD`, only after Revolut confirms USD support for the merchant |
| Taxes/invoice | Subject to accountant/owner approval; currently no approved tax policy and no real invoice is permitted |
| Payment completion | Owner manually completes Revolut Hosted Checkout |
| Refund | Only with separate owner approval, using MFA-admin idempotent provider refund |

The checkout-time quote is authoritative until expiry. A browser return remains
reconciliation only; credit requires authoritative provider state or a signed
webhook followed by provider lookup. After the real payment, the required
chain is: provider order → actual signed production webhook → PostgreSQL event
→ provider lookup → exactly one `CREDIT_PURCHASE` → confirmation email →
financial-admin visibility, with invoice only if the fiscal gate is approved.

## SmartBill CORE

The protected Coresome SmartBill credential was verified read-only against
V1:

- `GET /series?cif=53193948&type=f` returned HTTP 200 and
  `CORE`, `GAM`, `ZLB`, `ZLG`;
- authentication and company access succeeded on the payment-status preflight;
- no invoice was created and no SmartBill mutation occurred.

Evidence: `docs/evidence/phase5_3/smartbill-credential-preflight.json`.

The code remains gated by `invoicing.enabled=false` and
`invoicing.fiscal_gate_approved=false`. Invoice creation uses unique payment
association, exact decimal JSON, idempotent retry rules, ambiguity stop,
verified existing-invoice reconciliation and billing-email PDF attachment.
Fiscal approval, tax treatment, RO e-Factura applicability, refund correction
and final invoice wording remain accountant/owner decisions.

## Test and dependency results

| Check | Result |
|---|---|
| Full Python suite | **356/356 passed, 0 failed, 0 skipped** |
| Isolated PostgreSQL 17 runtime | **8/8 passed**, disposable tmpfs container, no production database |
| Go broker | **7/7 passed**, `go mod verify` passed, `go vet ./...` passed |
| Frontend commercial build | passed |
| Frontend workspace build | passed |
| `npm audit --omit=dev --audit-level=high` | 0 vulnerabilities |
| Repository Trivy vuln/secret | 0 HIGH/CRITICAL, 0 secrets |
| Synthetic billing browser | 20 checks passed, 0 browser errors, 12 screenshots |
| Production browser smoke | 17 checks passed, one expected MFA-gated 403, 0 unexpected browser errors |
| 70-GPU PostgreSQL load | 70 unique claims, 30 expected no-capacity, 0 duplicates, 0 unexpected errors |
| Concurrent financial load | 100/100 events, 0 errors, 0 balance-chain mismatches |

Evidence: `docs/evidence/phase5_3/final-test-results.json`,
`docs/evidence/phase5_3/postgres-70gpu-financial-benchmark.json`,
`docs/evidence/phase5_3/final-production-browser.json` and
`docs/evidence/phase5_2/billing-browser.json`.

## Image security findings

- `pearlfortune/pearl-miner:v2.3.7`: 6 HIGH package records, 3 unique IDs, 0
  secrets.
- `coresome/pytorch-cuda:phase3d`: 595 HIGH and 43 CRITICAL Ubuntu package
  findings, 0 secrets, from an extended Trivy scan.
- No image was silently rebuilt, retagged, replaced or ignored. The current
  customer image does not pass the commercial image security gate and requires
  a reviewed patched build, scan assessment, signature, SBOM attestation and
  CUDA/PyTorch/NCCL/vLLM/Jupyter requalification before customer onboarding.

This image-maintenance gate is separate from financial checkout activation.
Evidence: `docs/evidence/phase5_3/image-security-postflight.json`.

## GPU qualification

All 20 production GPUs remain `qualified_unsanitized`; no stronger hardware
sanitization claim is made. The final matrix records exact UUID, rig, IOMMU/NUMA,
reset capability, final miner container ID, exact one-UUID visibility, 320 W
limit and current state.

Controlled canary activity on Rig 1:

- stopped only one target miner at a time;
- used an unprivileged exact-CDI container with no network, no mounts and no
  capabilities;
- wrote a synthetic 8 GiB marker and scanned uninitialized allocations from a
  different UID;
- preserved all sibling miner container IDs and restored every miner;
- confirmed all four GPUs and 320 W limits after each attempt;
- observed no Xid increment;
- performed no host reboot, driver unload or PCIe bus reset.

NVIDIA default FLR was refused for the primary GPU, for the persistenced-held
device, and for a non-primary device while sibling GPU mining clients remained
active—even after pausing the monitor and `nvidia-persistenced` for the target.
This is a host-driver operational constraint, not proof that hardware cannot
reset. The next supported method is dedicated isolated canary hardware or a
separately approved full-rig-idle maintenance window. Sanitization-sensitive
workloads remain prohibited.

Evidence: `docs/GPU_SANITIZATION_EVIDENCE.md`,
`docs/evidence/phase5_3/final-gpu-state.json` and the five
`docs/evidence/phase5_3/gpu-canary-*.json` records.

## Security, MFA and secrets

- Internal ASVS-oriented review and regression tests are complete; independent
  review is not claimed.
- Financial and security administration remain fail-closed until owner TOTP
  enrollment. Production admin records currently show MFA not enrolled; no
  automatic enrollment was performed.
- Exact secret values were checked against 40 production config/bundle files,
  1,223 repository files and service logs with 0 hits. Repository and Trivy
  scans found 0 secrets. Purelymail replacement credentials remain an owner
  rotation action.
- Owner acceptance of the shared-kernel Docker/runc and NVIDIA driver trust
  boundary remains required before hostile public multi-tenancy.

## Remaining owner actions

The complete ordered checklist is in [`OWNER_ACTIONS.md`](OWNER_ACTIONS.md).
The immediate blockers are:

1. Confirm Revolut legal entity/settlement/currency support and create or
   explicitly approve the dedicated Credential and webhook.
2. Obtain accountant/owner approval for fiscal policies, final legal document
   versions, tax treatment, refunds and RO e-Factura.
3. Run the interactive credential installer and webhook registration script.
4. Approve and manually complete the controlled `$5` payment only after the
   prerequisites are recorded.
5. Enroll owner TOTP and securely store recovery codes.
6. Approve patched customer-image maintenance/requalification.
7. Approve an isolated canary or full-rig-idle GPU maintenance window.
8. Appoint the independent security reviewer and record owner risk acceptance.
9. Execute controlled Purelymail credential rotation.

Unrestricted public registration, real checkout and hostile public Docker
multi-tenancy remain disabled. No unverified gate was enabled to claim
completion.
