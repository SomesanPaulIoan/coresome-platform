# Phase 10 Owner Authorization — Global Checkout Activation

Date: 2026-12-24

## Operator and issuer

- Legal entity: **ZECE LA GRILE S.R.L.**
- CIF: **53193948**
- Standard Romanian VAT status: **not registered**
- SmartBill series: **CORE**
- Payment provider: existing Coresome Revolut Merchant integration

The owner confirmed that these facts describe the actual company and that the
existing Revolut and SmartBill integrations belong to this issuer. Credential
values remain outside Git and reports.

## Final currency policy

- Romanian billing profiles: USD-denominated service credits, RON payment,
  RON invoice and the official BNR USD/RON publication.
- Billing profiles outside Romania: USD-denominated service credits, direct
  USD payment and USD invoice with no RON conversion.
- Wallet balances, GPU prices, storage prices and promotional credits remain
  denominated in USD.

## Checkout authorization

The owner authorized commercial checkout for approved customer accounts and
instructed Coresome to retire the owner-only account allowlist. Account
identity and approval remain authentication and customer-control requirements.
Checkout eligibility is decided independently by the billing profile's
country, customer type, VAT classification, active fiscal policy and verified
provider currency support.

The owner directed Coresome to activate every category supported by the
company's actual facts and the verified legal rule, and to isolate a category
whose mandatory registration or factual threshold is genuinely missing.

This authorization does not create a tax registration, invent a VAT or Tax
Registration Number, establish company-wide cross-border turnover, confirm
VIES validity for an unknown customer, or assert an accounting approval that
has not been recorded. Those are facts rather than redundant confirmations.

## Seller facts and statutory boundaries

The verified domestic facts support the three Romanian policy contexts
already in production: individual, business not VAT registered, and business
VAT registered, all under the non-VAT supplier wording with zero supplier VAT
and no domestic reverse charge.

For another category to become active, the operator must record the actual
seller registration and/or factual threshold required by that category's
official rule, plus the verified destination customer treatment. The existing
MFA-protected policy action records the exact rate, reverse-charge mode,
invoice wording, reporting obligation, legal evidence and provider-currency
readiness. EU VAT-registered business policies can additionally require live
VIES validation at both quote and order creation.

## Automatic payment lifecycle

Every verified real payment must retain the Phase 7/9 controls:

1. immutable server-generated checkout quote;
2. signed Revolut webhook as the primary lifecycle trigger;
3. exact provider currency and minor-unit amount validation;
4. exactly-once purchased-credit ledger entry;
5. one SmartBill `CORE` invoice for the immutable order;
6. read-first, idempotent SmartBill collection recording;
7. original SmartBill PDF retrieval and secure cache;
8. billing-email delivery with the original PDF;
9. authenticated, customer-scoped invoice download; and
10. provider, database and ledger reconciliation.

The owner performs real payments manually. No real charge, refund, correction
or invoice is initiated by this release.

