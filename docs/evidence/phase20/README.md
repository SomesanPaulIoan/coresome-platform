# Phase 20 evidence

| Area | Records |
| --- | --- |
| Production rollout | [Theme](theme-deployment.json), [catalog and feedback](product-deployment.json), [readiness follow-up](readiness-deployment.json), [final benchmark rollout](benchmark-deployment.json) |
| Creative generation | [FLUX.2](rig3-flux.json), [Wan 2.2](rig2-wan.json), [FLUX image](flux-output.jpg), [Wan video](wan-output.webm), [full video decode](video-decode.json), [cleanup](cleanup.json) |
| Remediated ComfyUI | [FLUX.2 retest](rig3-flux-remediated.json), [Wan 2.2 retest](rig2-wan-remediated.json), [video](wan-remediated-output.webm), [full video decode](remediated-video-decode.json), [SDXL on Rig 1](rig1-sdxl-remediated.json), [SDXL on Rig 4](rig4-sdxl-remediated.json), [cleanup](remediated-cleanup.json) |
| Long-context inference | [Qwen 2.5 72B](rig2-pp4-16k.json), [cleanup](llm-cleanup.json) |
| Cache and image safety | [Disposable filesystem test](cache-filesystem.json), [image and SPDX scan review](runtime-image-review.json) |
| Browser checks | [Production public smoke](production-browser.json), [production benchmark page](production-benchmark-browser.json), [local deployment fixture](deployment-browser-fixture.json), [screenshots](screenshots/) |
| Accessibility | [Before](accessibility-before.json), [after](accessibility-after.json), [theme and keyboard fixture](theme-browser-fixture.json) |
| Regression and performance | [Test summary](validation-summary.json), [bundle comparison](frontend-bundle.json), [catalog API samples](production-catalog-requests.json) |

Generated media uses the synthetic prompts in the qualification harness. Browser fixtures use synthetic local accounts. Public production browser tests are read-only.

[Phase 20 report](../../PHASE_20_AI_PRODUCTION_READINESS_REPORT.md)
