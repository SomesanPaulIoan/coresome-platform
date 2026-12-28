# Coresome capabilities and rental rates

Public catalog snapshot at 2026-12-28T15:58:21Z. Each line represents one listed hardware choice. Availability can change. Rates are USD per hour for the entire configuration. The signed quote controls the final price and storage policy.

A dash means the feature does not apply or is unavailable. Frame counts describe native generation. Only rows marked for final-frame conditioning can extend a video. A new workspace always requires a separate deployment.

| Model | Application | GPU and location | USD/h | Mode | Native generation or limits | Output | Continuation | Audio |
|---|---|---|---:|---|---|---|---|---|
| Stable Diffusion 1.5 | ComfyUI — Image Generation | 1 × RTX 5080 · Năsăud | 0.27 | text to image, image to image, upscale | 256–1024 per side, step 64 | Still image | — | — |
| Stable Diffusion 1.5 | ComfyUI — Image Generation | 1 × RTX 4080 · Bistrița | 0.18 | text to image, image to image, upscale | 256–1024 per side, step 64 | Still image | — | — |
| Stable Diffusion 1.5 | ComfyUI — Image Generation | 1 × RTX 4080 SUPER · Bistrița | 0.20 | text to image, image to image, upscale | 256–1024 per side, step 64 | Still image | — | — |
| Stable Diffusion 1.5 | ComfyUI — Image Generation | 1 × RTX 5080 · Bistrița | 0.27 | text to image, image to image, upscale | 256–1024 per side, step 64 | Still image | — | — |
| Stable Diffusion 1.5 | ComfyUI — Image Generation | 1 × RTX 4090 · Bistrița | 0.35 | text to image, image to image, upscale | 256–1024 per side, step 64 | Still image | — | — |
| Stable Diffusion XL Base 1.0 | ComfyUI — Image Generation | 1 × RTX 5080 · Năsăud | 0.27 | text to image, image to image | 512–1536 per side, step 64 | Still image | — | — |
| Stable Diffusion XL Base 1.0 | ComfyUI — Image Generation | 1 × RTX 4080 · Bistrița | 0.18 | text to image, image to image | 512–1536 per side, step 64 | Still image | — | — |
| Stable Diffusion XL Base 1.0 | ComfyUI — Image Generation | 1 × RTX 4080 SUPER · Bistrița | 0.20 | text to image, image to image | 512–1536 per side, step 64 | Still image | — | — |
| Stable Diffusion XL Base 1.0 | ComfyUI — Image Generation | 1 × RTX 5080 · Bistrița | 0.27 | text to image, image to image | 512–1536 per side, step 64 | Still image | — | — |
| Stable Diffusion XL Base 1.0 | ComfyUI — Image Generation | 1 × RTX 4090 · Bistrița | 0.35 | text to image, image to image | 512–1536 per side, step 64 | Still image | — | — |
| FLUX.1 schnell | ComfyUI — Image Generation | — | — | Pending qualification | No deployable configuration or price | — | — | — |
| FLUX.2 Klein 4B FP8 | ComfyUI — Image Generation | 1 × RTX 4080 · Bistrița | 0.18 | text to image, image edit | 1024x1024, 1344x768, 768x1344 verified | Still image | — | — |
| FLUX.2 Klein 4B FP8 | ComfyUI — Image Generation | 1 × RTX 4080 SUPER · Bistrița | 0.20 | text to image, image edit | 1024x1024, 1344x768, 768x1344 verified | Still image | — | — |
| FLUX.2 Klein 4B FP8 | ComfyUI — Image Generation | 1 × RTX 5080 · Bistrița | 0.27 | text to image, image edit | 1024x1024, 1344x768, 768x1344 verified | Still image | — | — |
| Wan 2.1 T2V 1.3B | ComfyUI — Video Generation | 1 × RTX 5080 · Năsăud | 0.27 | Guided text to video | 240–832 × 240–480, step 16. 9/17/25/33 frames at 16 fps (0.5625–2.0625 s) | Guided video only | None | None |
| Wan 2.1 T2V 1.3B | ComfyUI — Video Generation | 1 × RTX 4080 · Bistrița | 0.18 | Guided text to video | 240–832 × 240–480, step 16. 9/17/25/33 frames at 16 fps (0.5625–2.0625 s) | Guided video only | None | None |
| Wan 2.1 T2V 1.3B | ComfyUI — Video Generation | 1 × RTX 4080 SUPER · Bistrița | 0.20 | Guided text to video | 240–832 × 240–480, step 16. 9/17/25/33 frames at 16 fps (0.5625–2.0625 s) | Guided video only | None | None |
| Wan 2.1 T2V 1.3B | ComfyUI — Video Generation | 1 × RTX 5080 · Bistrița | 0.27 | Guided text to video | 240–832 × 240–480, step 16. 9/17/25/33 frames at 16 fps (0.5625–2.0625 s) | Guided video only | None | None |
| Wan 2.1 T2V 1.3B | ComfyUI — Video Generation | 1 × RTX 4090 · Bistrița | 0.35 | Guided text to video | 240–832 × 240–480, step 16. 9/17/25/33 frames at 16 fps (0.5625–2.0625 s) | Guided video only | None | None |
| Wan 2.2 TI2V 5B | ComfyUI — Video Generation | 1 × RTX 4090 · Bistrița | 0.35 | Text or image · 24 fps | 832×480 · 49f (2.0417 s)<br>480×832 · 49f (2.0417 s), 81f (3.3750 s)<br>672×896 · 49f (2.0417 s) | Studio MP4¹ | One final frame | Studio audio² |
| Wan 2.2 T2V-A14B FP8 | ComfyUI — Video Generation | 4 × RTX 4090 · Bistrița | 1.40 | Text only · 16 fps | 832×480 · 49f (3.0625 s), 81f (5.0625 s), 121f (7.5625 s)<br>480×832 · 81f (5.0625 s)<br>384×672 · 161f (10.0625 s), 193f (12.0625 s)<br>288×512 · 241f (15.0625 s), 321f (20.0625 s)<br>1280×720 · 49f (3.0625 s) | Studio MP4¹ | No conditioning | Studio audio² |
| Wan 2.2 T2V-A14B FP8 | ComfyUI — Video Generation | 5 × RTX 5080 · Bistrița | 1.35 | Text only · 16 fps | 832×480 · 49f (3.0625 s), 81f (5.0625 s) | Studio MP4¹ | No conditioning | Studio audio² |
| Wan 2.2 T2V-A14B FP8 | ComfyUI — Video Generation | 6 × RTX 5080 · Bistrița | 1.62 | Text only · 16 fps | 832×480 · 49f (3.0625 s), 81f (5.0625 s) | Studio MP4¹ | No conditioning | Studio audio² |
| Wan 2.2 I2V-A14B FP8 | ComfyUI — Video Generation | 5 × RTX 5080 · Bistrița | 1.35 | Image required · 16 fps | 832×480 · 49f (3.0625 s)<br>480×832 · 49f (3.0625 s) | Studio MP4¹ | One final frame | Studio audio² |
| Qwen-Image-2512 FP8 | ComfyUI — Image Generation | 4 × RTX 5080 · Năsăud | 1.08 | text to image | 1024×1024 | Still image | — | — |
| Qwen 2.5 0.5B | Ollama | 1 × RTX 5080 · Năsăud | 0.27 | Playground chat | Runtime context applies | Text | History | — |
| Qwen 2.5 0.5B | Ollama | 1 × RTX 4080 · Bistrița | 0.18 | Playground chat | Runtime context applies | Text | History | — |
| Qwen 2.5 0.5B | Ollama | 1 × RTX 4080 SUPER · Bistrița | 0.20 | Playground chat | Runtime context applies | Text | History | — |
| Qwen 2.5 0.5B | Ollama | 1 × RTX 5080 · Bistrița | 0.27 | Playground chat | Runtime context applies | Text | History | — |
| Qwen 2.5 0.5B | Ollama | 1 × RTX 4090 · Bistrița | 0.35 | Playground chat | Runtime context applies | Text | History | — |
| Qwen 2.5 Coder 7B | Ollama | 1 × RTX 5080 · Bistrița | 0.27 | Playground chat | 4096 configured tokens | Text | History | — |
| Qwen3 8B | Ollama | 1 × RTX 4080 SUPER · Bistrița | 0.20 | Playground chat | 4096 configured tokens | Text | History | — |
| DeepSeek R1 Distill 7B | Ollama | 1 × RTX 5080 · Năsăud | 0.27 | Playground chat | 4096 configured tokens | Text | History | — |
| Mistral 7B | Ollama | 1 × RTX 5080 · Năsăud | 0.27 | Playground chat | 4096 configured tokens | Text | History | — |
| Qwen 2.5 0.5B Instruct | vLLM Inference | 1 × RTX 5080 · Năsăud | 0.27 | Private inference | Profile context applies | Text | Client context | — |
| Qwen 2.5 0.5B Instruct | vLLM Inference | 2 × RTX 4080 SUPER · Bistrița | 0.40 | Private inference | Profile context applies | Text | Client context | — |
| Qwen 2.5 0.5B Instruct | vLLM Inference | 2 × RTX 5080 · Năsăud | 0.54 | Private inference | Profile context applies | Text | Client context | — |
| Qwen 2.5 0.5B Instruct | vLLM Inference | 2 × RTX 5080 · Bistrița | 0.54 | Private inference | Profile context applies | Text | Client context | — |
| Qwen 2.5 0.5B Instruct | vLLM Inference | 2 × RTX 4090 · Bistrița | 0.70 | Private inference | Profile context applies | Text | Client context | — |
| Qwen 2.5 0.5B Instruct | vLLM Inference | 1 × RTX 4080 · Bistrița | 0.18 | Private inference | Profile context applies | Text | Client context | — |
| Qwen 2.5 0.5B Instruct | vLLM Inference | 1 × RTX 4080 SUPER · Bistrița | 0.20 | Private inference | Profile context applies | Text | Client context | — |
| Qwen 2.5 0.5B Instruct | vLLM Inference | 1 × RTX 5080 · Bistrița | 0.27 | Private inference | Profile context applies | Text | Client context | — |
| Qwen 2.5 0.5B Instruct | vLLM Inference | 1 × RTX 4090 · Bistrița | 0.35 | Private inference | Profile context applies | Text | Client context | — |
| Qwen 2.5 7B Instruct | vLLM Inference | 2 × RTX 4080 SUPER · Bistrița | 0.40 | Private inference | Tested tokens 2048 | Text | Client context | — |
| Qwen 2.5 Coder 7B | vLLM Inference | — | — | Pending qualification | No deployable configuration or price | — | — | — |
| DeepSeek R1 Distill Qwen 7B | vLLM Inference | 1 × RTX 4090 · Bistrița | 0.35 | Managed API³ | 2048 context · 1024 max output tokens | Text | Client context | — |
| Qwen 2.5 14B Instruct | vLLM Inference | — | — | Pending qualification | No deployable configuration or price | — | — | — |
| Qwen3 14B AWQ | vLLM Inference | 2 × RTX 4080 SUPER · Bistrița | 0.40 | Private inference DP2 | Tested tokens 2048/4096 | Text | Client context | — |
| Qwen3 14B AWQ | vLLM Inference | 2 × RTX 5080 · Bistrița | 0.54 | Private inference DP2 | Tested tokens 2048/4096 | Text | Client context | — |
| Qwen3 14B AWQ | vLLM Inference | 2 × RTX 5080 · Năsăud | 0.54 | Managed API³ TP2 | 2048 context · 1024 max output tokens | Text | Client context | — |
| Qwen3 14B AWQ | vLLM Inference | 3 × RTX 4080 SUPER · Bistrița | 0.60 | Private inference DP3 | Tested tokens 2048/4096 | Text | Client context | — |
| Qwen3 14B AWQ | vLLM Inference | 3 × RTX 5080 · Bistrița | 0.81 | Private inference DP3 | Tested tokens 2048/4096 | Text | Client context | — |
| Qwen3 14B AWQ | vLLM Inference | 3 × RTX 4090 · Bistrița | 1.05 | Private inference DP3 | Tested tokens 2048/4096 | Text | Client context | — |
| Qwen3 14B AWQ | vLLM Inference | 4 × RTX 5080 · Bistrița | 1.08 | Private inference DP4 | Tested tokens 2048/4096 | Text | Client context | — |
| Qwen3 14B AWQ | vLLM Inference | 5 × RTX 5080 · Bistrița | 1.35 | Private inference DP5 | Tested tokens 2048/4096 | Text | Client context | — |
| Qwen3 14B AWQ | vLLM Inference | 5 × RTX 5080 · Năsăud | 1.35 | Private inference DP5 | Tested tokens 2048/4096 | Text | Client context | — |
| Qwen3 14B AWQ | vLLM Inference | 6 × RTX 5080 · Bistrița | 1.62 | Private inference DP6 | Tested tokens 2048/4096 | Text | Client context | — |
| Qwen3 14B AWQ | vLLM Inference | 5 × RTX 4090 · Bistrița | 1.75 | Private inference DP5 | Tested tokens 2048/4096 | Text | Client context | — |
| Qwen3 14B AWQ | vLLM Inference | 1 × RTX 4080 · Bistrița | 0.18 | Private inference | Tested tokens 2048/4096 | Text | Client context | — |
| Qwen3 14B AWQ | vLLM Inference | 1 × RTX 4080 SUPER · Bistrița | 0.20 | Private inference | Tested tokens 2048/4096 | Text | Client context | — |
| Qwen3 14B AWQ | vLLM Inference | 1 × RTX 4090 · Bistrița | 0.35 | Private inference | Tested tokens 2048/4096 | Text | Client context | — |
| Qwen 2.5 32B Instruct | vLLM Inference | — | — | Pending qualification | No deployable configuration or price | — | — | — |
| Qwen3 32B AWQ | vLLM Inference | 2 × RTX 4080 SUPER · Bistrița | 0.40 | Managed API³ TP2 | 4096 context · 1024 max output tokens | Text | Client context | — |
| Qwen3 32B AWQ | vLLM Inference | 2 × RTX 4090 · Bistrița | 0.70 | Private inference TP2 | Profile context applies | Text | Client context | — |
| Qwen 2.5 72B Instruct | vLLM Inference | — | — | Pending qualification | No deployable configuration or price | — | — | — |
| Qwen 2.5 72B Instruct AWQ | vLLM Inference | 4 × RTX 4090 · Bistrița | 1.40 | Private inference PP4 | Profile context applies | Text | Client context | — |
| Qwen 2.5 72B Instruct AWQ | vLLM Inference | 4 × RTX 4090 · Bistrița | 1.40 | Managed API³ TP4 | 4096 context · 1024 max output tokens | Text | Client context | — |
| Mistral Small 3.2 24B | vLLM Inference | — | — | Pending qualification | No deployable configuration or price | — | — | — |
| Qwen3 Coder 30B A3B Instruct FP8 | vLLM Inference | 2 × RTX 4090 · Bistrița | 0.70 | Private inference TP2 | Profile context applies | Text | Client context | — |
| Whisper Large v3 | Audio & Transcription | 1 × RTX 5080 · Năsăud | 0.27 | Transcription | Speech with timestamps | TXT, SRT, VTT | — | Input audio |
| Whisper Large v3 | Audio & Transcription | 1 × RTX 4080 · Bistrița | 0.18 | Transcription | Speech with timestamps | TXT, SRT, VTT | — | Input audio |
| Whisper Large v3 | Audio & Transcription | 1 × RTX 4080 SUPER · Bistrița | 0.20 | Transcription | Speech with timestamps | TXT, SRT, VTT | — | Input audio |
| Whisper Large v3 | Audio & Transcription | 1 × RTX 5080 · Bistrița | 0.27 | Transcription | Speech with timestamps | TXT, SRT, VTT | — | Input audio |
| Whisper Large v3 | Audio & Transcription | 1 × RTX 4090 · Bistrița | 0.35 | Transcription | Speech with timestamps | TXT, SRT, VTT | — | Input audio |
| Qwen3 0.6B Fine-Tuning | PyTorch — Fine-Tuning | 1 × RTX 4080 SUPER · Bistrița | 0.20 | QLORA | Pinned base and adapter | Checkpoints, adapter | Resume | — |
| Qwen3 0.6B Fine-Tuning | PyTorch — Fine-Tuning | 1 × RTX 5080 · Năsăud | 0.27 | LORA | Pinned base and adapter | Checkpoints, adapter | Resume | — |
| Qwen3 0.6B Fine-Tuning | PyTorch — Fine-Tuning | 1 × RTX 5080 · Năsăud | 0.27 | LORA | Pinned base and adapter | Checkpoints, adapter | Resume | — |
| Qwen3 0.6B Fine-Tuning | PyTorch — Fine-Tuning | 1 × RTX 4080 SUPER · Bistrița | 0.20 | QLORA | Pinned base and adapter | Checkpoints, adapter | Resume | — |
| Qwen3 0.6B Notebook Fine-Tuning | JupyterLab — Fine-Tuning | 1 × RTX 5080 · Năsăud | 0.27 | LORA | Pinned base and adapter | Checkpoints, adapter | Resume | — |
| Qwen2.5 7B Instruct Fine-Tuning | PyTorch — Fine-Tuning | 1 × RTX 4080 SUPER · Bistrița | 0.20 | QLORA | Pinned base and adapter | Checkpoints, adapter | Resume | — |
| Qwen3 4B Instruct 2507 Fine-Tuning | PyTorch — Fine-Tuning | 1 × RTX 5080 · Năsăud | 0.27 | LORA | Pinned base and adapter | Checkpoints, adapter | Resume | — |

¹ Studio MP4 can retain project dimensions or use a delivery preset. A 16:9 export from 832×480 crops to 832×468. HD 1280×720 is native only on the indicated 49-frame profile. Other larger deliveries use scaling. 1080p and 4K are upscaled. 4K requires 16:9 or 9:16, up to 30 seconds and 30 fps. 60 fps is interpolation for eligible 480p-class clips up to 180 frames each, 30 seconds total and 720p output. Choosing a different export rate never generates additional native action.

² Studio audio is optional. Mix background sound and narration, choose a licensed German, English, Spanish, French or Romanian voice, and export captions as SRT or VTT. A native Wan take has no generated soundtrack.

³ [Managed API](INSTANCE_INFERENCE_API.md) requires an explicitly enabled Founding Beta account and a matching new deployment. Private model servers and Ollama Playground do not grant an external API key. DP and TP identify data and tensor parallelism. Fine-tuning requires a compatible dataset and base model.
