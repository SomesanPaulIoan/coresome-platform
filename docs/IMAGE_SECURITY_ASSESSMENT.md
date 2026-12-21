# Image Security Assessment

Date: 2026-12-21 UTC

This assessment covers every customer-deployable Coresome runtime image. It
does not cover the pinned Pearl mining image (`pearlfortune/pearl-miner:v2.3.7`),
which was not modified, or unrelated educational services.

## Outcome

All nine active customer images were cleanly rebuilt from pinned inputs, scanned
for HIGH/CRITICAL vulnerabilities and secrets, assessed by the checked-in
content policy, given SPDX SBOMs, pushed to the private registry by immutable
manifest digest, signed with Cosign, and attested with their SBOMs. Every image
then passed real workload requalification across the four physical rigs.

All nine final images passed the vulnerability publication gate with **zero blocked findings**; explicit Trivy secret scans of all nine final images also found **zero secrets**.
All remaining raw HIGH/CRITICAL records are the same unfixed kernel UAPI
development-package assessment described below. No blanket severity
suppression, path exclusion, or `--ignore-unfixed` option was used.

## Baseline finding audit

The Phase 5.3 baseline inspection of every active customer image found:

- `linux-libc-dev 6.8.0-155.155` in every image;
- 638 raw HIGH/CRITICAL records (595 HIGH, 43 CRITICAL; 586 in scans made
  before the last Trivy database refresh), all mapped to that single package;
- zero fixable HIGH/CRITICAL records (`FixedVersion` absent on all 638);
- zero HIGH/CRITICAL findings in Python, CUDA or application packages;
- zero detected secrets.

The checked-in `tools/image_vulnerability_policy.py` independently inspected
the installed package inside each exact image and verified:

- 1,043 files, all under `/usr/include/` or `/usr/share/doc/linux-libc-dev/`;
- no ELF file, executable file, kernel image, kernel module, or symlink;
- no package file outside header/documentation paths.

The package therefore contains C ABI headers only; it has no runtime
implementation to which the kernel advisories apply. The policy records this
as `assessed-not-affected` with `component_not_present`; it is a
package-specific, evidence-backed assessment rather than suppression.

## Base-image and dependency audit

- The official `nvidia/cuda:12.8.1-devel-ubuntu24.04` tag resolves to manifest
  list digest `sha256:520292dbb4f755fd360766059e62956e9379485d9e073bbd2f6e3c20c270ed66`,
  the same pinned digest already used by Coresome. No newer exact-CUDA 12.8.1
  manifest exists to adopt without changing the CUDA toolchain generation.
- The vLLM upstream image digest was preserved; its rebuilt layer updates the
  Ubuntu repository state and keeps the reviewed vLLM/PyTorch/CUDA versions.
- No Python dependency had a HIGH/CRITICAL finding. Dependencies whose versions
  are part of the qualified runtime (PyTorch `2.10.0+cu128`, vLLM `0.33.0`,
  Transformers, PEFT/TRL, ComfyUI, faster-whisper and CUDA/NCCL libraries) were
  kept at their qualified versions rather than changed without a security need.
- A direct comparison of every rebuilt image against the prior qualified image
  shows **zero OS package-version differences and zero Python package-version
  differences**. The rebuild therefore produced fresh immutable images from
  current repositories without silently changing runtime behavior.

Evidence: `docs/evidence/phase5_final/image-remediation-baseline.json` and
`docs/evidence/phase5_final/image-remediation-package-delta.json`.

## Rebuilt image artifacts

| Template | Immutable registry reference |
|---|---|
| Ubuntu + CUDA | `100.106.202.56:9500/phase5s/cuda-ubuntu@sha256:221446466acb3e403bc0b08b102a93840cb2880b57d91f81035141e340927c17` |
| PyTorch + CUDA | `100.106.202.56:9500/phase5s/pytorch-cuda@sha256:4e13bfe7565ab1b6190e16b5fe152071e4b96f86b2c5f6aba8e0fef6124bc0dd` |
| JupyterLab | `100.106.202.56:9500/phase5s/jupyterlab@sha256:641da03cbe1460880e85bc963139743cfa94b2b84515a7cc3fb83a0f58bf4802` |
| vLLM | `100.106.202.56:9500/phase5s/vllm-cuda@sha256:07895a895ce19d1124ac276b1ca2c0a3067da4fb4827b022811767feac0b8cdc` |
| ComfyUI | `100.106.202.56:9500/phase5s/comfyui@sha256:04254f31e0b112fee70657a7d6c61667b112685893370ec7a1bda71454c2dfde` |
| Ollama | `100.106.202.56:9500/phase5s/ollama@sha256:d1c83847cc5a1a53ae616cb6cc1d106d590bdc9a30376780eab2132afcaf17bf` |
| Audio transcription | `100.106.202.56:9500/phase5s/audio@sha256:a36bab6341eed47f2c31bfe69c139721941f28c35b468ce6558cffb35b4e43e3` |
| PyTorch fine-tuning | `100.106.202.56:9500/phase5s/pytorch-cuda-finetune@sha256:a355091411dacb45f1ada84689be0fdd9efb97f852199c1e194d5b696ac70040` |
| Jupyter fine-tuning | `100.106.202.56:9500/phase5s/jupyterlab-finetune@sha256:6501a755c30c85f00f85129ac9eb3e9fb73cda4329a0ca9e14825aa2e178be7f` |

Every reference above has a verified Cosign signature over the immutable
manifest digest and a signed SPDX JSON SBOM attestation. Rig 1/2 use the
container-image-store manifest ID; Rig 3/4 use the recorded overlay2 config ID.
The exact per-rig IDs are in
`docs/evidence/phase5_final/customer-image-manifest.json`.

Publication evidence, raw finding counts, SBOM hashes and policy dispositions are in
`docs/evidence/phase5_final/image-remediation-publications.json`; explicit final-image
secret scan results are in `docs/evidence/phase5_final/image-secret-scans.json`.

## Real workload requalification

The final requalification matrix executed **57 real workload cases** through
the real scheduler and exact CDI UUID allocations. All 57 passed:

- Ubuntu/CUDA, PyTorch and JupyterLab on RTX 4080, RTX 4080 SUPER, RTX 4090 and
  both RTX 5080 hosts, including same-NUMA multi-GPU NCCL;
- four-GPU allocations on Rig 1 and Rig 2, including the required Rig 2 case
  where the fifth independent miner container remained uninterrupted;
- vLLM single-GPU, TP2 on Rig 1/3/4, TP2 and PP4 on Rig 2, and a two-replica
  data-parallel run;
- ComfyUI SDXL on every GPU family plus the Wan text-to-video workflow;
- Ollama GPU inference on every GPU family, Whisper audio transcription on
  every GPU family, PyTorch LoRA/QLoRA training and the JupyterLab fine-tuning
  notebook.

Each case verified exact GPU visibility, CUDA/application execution, termination
cleanup, preservation of unrelated miner container IDs and 320 W limits. After
the matrix: zero active instances, zero GPU claims, zero orphaned local claims
and 20/20 GPUs back in independent mining containers.

Evidence: `docs/evidence/phase5_final/requalification/full-summary.json` and the
per-case JSON files in that directory.

## Residual risk and limits

- The 638 header-only `linux-libc-dev` records remain in the raw scan output
  and are never reported as zero. They are documented as not applicable only
  because the content inspection proves no executable/kernel implementation is
  present; if a future package version contains a runnable artifact or a fixable
  advisory, the publication gate blocks the image.
- The host kernel, NVIDIA driver and rootful Docker daemon remain outside the
  customer image and inside the Coresome shared-kernel trust boundary. Image
  hardening does not turn Docker into a virtual machine or eliminate that
  residual risk.
- The independent external security review and owner residual-risk acceptance
  remain separate launch gates.
