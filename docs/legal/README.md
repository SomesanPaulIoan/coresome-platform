# Coresome legal framework

**Active framework:** `commercial-2026-12-25`

**Published and effective:** 25 December 2026

**Status:** owner-approved and active

This directory is the authoritative publication source for the Coresome legal
framework. It contains 15 approved documents in English and Romanian, the
immutable manifest, the public bilingual rendering input, legal-source and
benchmark research, implementation records and the archived previous public
version.

## Package structure

- [`versions/commercial-2026-12-25/en/`](versions/commercial-2026-12-25/en/) contains the complete English documents.
- [`versions/commercial-2026-12-25/ro/`](versions/commercial-2026-12-25/ro/) contains Romanian versions of the
  consumer-facing documents and the liability and legal-notice provisions.
- [`manifest.json`](manifest.json) records document identity, active version,
  language, classification, publication and effective dates, acceptance scope
  and canonical public route.
- [`archive/commercial-2026-12-24/`](archive/commercial-2026-12-24/) preserves
  the exact customer-facing source that preceded the active framework.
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

Publication is controlled by the manifest, immutable database document rows,
the public bundle hash and the commercial billing version. The
`commercial-2026-12-25` package was explicitly approved for publication and
activation by the owner on 2026-12-25. Publication retires the prior active
metadata without rewriting an order, acceptance or withdrawal record.

The repository validation command is:

```bash
python3 scripts/legal/validate_legal_package.py
python3 scripts/legal/build_public_legal.py --check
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
