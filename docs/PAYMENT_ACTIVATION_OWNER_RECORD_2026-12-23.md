# Owner Payment Activation Record — 2026-12-23

## Owner confirmation received

In the active owner-controlled Coresome release session, the owner confirmed:

- legal entity: **ZECE LA GRILE S.R.L.**;
- CIF: **53193948**;
- SmartBill invoice series: **CORE**;
- the company and billing information previously supplied is correct;
- VAT status: **not registered for standard Romanian VAT**, as confirmed by
  the owner;
- authorization for controlled production Revolut payments, real service
  credits and automatic SmartBill `CORE` invoicing for the owner-approved
  test account;
- the owner will personally complete the first two real payments and select
  their amounts and actual billing information;
- no payment will be made by the operator, and no refund is authorized.

This is an explicit owner attestation. It is not represented as independent
accountant, tax-counsel or ANAF approval. International customer categories,
reverse charge, e-Factura transmission and commercial public onboarding are
not approved by this record.

## Read-only production preflight

Verified without mutation:

- dedicated Revolut Merchant production credentials authenticate;
- the provisioned Coresome webhook is
  `4ceb353d-6698-476a-bcb6-e9f97f8f000c`;
- webhook URL is exactly
  `https://coresome.eu/api/v1/payments/revolut/webhook`;
- all 13 configured order/payment/dispute events match;
- SmartBill production credentials authenticate for CIF `53193948`;
- SmartBill account series include `CORE`;
- official BNR USD/RON publication for 2026-12-23 is `5.0073`; the BNR
  response digest is
  `9a4e56d5f2ab720dde10b34269b20b3a24bc9bbd9990a678473df2dfd56fa458`;
- a `$5.00` credit purchase would be a `25.04 RON` subtotal at that BNR
  publication before the final controlled-test tax policy is recorded.

No Revolut order, payment, refund, SmartBill invoice or production ledger
entry was created.

## State that intentionally remains closed

Production still has:

- `payments.enabled=false`;
- `payments.checkout_enabled=false`;
- `invoicing.enabled=false`;
- `invoicing.fiscal_gate_approved=false`;
- `registration_mode=invite`;
- no owner administrator with MFA enrolled;
- only one tax-policy row, `ro-draft-accountant-review`, with status `DRAFT`;
- draft legal document versions in the customer interface.

The payment flags must not be enabled until the exact restricted-test
account, billing profile and legal versions are confirmed and the owner has
completed MFA enrollment.

## Exact remaining owner action and confirmation

First, the owner must personally enroll TOTP MFA in the private administration
interface using the intended account. Provisioning the authenticator and
storing its ten recovery codes must be done by the owner; the operator must
not generate, copy, log or retain them.

Then the owner must answer once:

> Please confirm that `paul.somesan02@gmail.com` is the sole allowlisted
> test account; that both payments will use a Romanian billing profile—state
> whether it is a personal/individual profile or a business profile for
> ZECE LA GRILE S.R.L. with no VAT ID—and that the current Terms and
> Conditions, Privacy Policy, Payment and Credit Policy, Refund Policy,
> Storage Retention Policy, Acceptable Use Policy and shared-security page are
> approved as the final restricted-test legal versions, with public
> registration, international tax categories, reverse charge, e-Factura
> transmission and commercial onboarding remaining disabled.

After that confirmation and MFA enrollment, the operator can record only the
matching Romanian restricted-test policy row, enable the one-account checkout
allowlist and create the first two Hosted Checkout links. Each checkout amount
is selected by the owner in the billing interface before payment.

## Customer locations

- Customer billing and credit purchase:
  `https://coresome.eu/dashboard/billing`
- Private administrator MFA enrollment:
  `http://100.119.169.43:8443/admin?tab=notifications`

Card, CVV, online-banking and payment-authentication data are entered only on
the Revolut Hosted Checkout page and must never be shared with Coresome.
