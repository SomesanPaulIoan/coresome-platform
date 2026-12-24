# Phase 11 Final Commercial Launch Report

> Historical release record. Phase 12 supersedes the geographic scope below:
> international checkout now uses global shared policies with targeted legal
> exceptions. See [PHASE_12_GLOBAL_CHECKOUT.md](PHASE_12_GLOBAL_CHECKOUT.md).

Date: 2026-12-24 UTC

Production release: `phase11-f6a1373-20261224`

Git commit: `f6a1373`

## Outcome

Coresome.eu is deployed with policy-grouped commercial checkout on the existing
Revolut, SmartBill, PostgreSQL, Purelymail and wallet infrastructure. The
one-account allowlist and duplicate `fiscal_gate_approved` switch are retired.
Approved accounts can purchase credits whenever their billing profile resolves
to an active fiscal group.

No payment provider, ledger, invoice processor, checkout flow, GPU catalog,
instance lifecycle, rig or unrelated service was rebuilt.

## Operational payment categories

| Category | Status | Payment / invoice | Live scope and treatment |
| --- | --- | --- | --- |
| Romanian Individual | **ACTIVE / DEPLOYED** | RON / RON | Official BNR USD/RON snapshot; supplier not registered for standard VAT; no VAT charged |
| Romanian Business | **ACTIVE / DEPLOYED** | RON / RON | Both customer VAT classifications supported; supplier charges no VAT; no domestic reverse charge |
| EU Individual | **ACTIVE / DEPLOYED** | Direct USD / USD | One reusable group for all 26 EU member states outside Romania; Romanian small-business exemption below EUR 10,000 |
| EU Business — not VAT registered | **ACTIVE / DEPLOYED** | Direct USD / USD | Same reusable below-threshold EU consumer treatment; no reverse charge |
| EU Business — VAT registered | **BLOCKED — SPECIFIC PREREQUISITE** | Direct USD / USD | Reverse-charge draft policy exists with live VIES; activation requires the seller's applicable Romanian intra-EU services VAT registration |
| Non-EU Individual | **ACTIVE FOR ASSESSED TERRITORIES** | Direct USD / USD | Oregon and New Hampshire; no U.S. federal VAT or general state sales tax |
| Non-EU Business | **ACTIVE FOR ASSESSED TERRITORIES** | Direct USD / USD | Oregon and New Hampshire; no U.S. federal VAT or general state sales tax |

Other non-EU countries and U.S. states are excluded individually until their
actual destination tax and registration rules are assessed. They do not
disable the active categories.

## Currency configuration

- Romania: RON payment and RON invoice using the official BNR USD/RON
  publication.
- Outside Romania: direct USD payment and USD invoice; no RON conversion.
- Wallet balances, GPU prices, storage prices and promotional credits remain
  denominated in USD.
- No EUR checkout or local-currency conversion was introduced.

## Fiscal controls

The database stores six reusable groups: `RO_INDIVIDUAL`, `RO_BUSINESS`,
`EU_INDIVIDUAL`, `EU_BUSINESS`, `NON_EU_INDIVIDUAL` and `NON_EU_BUSINESS`.
Shared countries use one policy with reusable country/state filters instead of
duplicated country rows.

The owner's factual declaration is recorded immutably for the EU below-threshold
treatment: exclusively Romanian establishment, no standard Romanian VAT
registration, aggregated current and prior-year EU B2C/intra-EU distance-sales
turnover below EUR 10,000, and no destination-VAT option.

The EU threshold is a hard checkout guard, not only an alert. It counts open
and completed current-year EU consumer orders, the preceding year's completed
platform sales, qualifying turnover entered from other company activities and
the proposed checkout subtotal, converted with official BNR rates. Checkout
fails closed when the limit is reached, the declaration is absent, or the
official exchange-rate source is unavailable.

The Romanian small-business monitor is enabled at the RON 395,000 ceiling and
accepts turnover from other company activities in private administration.
Alerts remain deduplicated and route to `paul.somesan02@gmail.com` through
Purelymail.

## Payment and invoice workflow

The existing automatic chain remains unchanged: signed Revolut webhook,
provider verification, exact currency/amount validation, exactly-once credit
ledger allocation, one SmartBill `CORE` invoice, read-first collection
registration, original PDF retrieval and cache, PDF email attachment,
authenticated download and reconciliation.

Customer success wording now reads: **“Payment successful! Your credits are
now available.”** Internal fiscal and reconciliation labels are not presented
as customer tax descriptions.

## Production verification

- Release: `/opt/coresome-commercial/releases/phase11-f6a1373-20261224`
- Commercial service: `active`
- Frontend asset: `/assets/index-C_YuFo3e.js`
- Revolut payments and checkout: enabled
- Legacy checkout allowlist fields: absent
- Legacy `fiscal_gate_approved` switch: absent
- `CORE` invoicing and SmartBill collection registration: enabled
- Revolut webhook: all 13 required events, signing secret present, no mutation
- Invalid webhook signature: HTTP `401`
- Protected containers: unchanged (`27f3c9f251b1`, `331dcc667b24`,
  `66e392389e1f`, `d9ae6154d8f2`)
- Control plane: 4/4 hosts online, 20/20 GPUs accounted for, scheduler state
  `MINING` on all 20, zero claims and zero active instances
- Direct measurements: 20 Pearl containers and 20 miner processes exist. Fourteen
  GPUs are at 100% utilization and 297.65–320.16 W with recent accepted shares.
  Rig 3's six RTX 5080s are idle at 11.00–19.72 W and have had no accepted
  share since 06:35 UTC because that host's DNS and direct outbound TCP path
  are failing. Its gateway and Tailscale/SSH remain reachable; no Rig 3 driver,
  network, miner or container configuration was changed by this release.
- `coresome.eu`, documentation, `zecelaexamene.ro` and `zecelainfo.ro`: HTTP
  `200`

Financial history is unchanged: one payment order, `$5.00` purchased credit,
one `CORE-0001` invoice, one recorded collection, seven retained webhook
events and zero promotional-ledger entries. No real payment, refund, credit or
invoice was initiated by this release.

## Validation

| Check | Result |
| --- | --- |
| Python backend suite | **450 passed**, 9 optional PostgreSQL tests skipped in the base run |
| Isolated PostgreSQL 17 runtime suite | **9/9 passed** |
| Documentation validation | 38 articles, 282 sections, 57 code examples |
| TypeScript and production builds | Commercial and workspace builds passed |
| Dependency audit | **0 vulnerabilities** |
| Phase 7.1 billing/notification browser suite | **7/7 passed** |
| Phase 7.2/7.3 billing profile and checkout browser suite | **23/23 passed** |
| Phase 9 administrator browser suite | **6/6 passed** |
| Phase 10 commercial browser suite | **6/6 passed** |
| Live public browser suite | **8/8 passed** |
| Live documentation browser suite | **10/10 passed**, all 38 routes |
| Deployed bundle scan | No retired allowlist, owner-test, simulated-funding or pre-launch footer terms |

## Backup and rollback

The pre-deployment encrypted all-service backup passed checksum, PostgreSQL
restore and controller-start verification and has two verified offsite copies.

- SHA-256: `b77e75d098143a7ca20695c7217e537e71b7f79c39b38ec99e44546966f71aee`
- size: `2,940,938` bytes
- encryption key: outside Git and the VPS

The deployment script switches the immutable release symlink to the previous
release and restores the backed-up configuration if health, financial or fleet
verification fails. Additive migrations and audit records are never deleted to
simplify rollback.

## Remaining mandatory prerequisites or limitations

1. **EU VAT-registered business reverse charge:** record the seller's
   applicable Romanian intra-EU services VAT registration evidence. The policy
   already supports live VIES validation and remains draft until that fact is
   present. This affects only VAT-registered EU business profiles; EU
   individuals and non-VAT EU businesses remain active.
2. **Other non-EU destinations:** each country requires its actual digital
   service scope and seller registration analysis. In the U.S., states other
   than Oregon and New Hampshire remain excluded pending state/local taxability
   and economic-nexus review. This does not restrict the assessed territories.
3. **e-Factura:** `CORE-0001` remains at its existing `REVIEW_REQUIRED` state
   because no applicability decision or SmartBill/SPV submission evidence has
   been supplied. Payment collection, PDF delivery and email are not treated as
   e-Factura acceptance evidence.
4. **Public unrestricted registration:** payment categories are active for
   approved accounts. Public onboarding remains behind the separate security,
   shared-kernel/NVIDIA risk acceptance and independent-review gates; billing
   eligibility was not used to bypass those controls.
5. **Rig 3 mining connectivity — operational, not a payment prerequisite:**
   restore Rig 3's upstream DNS and direct Internet route before treating its
   six miner processes as actively producing accepted shares. This condition
   predated and is independent of the commercial release; it does not affect
   the commercial service, PostgreSQL, Tailscale/SSH or the other 14 miners.

## Evidence

- [Deployment evidence](evidence/phase11/deployment.json)
- [Production state](evidence/phase11/production-state.json)
- [Backup verification](evidence/phase11/backup-verification.json)
- [Owner declaration and U.S. assessment](PHASE_11_EU_US_CHECKOUT_RECORD_2026-12-24.md)
- [Operations runbook](PHASE_10_OPERATIONS_RUNBOOK.md)
