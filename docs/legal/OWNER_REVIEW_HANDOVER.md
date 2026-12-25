# Coresome legal framework — owner review handover

**Prepared:** 25 December 2026

**Final status:** approved by the owner and activated as
`commercial-2026-12-25`, published and effective 25 December 2026.

> **Publication record:** the owner confirmed final legal review and explicitly
> authorized publication and activation of all 30 documents. This handover is
> retained as the review record; its pre-publication checklist is historical.
> The active acceptance, withdrawal, privacy/closure, hold, compensation,
> retention and vendor-register controls are described in
> [`LEGAL_OPERATIONS_IMPLEMENTATION.md`](LEGAL_OPERATIONS_IMPLEMENTATION.md).

## 1. Completed package

The complete English and Romanian package contains 30 active documents:

| # | English document | Romanian counterpart | Principal purpose |
| ---: | --- | --- | --- |
| 1 | [Terms of Service](versions/commercial-2026-12-25/en/01-terms-of-service.md) | [Termeni și condiții](versions/commercial-2026-12-25/ro/01-terms-of-service.md) | Integrated B2B/consumer contract, ownership, lifecycle, liability and disputes |
| 2 | [Payment, Billing and Credit Policy](versions/commercial-2026-12-25/en/02-payment-billing-credit-policy.md) | [Politica de plată și credite](versions/commercial-2026-12-25/ro/02-payment-billing-credit-policy.md) | USD credits, RON/USD checkout, exact billing states, ledger and invoices |
| 3 | [Refund and Service Compensation Policy](versions/commercial-2026-12-25/en/03-refund-service-compensation-policy.md) | [Politica de rambursare](versions/commercial-2026-12-25/ro/03-refund-service-compensation-policy.md) | Mandatory/voluntary refunds, failures, withdrawals, claims and double-remedy control |
| 4 | [Acceptable Use Policy](versions/commercial-2026-12-25/en/04-acceptable-use-policy.md) | [Politica de utilizare acceptabilă](versions/commercial-2026-12-25/ro/04-acceptable-use-policy.md) | Abuse, isolation, lawful research, security-test boundary and escalation |
| 5 | [Privacy Policy](versions/commercial-2026-12-25/en/05-privacy-policy.md) | [Politica de confidențialitate](versions/commercial-2026-12-25/ro/05-privacy-policy.md) | Controller/processor roles, purposes, bases, recipients, retention and rights |
| 6 | [Cookie and Browser Storage Policy](versions/commercial-2026-12-25/en/06-cookie-policy.md) | [Politica privind cookie-urile](versions/commercial-2026-12-25/ro/06-cookie-policy.md) | Actual cookies/local storage; no invented trackers |
| 7 | [Data Processing Agreement](versions/commercial-2026-12-25/en/07-data-processing-agreement.md) | [Acord privind prelucrarea datelor](versions/commercial-2026-12-25/ro/07-data-processing-agreement.md) | Article 28 clauses, processing/security annexes and role-separated vendor register |
| 8 | [Storage, Retention and Deletion Policy](versions/commercial-2026-12-25/en/08-storage-retention-deletion-policy.md) | [Politica de stocare și ștergere](versions/commercial-2026-12-25/ro/08-storage-retention-deletion-policy.md) | Stop/Terminate, local encrypted storage, backups, non-payment and hardware limits |
| 9 | [Service Availability and Support Policy](versions/commercial-2026-12-25/en/09-service-availability-support-policy.md) | [Politica de disponibilitate](versions/commercial-2026-12-25/ro/09-service-availability-support-policy.md) | Realistic objectives, incidents, support and no unsupported SLA |
| 10 | [Shared Responsibility and Security Policy](versions/commercial-2026-12-25/en/10-shared-responsibility-security-policy.md) | [Politica securității](versions/commercial-2026-12-25/ro/10-shared-responsibility-security-policy.md) | Native containers, shared kernel/NVIDIA boundary, network and sanitization limits |
| 11 | [Intellectual Property and Customer Data Policy](versions/commercial-2026-12-25/en/11-intellectual-property-customer-data-policy.md) | [Politica de proprietate intelectuală](versions/commercial-2026-12-25/ro/11-intellectual-property-customer-data-policy.md) | Customer ownership, limited licence, third-party models, notices, DSA/export scope |
| 12 | [Promotional Credit and Invitation Terms](versions/commercial-2026-12-25/en/12-promotional-credit-invitation-terms.md) | [Termeni pentru credite promoționale](versions/commercial-2026-12-25/ro/12-promotional-credit-invitation-terms.md) | Separate grant, invitation, expiry, priority, limits and non-cash nature |
| 13 | [Account Suspension and Termination Policy](versions/commercial-2026-12-25/en/13-account-suspension-termination-policy.md) | [Politica suspendării și încetării](versions/commercial-2026-12-25/ro/13-account-suspension-termination-policy.md) | Closure, misconduct, balances, data, appeals and review |
| 14 | [Vulnerability Disclosure Policy](versions/commercial-2026-12-25/en/14-vulnerability-disclosure-policy.md) | [Politica de divulgare](versions/commercial-2026-12-25/ro/14-vulnerability-disclosure-policy.md) | Private reporting, safe boundaries and coordinated handling; no bounty |
| 15 | [Legal Notice and Consumer Information](versions/commercial-2026-12-25/en/15-legal-notice-consumer-information.md) | [Notificare legală și informații](versions/commercial-2026-12-25/ro/15-legal-notice-consumer-information.md) | Verified company data, contacts, withdrawal, complaints and authorities |

Supporting records:

- [Legal-source verification](research/LEGAL_SOURCES.md);
- [Vast.ai/Runpod benchmarks and differences](research/INDUSTRY_BENCHMARKS.md);
- [Policy-to-implementation matrix](POLICY_IMPLEMENTATION_MATRIX.md);
- [Internal Legal Handbook](LEGAL_HANDBOOK.md);
- [Legal operations technical implementation](LEGAL_OPERATIONS_IMPLEMENTATION.md);
- [Machine-readable manifest](manifest.json); and
- the Legal Center implementation in `web/src/LegalPages.tsx` remains limited to
  the current approved/binding pages.

## 2. Significant proposed commercial decisions

1. **Credits remain prepaid USD service entitlements.** Paid credit does not
   ordinarily expire, is not transferable and has no general cash-withdrawal
   function. Paid and promotional credit remain legally and technically separate.
2. **There is no unrestricted discretionary cash refund.** Correctly purchased
   and used service remains final. Customer choice, excess purchase, forgotten
   Stop and idle compute do not by themselves reverse charges. Mandatory
   withdrawal, statutory reimbursement, verified errors and provider disputes
   remain outside that commercial rule.
3. **Promotional credit is not customer money.** It can expire, is consumed
   before paid credit when active, is limited by campaign and cannot substitute
   exclusively for a consumer's statutory monetary remedy.
4. **Billing follows measured states.** Provisioning before `READY` is free;
   running GPU and additional SSD begin at `READY`; confirmed Stop ends compute
   and bills the full reserved SSD; a failed Start stays storage-only; permanent
   Terminate ends billing and deletes only that Workspace/key.
5. **Genuine platform failures are corrected for the actual unavailable period.**
   Coresome may restore source credit, reverse a charge or make a monetary refund
   where law/approval requires. It does not compensate speculative profit or
   double-count one incident.
6. **Paid balances are not automatically confiscated.** Suspension/closure can
   hold a specific disputed amount and remove unused non-cash promotional credit,
   but a gross misconduct clause is not an automatic paid-balance forfeiture.
7. **Proposed business liability cap:** higher of USD 100 or the amount paid or
   consumed from paid credit for the affected Service in the preceding 12 months.
   Indirect/lost-profit exclusions apply where law permits. Death/injury,
   negligence, fraud, wilful misconduct, non-limitable law and properly accrued
   customer charges remain outside the cap.
8. **Consumers receive a separate, mandatory-rights-preserving liability rule.**
   The business cap is not mechanically applied to consumers.
9. **No US dispute mechanisms.** The approved documents use Romanian law and business courts,
   with consumer domicile/forum protections and no arbitration, class-action or
   jury waiver.
10. **No unsupported operational promises.** No numerical uptime SLA, 24/7 human
    support, independent certification, verified GPU hardware sanitization or
    customer-file recovery back up is claimed.

## 3. Owner decisions before publication

The owner should record an explicit approve/change/reject decision for:

1. the business liability cap and its USD 100 minimum;
2. the “no cash withdrawal” commercial rule, including how unused paid credit is
   offered at voluntary Account closure;
3. the treatment of promotional credit at campaign termination or Account
   closure;
4. whether and when the public consumer product is activated after the missing
   withdrawal, closure and retention workflows are implemented;
5. risk acceptance for the shared-kernel/NVIDIA/native-Docker trust boundary;
6. whether the public package remains invitation-only or opens after review;
7. the final vendor roles and cross-border safeguards, especially public DNS;
8. fixed retention periods for operational/security logs; and
9. which staff roles may approve voluntary refunds, statutory remedies and
   serious suspension/termination decisions.

## 4. Matters requiring Romanian counsel and accountant approval

- transaction classification, immediate-performance consent and OUG 18/2026
  online withdrawal implementation;
- digital-service conformity remedies under OUG 141/2021 for consumer credits,
  Workspace and managed applications;
- clause-by-clause consumer liability and change-of-terms review under Law
  193/2000;
- DSA scope by product surface;
- controller/processor roles, transfer mechanisms, TIAs and legitimate-interest
  assessments;
- current VAT registration, place of supply, reverse charge, OSS, invoice
  wording, e-Factura and correction requirements;
- actual retention rules and legal-hold implementation;
- sanctions/export-control screening and controlled end-use exclusions;
- intellectual-property notice and any intermediary-liability conditions; and
- independent security-review/owner gates for public multi-tenant use.

## 5. Technical implementation and remaining publication gates

The software controls for online withdrawal/receipts, separate
immediate-performance consent, registration/checkout version acceptance,
immutable acceptance evidence, Account closure, privacy export/deletion, scoped
legal holds, linked compensation actions, configurable retention and the
vendor register are implemented and covered by isolated automated/browser tests.

The owner has now recorded approval to publish and activate the package. The
following external contract and operational evidence items remain preserved as
internal governance and risk records; they are not additional publication
approval gates for the already-approved customer documents:

- owner and Romanian counsel approval of the binding English/Romanian versions;
- protected execution/location/SCC-TIA evidence for the real vendor contracts;
- owner approval of final enabled retention days after a production dry run;
- current counsel/accountant tax and e-Factura approval;
- counsel determination of DSA and consumer digital-service scope; and
- owner risk acceptance plus independent security review before hostile
  commercial multi-tenancy.

The matrix contains the full status and evidence notes. No missing feature has
been invented in the public pages and no current customer acceptance has been
modified.
