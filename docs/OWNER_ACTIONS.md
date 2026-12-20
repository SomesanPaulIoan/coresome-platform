# Owner Actions Required

Date: 2026-12-20

The software continues to fail closed until the actions below are recorded.
None of these items was approved or enrolled by the implementation agent.

## 1. Revolut legal entity and credentials

The read-only inspection confirmed that the existing production Merchant
credential exposes two educational/legacy webhooks and is configured alongside
SmartBill CIF `53193948`, but the Merchant API cannot return the legal entity,
CIF or full currency list. No existing credential or webhook was changed.

1. In Revolut Business, open the production Merchant account and confirm the
   legal entity is **ZECE LA GRILE S.R.L., CIF 53193948**, the settlement
   account is correct, and whether both **RON and USD** are enabled. Do not use
   the meditation account or any ZECE LA INFORMATICA credential.
2. Prefer a dedicated Coresome API key. In the Revolut API Console create a
   production Secret key for that merchant with only the required permissions:
   `merchant-orders:read`, `merchant-orders:write`,
   `merchant-disputes:read`, `merchant-webhooks:read`, and
   `merchant-webhooks:write`. Do not grant payouts, customer, report,
   subscription or unrelated write permissions.
3. If Revolut does not permit a second key, explicitly approve reuse of the
   existing main ZECE LA GRILE key in writing after confirming it cannot affect
   zecelainfo.ro. Reuse is not approved merely because the key exists.
4. Run the protected interactive installer. It verifies the key by read-only
   probe and writes it as `0600` owned by the commercial service:

   ```bash
   sudo /opt/coresome-commercial/current/scripts/phase5/install_revolut_credentials.py
   ```

5. Register the dedicated Coresome webhook and install its separate signing
   secret; this script never deletes or updates the two educational/legacy
   webhooks:

   ```bash
   sudo python3 /opt/coresome-commercial/current/scripts/phase5/configure_revolut_webhook.py \
     --check-only
   sudo python3 /opt/coresome-commercial/current/scripts/phase5/configure_revolut_webhook.py
   ```

   The script installs the webhook signing secret as `0600`, owned by the
   commercial service, without printing it and without enabling payments.

## 2. Accountant and legal policy approval

1. Give [`FISCAL_POLICY_REVIEW.md`](FISCAL_POLICY_REVIEW.md) and
   [`TAX_AND_EFACTURA_REVIEW.md`](TAX_AND_EFACTURA_REVIEW.md) to the Romanian
   accountant/tax counsel.
2. Obtain a written decision for every offered customer/category in the review
   matrix: fiscal event/document, place of supply, VAT rate/treatment, evidence
   required for EU VAT IDs, currency, rounding, refunds and RO e-Factura.
3. Approve final legal document versions for Terms, Privacy, Payment/Credit,
   Refunds and Storage. The current `phase5-draft-*` versions cannot enable
   checkout.
4. Record the approved versioned `tax_policies` rows and fiscal evidence. Do not
   use the zero-rate draft row.
5. Verify SmartBill company bank details, CORE tax names and final invoice
   wording.
6. Only after approval should an operator set
   `invoicing.fiscal_gate_approved=true` and `invoicing.enabled=true`. Run
   `scripts/phase5/check_launch_gates.py` before each financial flag change.

## 3. Administrator MFA

1. Open the private Tailscale-only Coresome Administration → Security & alerts.
2. Choose **Enroll MFA**, scan/enter the local TOTP provisioning secret into an
   authenticator you control, and confirm a current six-digit code.
3. Save the ten one-time recovery codes offline, separate from the password.
   They are shown once and stored only as hashes on the server.
4. Confirm the MFA status becomes enabled and sign out/in with TOTP.
5. Do not send recovery codes to support, email, chat or this repository.
6. Record the enrollment date and recovery-code storage location; do not record
   the codes.

Financial overview, refunds, adjustments, invoice retry/reconciliation and
exports already fail closed until the administrator has completed MFA.

## 4. Controlled real payment approval

Before any real charge, approve the following concrete proposal in writing:

| Field | Proposed controlled test |
|---|---|
| Service credits | `5.00 USD` (configured minimum) |
| Payment currency | `RON` for a Romanian billing profile; at BNR `4.9910` dated 2026-12-18, five USD is `24.96 RON`, with the checkout-time quote authoritative. `USD` is available only if Revolut confirms USD for the merchant and the customer bills outside Romania. |
| Credit received | Exactly `$5.00` USD service credit, independent of card/provider markup |
| Taxes | `$0.00` currently because no fiscal policy is approved; this test cannot proceed as a fiscal/invoice test without accountant approval |
| Invoice | No real fiscal invoice until the fiscal gate is approved; if activated, exactly one SmartBill CORE document |
| Refund | If desired, an administrator with MFA requests a full provider refund with a reason and idempotency key; USD credit is debited only after Revolut confirms completion |
| Owner action | Complete Revolut Hosted Checkout manually using your own payment method |

Approve the exact currency/profile, confirm whether a refund is part of the
test, and confirm that no fiscal document will be issued under the closed gate.
The implementation agent will not initiate the charge.

After the owner completes payment, verify one provider order, one webhook
reconciliation, one USD ledger credit, the confirmation email, no change to
simulated balance and (only if approved) one invoice.

## 5. GPU sanitization window or isolated canary

The controlled canary work established a hardware/driver constraint without
changing any GPU: the target miner, CUDA processes, monitor and
`nvidia-persistenced` can all be stopped for one GPU, but NVIDIA's per-GPU
default FLR still returns `In use by another client` while any sibling GPU
mining client remains active on the same host driver. Current host-wide reset,
PCIe bus reset and driver unload are prohibited. Choose one:

- provide dedicated isolated canary hardware with no mining or customer data;
  or
- approve a specific maintenance window in which **every GPU on one rig is
  idle**, listing exact host/GPU UUIDs, stop/start procedure, expected mining
  downtime, adjacent IOMMU/PCIe impact, rollback and recovery steps; or

Start with dedicated isolated hardware. Rig 3's shared IOMMU group 32 and Rig 2's
historical remapped rows must be respected. The approval must say explicitly
that reset/sanitization testing is authorized and identify the exact target;
generic maintenance approval is insufficient. No GPU is promoted from
`qualified_unsanitized` from a command exit code or memory-marker scan alone.

## 6. Independent security review and risk acceptance

1. Appoint a qualified independent security reviewer.
2. Provide [`SECURITY_AUDIT_PACKAGE.md`](SECURITY_AUDIT_PACKAGE.md),
   [`SECURITY_ARCHITECTURE.md`](SECURITY_ARCHITECTURE.md),
   [`SECURITY_RISK_REGISTER.md`](SECURITY_RISK_REGISTER.md) and the
   `docs/evidence/phase5_3/` artifacts.
3. Require written findings covering Docker/runc/kernel escape, rootful Docker,
   NVIDIA driver/device exposure, exact CDI UUID isolation, public SSH/browser
   gateway, payment callbacks, tenant isolation and backup recovery.
4. Do not treat internal tests or a successful penetration attempt as an
   independent review.
5. Record owner acceptance or rejection of residual shared-kernel/NVIDIA risk
   after review. Native Docker remains trusted-internal until accepted.

## 7. Restricted beta activation decision

After the financial, MFA, fiscal, sanitization and independent-review decisions
above:

1. Approve the restricted-beta cohort and invitation process.
2. Keep public registration disabled. An invitation creates only a pending
   account; approval and verified identity remain required.
3. Approve a reviewed customer-image maintenance plan for the current phase3d
   base images. The PyTorch canary scan found 638 HIGH/CRITICAL Ubuntu package
   records; build, scan, sign, attest an SBOM and requalify patched images before
   onboarding customers. Do not silently upgrade production images.
4. Keep sanitization-sensitive workloads prohibited while GPUs remain
   `qualified_unsanitized`.
5. Approve each commercial flag change: `funding_mode`, `payments.enabled`,
   `payments.checkout_enabled`, `invoicing.enabled`.
6. Run `scripts/phase5/check_launch_gates.py`; unresolved gates must block the
   activation.

## 8. Controlled rotation of the five Purelymail app passwords

The protected rotation path preserves mail service:

1. In Purelymail, create five new app passwords, one each for `billing@`,
   `noreply@`, `support@`, `contact@` and `alerts@`. Do not reuse a password.
2. On the Hostinger commercial VPS, run:

   ```bash
   sudo /opt/coresome-commercial/current/scripts/phase5/install_purelymail_credentials.py \
     --scope commercial
   ```

   Enter the new commercial passwords without echo. The script verifies SMTP
   and required IMAP authentication before atomically replacing files.
3. On Rig 2, run:

   ```bash
   sudo /home/paul-ioan-somesan-rig-ai-2/coresome-platform/scripts/phase5/install_purelymail_credentials.py \
     --scope alerting
   ```

   Enter only the new `alerts@` password. Do not copy it to the VPS.
4. Verify one controlled message per identity, the Support/Contact IMAP sync,
   an alert email through Rig 2 and received SPF/DKIM/DMARC results.
5. Only after all five new credentials are verified, revoke the five old app
   passwords in Purelymail one at a time and confirm delivery remains healthy.
6. Never rotate `zecelainfo.ro` or `zecelaexamene.ro` mail credentials as part
   of Coresome work.

If any verification fails, the script does not replace the working file; keep
the old app password active until the cause is resolved.

