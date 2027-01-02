# Creator Studio hardware parity review

2 January 2027 UTC · Internal qualification only

**Keep the current commercial contracts unchanged.** Two RTX 5080s are the first candidate for the Blackwell package. A third card remains a fallback pending full end-to-end trials. No evidence currently warrants enabling either footprint or the two-4090 equivalent. Existing deployments, prices, eligibility, contracts and the approved Masterpiece footage are unchanged.

## Read the evidence

- [Review targets](evidence/phase30/parity-targets.csv) contain 23 proposed combinations of model, source type, hardware, native canvas, preset and duration. All remain pending. The 77-picture trials require a 1920 × 1088 source, four lines cropped at each edge, and 75 native time intervals at 15 fps for 150 displayed frames at 30 fps. A picture used as context or interpolation guard does not extend the public duration.
- [Prior observations](evidence/phase30/parity-observations.csv) contain 20 compact trials, six individual jobs from the two older browser rotations and 36 complete short HD controls. Each has a source and media hash. Blank timing cells mean unmeasured. Peaks are per GPU in MiB in observation order. Session peaks include all phases and variants in the same process. Individual run peaks are available for the compact trials. Session READY time and cold time repeat for context. **Never add those columns down the sheet.** Cold to first weights includes fetching and preparation. The first expert alone does not include subsequent expert loading. Denoising, decode and encoding exclude model acquisition and CPU interpolation. Active seconds are not complete customer waiting time.
- Rebuild or check from the repository root with `python -m scripts.phase30parity.matrix --check`. The table reads closed experiments only. Technical controls stay separate from the [review of the five-second originals](PHASE_30_HD_REVIEW.md), [precision comparisons](PHASE_30_PRECISION.md) and [operating ledger](evidence/phase30/qualification-ledger.json). The archived three-card text study was on Rig 4. It does not qualify Rig 3.
- [Model provenance](PHASE_30_MODELS.md) and the [pinned weight register](evidence/phase30/weights.json) cover other investigated families and dependencies. The [legacy registry](../coresome/creator_capabilities.py) includes the old Wan 2.1 text engine. [VACE and Bernini-R](PHASE_30_REGRESSION.md) are editing trials. No one of these is a new tier entitlement. The A14B conversion used in the research workers starts from original publisher weights. Earlier FP8 browser runs use different checkpoints. Treat these paths separately.

## Proposed common libraries

| Edition | Developer target on every candidate | Candidate devices |
|---|---|---|
| Essential | Wan 2.2 TI2V-5B, text and image, landscape and portrait, 49 frames at 24 fps | One 4080 SUPER or one 5080 |
| Pro | TI2V-5B in landscape, T2V-A14B for text, I2V-A14B for images, LongCat-Video 13.6B for image-conditioned Masterpiece | Two 4090s and one reviewed Blackwell size, initially two 5080s |

The 16 GiB trials support a useful common starting point at 832 × 480 and 480 × 832. The 4080 SUPER had the lower measured cost per matched landscape run. The separate 5080 extension to 81 pictures is outside this common baseline. Do not copy it to the 4080 SUPER. The latter's visible shoreline error persisted after retesting. The [previous production browser test](CREATOR_STUDIO_HARDWARE_BENCHMARKS.md) exercised both A14B engines and TI2V in existing larger Pro rentals. That test omitted LongCat.

Short dense BF16 LongCat took a mean 1,004.98 s for the two 4090 seeds and 1,281.30 s for the two 5080 seeds. The LongCat Dual layout on a pair assigns each full guidance branch its own device, keeps the first 24 or 12 layers resident respectively and stages the remaining weights from host memory. Each branch still executes all 48 layers. The 16-step trials change the algorithm and process independent candidates. Their timing must not be used as evidence for dense Masterpiece. See [Dual transport evidence](LONGCAT_DUAL_VIDEO.md).

The two-5080 I2V FP8 replay reproduced both short three-card outputs. The measured first-seed denoising times were 2,152.67 s and about 2,208 s respectively. The 32 GiB machine has two separate memory ceilings. Reference encoding approached 15 GiB on a single board even on the short control. The longer candidate tiles this operation and preserves the pixel grid. Conditioning and visible consequences require a separate check. Wan uses successive high and low noise experts and contiguous layer partitions with CPU staging. A third board cannot provide an equal split of 40 attention heads or 32 LongCat heads.

## Release and switching boundaries

The private [review function](../coresome/creator_parity.py) takes preverified, server-side evidence. An upstream verifier must attest the host, device topology, driver, runtime, pins, delivery and review. It cannot grant an entitlement, sign a deployment, read browser claims or change a price. The operator must explicitly accept quality, rights, operational recovery and security for an exact configuration. Failure of any required model withholds the entire new configuration. Edition definitions are shared between the two GPU families. The existing public catalog remains the only deployed authority.

The [rotation experiment](../scripts/phase30parity/launch.py) uses a single scheduler allocation with four sequential workers. LongCat Dual BF16, Wan T2V FP8, the same LongCat Dual BF16 and Wan I2V FP8 each process 33 native pictures including context. This yields 32 LongCat or 33 Wan decoded pictures. Both retain a real right-hand guard for a two-second screening. The first and third take use identical code, image, prompt, negative prompt, seed and 50 steps. The text engine has no reference image. Child processes own CUDA contexts. Every transition checks device identity, temperature, return of used memory to the initial reading plus at most 64 MiB per device and each accumulated project asset hash. A failure prevents subsequent workers from loading. Only validated publisher bytes can be reused inside the same encrypted workspace. Closure uses the existing internal scheduler and verifies the unaffected miners.

The trial uses a private, signed video runtime. Its template's base cache identifier is not the name of the actual inference model. Read the worker's pinned checkpoint and executed branch records. The private file project does not establish editor persistence, cold restart, UI selection or commercial readiness. A complete test of these in an authorized candidate browser workspace, a separate preset change on the same renderer, sustained creative review, repeated loads and coverage of all four Pro models remain release requirements.

## Founder review of the archived footage

[Archive integrity and browser checks](evidence/phase30/parity-archive.json) cover the approved take at both frame rates and twelve synchronized anonymous comparisons across two seeds. Download the private archive, extract it, then open `index.html`. The selectors are a read-only review of the proposal. The measurements table intentionally does not import studies from a different host, even one with the same GPU model and count.

```sh
scp paul-ioan-somesan-rig-ai-2@100.106.202.56:/mnt/data/phase30/Parity/Review-01.zip ~/Downloads/
```

With the operator's signed history on disk, `PARITY_HISTORY=/mnt/data python -m unittest discover -s tests -p 'test_phase30_parity*.py'` also checks the two prior dense controls, the switched experts and deliberate changes to overlap and guidance. The first 4090 trajectory overlapped branch spans for 948.47 s out of 1,011.79 s. The first 5080 trajectory overlapped for 1,255.71 s out of 1,281.56 s. These are execution spans, including waits. They do not measure simultaneous Tensor Core occupancy.

## Queue handoff and project recovery

The editor queue can now accept initial, per-UUID memory readings from its trusted constructor. They are local to the queue lifetime. The application does not provide this input in the deployed product. Under this check each process must return to the original board readings plus at most 64 MiB before a new process starts. Reordering the same boards is safe. Missing, extra or duplicated UUIDs, invalid counters and residual allocations prevent a handoff. A failed or cancelled wait leaves the previous renderer recorded. Consecutive jobs on the same persistent TI2V engine can still reuse it. With no supplied baseline the existing resident-worker release path is unchanged.

[Four-file recovery check](evidence/phase30/parity-project-import.json) used existing 1920 × 1080, 30 fps clips from independent studies. The editor imported all four, retained the project image, reopened its database and restored its editable archive to fresh project and media identifiers. All four **editor** media hashes and the positions and durations survived the round trip. Import normalized the sources, changing all four incoming file hashes. Preserve the native files separately. The test supplied synthetic idle counters and a test-only archive receipt in temporary directories. It never provisioned a workspace or generated a shot.

The CPU suite passed 124 Phase 30 tests, 20 Dual tests and 63 additional studio, delivery, video and retiming tests with physical history fixtures available. The [replay command](../scripts/phase30parity/project.py) can use either archived footage or a separate verified rotation room. No commercial app, image, price, host policy or model entitlement was deployed.
