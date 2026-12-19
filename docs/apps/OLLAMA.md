# Ollama Local Inference Quickstart

The Ollama application provides local language-model inference in a browser
workspace on a dedicated Coresome GPU. It does not call a paid external AI
API.

## Deploy

1. Open **Apps** and select **Ollama**.
2. Choose a qualified live RTX 4080, RTX 4080 SUPER, RTX 4090 or RTX 5080
   configuration. One GPU is required; no SSH key is required.
3. The included package is 8 vCPU, RAM equal to nominal VRAM and 20 GiB
   encrypted local SSD. The qualified model is small; increase SSD only if
   you intend to keep additional manually managed models.
4. Review the simulated quote and deploy.

## Run inference

1. Open **Open Ollama**, select **Qwen 2.5 0.5B**, and click **Download
   model**. The card reports actual transferred bytes and SHA-256 completion.
2. Enter a message and click **Generate response**. The result area reports
   output tokens, measured tokens per second and model-load time.
3. Inside **Web Terminal**, the same loopback service is available with
   commands such as `ollama list`, `ollama ps` and `ollama run`.
   The API listens on `127.0.0.1:11434` inside the container only; it is
   never published on a rig or the public Internet.

Example inside Web Terminal:

```bash
curl http://127.0.0.1:11434/api/generate \
  -H 'Content-Type: application/json' \
  -d '{"model":"qwen2.5:0.5b","prompt":"Hello","stream":false}'
```

## Qualification and limits

The signed Ollama v0.40.24 image and Qwen 2.5 0.5B were tested on all five
host/GPU scopes. Each test confirmed the model on disk, `100% GPU` in
`ollama ps`, a real generated response and cleanup. First-request model load
took roughly 39–43 seconds in the tested environment; warm/cold timing is
reported by the application rather than inferred from model size.

Only the reviewed Qwen model appears in the guided catalog. A customer may
manage other models manually in the isolated terminal, but those downloads
consume the same encrypted SSD quota and are not represented as qualified
catalog options. Ollama is MIT-licensed; Qwen 2.5 0.5B is released under
Apache-2.0 according to the Qwen model-family distribution notes.

Open WebUI is not enabled in Phase 3B because its upstream proxy requirements
require a dedicated root hostname, which would change the reviewed browser
origin and cookie boundary. The Ollama browser workspace remains available
through the authenticated Coresome gateway.
