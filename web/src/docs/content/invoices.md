# Invoices and billing profiles

Coresome issues an invoice after a verified payment and records billing details before payment. The invoice issuer is **ZECE LA GRILE S.R.L., CIF 53193948**, using SmartBill invoice series **CORE**.

## Billing profiles

A billing profile stores the details used for a future checkout. You can save an individual or business profile for Romania or another country, set a default, edit it and archive it later. Saving a profile does not purchase credit, open checkout, create a payment order, generate an invoice or change your wallet.

Fields depend on the customer type:

- individual or business type;
- customer or company name;
- billing email;
- country, county/state/region, city and postal code where applicable;
- address line 1 and optional address line 2;
- company registration and tax identifiers where the selected category requires them;
- optional profile label and default selection.

Use the customer's real billing identity. Do not enter a business name or tax identifier merely to change tax treatment, and do not reuse another company's billing credentials. A VAT or tax identifier is requested only when it is relevant to the selected fiscal classification. Missing or inconsistent fields can make a profile ineligible for checkout.

Editing or archiving a profile changes future profile selection only. Historical payments and invoices keep the immutable billing snapshot captured when the transaction was created.

![Dedicated billing profile management dialog](/docs/screenshots/billing-profile-light.png)

## Checkout and invoice currency

Wallet credits are USD. Romanian billing profiles pay and invoice in RON using the official BNR USD/RON snapshot shown before payment. Profiles outside Romania pay and invoice in USD without a USD/RON conversion.

The checkout review shows the final credit amount, payable amount, currency, applicable tax information and exchange rate where required. A foreign currency choice does not override tax rules. If a required verification such as live VIES validation fails, no order is created and the review explains the actionable verification issue without exposing internal records.

## Original invoice preparation

An invoice is first recorded as **ISSUED**. The original SmartBill PDF is a separate availability state:

- **Preparing:** the invoice exists in the provider system, and Coresome is retrieving its original PDF.
- **Available:** a validated PDF has been stored safely and the **Download PDF** action is enabled.
- **Delivery queued or in progress:** the PDF is being attached to the billing email.

Coresome does not generate a replacement invoice to repair a missing download. It retries the original provider retrieval with a bounded backoff. While the PDF is preparing, the dashboard says so rather than claiming the document is ready. Do not create a second purchase because an invoice link is temporarily unavailable.

When the original PDF arrives, it is validated for PDF content, stored with an owner-scoped identifier and served as an `application/pdf` download named with the invoice number, such as `CORE-0001.pdf`. Download authorization checks your account and invoice ownership. A changed URL cannot reveal another customer's document.

## Email delivery

Each successfully issued invoice is sent from **Coresome Billing <billing@coresome.eu>**, with reply-to `billing@coresome.eu`, to the billing address. The email includes the invoice number and date, credits purchased, payment amount and currency, exchange-rate information where applicable, tax and total, a link to the authenticated billing page and the original PDF as an attachment.

Email delivery is idempotent. Provider/payment duplicate events, background retries or a repeated page refresh do not create a series of invoice emails. The dashboard distinguishes whether the message is queued, accepted by the mail service, failed or confirmed delivered where the mail service provides that information.

Use **Resend invoice** in the invoice row when the original message was not received. This action is rate limited and audited. It sends the same original PDF, not a newly generated document. Before resending, check spam or quarantine and confirm the billing email on the immutable invoice snapshot.

## Invoice history and corrections

Invoice history lists each invoice number, issue date, total and currency, PDF status and delivery status. Dates are shown in the browser's local display while the stored record remains UTC-based. Download the PDF from this table; it is the original provider document.

## Collection and tax-authority submission

Payment collection and PDF delivery are separate provider records. A verified successful card payment can be recorded as collected against the invoice, while the original PDF and attached email are confirmed independently. Payment collection does not change the invoice total or create another credit.

Where Romanian e-invoicing rules require a separate tax-authority submission, that submission is also tracked separately from the SmartBill invoice, its PDF, the billing email and the payment collection. Receiving the PDF or email does not by itself prove e-invoicing submission. Coresome does not display a submission or acceptance claim without an external provider or tax-authority record.

If a payment is refunded or disputed, a correction follows the requirements that apply to the original invoice. Coresome records the payment and ledger outcome separately from the invoice history. Never treat an invoice email as proof that a separate e-invoice submission or collection event happened; those statuses are recorded and reconciled separately.

For a missing or incorrect invoice, contact `billing@coresome.eu` with the payment reference and invoice number. Never send payment authentication codes or full card details. The governing terms remain in the [payment and credit policy](/legal/en/payment-billing-credit-policy), [refund policy](/legal/en/refund-service-compensation-policy) and [terms](/legal/en/terms).
