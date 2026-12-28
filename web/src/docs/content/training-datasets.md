# Preparing fine-tuning datasets

Choose one objective and collect examples of the intended behavior. For an instruction dataset, keep each instruction and its matching answer together. Use only material you are authorized to train on and store.

## Format the examples

An instruction JSONL file places one JSON object on each line. If your task supplies a document or passage, add it as the optional `input` field.

~~~json
{"instruction":"Classify the alert.","input":"A new checkpoint was written.","output":"training_status"}
{"instruction":"Summarize the note in one sentence.","input":"The exercise ended and the adapter was exported.","output":"The exercise finished and produced an adapter."}
~~~

A chat record uses a `messages` array with alternating user and assistant messages. You can start with one system message. End with the response the adapter should learn.

~~~json
{"messages":[{"role":"system","content":"Answer using one line."},{"role":"user","content":"What file stores the adapter weights?"},{"role":"assistant","content":"adapter_model.safetensors"}]}
~~~

For CSV, include a header row and quote text that contains commas or line breaks. When available, use the column mapping controls to name the instruction and response columns.

## Validate and split

In [AI Fine-Tuning](/apps/training), choose **Qwen3 0.6B Fine-Tuning** and review the qualified GPU options. Where the configuration includes Training Studio, use **Open Training Studio** when the instance is ready. Select your local JSONL, JSON or CSV file, choose **Validate dataset**, then review the preview and correct invalid records. The validator deduplicates normalized records before applying the seeded split. A holdout split helps reveal whether the model learned the task or memorized examples.

The guided profile supplies the adapter method for its GPU. The RTX 4080 SUPER profile uses QLoRA with 4-bit NF4 weights. The RTX 5080 profile uses LoRA. Start with short sequences and a small adapter, and choose a checkpoint interval you can afford to repeat. The instance’s normal GPU-hour rate applies.

The upload meter counts transferred bytes. Validation follows the upload. Check the preview and token limits before starting. If you change a dataset or configuration, validate again. The run selector lets you return to a saved run and check its reported steps, loss, checkpoints and downloadable artifacts. Status updates reconnect automatically after a temporary network interruption.

## Review and reuse outputs

The training view shows completed steps and observed loss. **Checkpoint and stop** requests a save after a training step. **Resume from checkpoint** uses the same workspace and data. For an interrupted run, keep the original step target or increase it. After completion, choose a new total above the last checkpoint. A 40-step run needs at least 41 steps to continue. At the 200-step limit, start a new run. A new dataset, tokenizer choice or adapter configuration belongs in a separate run.

Download the safetensors weights and adapter configuration together. Keep the recorded base-model revision with them. Load the adapter in a compatible runtime and compare it with the base on identical held-out prompts. Look at outputs and task-specific errors alongside loss. See [fine-tuning with LoRA and QLoRA](/docs/fine-tuning) for the developer workflow.

Before stopping an instance, wait for the saved checkpoint to appear and download any adapter files you need. After starting again, reopen the same run and confirm its dataset and completed step before resuming. Terminating the instance deletes its workspace. Refer to your rental terms for storage charges while stopped.
