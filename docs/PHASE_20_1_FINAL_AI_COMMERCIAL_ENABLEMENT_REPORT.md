# Phase 20.1 · Final AI commercial enablement

## Rezumat executiv

Coresome Founding Beta oferă acum două configurații ComfyUI verificate pe hardware. FLUX.2 Klein 4B FP8 rulează pe un RTX 5080 la 0,27 USD/oră, iar Wan 2.2 TI2V 5B rulează pe un RTX 4090 la 0,35 USD/oră. Ambele oferte includ CPU, RAM și SSD local. Cotațiile din producție sunt semnate și arată cost zero în starea Stopped.

Am generat imagini cu FLUX.2 și am decodat integral cele 49 de cadre ale clipului Wan. Ambele aplicații au păstrat fișierele după Stop și Start. Agentul pentru cache a fost actualizat pe toate cele patru servere. La final, toate cele 20 de GPU-uri minau și aveau share-uri acceptate în sesiunile curente. Rezidența integrală a greutăților în VRAM și acceptanța în producție cu sesiuni autentificate rămân deschise.

## Commercial release

Production started at `phase20-benchmarks-3026545` and moved to `phase20-1-creative-36ca9d0`. The two entries were already recorded as workload-qualified. The generic runtimes applied an eight-vCPU floor on Rig 3 or a 24 GiB host RAM floor on Rig 2. The model catalog had neither exact configuration available. The release binds a separately scanned and signed runtime to each exact model configuration. The ordinary ComfyUI templates retain their own hardware qualifications and published image identities.

| Live configuration | Included compute | Quoted SSD at rollout | GPU rate | Measured scope |
| --- | --- | ---: | ---: | --- |
| FLUX.2 Klein 4B FP8 | 1 × RTX 5080, 7 vCPU, 16 GiB RAM | 190 GiB | $0.27/h | Rig 3, 16 GB per GPU |
| Wan 2.2 TI2V 5B | 1 × RTX 4090, 8 vCPU, 20 GiB RAM | 149 GiB | $0.35/h | Rig 2, 24 GB per GPU |

The SSD figure is calculated from free capacity and commitments when the quote is issued. The workload probe used 190 GiB for FLUX.2 and 148 GiB for Wan, with zero copied model bytes in either workspace. Compute rates still start at READY. No funding, paid order, invoice or adjustment was created for these tests.

The catalog, compatibility matrix, configuration endpoint, wizard, signed quote and deployment revalidation use the same scoped runtime. The accepted quote binds the exact GPU, image, model cache revision and resources. The scheduler still reserves the GPU, CPU, memory, SSD and port. A rejected or changed qualification requires a new quote. Customer deployments retain the accepted contract for Start. The configuration endpoint also handles the included-resource pricing engine's absent SSD surcharge component.

[Encrypted backup and restore](evidence/phase20-1/backup.json) · [Deployment and live signed quotes](evidence/phase20-1/deployment.json) · [Catalog before](evidence/phase20-1/catalog-before.json) · [Catalog after the fleet update](evidence/phase20-1/catalog-after.json) · [Wizard regression](evidence/phase20-1/deployment-browser-fixture.json)

## Physical image and video results

Both probes verified GPU UUID and cgroup limits, read-only shared weights, successful generation and zero OOM kills. Host-local package checks verified all three artifacts for each model against the pinned SHA-256 values.

| Workload | Qualified default | First generation | Same-process repeat | Peak device memory | Peak container memory |
| --- | --- | ---: | ---: | ---: | ---: |
| FLUX.2 text-to-image | 1024 × 1024, 4 steps | 6.02 s | 2.51 s | 14,836 MiB | 2.12 GiB |
| Wan 2.2 text-to-video | 832 × 480, 49 frames, 20 steps | 31.06 s | 29.06 s | 23,164 MiB | 2.54 GiB |

FLUX.2 also generated a 1344 × 768 image in 3.51 s at eight steps, a 768 × 1344 image in 4.52 s at 12 steps and a 1024 × 1024 image edit in 4.52 s at four steps. Wan generated an image-to-video clip at 832 × 480 and 49 frames in 23.04 s with 16 steps. An independent PyAV process decoded all 49 VP9 frames of the attached text-to-video WebM. During the original two canaries, unrelated miners retained their container IDs. Cleanup verified 20 GPUs mining, 20 accepted-share reporters, 320 W power limits, zero new Xid, zero orphan claims and two closed usage intervals.

Provisioning to READY took 97.7 s for FLUX.2 and 96.7 s for Wan. Each first-generation run used a new application process with the files already present on SSD. The repeat used the same dimensions and steps with another seed. The time series does not isolate weight initialization or prove cold operating-system page cache. Peak device memory is NVIDIA sampling and peak container memory is the cgroup high-water mark. The previous remediated Wan run measured 16.02 GiB of cgroup memory, so the 20 GiB validated limit remains the commercial requirement.

ComfyUI logged GPU loading and CPU offload destinations for the text encoder and VAE. The actual bytes transferred for weights or activations and disk offload were not quantified. The scope does not claim whole-pipeline GPU residency or multi-GPU inference.

[FLUX.2 run](evidence/phase20-1/rig3-flux.json) · [Generated image preview](evidence/phase20-1/flux.jpg) · [Wan run](evidence/phase20-1/rig2-wan.json) · [Generated WebM](evidence/phase20-1/wan.webm) · [Independent decode](evidence/phase20-1/video-decode.json) · [Fleet cleanup](evidence/phase20-1/cleanup.json)

## Checkpoint licensing and runtime

- FLUX.2 diffusion revision `5b4408e59397a4a37ccb46afe426d8ed86379441`. The BF16 Qwen text encoder and FP32 VAE use the Comfy repack at `5b3abca5c0dc1ecd4eaf3340868d09063fc1c965`. On-disk tensor headers confirmed FP8 and BF16 diffusion tensors, BF16 encoder tensors and FP32 VAE weights. [Black Forest Labs checkpoint](https://huggingface.co/black-forest-labs/FLUX.2-klein-4b-fp8/tree/5b4408e59397a4a37ccb46afe426d8ed86379441) · [Comfy components](https://huggingface.co/Comfy-Org/Flux-2-Klein-4B/tree/5b3abca5c0dc1ecd4eaf3340868d09063fc1c965) · [Tensor headers](evidence/phase20-1/flux-storage-precision.json)
- Wan 2.2 TI2V 5B Comfy repack at `5df3a4a3ed0628002308022198249dbbbd045d09`. Tensor headers confirmed FP16 diffusion and VAE weights and a mixed-precision text encoder with FP8 tensors. [Wan upstream Apache license](https://github.com/Wan-Video/Wan2.2/blob/main/LICENSE.txt) · [Pinned repack](https://huggingface.co/Comfy-Org/Wan_2.2_ComfyUI_Repackaged/tree/5df3a4a3ed0628002308022198249dbbbd045d09) · [Tensor headers](evidence/phase20-1/wan-storage-precision.json)
- These exact public artifacts are Apache-2.0 licensed. Commercial hosting and redistribution are permitted under its terms. Retain the applicable license, notices and attribution if redistributing the artifacts. The scope excludes other FLUX.2 tiers and gated weights. [Artifact and license manifest](evidence/phase20-1/model-licensing.json) · [Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0)
- ComfyUI revision `3345662d7ab15b79fad722a618152b8d3d4dc7a7`, PyTorch 2.10.0 and CUDA 12.8. The registry manifest on both rigs is `sha256:d4bd50c5e0caaee46e736fbee1cdc55d5a6f246654bb958f8ed20bdccaff8488`. Rig 2 resolves the same local ID. Rig 3 resolves `sha256:ae219d61034c5c35b328a6a801dc923356b4412c7920ee31ff675aa17d09998d`. The admission requires both identities, Cosign signature and signed SPDX SBOM. The fresh scan counted 369 raw HIGH/CRITICAL `linux-libc-dev` advisories. The checked-in file-content rule verified the header-only package was outside the affected runtime surface. The image had zero remaining policy blockers and zero detected secrets. The SPDX scan had zero HIGH/CRITICAL findings. Legacy signed images still carry the separate package findings recorded by Phase 20. Those digests require their own rebuild, scan and hardware requalification before replacement. [Creative image verification](evidence/phase20-1/creative-image-security.json) · [Legacy image inventory and remediation status](evidence/phase20/runtime-image-review.json)

## Cache acceptance

Host-local artifacts are mounted read-only and occupy no customer workspace bytes. A new complete checksum verification read 12,451,817,860 bytes on Rig 3 and 18,144,966,705 bytes on Rig 2 in 8.81 s and 13.03 s respectively. The verified revision directories and files were root-owned and non-writable. Observed free space exceeded the 20% reserve on both cache filesystems.

A 112 MiB disposable ext4 loop image in a private mount namespace applied pressure during a synthetic download. The cache paused with 22,212,608 bytes free against a 21,167,309-byte reserve. It resumed at byte 2,097,152, verified SHA-256, refused eviction of a referenced artifact, and counted retained bytes toward the budget. A separate disposable filesystem test downloaded the exact public Ollama Qwen2.5 0.5B artifact set. The 397,823,196-byte cold transfer took 62.57 s and verified the checksum. Warm ready lookup took 5.33 ms. It stayed above the reserve and evicted the fixture only after its reference was released. One initial attempt encountered a transient upstream DNS error. A bounded retry succeeded. These cache timings measure the transfer and lookup, not model initialization.

Agent `0.4.16` was delivered over the existing authenticated agent channel and accepted using the release SHA-256. Rig 2 was the idle canary. Its five miners retained their container identities through the update. After the canary, a physical Wan deployment used the exact 149 GiB live quote package. Stop released compute and kept the encrypted workspace. Start preserved the SSH host identity, restored the guided application and returned the same SHA-256 for both generated videos. Only after that test passed did the other rigs receive the same release, one at a time. Each agent reported intact cache revisions, unchanged mining containers and power settings, filesystem capacity above the reserve, and a fresh heartbeat. The previous agent release remains available on each host.

On the updated Rig 3 agent, FLUX.2 also passed Stop and Start using the exact 190 GiB package. All four generated image files retained their SHA-256 values, the application returned healthy with the assigned model ready, and the original SSH host identity matched after reconnect.

Automatic downloads remain disabled on all four hosts. Normal operation uses read-only approved artifacts. Run write operations only in a controlled maintenance window with scheduling fenced on the target host, no in-flight allocations, persisted workspaces protected, and room for the entire artifact set above the reserve. Wait for the operation to finish and verify integrity and live capacity before restoring scheduling. This prevents a host-side cache import from racing a reservation waiting to be attached. Administration already exposes per-host identities, disk and budget usage, progress, integrity and the cache controls.

[FLUX.2 host cache](evidence/phase20-1/cache-rig3.json) · [Wan host cache](evidence/phase20-1/cache-rig2.json) · [Disk-pressure check](evidence/phase20-1/cache-filesystem.json) · [Real public download](evidence/phase20-1/cache-public-download.json)

[Rig 2 canary](evidence/phase20-1/agent-rig2.json) · [Wan Stop/Start](evidence/phase20-1/lifecycle-rig2-wan.json) · [FLUX.2 Stop/Start](evidence/phase20-1/post-agent-rig3-flux.json) · [Lifecycle cleanup](evidence/phase20-1/lifecycle-cleanup.json) · [Rig 3](evidence/phase20-1/agent-rig3.json) · [Rig 4](evidence/phase20-1/agent-rig4.json) · [Rig 1](evidence/phase20-1/agent-rig1.json)

## Multi-GPU and application boundaries

Qwen 2.5 72B AWQ retains its recommended four-RTX 4090 commercial configuration and its two qualified four-GPU inference strategies. The published five-GPU pipeline is an internal qualification. Four GPUs delivered 20.99 tokens/s versus 18.83 on five at the matched context and sampling settings. The 16,153-token prompt remained a separate four-GPU internal test with a 16,384-token configured context. The commercial profile exposes a 4,096-token context.

The post-update four-GPU pipeline used the commercial context limit and exact signed vLLM image. The test completed a 3,855-token prompt, rejected an unauthenticated API request with HTTP 401 and measured 113 ms to first token, 22.30 output tokens/s on one request and 168.40 aggregate output tokens/s on eight requests. The server took 88.09 s to become ready. Peak device and container memory were 19,726 MiB and 9.69 GiB. The fifth miner retained its container identity. The test used 32 vCPU, 80 GiB RAM and the then-current 596 GiB included workspace. [Post-update Qwen probe](evidence/phase20-1/post-agent-rig2-pp4-4k.json) · [Final GPU cleanup](evidence/phase20-1/post-agent-cleanup.json)

Final cleanup closed all three usage intervals from the two post-update probes and released their storage. All 20 GPUs returned to mining and reported accepted shares in their current miners. Power limits remained at 320 W. There were zero new Xid events, orphan claims and open test intervals. The commercial release and both protected sites passed the final production checks. [Final production snapshot](evidence/phase20-1/production-final.json)

The guided creative profiles use a single allocation and a single CUDA device per process. They provide no reviewed multi-GPU placement or communication plan. Upstream Wan's 5B multi-GPU benchmark uses CPU offload and CPU T5, with a different communication/runtime stack. Diffusers documents component placement and context parallelism for other pipelines. Current FLUX.2 Klein and Qwen-Image upstream transformer definitions both have 24 attention heads, so equal five-way head tensor parallelism does not divide these definitions. Four and six dividing the head count is only one prerequisite. No validated multi-GPU creative image digest or decoded output is available for the 4/5 RTX 4090 or 5/6 RTX 5080 combinations. A topological rule or aggregate VRAM figure cannot qualify them.

[Qwen long-context run](evidence/phase20/rig2-pp4-16k.json) · [Coresome benchmarks](https://coresome.eu/docs/compute-benchmarks) · [Wan distributed methodology](https://github.com/Wan-Video/Wan2.2/blob/main/README.md) · [Diffusers device placement](https://huggingface.co/docs/diffusers/optimization/device_map) · [FLUX.2 transformer configuration](https://huggingface.co/black-forest-labs/FLUX.2-klein-4B/raw/main/transformer/config.json) · [Qwen-Image transformer configuration](https://huggingface.co/Qwen/Qwen-Image/raw/main/transformer/config.json)

## Product and validation

- Production browser matrix covered 13 routes at 375, 390, 768, 1024, 1440 and 1920 pixels in light and dark themes. All 156 cases passed. The benchmark page passed 12 additional theme and width combinations. The production theme switch passed its keyboard and reload test. The accessibility runner used browser instrumentation while keeping the production CSP in place. All 56 public-route axe checks reported zero violations for the configured rules. These results cover the checked screens and rules.
- Isolated browser fixtures covered exact model handoff when the parent template was unavailable, three-step deployment, naming, event-stream readiness and reconnection, invitation use and registration, promotional balance visibility, billing profiles and checkout states, legal operations, administrative navigation and beta feedback. The existing founder interface already records redeemed invitations, verified customers, first Ready, repeat use, metered GPU hours, payment records, promotional consumption, failures and support feedback from operational data.
- The production initial JavaScript entry stayed at 294,288 bytes uncompressed. TypeScript, commercial and workspace production builds, Go tests and vet, the 559-test Python and PostgreSQL suite, package and secret checks, documentation and the legal package passed. The additive PostgreSQL rollout was exercised separately through upgrade, staging retry, activation and rollback.
- An approved production test account and a legitimate fresh administrator MFA session were unavailable. Remaining browser acceptance includes invitation delivery and verification mail, the customer upload and gateway reconnect through the production browser, account ownership on production records, original invoice PDF retrieval and reconciliation from an actual approved test instance. No authentication or MFA settings were changed.
- Public tutorials now describe the tested ComfyUI settings and exact model entry points, persistence and pricing. [FLUX.2 workflow](https://coresome.eu/docs/comfyui) · [Wan 2.2 workflow](https://coresome.eu/docs/video-generation) · [Live model catalog](https://coresome.eu/docs/model-catalog)

[Public browser records](evidence/phase20-1/public-browser.json) · [Accessibility records](evidence/phase20-1/accessibility-production.json) · [Screenshots](evidence/phase20-1/screenshots/) · [Theme retest](evidence/phase20-1/theme-production.json) · [Guest authorization checks](evidence/phase20-1/guest-auth-boundaries.json) · [Validation summary](evidence/phase20-1/validation-summary.json)

## Release classification

1. **Implemented, qualified and live.** The exact FLUX.2 and Wan 2.2 profiles, the read-only verified model weights on their qualified hosts, the cache agent on all four rigs, the signed-quote and wizard flow, and updated guides and benchmarks.
2. **Awaiting an external prerequisite.** Authenticated production browser acceptance needs an approved test identity and an administrator session with fresh MFA. Unrestricted public launch still requires the separate security review and the existing isolation and sanitization gates.
3. **Unsupported in this release.** Fully GPU-resident creative pipelines and multi-GPU creative configurations have no measured qualifying output in the signed runtime. The five-GPU Qwen pipeline remains internal. Legacy image CVEs need per-image remediation and requalification. Automatic cache downloads remain disabled while shared-disk write admission lacks a scheduler-coordinated reservation.

For the remaining production browser check, use one authorized beta test identity and one administrator session with fresh MFA. Run the existing invitation, workspace, invoice and feedback journeys against preapproved fixtures and reconcile the test allocation. For unattended cache imports, add a scheduler-coordinated reservation and test it against a competing workspace allocation before enabling automatic downloads. For legacy images, rebuild and requalify each affected runtime against the existing image policy before changing an active digest.

[Evidence directory](evidence/phase20-1/)
