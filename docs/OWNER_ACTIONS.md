# Owner Actions Required

> Phase 6 update: the current consolidated decisions, credential
> replacements and activation order are in
> [`FINAL_OWNER_ACTIONS.md`](FINAL_OWNER_ACTIONS.md).

Date: 2026-12-21

The software continues to fail closed until the actions below are recorded.
None of these items was approved or enrolled by the implementation agent.

## Immediate consolidated checklist

1. In Revolut Business, record the final confirmation that the production
   merchant account is **ZECE LA GRILE S.R.L., CIF 53193948**, and that the
   installed dedicated key has only the intended order/dispute/webhook scopes.
   Do not provide or regenerate the key again.
2. Obtain the accountant/owner written decision in [`FISCAL_POLICY_REVIEW.md`](FISCAL_POLICY_REVIEW.md),
   approve final Terms/Privacy versions, CORE invoice wording, refunds and
   RO e-Factura applicability, and record the approved tax-policy rows.
3. Confirm the controlled purchase: `$5.00` credits, Romanian RON billing
   profile at the checkout-time BNR rate (currently `4.9910` → `24.96 RON`
   subtotal), applicable tax, whether an invoice/refund is included, and the
   exact approved test-account user ID. Then complete Hosted Checkout manually.
4. Enroll the owner administrator in TOTP MFA and store the ten recovery codes
   offline in Security & Alerts.
5. Rig 4 is the prioritized first Stage 2 headless canary, but the recovery
   gate is **BLOCKED**: both IPMI LAN channels are unconfigured and no IPMI
   administrator user is enabled. Configure a reachable BMC management LAN and
   unique administrator credential, verify remote console and remote power
   status from an independent machine, and record that evidence before any
   Rig 4 reboot. No Rig 4 fence or production change has been made.
6. Appoint a qualified independent security reviewer, provide
   [`SECURITY_AUDIT_PACKAGE.md`](SECURITY_AUDIT_PACKAGE.md), and record findings
   and owner acceptance/rejection of residual Docker/NVIDIA risk.
7. Rotate the five Purelymail app passwords with the protected installer and
   verified replacement flow before revoking the old passwords.
8. Approve the restricted-beta cohort and invitation list while keeping public
   registration and unrestricted customer onboarding disabled.

## 1. Revolut production activation — COMPLETED

The owner supplied a dedicated production Coresome API key. It was installed
through the protected no-echo installer at
`/etc/coresome-commercial/secrets/revolut-secret.key` with mode `0600` owned by
`coresome-commercial`. No key value is present in Git, logs or reports.

Verified against production `merchant.revolut.com` with API version
`2025-12-04`:

- read-only order and dispute API access succeeded;
- pending order creation and cancellation succeeded for **RON and USD**;
- the dedicated Coresome webhook
  `https://coresome.eu/api/v1/payments/revolut/webhook` is registered with the
  13 supported order/payment/dispute events;
- its separate signing secret is installed at
  `/etc/coresome-commercial/secrets/revolut-webhook.key`, mode `0600`, owned by
  `coresome-commercial`;
- the existing `zecelainfo.ro` and `cloudgaming.ro` webhooks were listed and
  left unchanged;
- public HTTPS invalid-signature and stale-timestamp requests return `401`,
  a valid signed non-financial probe returns `204`, replay is deduplicated in
  PostgreSQL, and no real payment or credit was created.

The Merchant API does not expose the merchant legal-entity name, CIF, complete
permission set or a supported-currency list. Record the owner's confirmation
that the production merchant account is **ZECE LA GRILE S.R.L., CIF 53193948**
and that the key has only the operational scopes required for orders,
disputes and webhooks. Do not supply or reinstall the key. Never use a
ZECE LA INFORMATICA S.R.L. or meditation credential.

Evidence: `docs/evidence/phase5_final/revolut-api-probe.json`,
`docs/evidence/phase5_final/revolut-webhook-transport-probe.json`.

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
| Payment currency | `RON` for a Romanian billing profile; the official BNR publication checked on 2026-12-21 is `4.9910 RON/USD` dated 2026-12-18, giving a `24.96 RON` subtotal for `$5.00` credits. The checkout-time quote is authoritative. `USD` is available as a direct USD checkout for a non-Romanian profile. |
| Credit received | Exactly `$5.00` USD service credit, independent of card/provider markup |
| Taxes | **Blocked**: the production tax-policy row is still `DRAFT/PENDING_ACCOUNTANT_REVIEW`; no tax rate or final total is asserted |
| Invoice | No real fiscal invoice until the fiscal gate is approved; if activated, exactly one SmartBill CORE document |
| Refund | If desired, an administrator with MFA requests a full provider refund with a reason and idempotency key; USD credit is debited only after Revolut confirms completion |
| Owner action | Complete Revolut Hosted Checkout manually using your own payment method |

The production service now supports a per-account allowlist. Checkout remains
closed globally until the owner and accountant approve the fiscal policy and
final legal document versions, choose the exact approved test account user ID,
and confirm the `$5.00` test purchase. The operator will then configure
`payments.checkout_restrict_to_allowlist=true`, the one allowed user ID, the
approved tax policy and the approved flags, run
`scripts/phase5/check_launch_gates.py`, and only then generate the checkout
link. Unlisted approved customers receive `403 CHECKOUT_NOT_ALLOWED`.

Approve the exact currency/profile, confirm whether a refund is part of the
test, configure the approved tax treatment and final invoice behavior, and
identify the approved test account. The implementation agent will not initiate
the charge or enable unrestricted checkout.

After the owner completes payment, verify one provider order, one webhook
reconciliation, one USD ledger credit, the confirmation email, no change to
retired funding archive and (only if approved) one invoice.

## 5. GPU sanitization — Rig 1 Stage 1 completed

The owner approved the Rig 1-only full-idle plan and then the Stage 1
runtime-unload canary. The full-idle attempt initially returned `In use by
another client` even with all GPU clients stopped and a 30.34-second
holder-free interval. Read-only diagnostics separated the primary boot-VGA GPU
(`0000:65:00.0`) from the failed B3 target and identified loaded `nvidia_drm`
and `nvidia_modeset` as the strongest cause.

Stage 1 was executed on 2026-12-21. Rig 1 was fenced with zero active instances
and zero GPU claims. After stopping all four miners, monitor, host agent and
`nvidia-persistenced`, the canary unloaded only `nvidia_drm` and
`nvidia_modeset` with non-forced `rmmod`, while keeping `nvidia` and
`nvidia_uvm` loaded. The exact reset of
`GPU-3dd0c76b-d954-4dc9-7b87-1b2384b322ae` returned code `0`:
`GPU 00000000:B3:00.0 was successfully reset.` The exact CDI 8 GiB writer and
fresh-UID scan passed with only the target UUID exposed and zero marker hits.
The additional three-round scanner hit a PyTorch OOM caused by retained tensor
views in the test harness; the harness was corrected without repeating the
reset. Modules, CDI, services and all four miners were restored, 320 W limits
were preserved, zero Xid remained, Rigs 2–4 kept their original container IDs,
and Rig 1 returned to `NORMAL` at `2026-12-21T13:21:45Z`.

Evidence:

- `docs/evidence/phase5_3/rig1-full-idle-summary.json`
- `docs/evidence/phase5_3/rig1-full-idle-post-fleet.json`
- `docs/evidence/phase5_3/rig1-reset-cause-readonly.json`
- `docs/evidence/phase5_3/rig1-stage1-summary.json`
- `docs/evidence/phase5_3/rig1-stage1-execution-attempt2.json`
- `docs/evidence/phase5_3/rig1-stage1-after-fleet.json`
- `docs/evidence/phase5_3/rig1-stage1-fence-restored.json`
- `docs/evidence/phase5_3/stage2-headless-fleet-audit.json`
- `docs/evidence/phase5_3/rig1-stage2-headless-render.json`
- `docs/evidence/phase5_3/rig4-bmc-recovery-preflight.json`
- `docs/evidence/phase5_3/rig4-stage2-headless-render.json`
- [`RIG1_FULL_IDLE_SANITIZATION_PLAN.md`](RIG1_FULL_IDLE_SANITIZATION_PLAN.md)
- [`RIG1_RESET_CAUSE_DIAGNOSTICS.md`](RIG1_RESET_CAUSE_DIAGNOSTICS.md)
- [`STAGE2_PERSISTENT_HEADLESS_PLAN.md`](STAGE2_PERSISTENT_HEADLESS_PLAN.md)
- [`RIG4_HEADLESS_CANARY_BLOCKER.md`](RIG4_HEADLESS_CANARY_BLOCKER.md)
- [`GPU_SANITIZATION_MATRIX.md`](GPU_SANITIZATION_MATRIX.md)
- [`GPU_SANITIZATION_EVIDENCE.md`](GPU_SANITIZATION_EVIDENCE.md)

All 20 GPUs remain `qualified_unsanitized`. The successful B3 reset is
mechanical evidence, not proof that inaccessible or reserved VRAM was cleared.
The successful runtime unload identifies the display-module dependency but
does not persist across reboot. If sanitization-sensitive workloads are
required, the next decisions are:

1. Rig 4 is prioritized over Rig 1 for the first headless boot canary. The
   Rig 4-specific reversible bundle is prepared, but the BMC recovery gate
   failed: LAN channels 1 and 8 have no configured BMC address/gateway and no
   enabled IPMI administrator exists. Configure the BMC management LAN and a
   unique owner-controlled administrator account; verify authenticated remote
   power status, HTML5 KVM or SOL, and reconnect without changing power state
   from an independent machine. Record the evidence, then rerun the bundle with
   `--bmc-recovery-confirmed`. No fence, install or reboot was performed.
2. Designate two approved Coresome test accounts for the later commercial
   cross-account memory-isolation test after the GPU-level positive/negative
   controls. Different Unix container UIDs are not a substitute for distinct
   authenticated Coresome accounts.
3. For the primary boot-VGA GPU `0000:65:00.0`, approve a hardware/BIOS plan
   for a non-NVIDIA auxiliary display GPU selected as UEFI primary; an OS-only
   headless change is not expected to remove `boot_vga=1` from that GPU.

Do not repeat the completed B3 reset without a new objective, and do not
authorize a host-wide reset, PCIe bus reset, `nvidia`/`nvidia_uvm` unload or
reboot as a workaround.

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
3. Customer-image security remediation is complete: all nine customer runtime
   images were rebuilt, scanned, SBOM-attested, signed, distributed and
   requalified in 57 real workload cases across all four rigs. The remaining
   638 raw HIGH/CRITICAL records per image are the content-verified, unfixed
   `linux-libc-dev` header-only assessment, not runnable kernel code. The exact
   evidence is in [`IMAGE_SECURITY_ASSESSMENT.md`](IMAGE_SECURITY_ASSESSMENT.md)
   and `docs/evidence/phase5_final/`. No further owner action is required for
   image repair; initial account/cohort approval remains a separate decision.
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

