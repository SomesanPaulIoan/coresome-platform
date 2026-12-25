# Coresome legal-source verification

**Verification date:** 25 December 2026

**Purpose:** support the owner-approved and active framework; not legal advice

**Recheck rule:** confirm the consolidated text in force on the actual owner
approval and publication dates. Links and summaries below are not a substitute
for legal analysis of the product and customer category.

## 1. Contract, electronic commerce and consumer law

| Source | Official reference | Relevance and current implementation consequence |
| --- | --- | --- |
| Romanian Civil Code — Law 287/2009 | [Portal Legislativ](https://legislatie.just.ro/Public/DetaliiDocumentAfis/309285) | General formation, performance, remedies, damages, force majeure, assignment and contractual interpretation for a Romanian company. The Terms preserve mandatory non-contractual and consumer protections. |
| Law 365/2002 on electronic commerce, republished | [Portal Legislativ](https://legislatie.just.ro/Public/DetaliiDocument/77218) | Identifiable service provider, pre-contract information, electronic contract steps, acknowledgement and information-society duties. The Legal Notice uses only verified company data. |
| Government Emergency Ordinance 34/2014 on consumer rights in distance and off-premises contracts | [Consolidated Portal Legislativ record](https://legislatie.just.ro/Public/DetaliiDocument/158913) | Distance-contract information, confirmation on a durable medium, withdrawal, immediate-performance requests, refunds and the effect of withdrawal. The current checkout has no separate immediate-performance request and must add it before consumer publication. |
| Government Emergency Ordinance 18/2026, published 26 March 2026 | [Portal Legislativ](https://legislatie.just.ro/Public/FormaPrintabila/00000G3IVAXZUDWOPVC2PQS4KIO4NS37) | Transposes Directive (EU) 2023/2673 and introduces the online withdrawal function into Romanian consumer law, including identity/contract details, explicit confirmation and durable receipt. This is a **blocking implementation item** for an online consumer checkout. |
| Government Emergency Ordinance 141/2021 on digital content and digital services | [Portal Legislativ](https://legislatie.just.ro/Public/DetaliiDocument/250054) | Applies digital-service conformity, modification, defective-supply and remedy concepts to services that store, process or access digital data, subject to scope exclusions. A GPU environment, cloud Workspace, JupyterLab and managed application may fall in scope for consumers. Mandatory remedies cannot be treated as discretionary refunds. |
| Law 193/2000 on unfair terms between professionals and consumers | [Portal Legislativ](https://legislatie.just.ro/Public/DetaliiDocument/91502) | Requires plain, clear and balanced contract terms and allows judicial control of unnegotiated terms. The drafts avoid automatic forfeiture, one-sided modification, blanket exclusions and hidden burdens. |
| Law 363/2007 on unfair commercial practices | [ANPC official authority](https://anpc.ro/) | Pricing, advertising, “free” credit, urgency, dark patterns and availability claims must be accurate. Promotional credit is described as a limited entitlement, not cash or a payment. |
| Directive 2011/83/EU on consumer rights | [EUR-Lex](https://eur-lex.europa.eu/eli/dir/2011/83/oj) | EU framework for pre-contract information, confirmation, withdrawal and payment-button wording. Read with the 2023 amendment below. |
| Directive (EU) 2023/2673 amending Directive 2011/83/EU as regards online withdrawal | [EUR-Lex](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=OJ:L_202302673) | Requires an online withdrawal function for qualifying contracts concluded through an online interface and a durable acknowledgement. Romania's OUG 18/2026 is the national measure checked for this edition. |
| Directive (EU) 2019/770 on digital content and digital services | [EUR-Lex](https://eur-lex.europa.eu/eli/dir/2019/770/oj) | EU source for conformity, modification, remedies, burden and limitation rules reflected nationally in OUG 141/2021. The Terms preserve non-waivable remedies. |
| Directive 93/13/EEC on unfair terms | [EUR-Lex](https://eur-lex.europa.eu/eli/dir/1993/13/oj) | Underlies Law 193/2000. Liability caps, termination, change and modification clauses require a consumer-specific reasonableness check. |
| Regulation (EC) 593/2008 (Rome I), especially Article 6 | [EUR-Lex](https://eur-lex.europa.eu/eli/reg/2008/593/oj) | Supports Romanian governing law for business customers and for contracts subject to Romanian law while preserving mandatory protection of a consumer's habitual residence. |
| Regulation (EU) 1215/2012 (Brussels Ia), especially consumer jurisdiction | [EUR-Lex](https://eur-lex.europa.eu/eli/reg/1215/2012/oj) | Jurisdiction clause must not exclude a consumer from the protected forum. The Terms contain no mandatory arbitration or class-action waiver. |

### Specific consumer conclusions

1. A person may buy credits, start one Instance or consume part of a credit
   balance under more than one distinct distance contract. A single acknowledgement
   is not presumed to waive withdrawal for all unrelated unused credits.
2. Immediate supply of a service differs from the completed-supply exception for
   digital content not supplied on a tangible medium. The draft requires a
   transaction-specific express request and acknowledgement, and counsel must
   classify each credit, Workspace and compute transaction before publication.
3. A stated “no unrestricted cash refunds” policy is permitted only to the extent
   it does not override mandatory withdrawal, reimbursement, digital-content and
   digital-services national remedies or incorrect-billing corrections.
4. The former EU ODR platform is **not** a live route. The European Commission
   states that the platform stopped on 20 July 2025 following Regulation (EU)
   2024/3228. The Legal Notice instead points to ANPC, national consumer
   authorities/centres and competent courts.

## 2. Data protection and electronic privacy

| Source | Official reference | Relevance |
| --- | --- | --- |
| Regulation (EU) 2016/679 (GDPR) | [EUR-Lex](https://eur-lex.europa.eu/eli/reg/2016/679/oj) | Controller/processor roles, lawful basis, transparency, data-subject rights, security, breach, processor contracts, subprocessors, transfers and accountability. The public Privacy Policy covers controller processing; the DPA covers Workspace processing on documented Customer instructions. |
| Directive 2002/58/EC (ePrivacy) | [EUR-Lex](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32002L0058) | Confidentiality and terminal-storage access rules. |
| Law 506/2004 implementing electronic-privacy rules | [Portal Legislativ](https://legislatie.just.ro/Public/DetaliiDocumentAfis/101548) | Romanian rules for terminal storage and access. Current site uses first-party session/security, theme/sidebar preferences and upload-resume metadata; no analytics, advertising, marketing or third-party pixel was identified. |
| ANSPDCP complaint guidance | [Official ANSPDCP](https://dataprotection.ro/index.jsp?lang=ro&page=Transmiterea_plangerilor_catre_ANSPDCP) | Supports the complaint route and exercise of GDPR rights. |

### Current data-processing implementation findings

- Controller: ZECE LA GRILE S.R.L.
- Controller role: account, billing, support, security, website and platform
  administration.
- Processor role: customer Workspace personal data processed on the customer's
  documented instructions, ordinarily for a business controller.
- Known recipient roles: Revolut, SmartBill, Purelymail, Hostinger, Tailscale,
  public DNS providers on applicable paths, and public VIES/tax verification.
  Their exact processor/controller roles and transfer contracts require the
  evidence listed in the DPA register before publication.
- Current deployed public headers checked on 25 December 2026 allow
  `default-src 'self'`, same-origin scripts/styles/fonts/images and same-origin
  connections. No external analytics or marketing provider was observed.
- Customer Workspace files are on directly operated local rigs and are not
  ordinary content hosted on the control-plane VPS. Infrastructure database
  backups are not arbitrary Workspace backups.
- The implementation does not yet have final fixed retention periods for every
  operational log class. The handler-based retention engine is implemented;
  owner approval is still required before enabling email, billing-notification
  or operational-audit disposal. The Privacy and Storage Policies must not
  become effective until that schedule is approved.

### Vendor public-source completion

The following official pages were checked on 25 December 2026 and recorded in
the operational vendor register with the exact remaining contract gaps:

- [Hostinger DPA](https://www.hostinger.com/legal/dpa) identifies Hostinger
  International Ltd., Hostinger UK Limited and Hostinger Global S.a r.l. as
  possible contracting entities and states the processor role;
- [Revolut Pay Checkout privacy notice](https://www.revolut.com/lv-LV/legal/pay-with-revolut-checkout-privacy/)
  states that Revolut can act as both controller and processor;
- [SmartBill privacy notice](https://www.smartbill.ro/politica-de-confidentialitate)
  identifies Intelligent IT S.R.L.;
- [Purelymail privacy policy](https://purelymail.com/privacy) identifies
  Purelymail by Add Rabbit LLC and describes diagnostic/backup retention;
- [Tailscale privacy policy](https://tailscale.com/privacy-policy) and
  [DPA](https://tailscale.com/legal/dpa) describe processor/service-provider
  roles and processing in Canada, Germany, the United States and the United
  Kingdom;
- [Google transfer frameworks](https://policies.google.com/privacy/frameworks)
  and [OpenDNS/Cisco privacy](https://www.opendns.com/privacy-policy/) record
  the public-DNS recipient path; and
- [EU VIES](https://ec.europa.eu/taxation_customs/vies/) is recorded as a public
  authority validation source rather than a Coresome file subprocessor.

## 3. DSA and intermediary services

Regulation (EU) 2022/2065, the [Digital Services Act](https://eur-lex.europa.eu/eli/reg/2022/2065/oj),
applies to providers of intermediary services, including hosting, where the legal
definition is satisfied. A GPU compute environment with customer-only private
Workspace storage is not assumed to be an online platform, public social network
or marketplace. A public file-share, public Jupyter homepage, third-party model
marketplace or publicly disseminated customer content could change the analysis.

The package therefore does not claim DSA exemption or DSA compliance status. It
records the current features, requires feature-specific review, and keeps the
IP/removal, restriction, reason and complaint workflows available for any
covered feature. Counsel must confirm whether Coresome is a hosting service for
any particular product surface before public launch and before a DSA-specific
notice process is represented as live.

## 4. Invoicing, accounting, currency and tax

| Source | Official reference | Relevance |
| --- | --- | --- |
| Law 82/1991 on accounting, republished | [Portal Legislativ](https://legislatie.just.ro/Public/DetaliiDocument/94309) | Accounting organisation and documentary retention. Romanian guidance records a usual ten-year retention from the end of the relevant financial year, subject to exceptions and final accountant confirmation. |
| Law 227/2015, Romanian Fiscal Code | [Portal Legislativ](https://legislatie.just.ro/Public/DetaliiDocument/203761) | Invoice, VAT, place-of-supply and e-Factura rules as amended. The tax treatment must come from an approved policy, not generic Terms. |
| Fiscal Code Article 319 invoicing rules | [Consolidated official text](https://legislatie.just.ro/Public/FormaPrintabila/00000G3OJLQDM4N0QY2084M9GLYMBRR7) | Invoice content, assurance of authenticity/integrity, storage and reporting. |
| Council Directive 2006/112/EC on VAT | [EUR-Lex](https://eur-lex.europa.eu/eli/dir/2006/112/oj) | Place of supply, VAT registration, reverse charge and invoice treatment for the verified customer category. |
| BNR official USD/RON reference | [BNR XML endpoint](https://curs.bnr.ro/nbrfxrates.xml) | Official reference snapshot used for Romanian RON checkout and invoice. The captured quote remains immutable. |

The verified company record states `ZECE LA GRILE S.R.L.`, CIF `53193948`, Trade
Registry `J2025100876005`, registered office in Bistrița and no standard Romanian
VAT registration at the checked date. Phase 13 implementation uses RON for Romanian
profiles and USD for the other profiles, with shared tax groups; that commercial
implementation does **not** establish any unverified foreign tax registration.
Romanian and foreign tax counsel/accountants must recheck the registration,
place-of-supply and e-Factura position before every policy version is activated.

The contract describes the implemented USD/RON and USD mechanism, verified
payment, one-credit/one-invoice idempotency, and invoice correction process. It
does not turn prepaid credit into a bank deposit or promise a tax registration.

## 5. Sanctions and export controls

- Regulation (EU) 2021/821, as consolidated, governs dual-use export controls:
  [EUR-Lex](https://eur-lex.europa.eu/eli/reg/2021/821/2026-09-21). Software,
  technology, models, controlled end uses and destinations can require review.
- EU restrictive measures are published through the EU sanctions map and
  official legal acts. National Romanian implementation and competent authority
  guidance must be consulted before a block or refusal.
- Coresome may request limited, non-sensitive end-use information, restrict or
  decline a transaction where law or a credible sanctions/export risk requires.
  The standard GPU cloud is not marketed for controlled nuclear, military,
  chemical/biological or missile end uses.

## 6. Legal-counsel decisions that remain open

1. Confirm the exact distance-contract classification of paid credit purchases,
   individual implementations, retained storage and managed applications.
2. Draft and approve the Romanian withdrawal-function content, receipt and
   retention flow required by OUG 18/2026.
3. Confirm whether OUG 141/2021 digital-service remedies apply to each consumer
   feature and adapt the repair/reduction/termination workflow.
4. Confirm DSA scope for the public website, Workspace storage and any future
   public Jupyter/model/file feature.
5. Complete the vendor-role and transfer register, including Hostinger,
   Purelymail, Tailscale, public DNS and Revolut's controller/processor split.
6. Approve fixed retention periods for account, support, security and incident
   logs.
7. Confirm the business liability cap, base-amount definition and exclusions.
8. Confirm the legal entity's current tax registrations, e-Factura duties and
   invoice wording for every active customer category.
9. Confirm that the online Account-closure and Workspace-deletion workflow is
   implemented before publication.
10. Re-run the legal-source check on publication day and record the counsel
    approval reference without placing secrets or client-identifying material
    in Git.
