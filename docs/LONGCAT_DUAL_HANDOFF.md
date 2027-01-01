# LongCat Dual handoff to the Video Studio campaign

1 January 2027 UTC. Work stopped at the owner's request. This branch is independent of the Image Studio worktree. Base commit c66f265. The only paths to review are scripts/dual, tests/test_dual_inference.py and this handoff with the [sanitized probe receipt](evidence/longcat-dual/preflight.json). No changes to the existing runner, signed runtime, weights, Masterpiece inputs, catalog, prices or production deployment. No automated follow-up or live reservation is left by this study.

## Completed run

One scheduler reservation on Rig 1, two RTX 4080 SUPER, 34.585 READY seconds. No peer access in either direction. Both boards peaked at 4417 MiB, 62 and 63 °C. Guard stayed clear. Two unrelated miner container identities and power settings remained unchanged. Release acknowledged, storage released, exactly one usage interval closed, zero remaining claims, all four Rig 1 boards mining. The independent profile jobs on Rigs 2, 3 and 4 retained their host fences. The stop request arrived as the result was being returned. The normal controller teardown completed successfully.

This was a synthetic SDPA component probe. No checkpoint, denoising step, clip or visual qualification was run here. The geometry is 40,800 positions, 32 heads of 128, BF16, with 8,160 clean queries restricted to the clean prefix. Timings are warm medians. A separate PyTorch profiler trace computes overlap from the intersection of merged physical kernel intervals on the CUPTI timeline. The denominator spans the earliest to latest GPU activity including copies. Host synchronization may overlap useful device work. Unattributed gaps are not necessarily synchronization stalls.

| Work | Median ms | Simultaneous kernel time | Result |
| --- | ---: | ---: | --- |
| Two independent attention calls serially | 439.363 | 0% | Baseline |
| Same two calls concurrently | 221.191 | 99.34% | Exact outputs |
| Replay of both via CUDA graphs | 221.343 | 99.18% | Exact outputs |
| One call partitioned by heads and tokens | 219.902 | 51.24% | Exact output, includes staged exchange |
| One call partitioned by queries, exchange full K and V halves | 239.265 | 38.28% | Exact output, includes staged exchange |
| Two BF16 projections | 1.014 | 56.43% | Component only |
| Two E4M3 scaled projections including activation packing | 1.342 | 18.08% | Numerical difference, see receipt |

Count two partitioned passes when comparing with the paired CFG rows. The [publisher Ulysses wrapper](https://github.com/meituan-longcat/LongCat-Video/blob/58eb336edc5c8c63389838727e40b8c18434e54e/longcat_video/context_parallel/ulysses_wrapper.py) uses distributed all-to-all. This prototype models the same data layout with two host-staged lanes. The K/V exchange here materializes the complete set and does not implement an online ring reduction. No tensor-core throughput claim follows from dtype or the kernel name. See [PyTorch profiler](https://docs.pytorch.org/docs/2.10/profiler.html) for trace semantics.

## Unrun code for review

- launch.py, micro.py and timeline.py implement the measured attention harness. The separate wan-attention shape has not run. The same scheduler, signed image, exact GPU verification, mining transition checks and temperature guard are inherited. Keep the rig-specific lock and the one-controller rule. Check with the active Video operator before dispatch. No automatic replay.
- compose.py builds a separate private guided experiment from the pinned phase30 opening under /mnt/data/phase30. resident.py keeps a BF16 prefix on each GPU, sensitive projections in FP32, and one shared pinned CPU tail. Two device buffers per stream are reused only after a consumption event. A separate copy stream prefetches the next layer. guidance.py runs both guidance branches concurrently and compares first-step hashes with the same schedule in serial order. Host stream spans and CUDA copy waits are distinct from kernel overlap.
- The guided program only passed source assembly and Python compilation. Treat it as experimental. Check memory locking and cgroup headroom before materializing the CPU tail, validate actual checkpoint dtypes, watch staged traffic, confirm both towers use identical starting weights and compare with the original serial control, not just this branch's serial execution. Check failure behavior on host pressure. Do not expand privileges. The 77-frame path currently measures a single step. The two complete 17-frame paths use 50 steps and 16 post-anchor frames at 15 fps. There is no 5-second qualification or 30 fps interpolation result.
- Recheck the intended rig, scheduler policy, count and local source checksums before a new trial. Validate the existing phase30 tooling in an isolated environment with av, cv2 and numpy. Run python3 -m unittest discover -s tests -p test_dual_inference.py. The operator-only entry point is python3 -m scripts.dual.launch with rig, mode and a new private destination. It explicitly requires attended internal qualification. No production service imports these files.
- Keep the branch separate until independent review. Rollback is to leave the trial uncalled. The active Video Studio worktree was never edited.
