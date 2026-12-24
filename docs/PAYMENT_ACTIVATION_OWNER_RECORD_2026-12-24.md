# Payment Activation Owner Record — 2026-12-24

This record preserves the owner's Phase 9 authorization and the exact boundary between approved commercial configuration and decisions that still require the accountant or an external review.

## Confirmed seller identity

- Merchant and invoice issuer: **ZECE LA GRILE S.R.L.**
- Tax identifier: **53193948**
- SmartBill invoice series: **CORE**
- VAT status confirmed by the owner: **not registered for standard Romanian VAT**
- Existing Revolut Merchant account and existing SmartBill credentials remain the integration accounts.

## Owner-approved currency policy

- Romanian individuals and Romanian businesses: pay in **RON**; invoice in **RON**; use the official BNR USD/RON conversion.
- All international individuals and businesses: pay directly in **USD**; invoice in **USD**; do not apply a USD/RON checkout conversion.
- Wallet balances, GPU prices, storage prices and promotional credits remain denominated in **USD**.

The owner stated that this currency policy is final and must not be requested again.

## Approved Romanian supplier treatment

The owner instructed Coresome to apply the existing Romanian small-business VAT position where legally applicable and to enable every customer category for which ZECE LA GRILE S.R.L. is already eligible. Based on the confirmed supplier VAT status:

- Romanian individual purchases may use RON payment and invoice with **no supplier VAT charged**, because ZECE LA GRILE S.R.L. is not registered for standard Romanian VAT.
- Romanian business purchases with a non-VAT customer classification may use the same no-VAT supplier treatment.
- Romanian business purchases with a VAT-registered customer may retain the customer's VAT identifier on the invoice while the supplier still charges no VAT. No domestic reverse charge is applied.
- These domestic policies do not use reverse charge and do not imply that ZECE LA GRILE S.R.L. is registered for VAT.
- The Romanian small-business threshold monitoring policy remains disabled until the accountant supplies the exact current statutory threshold, the treatment of any other ZECE LA GRILE S.R.L. revenue, and the resulting reporting scope.

This is an owner business-status approval recorded for the Coresome product. It does not create accountant approval for any international tax category.

## Payment lifecycle and accounting collection

The Phase 9 instruction requires the full verified payment lifecycle to operate automatically, including SmartBill payment collection, and requires reconciliation of the existing CORE-0001 payment. The already implemented read-first SmartBill Card collection workflow may therefore be enabled for verified completed payments. It never records a collection from a browser redirect or assumes success from an ambiguous API response.

CORE-0001 remains unchanged as the original RON 25.04 invoice for $5.00 in service credits. Recording its verified payment as a collection does not reissue, replace or alter the invoice or the real-credit ledger.

## International tax boundary

The owner approved the international **currency policy**, not an unspecified tax treatment. No EU individual, EU business, non-EU individual, or non-EU business policy is approved by this record. Each category remains restricted until the exact country/customer/VAT treatment and any mandatory registration are recorded with evidence through the existing MFA-protected policy administration.

The owner instruction not to block all international checkout because one country needs registration is implemented as separate country/customer/VAT policies and checkout contexts. An approval for one country/category can be activated independently and does not unlock another.

## e-Factura position

No owner or accountant determination was provided in Phase 9 about whether CORE-0001 or later Coresome invoices require RO e-Factura submission. SmartBill's official V1 OpenAPI document exposes no e-Factura submission endpoint. The invoice therefore remains at **REVIEW_REQUIRED** with an explicit private audit note. The system does not mark it submitted or accepted based on PDF creation, email delivery, or payment collection.
