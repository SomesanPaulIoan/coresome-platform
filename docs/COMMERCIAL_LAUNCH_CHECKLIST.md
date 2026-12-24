# Commercial Launch Checklist — Phase 5.3

This checklist distinguishes implemented software, automated validation, live
verification, deployment and owner/security gates. No blocked item is treated
as complete because code exists.

The authoritative machine-readable gate file is
[`COMMERCIAL_LAUNCH_GATES.json`](COMMERCIAL_LAUNCH_GATES.json). Deployment and
pre/post-activation checks run `scripts/phase5/check_launch_gates.py`; it fails
when payment, checkout, invoicing or open-onboarding flags exceed unsatisfied
gates.

## Documentation and developer experience gate

- [ ] Every changed customer workflow, price source, model configuration, lifecycle boundary, security limit or public API is reflected in `web/src/docs/content/`.
- [ ] Internal deployment, recovery, provider and security procedures are updated under `docs/internal/` and the linked runbooks; no secret or customer data enters Git or public assets.
- [ ] `npm --prefix web run docs:validate` passes article, link, sitemap, search-index and code-example checks.
- [ ] `npm --prefix web run build` and, when the portal changed, `npm --prefix web run test:phase8-docs` pass.
- [ ] Public production smoke confirms `/docs`, deep links, sitemap, live pricing/model data and the absence of retired funding or internal operational terminology.
- [ ] Unimplemented customer API, SDK, CLI or webhook capabilities remain labeled as future work rather than documented as available.
- [ ] The release report states which tutorials were syntax-checked, which were browser-tested with synthetic state, and which were verified on a live qualified GPU environment.

Details: [DOCUMENTATION_CONTRIBUTING.md](DOCUMENTATION_CONTRIBUTING.md), [DOCUMENTATION_STYLE_GUIDE.md](DOCUMENTATION_STYLE_GUIDE.md) and the private [engineering handbook](internal/ENGINEERING_HANDBOOK.md).

## Software and validation

| Item | Status | Evidence |
|---|---|---|
| Paid USD wallet and promotional ledger separated; retired funding archived | **IMPLEMENTED / AUTOMATED TESTS PASSED** | `commercial/financial_ledger.py`, `commercial/promotions.py`, Phase 7 migration tests |
| Exact fixed-point ledger with append-only triggers | **IMPLEMENTED / AUTOMATED TESTS PASSED** | SQLite + PostgreSQL triggers, concurrency tests |
| Customer billing profile and country-aware validation | **IMPLEMENTED / AUTOMATED TESTS PASSED** | API + browser synthetic checkout |
| Romanian RON / international USD checkout | **IMPLEMENTED / AUTOMATED TESTS PASSED** | Mock Revolut/BNR end-to-end tests |
| Signed immutable quotes, provider creation claim and pending-order expiration | **IMPLEMENTED / AUTOMATED TESTS PASSED** | Phase 5.2 quote tamper, BNR-change, replay and provider-lock tests |
| Revolut hosted payment lifecycle and server verification | **IMPLEMENTED / AUTOMATED TESTS PASSED / SANDBOX MOCK VALIDATED** | No live purchase |
| Signature, replay, duplicate and out-of-order webhook handling | **IMPLEMENTED / AUTOMATED TESTS PASSED** | Raw-body HMAC and unique fingerprint tests |
| Refund, chargeback and idempotency reconciliation | **IMPLEMENTED / AUTOMATED TESTS PASSED** | Mock provider tests |
| Automated SmartBill CORE queue, exact Decimal JSON and safe ambiguity reconciliation | **IMPLEMENTED / AUTOMATED TESTS PASSED / MOCK VALIDATED** | Real issuance gated |
| Invoice history/PDF download and billing email PDF attachment | **IMPLEMENTED / AUTOMATED TESTS PASSED** | Provider mock; real invoice not active |
| Customer Usage & Billing redesign, Add Credits modal, filters, refunds and active/retained charges | **IMPLEMENTED / BROWSER VERIFIED WITH SYNTHETIC DATA** | `screenshots/phase5_2/`, `docs/evidence/phase5_2/billing-browser.json` (18 checks, zero browser errors) |
| Header real-balance indicator | **IMPLEMENTED** | Browser synthetic validation |
| Legal structured pages and acceptance versioning | **IMPLEMENTED / PROFESSIONAL REVIEW PENDING** | `web/src/LegalPages.tsx` |
| Purelymail five-identity integration and protected credential files | **IMPLEMENTED / DEPLOYED / LIVE VERIFIED** | `docs/evidence/phase5_1/email-integration.json`; least-privilege Rig 2 vs VPS separation |
| Transactional email templates, routed outbox and retry | **IMPLEMENTED / DEPLOYED / LIVE VERIFIED** | 340 tests; five-identity delivery accepted; zero failed messages |
| Support/contact IMAP threading, dedupe, attachments and enquiries | **IMPLEMENTED / DEPLOYED / LIVE VERIFIED** | Live ticket/enquiry creation, dedupe and threaded replies accepted |
| Public contact page and private administration email inbox | **IMPLEMENTED / DEPLOYED / BROWSER VERIFIED** | `screenshots/phase5_1/`, `docs/evidence/phase5_1/email-browser.json` |
| Administration email health, retry, sanitized logs and test controls | **IMPLEMENTED / DEPLOYED / LIVE VERIFIED** | Production administration browser checks; no secrets exposed |
| Live outbound email delivery and received SPF/DKIM/DMARC validation | **LIVE VERIFIED** | Port25 SPF/DKIM pass; aligned rejecting DMARC passes; all five sends accepted |
| PostgreSQL Phase 5.1 email migrations | **DEPLOYED / LIVE VERIFIED** | `postgres:003_phase5_1_email_integration`, `postgres:004_billing_notification_cancelled_status` |
| Private financial administration and CSV exports | **IMPLEMENTED / BROWSER VERIFIED WITH SYNTHETIC DATA** | MFA gate, audit, screenshots |
| PostgreSQL application adapters/baselines | **IMPLEMENTED / AUTOMATED TESTS PASSED / LIVE VERIFIED** | 8 PostgreSQL 17 runtime tests; least-privilege app-role coverage |
| Production PostgreSQL cutover and reconciliation | **DEPLOYED / LIVE VERIFIED** | All table digests, keys and indexes matched; fleet restored |
| PostgreSQL 70-GPU concurrency benchmark | **AUTOMATED TESTS PASSED ON PRODUCTION VPS** | 70 unique claims, zero duplicate, zero overcommit, p95 9.38 s under 32-worker burst |
| Encrypted PostgreSQL backup and restore drill | **LIVE VERIFIED** | Daily `pg_dump`, GPG on Rig 2, Rig 4 ciphertext replica, isolated PG restore and live control start |
| SmartBill `CORE` series under ZECE LA GRILE S.R.L. | **CREATED / CONFIGURED / READ-ONLY LIVE VERIFIED** | HTTP 200, CIF `53193948`, series `CORE`, `GAM`, `ZLB`, `ZLG` |
| GPU sanitization evidence/quarantine implementation | **IMPLEMENTED / AUTOMATED TESTS PASSED** | No production reset |
| Read-only sanitization preflight on 4 rigs / 20 GPUs | **LIVE READ-ONLY VERIFIED** | All 20 mining; 0 eligible for reset while active |
| Exact per-GPU live evidence including UUID, topology, 320 W limits, miner IDs and one-UUID container visibility | **LIVE READ-ONLY VERIFIED** | `docs/GPU_SANITIZATION_EVIDENCE.md`, `docs/evidence/phase5_3/gpu-health-qualification.json` |
| Financial/email/security observations to outside-VPS alerting | **IMPLEMENTED / AUTOMATED TESTS PASSED** | 45 alert categories; narrow commercial token; Phase 5.2 monitoring tests |
| Final commercial release | **DEPLOYED / LIVE VERIFIED** | `phase5-final-catalog-476ad0b-20261221`; phase5s catalog active; payment/invoicing flags remain disabled; protected container IDs unchanged |
| Revolut refund-order webhook reconciliation and admin lifecycle visibility | **IMPLEMENTED / AUTOMATED TESTS PASSED / DEPLOYED** | Signed `ORDER_COMPLETED`/`ORDER_FAILED` refund orders reconciled through `related_order_id`; webhook and lifecycle audit visible to MFA administrators |
| Deployed financial/email monitoring flow | **DEPLOYED / LIVE VERIFIED** | Sanitized report reached control DB; Rig 2 monitor exit 0 with zero pending events |
| Production webhook endpoint and signature check | **DEPLOYED / LIVE VERIFIED** | Dedicated webhook registered with 13 events; invalid signature and stale timestamp return `401`, valid non-financial signed probe returns `204`, replay is deduplicated in PostgreSQL; no real credit created |
| SmartBill CIF `53193948` / `CORE` read-only preflight | **LIVE READ-ONLY VERIFIED** | `/series?cif=53193948&type=f` returned HTTP 200 with `CORE`, `GAM`, `ZLB`, `ZLG`; auth probe succeeded; no invoice issued |
| Customer-container image security | **IMPLEMENTED / AUTOMATED TESTS PASSED / LIVE VERIFIED** | All 9 customer images rebuilt, scanned, content-assessed (638 unfixed header-only `linux-libc-dev` records, 0 blocked, 0 secrets), SBOM-attested, signed, distributed and requalified in 57/57 real cases; `docs/IMAGE_SECURITY_ASSESSMENT.md` |
| Full PostgreSQL and Go test closure | **AUTOMATED TESTS PASSED** | 361 Python tests passed across the combined run (353 default + 8 isolated PostgreSQL 17); Go tests, `go mod verify` and `go vet` passed |
| 70-GPU and concurrent financial PostgreSQL benchmark | **AUTOMATED TESTS PASSED** | 70 unique claims, 0 duplicates, 0 unexpected errors; 100 concurrent ledger events, 0 chain mismatches |
| Coresome.eu brand kit, favicons, social metadata and application branding | **IMPLEMENTED / AUTOMATED TESTS PASSED / DEPLOYED** | 34/34 supplied assets match; 8 domain browser screenshots with zero errors |
| Domain defaults, payment/email URLs, Caddy route and rollback | **IMPLEMENTED / TESTED / DEPLOYED / LIVE VERIFIED** | `coresome.eu`, `www` redirect and isolated `jupyter.coresome.eu` active |
| Public `https://coresome.eu` DNS/TLS cutover | **LIVE VERIFIED** | Trusted IPv4/IPv6 HTTPS, `www` redirect, public SSH and protected-site continuity passed |
| Internal ASVS-oriented security assessment | **IMPLEMENTED / AUTOMATED TESTS PASSED** | `docs/PHASE_5_3_REPORT.md`; not represented as independent audit |
| Independent security review package | **PREPARED / REVIEW NOT COMPLETED** | `docs/SECURITY_AUDIT_PACKAGE.md` and evidence |

## Payment activation gates

- [ ] Legal Terms, Privacy, Payment/Credit, Refund and Storage policies reviewed
  and approved by Romanian counsel with final version identifiers.
- [ ] Accountant approves tax policies for every offered country/customer/VAT
  combination; the draft zero-rate test row is not used.
- [ ] Owner enrolls TOTP MFA and stores one-time recovery codes; private
  financial administration remains fail-closed until this is complete.
- [x] Official SmartBill `CORE` series created under Zece la Grile and configured
  for Coresome; read-only provider check returned HTTP 200 for CIF `53193948`.
- [ ] SmartBill company bank details, tax name and final accounting settings
  reviewed and approved.
- [x] Owner-attested merchant account is ZECE LA GRILE S.R.L., CIF `53193948`,
  and the dedicated Coresome production key was securely installed.
- [x] Dedicated Coresome production webhook registered; separate signing secret
  installed as `0600` without modifying educational webhooks.
- [x] Root/service-owned Revolut secret and webhook files installed outside Git;
  authentication, RON/USD pending-order probes, signature, timestamp, replay and
  PostgreSQL persistence checks passed.
- [x] BNR fresh official rate (`4.9910`, publication `2026-12-18`) retrieved
  with exact Decimal arithmetic; stale/unavailable-rate behavior fails closed.
- [x] Restricted per-account checkout allowlist implemented and deployed;
  unlisted accounts receive `403 CHECKOUT_NOT_ALLOWED`.
- [ ] Real invoice sample reviewed for RO individual, RO business, EU B2B and
  non-EU USD.
- [ ] RO e-Factura obligation reviewed and whatever workflow applies is implemented
  before being represented as compliant.
- [ ] Low-balance and Stop behavior measured against a funded, controlled account;
  encrypted files retained; 20/20 mining restored afterward.
- [ ] Machine launch check passes for every financial flag change.
- [ ] Owner initiates one small real production payment only after all above are
  approved; confirm exactly one ledger credit and one permitted invoice.
- [ ] Enable quote/checkout/payment/invoicing flags separately in that order.

Current production flags remain disabled.

## Security and infrastructure gates

- [ ] Independent security review closes or explicitly accepts shared-kernel
  Docker, rootful daemon and NVIDIA driver TCB risks.
- [ ] Vendor-supported GPU reset/sanitization procedure measured on isolated
  canary hardware and then per physical GPU; failure paths quarantine exact UUID.
- [x] Rig 1 full-rig-idle maintenance approved and executed on 2026-12-21;
  exact-UUID reset was refused by NVIDIA driver `580.178.04` despite verified
  full-idle/holder-free conditions, the sequence stopped safely, all services
  and miners were restored, Rig 2–4 remained untouched and 20/20 GPUs were
  verified healthy. Evidence: `docs/evidence/phase5_3/rig1-full-idle-summary.json`.
- [x] Read-only Rig 1 causality diagnostics separated the sole `boot_vga=1`
  primary-GPU refusal (`0000:65:00.0`) from the non-primary B3 refusal, found
  no active fbcon/display client, and identified loaded `nvidia_drm`/
  `nvidia_modeset` as the strongest cause candidate; Stage 1 then confirmed it.
  Evidence: `docs/RIG1_RESET_CAUSE_DIAGNOSTICS.md`.
- [x] Rig 1 Stage 1 runtime-unload canary executed: unloading only
  `nvidia_drm`/`nvidia_modeset` while retaining `nvidia`/`nvidia_uvm` made the
  exact B3 reset succeed (`GPU 00000000:B3:00.0 was successfully reset.`). The
  exact-CDI writer and fresh-UID 8 GiB scan passed, all modules/CDI/services and
  four miners were restored, and 20/20 GPUs remained at 320 W with zero Xid.
  This is mechanical evidence only; primary-GPU reset, persistent headless
  operation and full sanitization remain open.
- [ ] Stage 2 persistent-headless canary: **Rig 4 prioritized** and its
  reversible one-shot bundle is prepared, but the canary is blocked before
  fence/install/reboot because IPMI LAN channels 1 and 8 are unconfigured, no
  IPMI administrator is enabled and remote BMC console recovery cannot be
  verified. See `docs/RIG4_HEADLESS_CANARY_BLOCKER.md` and
  `docs/evidence/phase5_3/rig4-bmc-recovery-preflight.json`. The Rig 1 fallback
  bundle remains prepared but unapplied; no GRUB, module-policy, CDI or systemd
  production change was made.
- [ ] Independent exact-UUID lifecycle reset with real sibling Pearl miners
  active qualified per safe target; harness prepared in
  `scripts/phase5/stage2/gpu_lifecycle_canary.py`, not executed.
- [ ] Commercial cross-account memory-isolation test completed with positive and
  negative controls and two distinct authenticated Coresome test accounts;
  probe and fixed multi-round scanner prepared, not GPU-validated during this
  preparation task.
- [ ] No sanitization-sensitive workload scheduled while GPUs remain
  `qualified_unsanitized`; `require_gpu_sanitization` stays enforced for that tier.
- [x] Bounded dedicated PostgreSQL 17 container deployed on the existing VPS
  with loopback-only SCRAM access, least-privilege roles, resource caps and
  connection pooling; protected `zle-prod` containers remained unchanged.
- [x] Controlled production cutover completed at a quiescent checkpoint with
  exact row/schema reconciliation and the 70-GPU benchmark repeated on the
  production VPS.
- [x] Rollback snapshot checksums, SQLite integrity and non-mutating rollback
  dry run passed; actual write-gap rollback requires owner reconciliation.
- [x] Encrypted PostgreSQL backup, Rig 4 ciphertext replica and disposable
  restore/live-start drill passed.
- [ ] Shared-failure-domain HA, PITR/WAL replication and automatic failover are
  independently provisioned and actually failover-tested before any HA claim.
- [x] Public domain/DNS/ACME configured; `/admin*`, `/api/v1/admin*` and
  `/internal*` return 404 publicly.
- [x] Public SSH port 2222 presents the same pinned Ed25519 fingerprint on IPv4
  and IPv6; no forwarding or raw-rig endpoint.
- [x] SPF, all three DKIM CNAMEs, DMARC, Autoconfig and MX published and
  independently verified through authoritative and three public resolvers.
- [x] Purelymail domain signing is active; controlled delivery, received
  SPF/DKIM and aligned DMARC evaluation passed.
- [ ] External paging/on-call destination independent of the VPS is configured
  and tested.
- [ ] Public browser workspace ingress reviewed independently or remain private.

## Fleet and operational gates

- [x] 4/4 hosts online and 20/20 GPUs accounted for.
- [x] Zero active test instances, GPU claims, storage claims, SSH grants/ports,
  browser sessions and test volumes after acceptance.
- [x] All unallocated RTX 4080, 4080 SUPER, 4090 and 5080 GPUs mining on their
  independent original containers after tests.
- [x] Unrelated mining container IDs unchanged when a four-GPU Rig 2 allocation
  runs.
- [x] `zecelaexamene.ro` and `zecelainfo.ro` healthy; protected `zle-prod`
  container IDs unchanged; no global Docker/firewall/Tailscale rewrite.
- [ ] No orphan claims or uncertain resources released by expiry; acknowledged
  cleanup only.
- [x] No credentials, private keys, tokens, webhook secrets, decrypted backups or
  customer billing PII leaked into Git/logs/reports/screenshots.
- [x] Current-tree and commit-history secret-pattern scans found no real
  provider/private secret; one PostgreSQL DSN match is a dynamic shell template.

## Current launch decision

Unrestricted real payments, public onboarding and hostile multi-tenancy remain
**disabled**. The dedicated Revolut production credentials and webhook are
installed and live-verified for non-financial transport and signature checks,
but `payments.enabled`, `payments.checkout_enabled`, `invoicing.enabled` and
`funding_mode=real` remain closed pending fiscal approval and the controlled
real payment. The Coresome.eu brand migration, DNS cutover, trusted HTTPS,
isolated Jupyter origin and `coresome.eu:2222` public SSH are live and
validated. All nine customer images are rebuilt, signed, SBOM-attested,
distributed and requalified, with the residual header-only findings documented.
All 20 GPUs remain `qualified_unsanitized`; the approved Rig 1 Stage 1
runtime-unload canary confirmed that loaded `nvidia_drm`/`nvidia_modeset`
caused the B3 refusal and made the exact B3 reset succeed, then restored all
modules, CDI, services and four miners with 20/20 fleet verification. Primary
boot-GPU reset, persistent headless boot and complete hardware sanitization
remain open. The legal/fiscal review, controlled real payment, owner TOTP
enrollment, independent security review and owner residual-risk acceptance are
still required. The single-VPS PostgreSQL cutover, encrypted backup, Phase 5.1
migration and `CORE` configuration are complete; high availability is not
claimed and no separate VPS is required for the current stage.
