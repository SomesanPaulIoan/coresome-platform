# Phase 29.7 evidence

Read the [decision and measured results](../../PHASE_29_7_REPORT.md) alongside the [component review](../../PHASE_29_7_MODELS.md). The large masters and original takes are in the private founder archive. Use the SHA-256 manifest at the archive root to check the extracted files.

- [runs.json](runs.json) records 26 attempts, 24 closed Ready intervals, 88 MP4 streams and per-master cost attribution. The two attempts without an interval cost zero. Missing stage data means the trial returned no measurement. A receipt without media is never a successful render.
- [fleet.json](fleet.json) compares board-level snapshots with pseudonymous device and miner identifiers. One independent rental ended during the campaign. The final five claims belong to a separate workload. Eligible miners retained their own units. Adaptive power changes were left in effect.
- [tests.json](tests.json) records the automated regressions, local browser workflows and checks on the delivered masters. The reference browser harness replays real logits. Actual ranking and the six generated shots came from the separate internal worker run.

## Offline verification

With PyAV and Pillow available, run the following from the repository root. Set REVIEW to the extracted archive directory and OUT to a separate new file. These steps require no scheduler, account, model cache, network, GPU claim or running customer workspace.

```sh
(cd "$REVIEW" && sha256sum --check SHA256SUMS.txt)
node web/e2e/phase297-screening.mjs "$REVIEW"
python3 scripts/phase297/review.py "$REVIEW" scripts/phase297/screening.json "$OUT"
```

The Chrome test checks 44 media panels, three-way playback, shared seek, resume, pause and horizontal fit at two viewport sizes. The gallery was also checked in three independent sessions. Every MP4 listed in a physical receipt was verified against its worker digest. Repackaging regenerates the four poster images from the masters and creates a new archive digest. The archive excludes weights, model executables, instance credentials and workspace databases.

The physical trial scripts are operator-only experiments. They do not register a model, expand an offer or enable customer jobs. The distributed recipe and repeat recipe in the source are unmeasured in this campaign. No further execution is implied by these instructions.
