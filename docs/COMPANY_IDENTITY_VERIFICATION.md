# Company Identity Verification — Phase 5

Verification date: 2026-12-20 (UTC). No credential value, token, private key,
webhook secret, customer record, or decrypted backup was copied into this
repository or included in this report.

## Verified operating company

The Coresome operating entity is:

| Field | Verified value |
|---|---|
| Legal name | **ZECE LA GRILE S.R.L.** |
| Tax identification number | `53193948` |
| Trade Registry number | `J2025100876005` |
| Registered office | Str. Împăratul Traian nr. 27, Mun. Bistrița, Județul Bistrița-Năsăud, România |
| VAT registration status | Not registered for VAT in the official register checked on 2026-12-20 |
| RO e-Factura register status | Not listed as a registered issuer in the same checked response |

The identity was confirmed against the official Romanian ANAF taxpayer web
service (`https://webservicesp.anaf.ro/api/PlatitorTvaRest/v9/tva`). The public
VAT/e-Factura status is evidence at the verification time only. It must be
rechecked before live invoicing and must not be turned into a hardcoded VAT
exemption rule. Tax treatment remains behind an approved policy record and
accountant review.

## Zece la Info VPS discovery

The Zece la Info production VPS was inspected read-only over the owner-supplied
Tailscale SSH account. The discovery established the following account
mapping without reading secret values into this repository:

- the main Zece la Info SmartBill configuration identifies company CIF
  `53193948`; initial authenticated discovery returned `GAM`, `ZLG` and `ZLB`,
  and a post-creation read-only check returned `CORE`, `GAM`, `ZLG` and `ZLB`;
- the main application code uses the main `REVOLUT_*` and `SMARTBILL_*`
  settings for `zecelainfo.ro` and invoice series `ZLG`;
- the meditation implementation uses separately named
  `MEDITATIONS_REVOLUT_*` and `MEDITATIONS_SMARTBILL_*` credentials and series
  `ZLI`;
- the main Revolut account's registered webhook list includes
  `https://zecelainfo.ro/api/payments/revolut/webhook/main`; the meditation
  integration is separately configured with its own webhook secret.

This establishes that the discovered main Revolut and SmartBill configuration
belongs to the Zece la Grile flows rather than the meditation/tutoring flows.
Revolut's Merchant API does not expose a legal-entity-name lookup for the
authenticated secret key. The provider dashboard owner/mapping confirmation
remains an activation prerequisite before live checkout.

## Explicitly excluded company and credentials

**ZECE LA INFORMATICA S.R.L.** is a separate company used for tutoring or
educational activity. Its credentials, company identity, invoice series,
customer data, and bank details are excluded from Coresome. The `ZLI` series
and any `MEDITATIONS_*` setting must never be used by Coresome.

No credential from an existing website was transferred automatically. Coresome
must receive dedicated server-side secret files where the provider supports
isolated keys, webhooks, or users. If provider account sharing is unavoidable,
strict namespaced order references, separate webhooks, least-privilege keys,
and independent monitoring are required before activation.

## Bank account status

The ANAF public response returned no IBAN, and the application configuration
does not contain a bank account. Existing educational invoice PDFs were not
copied. Card payments will be handled by Revolut hosted checkout; any bank
details required on SmartBill-issued invoices must be confirmed by the owner
and accountant directly in SmartBill Cloud.

## Coresome-specific provider setup

Before live payments:

1. Create a dedicated Coresome Revolut API key and webhook secret under the
   verified Zece la Grile merchant account. Never reuse the meditation key.
2. Confirm the merchant account legal entity name in Revolut Business with
   the owner.
3. The dedicated SmartBill series `CORE` has been created under Zece la Grile
   and configured in Coresome. Confirm the applicable tax name/rate and company
   bank details with the accountant before invoicing activation.
4. SmartBill credentials are stored in root/service-owned files outside Git
   with restrictive permissions. Revolut credentials remain pending.
5. Confirm company bank details in SmartBill only after accountant approval.

The current Phase 5 deployment has `CORE` configured and SmartBill credentials
stored securely, while checkout, invoicing, and live email delivery remain
disabled. No real payment or real invoice is created by this release.
