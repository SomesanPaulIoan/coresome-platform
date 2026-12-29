# Studio video enhancement candidate review

Reviewed 29 December 2026. These are engineering candidates. No commercial profile, image or public claim is approved by this review. A service license does not certify training-data rights, output rights, suitability for a particular customer or codec patent coverage.

## Checkpoints used for private evaluation

| Artifact | Author revision | Verified bytes | SHA-256 |
| --- | --- | ---: | --- |
| [4xNomosUni_span_multijpg.safetensors](https://huggingface.co/Phips/4xNomosUni_span_multijpg/tree/eb7c9845fb088203dcc9b5d94735c2a5f6b6213a) | eb7c9845fb088203dcc9b5d94735c2a5f6b6213a | 4,492,232 | 3bedff643a1ba51b12e0174ebca62649a930ae3e7b0868be9706d8659d4d32a2 |
| [RIFEv4.26_0921.zip](https://huggingface.co/hzwer/RIFE/tree/01fdc7e97404120c243c3ea7b427046e5dc7643e) | 01fdc7e97404120c243c3ea7b427046e5dc7643e | 22,869,906 | 1fa9b9cda3d9b8c3e301359e2595960902f97bf926c08598b0e9957a3f3f760e |

The author repositories' LFS metadata matched both downloaded files and full local cache validation. The two manifests in [candidates](../models/candidates/) do not enroll a cache or grant a rental. Production requires read-only mounts, exact identifiers, SHA-256 and sizes checked on the actual bytes used. The runtime reads the single named RIFE checkpoint in memory with PyTorch restricted weights-only loading. It never unpacks archive paths, imports archive modules, installs a plugin or calls the network. The weights and the zip are excluded from Git. Recheck the runtime build and checkpoint loader against current advisories before promotion.

* **Philip Hofmann (Phips), 4xNomosUni_span_multijpg**, [model card](https://huggingface.co/Phips/4xNomosUni_span_multijpg/blob/eb7c9845fb088203dcc9b5d94735c2a5f6b6213a/README.md), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The card specifies the weights' license. Commercial use, adaptation and redistribution are permitted with attribution, link and changes indicated. Retain the author, model name, source and license in the catalog and any distributed copies. No endorsement is implied. The card identifies NomosUni and a prior SPAN checkpoint. The underlying data rights were not independently cleared. The [SPAN architecture](https://github.com/hongyuanyu/SPAN/tree/c77a5917759f09e66fbc7124220c5afc5ee221e5) has an [Apache 2.0 notice](licenses/SPAN-Apache-2.0.txt). Our implementation folds the trained branches in FP32, evaluates cropped overlapping tiles and omits training code. Learned scaling is exactly 4×. The compositor separately fits the result to the requested aperture, including 3328 × 1872 to 3840 × 2160 for the Ridge shots. This model has no temporal memory.
* **hzwer, Practical-RIFE 4.26**, [project and model license statement](https://github.com/hzwer/Practical-RIFE/blob/0ad9b77d61b63121219e605f0c00649ad05aeab0/README.md), [MIT notice](licenses/Practical-RIFE-MIT.txt). The upstream statement includes model downloads. Retain the copyright and license in any distributed copies or substantial portions. Commercial hosted inference is permitted under those terms. The author archive provides the 4.26 reproduction reference. The author also recommends 4.25, which has not been compared on this fleet. The inference implementation replaces training modules with a functional five-scale network, estimates bidirectional flow and visibility at the requested time and uses FP32 warp coordinates. No recursive midpoint approximation is required.

## Deferred alternatives

* [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN/blob/master/docs/model_zoo.md) includes lightweight general x4v3 and larger general models. BSD-3-Clause code alone did not settle the [open question on SaaS and weights](https://github.com/xinntao/Real-ESRGAN/issues/1016). No commercial grant was inferred.
* [RealBasicVSR](https://github.com/ckkelvinchan/RealBasicVSR) offers temporal propagation and cleaning. State, buffering, upstream checkpoint rights and the MMEditing runtime need separate review. No validated bounded CUDA deployment here.
* [Google FILM](https://github.com/google-research/frame-interpolation/blob/main/models/film_net/interpolator.py) documents the limitation of midpoint-trained models. Adding TensorFlow and recursive synthesis for non-dyadic ratios did not justify adoption without measured evidence. [GMFSS](https://github.com/98mxr/GMFSS_Fortuna) also needs a component-by-component flow, fusion and weight review. Neither was run.
* No independent restoration model, strength control, face recreation, deblocking or temporal deflicker is qualified. SPAN's JPEG-degradation training is insufficient to advertise those functions. HEVC is excluded pending codec rights and playback review.

## Dependency and distribution boundary

Use the existing signed workspace libraries. The CPU lab used a separate private environment. No fleet package or lockfile changed. [PyTorch](https://github.com/pytorch/pytorch/blob/main/LICENSE) includes BSD-style terms and bundled third-party notices. [Safetensors](https://github.com/huggingface/safetensors/blob/main/LICENSE) uses Apache 2.0, [NumPy](https://github.com/numpy/numpy/blob/main/LICENSE.txt) uses BSD terms, [Pillow](https://github.com/python-pillow/Pillow/blob/main/LICENSE) uses HPND-style terms and [PyAV](https://github.com/PyAV-Org/PyAV/blob/master/LICENSE.txt) uses BSD terms. Retain the applicable notices on redistribution. [FFmpeg](https://ffmpeg.org/legal.html) licensing depends on build options. The existing libx264-enabled path needs GPL or applicable commercial terms reviewed on the exact build, along with H.264 and AAC patent obligations. No codec or CUDA binaries are repackaged here. Before commercial activation reconcile the actual image SBOM, CUDA and driver terms, codec build, attribution delivery and upstream data review. No claim of independent legal clearance is made.

## Additional controlled comparisons

Philip Hofmann's [4× SPAN pretrains](https://huggingface.co/Phips/4xSPAN_pretrains/blob/e831aeca4b8baa5de427616c74c3f562a420c8cf/README.md) identify both weights as [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The same author credit, source, license and modification notice apply. The card identifies NomosUni as training data. No independent dataset clearance is implied. Both were used unmodified with the local FP32 inference implementation. The author safetensors files match LFS sizes and SHA-256 at revision `e831aeca4b8baa5de427616c74c3f562a420c8cf`.

| CPU experiment only | Bytes | SHA-256 |
| --- | ---: | --- |
| 4xpix_span_pretrain.safetensors | 8,965,812 | 5b654da0254c5e28196de2c660460a5b167d48aa5289e47345e209f6f8a8333c |
| 4xmssim_span_pretrain.safetensors | 8,965,812 | e0468355ee34977c73394d3068a98703aa9601e51f2ded6569f371b17d64fe68 |

An initial experiment reused the NomosUni input normalization and returned grossly inaccurate samples. Inspection of the tensors and the [reference implementation](https://github.com/neosr-project/neosr/blob/master/neosr/archs/span_arch.py) identified the explicit `no_norm` marker on both pretrains. The corrected test requires that marker and uses the original 0–1 pixels. Neither pretrain is enrolled for runtime use. The [corrected results](evidence/phase27/texture.json) do not justify substituting one into the release. No third-party training package was installed.
