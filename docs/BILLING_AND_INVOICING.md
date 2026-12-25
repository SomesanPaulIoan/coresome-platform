# Billing and Automated Invoicing

## Current state

Coresome operates prepaid USD service credits for approved accounts. Checkout and invoicing are active under the global billing rules. Public registration is separate and remains closed.

The seller and issuer is ZECE LA GRILE S.R.L., CIF 53193948, using SmartBill series `CORE`. Coresome does not collect or store card credentials; payment authentication takes place on Revolut Hosted Checkout.

## Currency

Wallet balances, GPU rates, storage rates and usage remain in USD.

| Billing profile | Payment | Invoice | Conversion |
| --- | --- | --- | --- |
| Romania | RON | RON | Official BNR USD/RON snapshot shown before checkout |
| Outside Romania | USD | USD | None |

An accepted quote freezes the payment currency, total and exchange snapshot for that order. A later rate never rewrites it.

## Tax-policy selection

The application stores reusable policies for the complete ISO country set. It does not use a geographic allowlist or infer tax treatment from IP address.

- Romanian profiles use the recorded supplier status and BNR conversion.
- EU consumers use shared threshold-monitored treatment.
- EU VAT-registered businesses use reverse charge after live VIES validation.
- Non-EU profiles use the shared USD treatment and an invoice statement that Coresome collects no destination tax.
- Non-EU VAT-registered businesses account for applicable local tax under self-assessment.

Activating a policy does not invent a registration. Statutory registrations and filings remain company/accountant obligations.

## Payment verification

A browser return is not proof of payment. The server verifies provider order identity, account ownership, exact amount, currency, reference and state. A signed webhook accelerates reconciliation but does not replace provider verification.

Replay fingerprints, idempotent transitions and unique ledger keys prevent duplicate credit. Refunds and disputes are verified by provider ID and bounds.

## Invoice issuance

After a verified completed payment, Coresome queues one eligible SmartBill invoice using the immutable billing snapshot.

- The request uses exact Decimal values.
- One payment order can create at most one invoice.
- SmartBill number and provider identity are stored once confirmed.
- Ambiguous submission responses stop for operator reconciliation.
- A retry references the original operation and cannot blindly create a replacement.

## PDF and email

The original SmartBill PDF is retrieved after issuance, verified by provider content and cached as the downloadable document. Billing email attaches that original file.

Issuance, PDF availability, email delivery and accounting collection are separate statuses:

- a delay in one does not imply the invoice is missing;
- resending email sends the same original document under rate limits;
- a missing PDF triggers retrieval of the original invoice, not a new invoice;
- Download PDF is enabled only after the original bytes are available.

## Collection and tax-authority state

A provider-confirmed collection can be recorded against the matching invoice without changing its total or issuing another credit.

RO e-Factura or another tax-authority submission is tracked separately from invoice issuance, PDF, email and payment collection. Coresome does not mark a submission or acceptance state without its own evidence. SmartBill's available API does not provide an e-Factura submission operation, so external confirmation remains manual where applicable.

## Refunds and disputes

Refund state, provider identity and cumulative amount are reconciled before any ledger or invoice correction. Applicable credit notes or storno follow the approved accounting process. A refund email, PDF message or customer notice does not create a financial effect.

## Customer records

Customers see account-owned payment orders, invoice numbers, amounts, currencies, PDF and delivery states. Cross-account invoices return not-found. Billing profiles used by an issued invoice remain snapshotted and cannot rewrite history.

See [PAYMENT_ARCHITECTURE.md](PAYMENT_ARCHITECTURE.md), [FINANCIAL_LEDGER.md](FINANCIAL_LEDGER.md), [BNR_EXCHANGE_RATE_POLICY.md](BNR_EXCHANGE_RATE_POLICY.md) and [SMARTBILL_PRODUCTION_RUNBOOK.md](SMARTBILL_PRODUCTION_RUNBOOK.md).
