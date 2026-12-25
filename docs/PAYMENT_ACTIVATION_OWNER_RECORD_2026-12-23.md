# Owner Payment Activation Record — 2026-12-23

> Historical activation record. The private administration-origin reference
> was superseded by the 2026-12-25 public HTTPS administration architecture.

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

The owner subsequently completed the required administrator MFA enrollment
and confirmed on the same date:

- MFA enrollment is complete;
- `paul.somesan02@gmail.com` is the sole allowlisted account for the initial
  two real purchases;
- the customer for the Romanian purchase is an individual, separate from the
  seller ZECE LA GRILE S.R.L.;
- the two manual purchases are `$5.00` and `$10.00` of service credits;
- the final restricted-test legal documents and Romanian individual non-VAT
  policy may be presented for confirmation and activated for this controlled
  test;
- e-Factura obligations must be checked after invoice issuance and submitted
  manually when required because automatic ANAF SPV/e-Factura submission is not implemented;
- public registration remains restricted.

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

## Activation completed

The restricted production payment configuration was activated at
`2026-12-23T12:17:50Z` after all prerequisites passed:

- `payments.enabled=true`;
- `payments.checkout_enabled=true`;
- `payments.checkout_restrict_to_allowlist=true`;
- allowlist: only `usr-befcc779-7fdf-44fd-9986-cb3129e0328a`
  (`paul.somesan02@gmail.com`);
- `invoicing.enabled=true` and `invoicing.fiscal_gate_approved=true`;
- legal version `owner-test-2026-12-23` in the installed production bundle;
- approved policy `ro-individual-owner-test-2026-12-23`;
- registration remains `invite`;
- public origin `https://coresome.eu`, private admin origin retained at
  `http://100.119.169.43:8443`;
- protected Docker IDs unchanged.

No payment order, invoice or credit was created by activation. The first
authorized purchase remains the owner's manual `$5.00` checkout transaction.

## Completed confirmation and activation scope

The owner completed TOTP MFA enrollment in production. Verification reads the
owner account as `mfa_enrolled=true` with recovery codes retained, without
copying any code or authenticator secret into Git or reports.

The final restricted-test legal version is `owner-test-2026-12-23`, documented
in [`OWNER_RESTRICTED_PAYMENT_LEGAL_PACKAGE_2026-12-23.md`](OWNER_RESTRICTED_PAYMENT_LEGAL_PACKAGE_2026-12-23.md).
The exact fiscal row is `ro-individual-owner-test-2026-12-23` for Romanian
individuals, zero VAT basis points, no reverse charge. Business and
international profiles remain blocked.

The two checkout amounts will be selected separately by the owner in
`https://coresome.eu/dashboard/billing`: first `$5.00`, then `$10.00`. Each
requires a fresh BNR rate, immutable quote, legal acceptance and manual
Revolut Hosted Checkout completion.

At the verified `5.0073` BNR publication for 2026-12-23 and the approved
zero-rate individual policy, non-persistent production quote previews are:

| USD service credits | RON payable | Tax | Treatment |
|---:|---:|---:|---|
| `$5.00` | `25.04 RON` | `0.00 RON` | `RO_INDIVIDUAL_NON_VAT_OWNER_TEST` |
| `$10.00` | `50.07 RON` | `0.00 RON` | `RO_INDIVIDUAL_NON_VAT_OWNER_TEST` |

The final checkout quote remains authoritative if the official BNR
publication changes before purchase.

## Customer locations

- Customer billing and credit purchase:
  `https://coresome.eu/dashboard/billing`
- Private administrator MFA enrollment:
  `http://100.119.169.43:8443/admin?tab=notifications`

Card, CVV, online-banking and payment-authentication data are entered only on
the Revolut Hosted Checkout page and must never be shared with Coresome.
