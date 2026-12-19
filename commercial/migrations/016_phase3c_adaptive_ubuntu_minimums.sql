-- Ubuntu + CUDA uses the authoritative standard_package_policy minimums
-- (2 vCPU and 8 GiB RAM per GPU by default). The legacy qualification rows
-- retained the one-GPU standard package as a hard total minimum, which made
-- the last safe capacity-balanced GPU on a partially occupied host appear
-- unavailable. Workload-specific templates keep their measured minimums.

UPDATE template_qualifications
SET
    min_vcpus = 2,
    min_memory_mb = 8192,
    evidence_json = json_set(
        COALESCE(NULLIF(evidence_json, ''), '{}'),
        '$.adaptive_resource_policy', 'standard_package_policy.minimums',
        '$.phase3c_minimum_package', '2 vCPU / 8 GiB RAM per GPU'
    ),
    updated_at = strftime('%s','now')
WHERE template_id = 'ubuntu-cuda'
  AND active = 1;
