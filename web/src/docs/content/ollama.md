# Ollama inference

The Ollama application runs a local language-model service inside an isolated GPU workload. The guided browser workspace exposes reviewed, pre-cached models; the service itself listens only on loopback inside the instance.

## Objective

Choose a qualified model in the guided Ollama workspace, generate a response while verifying GPU use, and optionally call the loopback API from the terminal.

## Prerequisites

- An approved account and a READY Ollama-compatible instance.
- One qualified GPU configuration from the live app catalog.
- No personal SSH key for the guided browser workflow.

## Recommended configuration

One RTX 4080, RTX 4080 SUPER, RTX 4090 or RTX 5080 is sufficient for the reviewed small and medium model profiles listed for Ollama. The quote shows included CPU, RAM and local encrypted SSD.

Shared model blobs are mounted read-only and are not copied into your workspace quota. Customer-generated prompts, outputs, scripts and any manually downloaded files under `/workspace` do count against the quota. Check that the included workspace can hold the data you need to retain.

The guided catalog is authoritative. Current examples include Qwen 2.5 0.5B, Qwen3 8B, Qwen 2.5 Coder 7B, DeepSeek R1 Distill 7B and Mistral 7B where the host and model qualification match. A model that appears in a general Ollama library is not automatically qualified or pre-cached by Coresome.

## Supported GPU requirements

Deploy Ollama from the application catalog and choose only the compatible configurations shown for your GPU. The service reports whether the model is on GPU with `ollama ps` when viewed from the instance terminal; do not infer acceleration from a response speed alone.

## Step-by-step instructions

### 1. Deploy and open the guided workspace

Open **Apps**, select **LLM Inference** and choose the Ollama model you want to run. Compare its qualified GPU configurations, review the signed quote and deploy. When the instance reaches **READY**, open its guided Ollama workspace. The workspace uses that rental.

### 2. Select a reviewed model

The model cards show the exact model name, license and cache state. Choose a reviewed model such as `qwen2.5:0.5b` for a quick smoke test. The guided interface verifies the cached artifact and reports its measured load timing and token rate.

### 3. Generate a response

Enter a short prompt and select **Generate response**. Streaming-capable deployments show text as it arrives and report engine token usage and timing when available. Use **Response settings** for system instructions, temperature, top-p and seed when the controls appear. **Stop response** ends the current stream. **Regenerate** sends the last prompt again. Review any generated code before running it.

### Manage conversations

The controls depend on the installed runtime. If you see a **Conversation** menu, select **New conversation** to keep the current thread and start another. **Rename** and **Delete conversation** apply only to the selection. Names must be unique for that model. You can keep up to 24 conversations per model within the shared history size limit. Only recent turns fit into the prompt sent to the model.

If you see **Clear conversation**, that runtime stores a single conversation per model. Save any text you want to keep before clearing it. Earlier workspaces keep their original runtime. Creating another instance incurs its own rental and leaves the original workspace in place.

After a reload, choose the same installed model. If the workspace reports a conflicting edit, reload before sending another prompt. If it reports a save error, copy the response before closing the page and check available workspace storage. Loading a cold model can take time. A measured Qwen 2.5 0.5B trial on one RTX 5080 took about 108 seconds to first text. READY time includes model loading.

### 4. Inspect from Web Terminal

Open **Web Terminal** and run:

~~~bash
ollama list
ollama ps
curl -fsS http://127.0.0.1:11434/api/tags
~~~

`ollama ps` should report the loaded model and GPU percentage. The API is bound to `127.0.0.1:11434` inside this instance; it is not a public endpoint and cannot be used from another customer's container.

### 5. Call the loopback generate API

~~~bash
curl -fsS http://127.0.0.1:11434/api/generate \
  -H 'Content-Type: application/json' \
  -d '{
    "model": "qwen2.5:0.5b",
    "prompt": "Write a two-sentence greeting.",
    "stream": false
  }'
~~~

The response contains a `response` field and timing fields reported by Ollama. If you use an interactive terminal, you can also run `ollama run qwen2.5:0.5b` and type a prompt.

## Expected output

The guided page returns a coherent short response, `ollama ps` shows the model loaded on GPU and the loopback API returns JSON. Model load time depends on whether the model is cold or warm.

## Troubleshooting

- **Model not listed:** use the model dropdown shown in the guided workspace; do not assume a larger model is qualified on the selected 16 GB GPU.
- **Connection refused:** wait for READY and check `ollama ps`; the workspace may still be starting.
- **Slow first response:** cold loads can take tens of seconds; measured load time is reported separately from generation.
- **Out of memory:** select a smaller reviewed model or a higher-memory qualified GPU configuration.

## Cleanup

Stop the instance after your experiments to release the GPU and stop compute billing. Use **Terminate** only after downloading any files you need from `/workspace`. Closing the Ollama tab does not stop the instance.

## Cost considerations

The GPU-hour rate applies while the instance is billable, including time spent reading prompts or leaving the browser idle. A model being cached does not add a GPU reservation; the instance does. Review the current quote and [credits and pricing](/docs/credits-and-pricing) before long-running sessions.
