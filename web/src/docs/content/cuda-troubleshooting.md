# CUDA and GPU troubleshooting

CUDA problems usually fall into one of four groups: the instance is not ready, a process cannot see the allocated device, the model exceeds memory or a software package does not match the qualified runtime. Work from the outside in before changing packages.

## GPU unavailable or no device visible

**Symptoms:** `torch.cuda.is_available()` is false, `nvidia-smi` reports no devices or a CUDA call reports no compatible driver.

**Likely causes:** the instance is not READY, the terminal is on the wrong host or an unsupported command changed `CUDA_VISIBLE_DEVICES`, or an unqualified image was installed.

**Safe diagnostics:**

~~~bash
pwd
nvidia-smi
nvidia-smi --query-gpu=name,memory.total --format=csv,noheader
python3 -c 'import torch; print(torch.__version__, torch.cuda.is_available(), torch.cuda.device_count())'
~~~

The expected device count matches the accepted reservation. Do not set `CUDA_VISIBLE_DEVICES` to a host index such as `0` or `1` guessed from `nvidia-smi` outside the container. The scheduler's CDI allocation already defines the visible devices.

**Resolution:** reconnect to the instance from its dashboard page and use the provided template. Save work, restart or redeploy only if the state indicates failure.

## CUDA out of memory

**Symptoms:** `torch.OutOfMemoryError`, a model server exits during load or `nvidia-smi` shows the process using most of VRAM.

**Likely causes:** batch size or sequence length is too large, multiple workers each load a model, a previous process still holds memory, or the selected configuration requires more VRAM than the catalog recommends.

**Safe diagnostics:**

~~~bash
nvidia-smi
nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv
ps -ef | grep -E 'python|vllm|ollama' | grep -v grep
~~~

Stop client processes, reduce batch size or context length, clear references to large tensors and let Python garbage collection run. For training, try gradient accumulation instead of a larger micro-batch, activation checkpointing or QLoRA. For inference, reduce concurrent requests, max sequence length or choose a model configuration with less memory use.

Do not reboot a rig or use a GPU reset command. Stop the affected instance and choose a qualified configuration with sufficient VRAM if the model cannot fit.

## PyTorch or package compatibility

**Symptoms:** an import fails, a CUDA op reports an unsupported architecture, `pip check` fails or a wheel expects a different CUDA runtime.

**Likely causes:** an added package replaced a system package, a user wheel was built for a different Python/CUDA combination or a compiled extension is unqualified.

Create an isolated project environment under `/workspace` with `coresome-new-env`, then run `python -m pip check`. Prefer a package version documented for the image's Python and CUDA. Never use `sudo` or overwrite libraries under `/usr/local/lib` to fix a dependency. Keep the original environment available so you can switch back.

## Model loading fails

**Symptoms:** a model download is incomplete, a model card cannot be read, a licence gate blocks access or the server reports an unrecognized architecture.

Check the live model catalog for the exact revision and runtime. A shared-cache model path is read-only; copy or export customer-owned data to `/workspace` when required. Confirm the token, if any, belongs to your account and is never printed in logs. A model that is not listed as compatible with the selected template is not a qualified Coresome configuration, even if its download completes.

## Multi-GPU or NCCL failure

**Symptoms:** a distributed process hangs, reports an NCCL timeout, or fails with a peer-access/segmentation error.

Verify that the deployment's GPU count, host and topology appear in the qualified model configuration. On RTX 5080 hosts, use same-NUMA configurations only. Check that `torch.cuda.device_count()` equals the number of ranks and that every rank calls the same rendezvous endpoint. Do not run a process count that exceeds the allocated GPUs or infer that data-parallel replicas are a distributed shard.

If the job fails after a package change, switch back to the qualified image or environment before retrying. Capture the last 40 lines of the error and whether the browser terminal still shows the allocated GPUs.

## Slow startup or slow generation

A cold model load, kernel compilation, first JIT use or CPU bottleneck can dominate a short request. Check the runtime's log, reported load time and `nvidia-smi` process list. Lowering a batch or context size may reduce memory but not necessarily time. Do not compare a cold result with a warm result as if they were the same measurement.

## Safe escalation

Contact `support@coresome.eu` when CUDA remains unavailable on a READY instance, the exact qualified configuration fails repeatedly or a deployment error is reproducible. Include the instance ID, template/model name, GPU model, UTC time, exact error, `nvidia-smi` summary and whether the steps worked before. Never include private keys, provider tokens or customer data in the report; redact paths and identifiers.
