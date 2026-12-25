> Historical Phase 6–7 record. Superseded by [OWNER_ACTIONS.md](OWNER_ACTIONS.md) and [PRODUCTION_READINESS.md](PRODUCTION_READINESS.md).

# Final Owner Actions — Phase 6

> Phase 10 supersedes the checkout-allowlist and commercial-category sections
> of this historical action list. See
> [PHASE_10_GLOBAL_CHECKOUT_REPORT.md](PHASE_10_GLOBAL_CHECKOUT_REPORT.md) for
> the current live categories and exact remaining facts.
> The current state is in
> [PHASE_11_FINAL_COMMERCIAL_LAUNCH_REPORT.md](PHASE_11_FINAL_COMMERCIAL_LAUNCH_REPORT.md).

Date: 2026-12-23 UTC

The software and production configuration are deployed in a safe,
invitation-only state. The actions below are the genuinely outstanding owner,
accounting, legal, credential and external-review decisions. None was treated
as approved automatically.

## Consolidated decisions

### 1. Fiscal, VAT, e-Factura and invoice policy

Owner confirmation of the company identity and non-VAT registration status was
received on 2026-12-23. The remaining exact restricted-test confirmation is in
[`PAYMENT_ACTIVATION_OWNER_RECORD_2026-12-23.md`](PAYMENT_ACTIVATION_OWNER_RECORD_2026-12-23.md).
International/commercial categories, e-Factura transmission and final legal
versions are not approved by that confirmation.

Obtain the owner/accountant written decision in `FISCAL_POLICY_REVIEW.md` and
record the exact approved production `tax_policies` rows. The decision must
cover:

- individual and business customers in Romania and outside Romania;
- place of supply and country-specific fiscal treatment;
- VAT status, rate, tax-inclusive/exclusive treatment and tax name;
- USD credit purchases paid in RON through the official BNR rate;
- the approved fiscal event for invoice issuance;
- the approved currency of the invoice and exchange-rate wording;
- full/partial refund, unused-credit refund, consumption-adjusted refund and
  chargeback corrections;
- RO e-Factura applicability, recipient details and operational procedure;
- final SmartBill `CORE` wording, legal company/bank details and delivery
  address.

Do not enable `invoicing.fiscal_gate_approved` or `invoicing.enabled` until
this record exists.

### 2. Final legal documents

The restricted owner-test legal set `owner-test-2026-12-23` is approved for
the two controlled payments only. Final review for unrestricted public
registration and commercial customer categories remains outstanding.

Approve final, production-version terms for:

- Terms and Conditions;
- Privacy Policy;
- Acceptable Use Policy;
- Payment and Credit Policy;
- Refund Policy;
- Storage Retention Policy;
- Promotional Credit Terms;
- Shared Security Responsibility.

Replace the draft production versions through reviewed configuration. Do not
let the browser or an implementation default approve legal text.

The software enforces that promotional credit is non-transferable,
non-withdrawable, cash-non-refundable, not convertible into paid credit, and
expires; the final customer wording still requires approval.

### 3. Owner MFA and recovery custody

**COMPLETED — 2026-12-23:** `paul.somesan02@gmail.com` is TOTP-enrolled with 10
unused recovery codes. No secret code is recorded in Git or reports.

In the private production administration interface:

1. Enroll the owner administrator in TOTP MFA.
2. Confirm one valid TOTP login.
3. Store all ten recovery codes offline in a protected password manager or
   sealed physical record.
4. Confirm no recovery code was copied into Git, email, chat, screenshots or
   this repository.

Financial administration and the new Invitations & Promotions panel remain
inaccessible until this is complete.

### 4. Credential replacement and rotation

Coordinate credential replacement with the owner. Never revoke a working
credential before its replacement is installed and verified.

1. Confirm the installed Revolut API key and webhook signing secret are the
   dedicated production replacements for ZECE LA GRILE S.R.L. If either value
   was previously shared in a conversation and is still active, rotate it
   through the protected installer/webhook workflow, verify a signed webhook,
   then revoke the old value.
2. Prepare and install replacement Purelymail application passwords for the
   five Coresome identities through `scripts/phase5/install_purelymail_credentials.py`
   with its protected replacement flow.
3. Verify SMTP delivery, invoice attachment delivery, support/reply routing and
   IMAP synchronization for `alerts`, `billing`, `contact`, `noreply` and
   `support`.
4. Revoke each old Purelymail password only after its replacement succeeds.

Do not alter credentials belonging to `zecelainfo.ro`, `cloudgaming.ro` or
unrelated VPS services.

### 5. Controlled real payment approval

After decisions 1–4 are complete, provide:

- the exact approved owner test user ID;
- explicit authorization for one service-credit purchase of approximately
  `$5.00`;
- approval to enable checkout only for the one-account allowlist;
- confirmation whether the test includes an invoice and/or a separately
  approved refund test.

The operator will prepare the quote and checkout URL; the owner manually enters
all payment details on Revolut Hosted Checkout. Never provide a card number,
CVV, banking credential or authentication code to Coresome or support.

Follow `LIVE_PAYMENT_ACCEPTANCE_REPORT.md`. A synthetic webhook or cancelled
order does not satisfy this approval.

### 6. Real 20-instance stability test funding

Approve the exact internal test-account funding method required for the
twenty-simultaneous live lifecycle run. Because production now uses the real
wallet and simulated top-ups are disabled, this must be an audited operator
decision, normally an MFA-authenticated administrative adjustment on a
dedicated internal account.

Also approve the internal account(s) and time window. Confirm affected hosts
have no external customer workloads. The complete acceptance matrix is in
`CONCURRENT_GPU_STABILITY_REPORT.md`.

### 7. Invitation campaign approval

The initial campaign remains disabled. Before any promotion link is issued,
approve:

- the exact cohort and recipient list;
- the credit amount, invitation expiry and credit expiry;
- final promotional-credit terms;
- the approved private outreach channel.

After MFA enrollment, create the campaign disabled, verify its immutable
settings, activate it with the explicit confirmation step, generate the batch,
and share links privately. No code or link has been distributed automatically.

### 8. Public onboarding decision

Keep `registration_mode=invite`. Do not approve unrestricted public registration
or hostile public multi-tenancy until all of the following close together:

- final legal/fiscal approval;
- owner MFA and credential rotation;
- controlled real payment and invoice acceptance;
- successful approved 20-instance live stability test;
- independent security review;
- informed owner acceptance of the shared-kernel, rootful Docker and NVIDIA
  trust boundary;
- documented unsanitized-GPU product limitations remain enforced.

### 9. Independent security review and risk acceptance

Appoint a qualified independent reviewer and provide
`docs/SECURITY_AUDIT_PACKAGE.md` with the deployed release evidence. Record the
reviewer's actual findings and closure actions. Internal tests, browser tests,
Penetration attempts and this report are not an independent audit.

Record the owner's informed acceptance or rejection of residual risks after
review. Do not describe this as complete before an external review actually
occurs.

### 10. Stage 2 headless canary recovery gate

Rig 4 Stage 2 remains blocked until a reachable out-of-band BMC management LAN,
unique administrator credential, remote console and remote power-state check
are independently verified. No Rig 4 reboot or production hardware reset has
been performed for the canary.

### 11. Rig 2 historical Remapped Rows disposition

Rig 2 `GPU-4d894d9b-859c-f833-0513-6f42e8c491be` remains commercially qualified
and mining at 320 W, but reports the same historical `Remapped Rows
uncorrectable counter=2` documented since Phase 0. Its prior 10-minute canary
showed no counter increase.

Before public commercial launch, confirm the existing acceptance remains current
or choose hardware remediation/replacement. If replaced, preserve the old UUID
in evidence and requalify the replacement instead of editing history. Continue
monitoring the counter, Xid and temperature; do not reset it on a production
rig without a separately approved isolated-canary procedure.

## Activation order after approvals

Use this order to avoid exposing a financial feature before its controls are
ready:

1. Record fiscal and legal approvals.
2. Enroll owner MFA and verify recovery custody.
3. Rotate and verify credentials.
4. Create a fresh verified encrypted backup and rollback proof.
5. Run `scripts/phase5/check_launch_gates.py`; require zero violations.
6. Enable restricted checkout for the approved test account and run the real
   payment/invoice/usage acceptance.
7. Complete the approved live 20-instance stability run and restore 20/20
   mining with zero claims.
8. Confirm the Rig 2 historical Remapped Rows disposition remains accepted or
   complete the qualified replacement.
9. Obtain independent review and owner risk acceptance.
10. Approve the first invitation campaign cohort.
11. Separately approve broader checkout and public onboarding only after the
    launch gate matrix is fully satisfied.

## Phase 7.1 production billing recovery - 2026-12-23

The restricted owner account completed one real $5.00 purchase. The original
CORE-0001 PDF is now cached and downloadable as CORE-0001.pdf, the invoice was
emailed once through billing@coresome.eu, and the false idle low-balance
notification is removed. No new payment, credit, invoice, refund or dispute
was created during recovery.

Two accounting confirmations remain, and they do not require interrupting the
restricted second owner purchase:

1. **SmartBill collection decision.** The provider currently reports CORE-0001
   as unpaid: invoice 25.04 RON, paid 0.00 RON, unpaid 25.04 RON. The official
   Card collection workflow is implemented behind
   invoicing.record_collection=false. Confirm whether the accountant authorizes
   enabling it to record the completed Revolut payment once against CORE-0001,
   or whether the accountant will record the collection manually in SmartBill.
2. **RO e-Factura decision.** The official SmartBill OpenAPI specification
   retrieved on 2026-12-23 exposes no e-Factura submission endpoint. Confirm
   whether CORE-0001 requires submission and, if so, complete and record the
   manual SmartBill/SPV step. PDF email delivery is not e-Factura evidence.

The owner may separately confirm Gmail receipt. SMTP acceptance is already
recorded with one accepted delivery attempt and one Message-ID.

### Phase 7.2 international checkout approvals - 2026-12-23

The UAE individual quote is blocked because no approved AE/INDIVIDUAL/NO
tax_policies row exists. The profile now saves independently and checkout
shows a customer-friendly regional unavailability message. No order or payment
is created.

Record these accountant decisions before enabling international categories:

1. General Romanian individual wording and separate Romanian business
   VAT/non-VAT customer policies.
2. EU individual: EUR 10,000 threshold, Romanian VAT/Union OSS registration,
   destination VAT, invoice currency and customer-location evidence.
3. EU business: VIES validation, Article 44 reverse charge, invoice wording,
   currency and cross-border reporting for a supplier not registered for VAT.
4. UAE individual: whether Coresome's service falls under UAE electronic-service
   rules, whether foreign-business registration is required, VAT rate,
   invoicing and Romanian reporting.
5. UAE business: reverse charge/self-accounting, 15-digit TRN evidence and
   invoice wording.
6. Every other non-EU destination individually, without a blanket zero rate.

The full matrix and official references are in
docs/PHASE_7_2_INTERNATIONAL_TAX_MATRIX.md and
config/tax-policy-matrix.phase7_2.json.

### Phase 7.3 international activation confirmation - 2026-12-24

Currency policy is approved and no longer needs confirmation. Tax treatment is
not approved by that currency decision. No international category was
activated by Phase 7.3.

The production activation form is ready at Administration -> Financial ->
International checkout policies. It is MFA-protected and requires the exact
approved treatment, rate, VAT classification, SmartBill tax name, invoice
wording, reporting obligation, evidence reference and both Revolut/SmartBill
currency-readiness confirmations.

One consolidated confirmation is needed from the owner and accountant:

1. **Romania:** confirm whether the existing non-VAT seller/no-VAT treatment
   becomes the general RO individual policy, and approve RO business VAT and
   non-VAT customer policies separately.
2. **EU individuals:** confirm Romanian VAT/Union OSS registration, current
   EUR 10,000 threshold position, each destination country/rate and reporting.
3. **EU business:** confirm VIES evidence, reverse-charge wording, Romanian
   VAT registration/reporting and whether non-VAT businesses must use an
   approved consumer treatment instead.
4. **UAE individual:** confirm whether Coresome GPU credits are within UAE
   electronic-service use-and-enjoyment rules, whether ZECE LA GRILE S.R.L.
   must register with the UAE FTA, whether the rate is 5%, the exact invoice
   wording and who files/pays the UAE return.
5. **UAE business:** approve separate VAT-registered reverse-charge and
   non-VAT treatments, 15-digit TRN-only-when-applicable evidence and local
   reporting.
6. **Other non-EU countries:** approve each destination separately; do not
   approve a blanket zero rate.
7. **Provider readiness:** verify and record production Revolut USD checkout
   capability and SmartBill USD invoice/tax-rate configuration before a USD
   policy can become eligible.

Until these are recorded, the UAE profile remains saveable and visibly marked
checkout unavailable. No unsupported order can be created.

## Effective credential-rotation checklist

| Credential | Replacement first | Verify | Revoke old only after verification |
|---|---|---|---|
| Revolut API secret if previously shared | Yes | Authenticated read-only provider probe | Yes |
| Revolut webhook signing secret if previously shared | Yes | Signed non-financial delivery | Yes |
| Purelymail `alerts` | Yes | SMTP test to approved recipient | Yes |
| Purelymail `billing` | Yes | Invoice mail and PDF attachment | Yes |
| Purelymail `contact` | Yes | Contact reply routing | Yes |
| Purelymail `noreply` | Yes | Transactional outbox delivery | Yes |
| Purelymail `support` | Yes | Support reply and IMAP sync | Yes |
