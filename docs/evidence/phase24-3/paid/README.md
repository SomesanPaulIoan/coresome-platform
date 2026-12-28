# Controlled customer acceptance, 28 December 2026

These tests used internal administrative credits. No sale, payment, invoice issuance or third-party customer account was used to run them. The historical zero-balance attempts are documented separately. All timestamps are UTC. Identifiers, access material, private URLs and owner-bound archives are excluded.

## Reading the evidence

- `credits`, `wallets`, `closing-wallets`, `meter` and `paid-reconciliation` connect the two audited adjustments to the customer views, READY intervals, stopped storage, debits and authorized ceiling. The field `remaining_before_open_usage_usd` is final when all intervals are closed.
- `lifecycle` covers real launches, workspace entry, foreign resource checks and transitions. Short names join records to `meter`. An accepted action can take time to settle. Use the subsequent observed state. The concurrent declined quote never entered READY.
- `inference` contains production HTTPS outcomes, including the first unsuccessful cURL invocation, later successful clients, intentional denials and measured usage. `key-audit` records aggregate storage and revocation checks. `log-check` covers the named service journals only. `canary` and `beta-api` are distinct policy stages.
- `training`, `playground`, `studio` and `cloud` contain customer browser observations. Temporary failures and pre-fix results are retained. The final training aliases are ada and bw. The earlier oll session lacked named history. The runs named, deep and mistral tested the corrected helper. The cloud ZIP size assertion was corrected in `file-check`.
- `src` is the transferred Studio source. The earlier dst and target attempts rejected its valid scene. The corrected destination is bridge. The foreign account was refused. `content`, `trip-verified` and `roundtrip-verified` cover actual asset and metadata checks. There are no reusable transfer receipts in this folder.
- `First-Light.json` describes the production browser sequence and separate workstation delivery pass. The original MP4 and the upscaled delivery have separate hashes. The sampled review is visual evidence, with limitations described in the [report](../../../PHASE_24_3_FINAL_COMMERCIAL_ACTIVATION_REPORT.md).
- `api-panel`, `browser-test`, `training-browser` and `history-ui` use local fixtures. `preview`, `studio-smoke` and `quotes` use public HTTPS. The screenshots are browser viewports. No physical phone or independent accessibility sign-off is implied.
- `initial-policy` and `first-fleet` are snapshots after the first 20 QA rentals closed. `fleet` checks the scheduler, shares, storage reserve, power and driver state. Its name-filtered test counters cover internal scheduler trials. Customer-role QA allocations are reconciled by the separate meter. Consecutive miner snapshots can include complete rentals between observations.

Run `python3 scripts/phase24_3/verify_acceptance.py` from the repository root to cross-check the evidence. This offline verifier neither contacts production nor grants access.
