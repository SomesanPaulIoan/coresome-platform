# Legal publication and activation — 25 December 2026

**Active legal framework:** commercial-2026-12-25

**Publication date:** 2026-12-25

**Effective date:** 2026-12-25

**Publication scope:** 15 documents in English and 15 documents in Romanian

**Deployed source:** eeb43d3

The owner confirmed final legal review and explicitly authorized publication
and activation of the complete package. The activation completed at
2026-12-25T18:18:24Z. No development phase was created.

## Approved document URLs

Each row has an English and Romanian page. Both require no account and no
private network connection.

| Document ID | Document | English | Romanian |
| --- | --- | --- | --- |
| COR-TOS | Terms of Service | /legal/en/terms | /legal/ro/terms |
| COR-PAY | Payment, Billing and Credit Policy | /legal/en/payment-billing-credit-policy | /legal/ro/payment-billing-credit-policy |
| COR-REF | Refund and Service Compensation Policy | /legal/en/refund-service-compensation-policy | /legal/ro/refund-service-compensation-policy |
| COR-AUP | Acceptable Use Policy | /legal/en/acceptable-use | /legal/ro/acceptable-use |
| COR-PRIV | Privacy Policy | /legal/en/privacy | /legal/ro/privacy |
| COR-COOK | Cookie and Browser Storage Policy | /legal/en/cookie-browser-storage-policy | /legal/ro/cookie-browser-storage-policy |
| COR-DPA | Data Processing Agreement | /legal/en/data-processing-agreement | /legal/ro/data-processing-agreement |
| COR-STOR | Storage, Retention and Data Deletion Policy | /legal/en/storage-retention-deletion-policy | /legal/ro/storage-retention-deletion-policy |
| COR-AVAIL | Service Availability and Support Policy | /legal/en/service-availability-support-policy | /legal/ro/service-availability-support-policy |
| COR-SEC | Shared Responsibility and Security Policy | /legal/en/shared-responsibility-security-policy | /legal/ro/shared-responsibility-security-policy |
| COR-IP | Intellectual Property and Customer Data Policy | /legal/en/intellectual-property-customer-data-policy | /legal/ro/intellectual-property-customer-data-policy |
| COR-PROMO | Promotional Credit and Invitation Terms | /legal/en/promotional-credit-invitation-terms | /legal/ro/promotional-credit-invitation-terms |
| COR-TERM | Account Suspension and Termination Policy | /legal/en/account-suspension-termination-policy | /legal/ro/account-suspension-termination-policy |
| COR-VDP | Vulnerability Disclosure Policy | /legal/en/vulnerability-disclosure-policy | /legal/ro/vulnerability-disclosure-policy |
| COR-LEGAL | Legal Notice and Consumer Information | /legal/en/legal-notice-consumer-information | /legal/ro/legal-notice-consumer-information |

The Legal Centre is at https://coresome.eu/legal-center. Language switching is
available on the centre and on every document. Previous route aliases render
the corresponding approved English document.

## Activation controls

- The manifest is ACTIVE and pins every document to commercial-2026-12-25.
- The generated public bundle contains 30 bodies and 30 SHA-256 content hashes.
- PostgreSQL contains 30 active package rows, no other active version and the
  seven prior commercial-2026-12-24 rows in RETIRED state.
- billing.terms_version and billing.privacy_version are commercial-2026-12-25.
- The separate consumer immediate-performance statement is versioned
  service-credit-immediate-2026-12-25 and links to the active Refund and
  Service Compensation Policy.
- Registration requires unchecked Terms of Service and Privacy acknowledgement
  boxes at the server-provided versions and links the complete Legal Centre.
- Checkout records all 15 active English incorporated policies against the
  immutable order reference.
- Existing approved customers without current Terms and Privacy records receive
  a dashboard warning and one deduplicated legal_notice email. The dedicated
  reacceptance endpoint appends REACCEPTANCE rows without rotating the session
  or changing payment eligibility.

## Historical preservation

The exact previous customer-facing source is retained under
docs/legal/archive/commercial-2026-12-24/. Prior database rows remain in
RETIRED state. Existing payment orders retain their original terms versions
and snapshots. No legal acceptance, withdrawal, immediate-performance consent,
payment, invoice, ledger or customer lifecycle record was fabricated or
rewritten by activation.

Two deliverable existing customer accounts received the contractual change
notice. Test and non-deliverable fixture domains remained subject to the
existing email suppression policy. The final notice-gap check was zero.

## Deployment and preservation

Only coresome-commercial.service was stopped and restarted. The additive
PostgreSQL migration was the legal-notice template extension. The guarded
first attempt detected an incorrect notice-gap count for suppressed fixture
addresses and automatically restored the prior configuration, release and
document statuses. The corrected deployment then completed successfully; the
two cancelled notice rows from the rollback were safely reactivated and sent
once.

The encrypted backup passed checksum, integrity, restore-drill and
second-replica verification. Protected container identities and Caddy identity
were unchanged. Unrelated websites continued to return HTTP 200.

Post-deployment inventory:

- four online hosts;
- 20 physical GPUs;
- 20 mining GPUs;
- zero GPU claims;
- zero active customer instances.

## Validation

- Legal package validation: 15 document pairs and 30 active language versions.
- Full Python suite with PostgreSQL 17: 495 tests passed, zero failures.
- Targeted legal, billing, email, migration, release-tool and payment tests:
  76 tests passed after final edits.
- Commercial and workspace frontend production builds passed.
- Live public legal-center browser suite passed: 30 document URLs, bilingual
  switching, tables of contents, internal cross-references, desktop/mobile,
  light/dark, footer and Legal Centre.
- Legal operations browser suite passed registration acceptance, checkout
  versioning, withdrawal receipt, existing-customer reacceptance, privacy
  export/deletion, closure and integrated compensation/vendor controls.
- Public documentation validation passed for 38 articles, 300 headed sections,
  38 search records, 78 sitemap URLs and 57 examples.
- The live sitemap contains all 30 canonical legal URLs.
- Public legal APIs and canonical URLs returned HTTP 200 without
  authentication.

This is publication and functional/security-regression evidence. It does not
represent an independent security audit, certification or completion of the
documented external contract-evidence and launch-risk gates.

Sanitized evidence:
[deployment verification](../evidence/legal-publication/deployment.json),
[live public browser acceptance](../evidence/legal-publication/live-browser.json)
and [operations browser acceptance](../evidence/legal-operations/browser-acceptance.json).
