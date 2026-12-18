ALTER TABLE templates
ADD COLUMN supply_chain_state TEXT NOT NULL DEFAULT 'legacy-internal'
    CHECK (supply_chain_state IN ('legacy-internal', 'signed-internal'));

ALTER TABLE templates
ADD COLUMN registry_digest TEXT;

ALTER TABLE template_qualifications
ADD COLUMN signature_required INTEGER NOT NULL DEFAULT 0;

ALTER TABLE template_qualifications
ADD COLUMN sbom_required INTEGER NOT NULL DEFAULT 0;

ALTER TABLE template_qualifications
ADD COLUMN registry_digest TEXT;
