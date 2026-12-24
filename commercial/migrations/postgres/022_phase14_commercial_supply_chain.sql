-- Phase 14 commercial supply-chain qualification reconciliation. Earlier
-- phases published, signed, SBOM-attested and requalified the phase5s
-- customer images, but the catalog metadata remained internal-only.

ALTER TABLE templates
ADD COLUMN commercial_supply_chain_qualified INTEGER NOT NULL DEFAULT 0
CHECK (commercial_supply_chain_qualified IN (0, 1));

ALTER TABLE templates ADD COLUMN qualified_at DOUBLE PRECISION;

ALTER TABLE templates
ADD COLUMN commercial_evidence_json TEXT NOT NULL DEFAULT '{}';

UPDATE template_qualifications
SET qualification_state = 'production-qualified',
    updated_at = FLOOR(EXTRACT(EPOCH FROM NOW()))::DOUBLE PRECISION
WHERE active = 1
  AND signature_required = 1
  AND sbom_required = 1
  AND registry_digest IS NOT NULL
  AND image_digest IS NOT NULL
  AND template_version = 'phase5s';

UPDATE templates t
SET catalog_tier = 'production',
    commercial_supply_chain_qualified = 1,
    qualified_at = FLOOR(EXTRACT(EPOCH FROM NOW()))::DOUBLE PRECISION,
    commercial_evidence_json = '{"policy":"phase5-commercial-supply-chain-v1","publication_evidence":"docs/evidence/phase5_final/image-remediation-publications.json","requalification_evidence":"docs/evidence/phase5_final/requalification/full-summary.json","package_delta_evidence":"docs/evidence/phase5_final/image-remediation-package-delta.json","secret_scan_evidence":"docs/evidence/phase5_final/image-secret-scans.json","publication_all_pipeline_passed":true,"requalification_cases_passed":57,"signature_required":true,"sbom_required":true,"live_registry_verified":true,"live_local_image_checks":36,"live_local_image_mismatches":0}',
    updated_at = FLOOR(EXTRACT(EPOCH FROM NOW()))::DOUBLE PRECISION
WHERE t.active = 1
  AND t.template_version = 'phase5s'
  AND t.supply_chain_state = 'signed-internal'
  AND t.registry_digest IS NOT NULL
  AND split_part(t.image, '@', 2) = t.registry_digest
  AND EXISTS (
      SELECT 1 FROM template_qualifications q
      WHERE q.template_id = t.id AND q.active = 1
  )
  AND NOT EXISTS (
      SELECT 1 FROM template_qualifications q
      WHERE q.template_id = t.id AND q.active = 1
        AND (
            q.qualification_state <> 'production-qualified'
            OR q.signature_required <> 1
            OR q.sbom_required <> 1
            OR q.registry_digest IS NULL
            OR q.registry_digest <> t.registry_digest
        )
  );
