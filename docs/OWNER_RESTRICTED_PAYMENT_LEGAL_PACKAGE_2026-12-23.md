# Owner Restricted Payment Legal Package — 2026-12-23

Version: `owner-test-2026-12-23`

This package is presented for the owner's two controlled production payment
purchases. The customer pages are the authoritative text shown before checkout
acceptance:

- `https://coresome.eu/terms` — Terms and Conditions;
- `https://coresome.eu/privacy` — Privacy Policy;
- `https://coresome.eu/acceptable-use` — Acceptable Use Policy;
- `https://coresome.eu/payment-credit-policy` — Payment and Credit Policy;
- `https://coresome.eu/refund-policy` — Refund Policy;
- `https://coresome.eu/storage-retention-policy` — Storage Retention and
  Deletion Policy;
- `https://coresome.eu/security-shared-responsibility` — Security and Shared
  Responsibility;
- `https://coresome.eu/legal` — Legal company information.

## Operating identity

- Seller/merchant: ZECE LA GRILE S.R.L.
- CIF: 53193948
- Trade Registry: J2025100876005
- Registered office: Str. Împăratul Traian nr. 27, Bistrița, Bistrița-Năsăud,
  Romania
- SmartBill invoice series: CORE
- VAT status: not registered for standard Romanian VAT, confirmed by the owner
- Controlled buyer: Romanian individual with separate actual billing details;
  the buyer is not ZECE LA GRILE S.R.L.

## Restricted payment terms

1. The only enabled checkout account is `paul.somesan02@gmail.com`.
2. The approved customer category is a Romanian individual account. Business,
   international, reverse-charge and USD customer categories remain disabled.
3. Requests of USD service credits are quoted and paid in RON using the exact
   official BNR USD/RON publication in force when the quote is created.
4. The quote is immutable and displays USD credit, BNR rate/publication date,
   RON subtotal, zero VAT treatment, total and expiry before Revolut Checkout.
5. Payment completion is established only by a verified signed webhook or
   authoritative Revolut server verification. A browser redirect never funds
   the wallet.
6. One verified payment produces at most one paid-credit ledger entry and one
   SmartBill `CORE` invoice for the exact paid amount. Duplicate webhook or
   reconciliation calls cannot duplicate either record.
7. Paid credit is non-transferable, has no standalone cash value and funds only
   eligible GPU compute, applications, additional SSD and retained storage.
8. Promotional credit is separate and expiring; no simulated funding mechanism
   exists.
9. Running compute and storage are charged from the accepted immutable pricing
   snapshot. Stop releases GPU charges and retains the encrypted local SSD.
10. No refund is initiated during this test without separate owner approval.
11. SmartBill invoice PDF downloads and billing email are enabled.
12. Coresome does not claim automatic ANAF SPV submission in this release. Any
    e-Factura obligation applicable to the issued `CORE` documents must be
    checked in SmartBill and submitted manually where required.
13. Public registration, unrestricted onboarding, international tax categories
    and the remaining security launch gates remain disabled.

The owner must review the linked documents and check the Terms/Privacy
acceptance controls in the billing page before each Hosted Checkout payment.
No payment is made by the operator.

## Romanian fiscal policy to activate

| Field | Value |
|---|---|
| Policy ID | `ro-individual-owner-test-2026-12-23` |
| Country | `RO` |
| Customer type | `INDIVIDUAL` |
| Customer VAT registration | `NO` |
| Treatment | `RO_INDIVIDUAL_NON_VAT_OWNER_TEST` |
| Rate | `0` basis points, consistent with owner-confirmed non-VAT-registration for this restricted test |
| Tax inclusive | `false` |
| Reverse charge | `false` |
| Approved by | `owner:paul.somesan02@gmail.com` |
| Evidence | owner activation record dated 2026-12-23 |

This row is not an accountant or tax-counsel sign-off for international,
business, reverse-charge, e-Factura or public commercial categories. Those
categories remain closed.
