import type { Deployment } from "./types";
const TEMPLATE_LABELS: Record<string, string> = {
  "ubuntu-cuda": "Ubuntu + CUDA",
  "pytorch-cuda": "PyTorch + CUDA",
  "comfyui-image": "Image Studio",
  "comfyui-video": "Video generation",
  "pytorch-finetune": "Training Studio",
  "jupyter-finetune": "Notebook fine-tuning",
  "audio-transcribe": "Transcription",
  ollama: "Playground",
  jupyterlab: "JupyterLab",
  "vllm-cuda": "vLLM Inference",
};


export function workloadName(instance: Deployment) {
  const app = instance.workspace?.application?.name || TEMPLATE_LABELS[instance.template_id] || "Compute environment";
  const model = instance.selected_model?.name;
  return model && !app.includes(model) ? app + " — " + model : app;
}
