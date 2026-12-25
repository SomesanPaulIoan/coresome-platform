# Commercial Readiness Checklist

Status: **approved-account commerce operational; public onboarding remains closed**

Reviewed: 2026-12-25 UTC

This checklist separates implemented behavior, automated testing, live operation and external review. The older Phase 5 gate file and allowlist script are historical release artifacts and are not the current commercial authority.

## Operating commerce

- [x] Paid USD service-credit ledger with exact integer units and append-only triggers.
- [x] Separate expiring promotional ledger with database-enforced campaign, redemption and face-value limits.
- [x] Retired pre-production funding isolated and inaccessible to the commercial application.
- [x] Individual and business billing profiles with explicit country and VAT classification.
- [x] Romanian RON checkout and invoice using a verified official BNR USD/RON snapshot.
- [x] Direct USD checkout and invoice for international profiles.
- [x] Shared global tax treatments across the ISO country set; no runtime geographic allowlist.
- [x] EU VAT-registered business reverse charge with live VIES verification.
- [x] Immutable signed quotes, expiry, exact currency/amount and database provider-order claim.
- [x] Revolut Hosted Checkout; Coresome does not collect card credentials.
- [x] Raw-body webhook signature, timestamp window, replay fingerprint and authoritative provider lookup.
- [x] One idempotent paid-credit entry per completed order.
- [x] Refund, dispute, duplicate and cumulative-bound reconciliation.
- [x] SmartBill `CORE` invoice queue with exact Decimal payload and ambiguity stop.
- [x] Original PDF retrieval, authenticated customer download, email attachment and resend.
- [x] Provider-confirmed collection tracked independently from invoice, PDF and email.
- [x] Financial administration requires administrator role, TOTP MFA, confirmation and audit.
- [x] Paid and promotional consumption remain distinct and exact.
- [x] Low-balance notification depends on real active charges, not purchase size.
- [x] Global checkout and invoice flows are deployed.

## Production acceptance

- [x] Full-fleet run created 20 independent single-GPU deployments and occupied the fleet for 1,834.2 seconds.
- [x] Full run produced 42 usage snapshots, 23 meters and 7,082 ledger entries with unique idempotency keys and exact net consumption.
- [x] Lifecycle run produced 20 snapshots reconciled exactly to the recorded cost.
- [x] Termination closed stopped-storage and provisioning gaps without duplicate or missing charges.
- [x] Final paid balance and cumulative acceptance consumption reconcile to the exact integer unit.
- [x] Completed payment and invoice records remained unchanged during operational acceptance.
- [x] Backup restore included all three PostgreSQL databases and matched the second ciphertext replica.
- [x] Final fleet state is zero instances, zero GPU claims and 20/20 independent mining.

Evidence: [billing reconciliation](evidence/phase14/billing-reconciliation.json), [lifecycle acceptance](evidence/phase14/lifecycle-acceptance.json), [backup verification](evidence/phase14/backup-verification.json).

## Supply-chain and catalog

- [x] Twelve active templates and 55 active production rules are commercially supply-chain qualified.
- [x] Catalog uses immutable signed digests and SPDX SBOM attestations.
- [x] Host-specific expected local image identities are recorded and verified.
- [x] Legacy phase-labelled catalog rows are inactive.
- [x] Unaccepted HIGH/CRITICAL image findings block publication.
- [x] Customer containers set `USE_HUB_KERNELS=NO` and cannot override it.
- [ ] Independent review of registry ACL, signing-key identity separation and rotation.

## Customer experience

- [x] Public pricing, model, application and template data come from authoritative backend endpoints.
- [x] Quotes, deploy and Start revalidate exact resources and pricing versions.
- [x] Stale quotes return a refreshed quote for explicit confirmation.
- [x] Every accepted deployment stores immutable pricing, standard-package and qualification snapshots.
- [x] Web Terminal, File Manager, JupyterLab, guided apps, SSH, SCP and SFTP passed live acceptance.
- [x] Cross-account instance, file, invoice and billing checks failed closed.
- [x] Support queue, administrative reply, email delivery and resolution work without a reply loop.

## Remaining gates for public onboarding

- [ ] Independent security assessment and explicit owner risk acceptance.
- [ ] Permission for the selected customer/workload sensitivity.
- [ ] Sanitization-sensitive workloads remain prohibited.
- [ ] Independent pager and secondary on-call coverage.
- [ ] Complete Purelymail verify-before-revoke rotation.
- [ ] Reviewed public bulk-data path and edge abuse controls.
- [ ] Public registration remains disabled until the owner explicitly approves it.

Commerce must not be used as a bypass for account approval, public registration or infrastructure security controls.
