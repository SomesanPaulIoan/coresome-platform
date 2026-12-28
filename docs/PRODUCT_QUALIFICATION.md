# Coresome product qualification

Start with the [current model and rate matrix](CURRENT_MODEL_CAPABILITIES.md), [Creator Studio guide](../web/src/docs/content/creator-studio-projects.md) and [operating checks](PHASE_24_2_ACCEPTANCE_HANDOFF.md). Exact offers, active capacity and the signed quote are authoritative at deployment.

## Engineering evidence

- [Current qualification results and remaining acceptance checks](PHASE_24_2_FINAL_PRODUCT_QUALIFICATION_REPORT.md)
- [Studio configurations and voices](PHASE_22_3_CREATOR_STUDIO_PARITY.md), [production acceptance](PHASE_22_23_PRODUCTION_ACCEPTANCE.md), [requirements](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md) and [commercial readiness](PHASE_22_23_FINAL_COMMERCIAL_READINESS.md)
- [Studio pipeline](PHASE_22_CREATOR_STUDIO_PRO_REPORT.md), [training and inference](PHASE_23_ADVANCED_AI_TRAINING_REPORT.md) and [managed inference status](PHASE_23_2_FINAL_INFERENCE_AND_TRAINING_CLOSURE.md)
- [Original interface review](PHASE_24_PREMIUM_PRODUCT_EXPERIENCE_REPORT.md) and [marketplace and Studio review](PHASE_24_1_NEXT_LEVEL_PRODUCT_EXPERIENCE_REPORT.md)
- [Earlier image review](evidence/phase20/runtime-image-review.json) and [current isolated scanner results](evidence/phase24-2/security.json)

## Portability boundaries

The candidate transfers one account-bound project archive through the existing authenticated file tools. It has no central media store and makes no provisioning request. The source and destination retain independent encrypted local quotas. Export uses an anonymous file and publishes a complete archive atomically on Linux. Reception checks the owner receipt, manifest hash, exact profile, per-file digests, media properties and free space. Existing imports reopen by digest. No input path becomes an output path. Raw media is uncompressed, with a 512 KiB manifest cap, 512 MiB media cap and a 20% workspace reserve in addition to the scheduler's host storage policy.

A 49-frame 832×480 T2V project can preserve its media and metadata on the [physically tested I2V destination](evidence/phase24-3/resume/target.json). The [installed source](evidence/phase24-3/resume/source.json) kept the original intact. The exercise used private test receipts. A 121-frame scene cannot transfer to a 49-frame-only inference profile. An imported delivery remains a historical export. Extend a linked source clip with a valid native final frame. The production flag remains off until the complete signed-in two-account path passes.
