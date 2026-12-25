# Coresome legal framework — counsel review edition

**Status:** prepared for owner and Romanian legal-counsel review on
2026-12-25. This edition is **not effective and is not published as binding
terms**. The currently effective public documents remain the
`commercial-2026-12-24` pages served by `coresome.eu`.

This directory is the authoritative staging location for the proposed legal
framework. It contains the complete draft package, Romanian consumer-language
versions, legal-source and benchmark research, the policy-to-implementation
matrix, operating procedures, and the review handover.

## Package structure

- [`drafts/en/`](drafts/en/) contains the complete English documents.
- [`drafts/ro/`](drafts/ro/) contains Romanian versions of the
  consumer-facing documents and the liability and legal-notice provisions.
- [`manifest.json`](manifest.json) records document identity, proposed version,
  language, classification, status, and planned public route.
- [`research/LEGAL_SOURCES.md`](research/LEGAL_SOURCES.md) records official
  Romanian and European sources checked for this edition.
- [`research/INDUSTRY_BENCHMARKS.md`](research/INDUSTRY_BENCHMARKS.md) records
  the Vast.ai and Runpod comparisons and the differences deliberately adopted
  for a Romanian operator.
- [`POLICY_IMPLEMENTATION_MATRIX.md`](POLICY_IMPLEMENTATION_MATRIX.md) compares
  every contractual commitment with the implementation evidence.
- [`LEGAL_HANDBOOK.md`](LEGAL_HANDBOOK.md) is the repository-only operations
  and governance manual.
- [`LEGAL_OPERATIONS_IMPLEMENTATION.md`](LEGAL_OPERATIONS_IMPLEMENTATION.md)
  records the implemented technical controls, vendor verification and tests.
- [`OWNER_REVIEW_HANDOVER.md`](OWNER_REVIEW_HANDOVER.md) is the concise owner
  decision list.

## Publication control

A draft becomes effective only after an owner approval record is created, the
Romanian and English wording is reviewed, every blocking implementation item
in the policy-to-implementation matrix is closed or accepted in writing, and a
new immutable version is placed in the commercial billing configuration. No
current payment order or customer acceptance is rewritten by publication.

The repository validation command is:

```bash
python3 scripts/legal/validate_legal_package.py
```

It checks manifest integrity, company identity, version metadata, prohibited
US-only dispute clauses, internal links, mandatory consumer-right language,
and accidental secret material. It does not replace legal review.

The external-source check is:

```bash
python3 scripts/legal/check_external_links.py \
  --output docs/evidence/legal-center/source-link-validation.json
```

Anti-bot and rate-limit responses require manual opening; a non-200 response is
not treated as evidence that an official source supports a claim.
