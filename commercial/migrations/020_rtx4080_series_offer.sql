-- Present Rig 1 as one four-GPU RTX 4080 Series offer while retaining the
-- exact physical models for qualification, UUID allocation and per-model
-- pricing. Generic Ubuntu has an explicit mixed rule for all four GPUs;
-- workload-specific runtimes continue to use their concrete model rules.

UPDATE offers
SET
    model = 'RTX 4080 Series',
    updated_at = strftime('%s','now')
WHERE public_id = 'off_mixed_rig1';

UPDATE offers
SET
    active = 0,
    updated_at = strftime('%s','now')
WHERE host_id = 'rig1'
  AND pricing_mode = 'single_model'
  AND model IN (
      'NVIDIA GeForce RTX 4080',
      'NVIDIA GeForce RTX 4080 SUPER'
  );

UPDATE deployments
SET model = 'RTX 4080 Series'
WHERE offer_public_id = 'off_mixed_rig1'
  AND model = 'Mixed NVIDIA GPUs';
