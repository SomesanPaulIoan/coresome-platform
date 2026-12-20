# Phase 5.3 — Final Security Qualification Report

Date: 2026-12-20

## Outcome and assurance boundary

Phase 5.3 completed an **internal**, code-and-live-read-only security review
oriented to OWASP ASVS 5.0 Level 2. It fixed the confirmed implementation
defects listed below and captured per-GPU live evidence for all 20 devices.

It is not an independent security audit. The owner-approved Docker/runc/kernel,
rootful Docker and NVIDIA-driver trust boundary remains unresolved and must
not be represented as a proven hostile multi-tenant boundary. Public
registration, real payments and sanitization-sensitive workloads remain gated.

| Qualification area | Classification | Basis |
|---|---|---|
| Native Docker security baseline | **IMPLEMENTED / AUTOMATED TESTS PASSED** | Exact CDI UUID, pinned image ID, `--pull=never`, minimal capability set, seccomp, AppArmor, no-new-privileges, read-only root, private namespaces, limits, LUKS2 workspace, egress policy |
| Hostile shared-kernel multi-tenancy | **BLOCKED — EXTERNAL REVIEW REQUIRED** | Docker/runc, rootful daemon and NVIDIA driver share host TCB; independent review and owner acceptance required |
| Per-GPU sanitization assessment | **LIVE READ-ONLY VERIFIED** | 20/20 exact UUIDs assessed; 20/20 mining; 0 eligible for reset; all remain `qualified_unsanitized` |
| Stronger hardware sanitization proof | **UNSUPPORTED — DOCUMENTED LIMITATION** | No approved isolated canary or maintenance window; reset/marker methods are not proof of reserved VRAM sanitization |
| Two-account and lifecycle authorization | **AUTOMATED TESTS PASSED / LIVE PHASE 5.1+2 FLEET EVIDENCE** | Instance/storage cross-account 404, SSH/workspace grants, billing profile/order/invoice ownership tests, concurrent scheduler tests |
| Public SSH ingress | **LIVE VERIFIED** | IPv4 and IPv6 port 2222 return the same pinned Ed25519 fingerprint; forwarding disabled; exact route/lease checks |
| Browser workspace controls | **IMPLEMENTED / AUTOMATED TESTS PASSED / LIVE PHASE 4-5.1 EVIDENCE** | Per-grant SSH, loopback Jupyter bridge, owner-scoped files, no whole-file VPS buffering, revocation fail-closed |
| Internal ASVS-oriented review | **IMPLEMENTED / AUTOMATED TESTS PASSED** | Controls and findings recorded in this report and security documents |
| Independent external review | **BLOCKED — EXTERNAL REVIEW REQUIRED** | Reviewer package prepared; no reviewer report exists |
| Administrator MFA | **IMPLEMENTED / AUTOMATED TESTS PASSED / BLOCKED — OWNER ACTION REQUIRED** | TOTP, replay prevention, recovery codes, reset and session invalidation; owner enrollment not automatic |
| Secret handling | **IMPLEMENTED / AUTOMATED SCAN PASSED** | Protected files outside Git; current-tree and commit-history pattern scan found no real provider/private secret |
| PostgreSQL production security | **DEPLOYED / LIVE READ-ONLY VERIFIED** | PostgreSQL 17.12, loopback-only, SCRAM least privilege, bounded resources, append-only triggers, 7/40 connections in captured preflight |
| Backup/restore recovery | **LIVE VERIFIED** | Encrypted off-VPS backup, isolated restore/live start, Rig 4 ciphertext replica; current freshness monitored |
| Security/financial monitoring | **DEPLOYED / LIVE VERIFIED** | Sanitized commercial observation reached control DB; Rig 2 external monitor ran successfully with zero pending events |

## Docker-only architecture and residual risk

The owner-selected runtime is native Docker/runc on all four rigs. Implemented
controls remain:

- exact device declaration `--device nvidia.com/gpu=<UUID>` per container;
- local SHA-256 image ID as runtime identity and `--pull=never`;
- non-privileged container, private namespaces and no Docker socket or raw host
  mount;
- exact eight-capability allowlist: `CHOWN`, `DAC_OVERRIDE`, `FOWNER`, `KILL`,
  `SETGID`, `SETUID`, `SYS_CHROOT`, `NET_BIND_SERVICE`;
- Docker built-in seccomp, `docker-default` AppArmor and
  `no-new-privileges`;
- read-only root filesystems, bounded tmpfs, exact CPU/RAM/swap/PID/I/O limits
  and encrypted quota-controlled `/workspace`;
- no-new container-to-host traffic and blocked private/metadata ranges,
  Internet TCP/UDP 80/443 through Docker DNS with per-instance rates;
- signed/approved image admission, SBOM and vulnerability gates for the
  commercial catalog;
- separate sandboxed services without the admin token or Docker socket;
- exact independent mining unit and container per GPU, masked only for the
  claimed UUID and restored after acknowledged cleanup.

Residual risks remain high: a kernel/runc escape or malicious GPU ioctl can
reach the host kernel, rootful Docker/NVIDIA driver and sibling workloads.
Native Docker is therefore approved only for the current trusted-internal
model. Public hostile multi-tenancy requires independent review and a written
owner decision; the implementation does not claim that Docker removes that
risk.

## GPU sanitization result

Read-only preflight ran on Rig 1-4 for all 20 exact UUIDs. It recorded model,
driver/kernel, PCIe bus, IOMMU group, NUMA node, negotiated/max link, reset
methods, active processes, mining unit, power draw/limit and temperature.
Every mining container was queried with `nvidia-smi -L` and exposed exactly its
own GPU UUID. All configured power limits were 320 W. The initial read-only
preflight performed no reset, driver unload, reboot or marker experiment.

The owner subsequently authorized controlled single-GPU maintenance. Rig 1 was
used sequentially for three canary targets. Each target miner was stopped and
restored; an unprivileged exact-CDI container wrote an 8 GiB synthetic marker,
a different UID scanned an uninitialized CUDA allocation, and sibling miner
container IDs were preserved. NVIDIA default FLR refused the devices because
of the primary-GPU rule, a `nvidia-persistenced` client, or sibling GPU mining
clients remaining active on the host driver. With the target idle and monitor
and persistenced paused, the driver still refused a per-GPU reset while the
other miners were active. No reset, bus reset, driver unload or host reboot
occurred. Full-rig-idle maintenance or dedicated isolated canary hardware is
the supported next step. All 20 GPUs remain `qualified_unsanitized`.

Exceptions that must remain visible:

- Rig 3 `GPU-281bcb28-66ac-20fa-7a28-ac0a064b755f` and
  `GPU-8473b220-75da-33f4-79f5-a1c442d95226` share IOMMU/reset group 32.
- Rig 2 `GPU-4d894d9b-859c-f833-0513-6f42e8c491be` reports two historical
  uncorrectable remapped rows.
- Driver versions are 580.178.04 on Rigs 1-3 and 580.196.07 on Rig 4.
- All production mining must remain uninterrupted; current preflight correctly
  reports zero eligible reset targets.

See [`GPU_SANITIZATION_EVIDENCE.md`](GPU_SANITIZATION_EVIDENCE.md),
[`GPU_SANITIZATION_MATRIX.md`](GPU_SANITIZATION_MATRIX.md) and
`docs/evidence/phase5_3/gpu-health-qualification.json`.

## Internal ASVS 5.0 Level 2 assessment

This is a manual and automated internal assessment. “Pass” means implemented
and covered by the cited tests or live read-only check; it is not independent
certification.

| ASVS area | Result | Implemented evidence | Residual note |
|---|---|---|---|
| Authentication | Pass for restricted beta | scrypt passwords, enumeration resistance, rate limits, single-use verification/reset tokens, TOTP/recovery codes | Owner MFA enrollment outstanding |
| Session management | Pass | HttpOnly SameSite=Strict cookies, idle/absolute expiry, logout/account-status invalidation, secure origin | Independent browser/session audit still required |
| Access control | Pass | Owner checks at every resource lookup; cross-account 404; MFA for financial/security admin; service tokens narrowly scoped | New endpoints require continued tests |
| CSRF/origin | Pass | Bound cookie/header pair, exact allowlisted origin, sensitive admin confirmation | Provider webhook uses raw HMAC instead of browser CSRF |
| Input validation | Pass | Bounded JSON/request sizes, schemas, country/postal rules, identifier validation, no shell command input | Complex GPU workloads remain image-qualified |
| Injection | Pass in reviewed code | Parameterized SQL through database adapter; no browser-supplied SQL/shell/path authority | Continue review for future endpoints |
| XSS | Pass | React escaping, sanitized inbound email text, strict CSP with no remote script, no `unsafe-eval` | CSP still permits inline styles for current design system |
| SSRF | Pass for reviewed services | Fixed provider URLs, strict URL parsing, browser cannot supply destination/upstream | Model-cache/source URLs are host-admin qualified |
| File handling | Pass | LUKS workspace confinement, fd-relative/no-follow file manager, traversal/symlink denial, bounded streaming | VPS bulk data scale remains a separate architecture gate |
| Payments | Pass in automated tests | Signed raw-body webhook, timestamp/replay/duplicate/order/amount/currency checks, server-side confirmation, immutable signed quote, provider creation claim, MFA refunds | Real provider and controlled payment not yet live |
| Secrets | Pass in reviewed scope | Protected files outside Git, no secrets in bundles/logs/templates/errors, current-tree and history pattern scan | Purelymail rotation remains owner-controlled |
| Security headers/TLS | Pass with low-risk note | Trusted IPv4/IPv6 TLS, HSTS, CSP, nosniff, frame deny, permissions policy, no-referrer on application responses | Caddy-generated public 404 responses do not carry the application security-header set; no protected route is exposed |
| Rate limiting/DoS | Pass for application baseline | Connection limits, body limits, auth/IPv6 limits, public SSH per-/64 limits | Provider DDoS/WAF and external time-series observability remain scaling items |
| Cryptography | Pass | TLS verification, scrypt passwords, random token hashes, HMAC signatures, LUKS2 PBKDF2 with 64-byte key-file length, Ed25519 keys | No custom crypto; provider/driver CVE monitoring remains ongoing |
| Logging/monitoring | Pass for reviewed events | Sanitized audit, structured alerts, redaction, deduplication, recovery notices, email-only operational recipient | Production observation deployment must be live-verified |
| Data protection | Pass for implemented controls | PII minimized, billing snapshots immutable, backup encryption, no card data, account-scoped not-found | Legal/privacy counsel approval outstanding |
| Supply chain | Partial | Pinned images/digests, local image ID, signatures/SBOM/vulnerability policy, npm audit 0 | Commercial catalog global signature mode and external registry review remain gates |
| Business logic | Pass in automated tests | Reservation transaction, exact GPU UUID claims, one miner per GPU, storage quota, stop/terminate accounting, refund bounds | No real-money test |

## Confirmed findings fixed in Phase 5.2/5.3 work

| ID | Finding | Remediation | Regression evidence |
|---|---|---|---|
| P53-01 | Quote preview was not cryptographically bound to the eventual provider order; a rate change between review and click could alter the amount silently | Persisted immutable signed quote token bound to user/profile/credit/tax/FX/expiry; unique token hash on order | `test_quote_token_preserves_exact_bnr_quote_and_rejects_tampering` |
| P53-02 | Parallel provider order preparation lacked a multi-worker claim | Time-bounded database creation claim plus reference lookup | `test_provider_creation_lock_prevents_parallel_duplicate_orders` |
| P53-03 | Partial refund requests could cumulatively exceed the provider payment | Locked cumulative non-failed refund check; provider refund type/related-order/amount/currency verification | `test_partial_refunds_cannot_exceed_payment_total`; refund reconciliation tests |
| P53-04 | Signed webhook order ID and merchant reference could conflict without an explicit association rejection | Both identifiers must resolve to the same local order | Phase 5 webhook tests and association guard |
| P53-05 | SmartBill financial amounts were converted through Python floats | Exact Decimal JSON serializer; exact Decimal tax/price payload assertions | `test_smartbill_payload_uses_exact_decimal_json_and_reconciles_ambiguity` |
| P53-06 | Ambiguous SmartBill response had no safe resolution path | No automatic retry; MFA-admin exact-number/total/PDF reconciliation with unique association and audit | Same SmartBill test; administration schema/tests |
| P53-07 | Issued-invoice email linked to billing page but did not attach the verified PDF | Billing processor retrieves verified PDF and attaches it; delivery failure retries durably | `test_issued_invoice_email_attaches_the_verified_pdf` |
| P53-08 | Billing history lacked filters/date selection and refund/dispute visibility | Search/type/UTC date filters, refunds/disputes, active and retained charges | Synthetic browser evidence with 18 checks and zero errors |
| P53-09 | Financial, email and security failures lacked a path into the outside-VPS alert engine | Commercial worker sends sanitized observations via narrow token; Rig 2 alerting consumes them | `test_phase5_2_monitoring.py`, 45 alert categories, control-route authorization test |
| P53-10 | Production PostgreSQL health endpoint did not expose capacity/connection pressure | Backend-aware database metrics and monitor threshold at 80% connections | Code/test coverage; production preflight captured 7/40 for commercial database |

The generated Caddy 404 header gap is low risk because `/admin*`,
`/api/v1/admin*` and `/internal*` return 404 without disclosing resources. Do
not modify unrelated educational Caddy routes merely to add cosmetic headers;
any future Coresome-specific 404 handler must remain inside its route block.

### Customer image security postflight

Trivy 0.77.0 was run without global ignores or unfixed suppression. The
repository scan found 0 HIGH/CRITICAL vulnerabilities and 0 secrets,
`npm audit` found 0 vulnerabilities, and `go mod verify` passed. The pinned
Pearl miner image had 6 HIGH package records, 3 unique IDs and 0 secrets. The
current `phase3d` PyTorch customer image completed an extended scan and reported
595 HIGH and 43 CRITICAL Ubuntu package findings with 0 secrets. These are real
image findings, not repository false positives.

Per the patch policy, no production image was silently rebuilt, retagged,
replaced or globally ignored. Customer onboarding remains blocked until a
patched base is built, scanned under `IMAGE_SECURITY_ASSESSMENT.md`, signed,
SBOM-attested and requalified for CUDA/PyTorch/NCCL/vLLM/Jupyter workloads.
Payment checkout is a separate financial gate and is not blocked by this image
qualification item.

## Two-account and lifecycle validation

The regression suite retains the earlier two-account fleet/storage evidence
and adds owner-scope assertions for billing profiles, payment orders, invoices
and invoice PDFs. Cross-account lookup returns 404/not-found rather than
revealing ownership.

Existing lifecycle and concurrency coverage includes:

- concurrent deploy/claim/usage and duplicate claim prevention;
- Stop during workload, Start after GPU release, Restart after confirmed stop,
  Terminate during an access lease and retained-storage access;
- host-agent and scheduler restart reconciliation;
- uncertain cleanup fencing and no timeout release after agent interaction;
- public SSH/browser revocation and one-time grants;
- independent customer instances on one host while unrelated mining container
  IDs remain unchanged;
- exact four-GPU Rig 2 preservation of the fifth miner;
- the production-VPS PostgreSQL 70-GPU benchmark: 70 unique claims, zero
  duplicate/overcommit and zero unexpected errors.

These are synthetic/internal tests and prior controlled live fleet evidence;
they do not replace an independent reviewer's negative tests.

## Public SSH and browser workspace live checks

Live read-only verification on 2026-12-20 found `coresome.eu:2222` returning the
same Ed25519 host-key fingerprint on IPv4 and IPv6:

`SHA256:Vbg88RcVOIZkrmitYPiandl5J81QOfz4J90aIQZdtUs`

The existing Go broker/session tests enforce account/key/route/lease checks,
no forwarding, SCP/SFTP/VS Code session compatibility and revocation. Browser
tools remain private/account-scoped, Jupyter remains loopback inside the
container, file operations are fd-relative/no-follow and no customer data is
recorded. The live browser regression in `docs/evidence/phase5_2/` passed
desktop/mobile light/dark billing and administration; prior Phase 4/5.1
evidence covers workspace and email screens.

## Secret handling and rotation

Automated scans covered the working tree and Git history for Revolut live-key,
webhook-secret, private-key, PostgreSQL embedded-password and Purelymail
credential patterns. No real secret match was found. One commit-history match
was a dynamic PostgreSQL DSN template in
`scripts/phase5/deploy-production-postgres.sh`; it contains shell variables,
not credential material.

All five Purelymail credentials remain in their protected split locations.
The controlled replacement procedure is documented in
[`OWNER_ACTIONS.md`](OWNER_ACTIONS.md): install and verify replacements first,
then revoke old app passwords. No credential was printed or copied during this
review.

## Final automated verification

On 2026-12-20 the final suite completed **356 Python tests, all passed, zero
skipped**, using a disposable isolated PostgreSQL 17.12 container on Rig 2.
All eight previously skipped PostgreSQL runtime cases passed. The complete frontend build
passed, `npm audit --omit=dev --audit-level=high` reported zero vulnerabilities,
the 18-check synthetic billing browser suite passed with zero browser errors,
and the 17-check production browser smoke passed with one expected 403 denial
from the MFA-gated financial administration endpoint. An official
SHA-256-verified Go 1.25.0 toolchain was extracted under `/tmp`;
`go mod verify`, seven Go broker tests and `go vet ./...` all passed with zero
skips. The 70-GPU plus 100-concurrent-ledger PostgreSQL benchmark also passed
with zero duplicate claims and zero balance-chain mismatches.

## External review package and open gates

[`SECURITY_AUDIT_PACKAGE.md`](SECURITY_AUDIT_PACKAGE.md) provides the reviewer
with architecture, routes, privilege boundaries, evidence, required tests and
explicit decisions not to assume. The package explicitly records that:

- all 20 GPUs remain unsanitized;
- no real payment or invoice occurred;
- PostgreSQL shares the VPS failure domain and is not HA;
- Docker/NVIDIA risk requires independent assessment and owner acceptance;
- owner MFA enrollment is outstanding; and
- internal work is not represented as an independent audit.

The final launch checklist is machine-readable in
`docs/COMMERCIAL_LAUNCH_GATES.json` and enforced by
`scripts/phase5/check_launch_gates.py`.
