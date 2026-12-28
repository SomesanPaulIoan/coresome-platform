# vLLM inference

Before running a terminal command, check the instance page. If you have **API Access**, the managed engine starts on your instance. Use the [instance key and streaming examples](/docs/api-authentication) to connect over HTTPS. Starting a second copy can exhaust GPU memory.

The steps below are for a private terminal server. It binds to loopback with authentication. Run the client inside the same instance and keep the runtime port private.

## Objective

Start a qualified Qwen model on loopback, wait for vLLM health, send an OpenAI-compatible chat request and measure the basic behavior of your allocated configuration.

## Prerequisites

- An approved account and a READY vLLM instance.
- A model-first configuration selected from the live catalog.
- Enough encrypted workspace for logs and any custom artifacts; approved shared weights are mounted read-only and do not consume your SSD quota.
- A browser terminal or SSH session inside the instance.

## Recommended configuration

Choose your model in [LLM Inference](/apps/llm) and compare the qualified locations and GPU packages. Expand **Hardware details** for the measured placement and context limit. **Review deployment** quotes the package you selected.

Examples of qualified patterns include Qwen3 14B AWQ on one GPU or with tensor parallelism on two same-NUMA RTX 5080s, Qwen3 32B AWQ with tensor parallelism on two RTX 4090 or two same-NUMA RTX 4080 SUPER GPUs, and Qwen 2.5 72B AWQ with tensor or pipeline parallelism on four RTX 4090 GPUs. The live [model catalog](/docs/model-catalog) shows the exact runtime and current capacity for each setup.

## Supported GPU requirements

Only deploy a model on a GPU/count combination shown in the catalog. The RTX 5080 hosts require same-NUMA placement for qualified vLLM tensor and pipeline configurations; independent data-parallel replicas are a separate pattern and must not be described as one model split across all GPUs.

Approved models are mounted from the read-only shared cache. Do not edit those files or copy them into `/workspace` unless your own workflow specifically needs a private copy.

## Step-by-step instructions

### 1. Inspect the runtime and cache

~~~bash
python3 -c 'import torch, vllm; print(torch.__version__); print(vllm.__version__)'
ls -lh /opt/coresome/models
nvidia-smi --query-gpu=name,memory.total --format=csv,noheader
~~~

The exact path and model directory appear on the deployment page. The example uses Qwen3 14B AWQ with two independent GPU replicas and a 2,048-token context. Select a configuration that lists those settings before following the example.

### 2. Create a local API key

Generate a random key in a mode-600 workspace file:

~~~bash
umask 077
python3 -c 'import secrets; print(secrets.token_urlsafe(32))' > /workspace/.vllm-api-key
~~~

Keep this key in the local workspace file. Run the example client in Web Terminal or through your authorized SSH session. The OpenAI-compatible endpoints use the instance's loopback interface.

### 3. Start vLLM on loopback

Run the model, precision, context and parallelism shown by the accepted configuration. To start two Qwen3 14B AWQ replicas in one instance, run the following in Web Terminal or SSH.

~~~bash
nohup vllm serve /opt/coresome/models/qwen3-14b-awq \
  --served-model-name qwen3-14b-awq \
  --host 127.0.0.1 --port 8000 \
  --api-key "$(cat /workspace/.vllm-api-key)" \
  --dtype float16 --max-model-len 2048 --max-num-seqs 8 \
  --data-parallel-size 2 --data-parallel-size-local 2 \
  > /workspace/vllm.log 2>&1 &
echo $! > /workspace/vllm.pid
~~~

Use `--tensor-parallel-size N` or `--pipeline-parallel-size N` only for a configuration that explicitly lists that mode. For a tested independent-replica configuration, use `--data-parallel-size N --data-parallel-size-local N` with that GPU count and the tested model and context. Each replica needs enough memory for a complete copy of the model. The extra GPUs serve concurrent requests.

### 4. Wait for health and inspect the model list

~~~bash
for attempt in $(seq 1 120); do
  if curl -fsS http://127.0.0.1:8000/health >/dev/null; then
    echo ready
    break
  fi
  sleep 2
done

curl -fsS -H "Authorization: Bearer $(cat /workspace/.vllm-api-key)" \
  http://127.0.0.1:8000/v1/models
~~~

Large models can take several minutes to load even when weights are pre-downloaded. Check `/workspace/vllm.log` if the loop expires. A successful response lists `qwen3-14b-awq`.

### 5. Send an OpenAI-compatible request

~~~bash
curl -fsS http://127.0.0.1:8000/v1/chat/completions \
  -H "Authorization: Bearer $(cat /workspace/.vllm-api-key)" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "qwen3-14b-awq",
    "messages": [{"role":"user","content":"Explain tensor parallelism in one sentence."}],
    "max_tokens": 64,
    "temperature": 0.2
  }'
~~~

The response follows the OpenAI chat-completions shape and includes generated content, finish reason and usage counts when supplied by vLLM. Use the documented model name from `/v1/models`, not a guessed name.

Run the same request from Python inside the instance. The local key stays in the filesystem and goes into the authorization header.

~~~python
import json
from pathlib import Path
from urllib.request import Request, urlopen

key = Path("/workspace/.vllm-api-key").read_text().strip()
request = Request(
    "http://127.0.0.1:8000/v1/chat/completions",
    data=json.dumps({
        "model": "qwen3-14b-awq",
        "messages": [{"role": "user", "content": "Explain tensor parallelism in one sentence."}],
        "max_tokens": 64,
        "temperature": 0.2,
    }).encode(),
    headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
)
with urlopen(request, timeout=60) as response:
    result = json.load(response)
print(result["choices"][0]["message"]["content"])
~~~

## Expected output

The health loop prints `ready`, `/v1/models` identifies the qualified model, and the chat request returns a non-empty assistant message. Startup time and tokens per second vary with GPU type, model, context, quantization and concurrency; they are not a service guarantee.

## Troubleshooting

- **Model path not found:** verify that the deployed model configuration is the approved one and inspect `/opt/coresome/models`.
- **Out of memory:** reduce `--max-model-len` or `--max-num-seqs` within the model's supported limits, or select a catalog configuration with more VRAM.
- **Health never becomes ready:** read the end of `/workspace/vllm.log` and confirm the model cache is mounted read-only.
- **Authorization error:** put `Authorization: Bearer ...` in the request header and keep the key file out of logs.
- **Multi-GPU failure:** verify the exact parallelism option, GPU count and same-NUMA qualification from the deployment page. Do not add an unqualified cross-NUMA mode.

## Cleanup

Stop your client and server processes before releasing the instance:

~~~bash
kill "$(cat /workspace/vllm.pid)" 2>/dev/null || true
rm -f /workspace/.vllm-api-key /workspace/vllm.pid
~~~

Keep `/workspace/vllm.log` only if you need diagnostics. Then Stop to retain files or Terminate to destroy the workspace. GPU billing ends at confirmed Stop. Your accepted quote specifies the retained storage terms.

## Cost considerations

Compute billing begins when the instance reaches READY. GPU time used by an on-demand model load or an idle server after READY counts toward usage. Stop the instance when you finish the inference session. [Credits and hourly pricing](/docs/credits-and-pricing) · [Benchmark methodology](/docs/benchmark-methodology)
