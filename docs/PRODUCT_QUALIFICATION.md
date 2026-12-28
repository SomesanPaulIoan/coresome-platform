# Coresome product qualification

Start with the [current model and rate matrix](CURRENT_MODEL_CAPABILITIES.md), [Creator Studio guide](../web/src/docs/content/creator-studio-projects.md) and [operating checks](CORESOME_SECURITY_AND_PRODUCTION_ACCEPTANCE.md). Exact offers, active capacity and the signed quote are authoritative at deployment.

## Engineering evidence

- [Current qualification results and remaining acceptance checks](PHASE_24_3_FINAL_COMMERCIAL_ACTIVATION_REPORT.md)
- [Studio configurations and voices](PHASE_22_3_CREATOR_STUDIO_PARITY.md), [production acceptance](PHASE_22_23_PRODUCTION_ACCEPTANCE.md), [requirements](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md) and [commercial readiness](PHASE_22_23_FINAL_COMMERCIAL_READINESS.md)
- [Studio pipeline](PHASE_22_CREATOR_STUDIO_PRO_REPORT.md), [training and inference](PHASE_23_ADVANCED_AI_TRAINING_REPORT.md) and [managed inference status](PHASE_23_2_FINAL_INFERENCE_AND_TRAINING_CLOSURE.md)
- [Original interface review](PHASE_24_PREMIUM_PRODUCT_EXPERIENCE_REPORT.md) and [marketplace and Studio review](PHASE_24_1_NEXT_LEVEL_PRODUCT_EXPERIENCE_REPORT.md)
- [Earlier image review](evidence/phase20/runtime-image-review.json) and [current isolated scanner results](evidence/phase24-2/security.json)

## Portability boundaries

On eligible new Founding Beta instances, **Transfer project** transfers one account-bound project archive through the existing authenticated file tools. It has no central media store and makes no provisioning request. The source and destination retain independent encrypted local quotas. Export uses an anonymous file and publishes a complete archive atomically on Linux. Reception checks the owner receipt, manifest hash, exact profile, per-file digests, media properties and free space. Existing imports reopen by digest. No input path becomes an output path. Raw media is uncompressed, with a 512 KiB manifest cap, 512 MiB media cap and a 20% workspace reserve in addition to the scheduler's host storage policy.

The accepted route starts with four RTX 4090s running Wan 2.2 T2V-A14B FP8 and continues on five RTX 5080s running I2V-A14B FP8. Save a 49-frame 832×480 scene. Download the private archive, open the destination under the same account and review before importing. Keep the original until the result is verified. A new-scene default of 81 can change to 49. An existing 81- or 121-frame scene cannot be shortened silently. The latest stored export travels with the timeline. Download any extra variations separately. Extend the linked source clip, since a standalone delivery lacks a native reference frame.

The [production round trip](evidence/phase24-3/paid/content.json) preserved all eight asset digests, the original seed and rendering metadata. [Customer checks](evidence/phase24-3/paid/studio.json) cover interruption, damage, account denial, confirmation, duplicate handling, further generation and recovery. The [archive boundary tests](../tests/test_phase241_portability.py) exercise the size limit and storage failure paths in isolation. No direct server-to-server move or automatic rental is offered.
