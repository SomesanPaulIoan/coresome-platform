# Commercial Launch Checklist — Phase 5

This checklist distinguishes implemented software, automated validation, live
verification, deployment and owner/security gates. No blocked item is treated
as complete because code exists.

## Software and validation

| Item | Status | Evidence |
|---|---|---|
| Prepaid USD real wallet separate from simulated credit | **IMPLEMENTED / AUTOMATED TESTS PASSED** | `commercial/financial_ledger.py`, Phase 5 billing core tests |
| Exact fixed-point ledger with append-only triggers | **IMPLEMENTED / AUTOMATED TESTS PASSED** | SQLite + PostgreSQL triggers, concurrency tests |
| Customer billing profile and country-aware validation | **IMPLEMENTED / AUTOMATED TESTS PASSED** | API + browser synthetic checkout |
| Romanian RON / international USD checkout | **IMPLEMENTED / AUTOMATED TESTS PASSED** | Mock Revolut/BNR end-to-end tests |
| Revolut hosted payment lifecycle and server verification | **IMPLEMENTED / SANDBOX MOCK VALIDATED** | No live purchase |
| Signature, replay, duplicate and out-of-order webhook handling | **IMPLEMENTED / AUTOMATED TESTS PASSED** | Raw-body HMAC and unique fingerprint tests |
| Refund, chargeback and idempotency reconciliation | **IMPLEMENTED / AUTOMATED TESTS PASSED** | Mock provider tests |
| Automated SmartBill invoice queue and retry | **IMPLEMENTED / MOCK VALIDATED** | Real issuance gated |
| Invoice history/PDF download | **IMPLEMENTED** | PDF proxy mock-tested; real provider not active |
| Customer Usage & Billing redesign and Add Credits modal | **IMPLEMENTED / BROWSER VERIFIED WITH SYNTHETIC DATA** | `screenshots/phase5/`, `docs/evidence/phase5/billing-browser.json` |
| Header real-balance indicator | **IMPLEMENTED** | Browser synthetic validation |
| Legal structured pages and acceptance versioning | **IMPLEMENTED / PROFESSIONAL REVIEW PENDING** | `web/src/LegalPages.tsx` |
| Transactional email templates/outbox/retry | **IMPLEMENTED / MOCK TRANSPORT PASSED** | Live sender disabled |
| Private financial administration and CSV exports | **IMPLEMENTED / BROWSER VERIFIED WITH SYNTHETIC DATA** | MFA gate, audit, screenshots |
| PostgreSQL application adapters/baselines | **IMPLEMENTED / AUTOMATED TESTS PASSED** | PostgreSQL 17 runtime tests |
| Sanitized current-production PostgreSQL rehearsal | **AUTOMATED TEST PASSED** | All source table digests matched |
| PostgreSQL 70-GPU concurrency benchmark | **AUTOMATED TEST PASSED** | 70 unique claims, zero duplicate, p95 6.24 s in isolated rehearsal |
| GPU sanitization evidence/quarantine implementation | **IMPLEMENTED / AUTOMATED TESTS PASSED** | No production reset |
| Read-only sanitization preflight on 4 rigs / 20 GPUs | **LIVE READ-ONLY VERIFIED** | All 20 mining; 0 eligible for reset while active |
| Domain migration script and rollback | **PREPARED / NOT APPLIED** | DNS/domain purchase pending |
| Independent security review package | **PREPARED / REVIEW NOT COMPLETED** | This document set and evidence |

## Payment activation gates

- [ ] Legal Terms, Privacy, Payment/Credit, Refund and Storage policies reviewed
  and approved by Romanian counsel with final version identifiers.
- [ ] Accountant approves tax policies for every offered country/customer/VAT
  combination; the draft zero-rate test row is not used.
- [ ] Official smartbill `CORE` series created under Zece la Grile and confirmed
  with company/bank/tax settings.
- [ ] Revolut Business owner confirms legal entity and dedicated Coresome
  merchant key/webhook.
- [ ] Root/service-owned Revolut secret and webhook files installed outside Git.
- [ ] BNR fresh official rate retrieved and monitored; failure behavior tested on
  production deployment with checkout still disabled.
- [ ] Real invoice sample reviewed for RO individual, RO business, EU B2B and
  non-EU USD.
- [ ] RO e-Factura obligation reviewed and whatever workflow applies is implemented
  before being represented as compliant.
- [ ] Low-balance and Stop behavior measured against a funded, controlled account;
  encrypted files retained; 20/20 mining restored afterward.
- [ ] Owner initiates one small real production payment only after all above are
  approved; confirm exactly one ledger credit and one permitted invoice.
- [ ] Enable quote/checkout/payment/invoicing flags separately in that order.

Current production flags remain disabled.

## Security and infrastructure gates

- [ ] Independent security review closes or explicitly accepts shared-kernel
  Docker, rootful daemon and NVIDIA driver TCB risks.
- [ ] Vendor-supported GPU reset/sanitization procedure measured on isolated
  canary hardware and then per physical GPU; failure paths quarantine exact UUID.
- [ ] No sanitization-sensitive workload scheduled while GPUs remain
  `qualified_unsanitized`; `require_gpu_sanitization` stays enforced for that tier.
- [ ] Dedicated PostgreSQL failure domain provisioned with TLS/SCRAM,
  least-privilege roles, WAL/PITR, encrypted offsite backups and restore drill.
- [ ] PostgreSQL cutover rehearsal at the final write-quiescent checkpoint and
  controlled event completed; 70-GPU benchmark repeated on target hardware.
- [ ] Rollback from PostgreSQL to the final SQLite baseline tested with service
  quiescence and no dual-controller window.
- [ ] Backup replication/restore verified on the new failure domains; HA only
  claimed after real failover.
- [ ] Public domain/DNS/ACME configured; `/admin*`, `/api/v1/admin*` and
  `/internal*` return 404 publicly.
- [ ] SPF, DKIM and DMARC verified from an actual received message.
- [ ] External paging/on-call destination independent of the VPS is configured
  and tested.
- [ ] Public browser workspace ingress reviewed independently or remain private.

## Fleet and operational gates

- [ ] 4/4 hosts online and 20/20 GPUs accounted for.
- [ ] Zero active test instances, GPU claims, storage claims, SSH grants/ports,
  browser sessions and test volumes after acceptance.
- [ ] All unallocated RTX 4080, 4080 SUPER, 4090 and 5080 GPUs mining on their
  independent original containers after tests.
- [ ] Unrelated mining container IDs unchanged when a four-GPU Rig 2 allocation
  runs.
- [ ] `zecelaexamene.ro` and `zecelainfo.ro` healthy; protected `zle-prod`
  container IDs unchanged; no global Docker/firewall/Tailscale rewrite.
- [ ] No orphan claims or uncertain resources released by expiry; acknowledged
  cleanup only.
- [ ] No credentials, private keys, tokens, webhook secrets, decrypted backups or
  customer billing PII leaked into Git/logs/reports/screenshots.

## Current launch decision

Unrestricted real payments, public onboarding and hostile multi-tenancy remain
**disabled**. The application implementation is substantially ready behind
gates, but the owner-approved legal/fiscal review, real provider credentials,
dedicated PostgreSQL target, independent security review and GPU sanitization
qualification are still required.
