import { parseTimestamp } from "./datetime";
import type { LifecycleEventPayload } from "./hooks";
import type { Deployment } from "./types";
import type { WorkspaceTool } from "./workspace";

const TEMPLATE_LABELS: Record<string, string> = {
  "ubuntu-cuda": "Ubuntu + CUDA",
  "pytorch-cuda": "PyTorch + CUDA",
  "comfyui-image": "ComfyUI",
  "comfyui-video": "ComfyUI",
  "pytorch-finetune": "Training Studio",
  "jupyter-finetune": "Notebook fine-tuning",
  "audio-transcribe": "Transcription",
  ollama: "Playground",
  jupyterlab: "JupyterLab",
  "vllm-cuda": "vLLM Inference",
};

export function workloadName(instance: Deployment) {
  if (instance.application_product) return instance.application_product.name;
  const app = instance.workspace?.application?.name || TEMPLATE_LABELS[instance.template_id] || "Compute environment";
  const model = instance.selected_model?.name;
  return model && !app.includes(model) ? app + " — " + model : app;
}

export function launchLabel(instance: Deployment) {
  return instance.application_product?.action_label || instance.workspace?.application?.action_label || "Open application";
}

export function canOpen(instance: Deployment, tool: WorkspaceTool) {
  const workspace = instance.workspace;
  if (!workspace?.available || !workspace.supported_tools[tool] || !workspace.tools[tool]) return false;
  if (instance.status === "STOPPED") return tool === "files" && workspace.files_without_compute !== false;
  return instance.status === "READY" && (tool !== "application" || workspace.application?.available === true);
}

const messages: Record<string, string> = {
  REQUESTING: "Reserving resources",
  PROVISIONING: "Preparing workspace",
  STARTING: "Starting workspace",
  RESTARTING: "Restarting workspace",
  READY: "Workspace ready",
  STOPPING: "Stopping workspace",
  STOPPED: "Workspace stopped",
  TERMINATING: "Removing workspace",
  TERMINATED: "Workspace deleted",
  INTERRUPTED: "Workspace interrupted",
  FAILED: "Workspace failed",
};

export function lifecycleLabel(instance: Deployment) {
  if (instance.status === "READY" && instance.workspace?.supported_tools.application)
    return canOpen(instance, "application") ? "Application ready" : "Application unavailable";
  return messages[instance.status] ?? "Checking workspace status";
}

export function currentRate(instance: Deployment) {
  if (instance.status === "STOPPED")
    return instance.current_hourly_estimate_usd ?? instance.pricing.stopped_totals.per_hour_usd;
  if (instance.status === "STARTING" || instance.status === "INTERRUPTED")
    return instance.current_hourly_estimate_usd ?? null;
  if (instance.status === "READY" || instance.status === "STOPPING")
    return instance.current_hourly_estimate_usd ?? instance.hourly_estimate_usd;
  return null;
}

// A delayed GET or reconnect snapshot cannot undo a later lifecycle event.
// A completed deletion is irreversible, even when timestamps have equal precision.
export function reconcileDeployment(previous: Deployment, next: Deployment) {
  if (previous.id !== next.id) return next;
  if (previous.status === "TERMINATED" && next.status !== "TERMINATED") return previous;
  if (previous.status === "TERMINATING" && !["TERMINATING", "TERMINATED", "FAILED"].includes(next.status)) return previous;
  const before = parseTimestamp(previous.updated_at), after = parseTimestamp(next.updated_at);
  if (before && after && after < before) return previous;
  return next;
}

export function applyLifecycle(instance: Deployment, event: LifecycleEventPayload) {
  if (event.deployment_id !== instance.id || event.status === instance.status) return instance;
  // Events carry no tool grants or rates. Wait for the complete projection.
  const workspace = instance.workspace;
  return reconcileDeployment(instance, {
    ...instance, status: event.status, status_reason: event.status_reason,
    updated_at: event.updated_at ?? instance.updated_at, ready_at: event.ready_at ?? instance.ready_at,
    terminated_at: event.terminated_at ?? instance.terminated_at, current_hourly_estimate_usd: undefined,
    workspace: workspace && {...workspace, available:false, reason:"",
      tools:{application:false, terminal:false, files:false, jupyter:false}},
  });
}

export function reconcileList(previous: {instances: Deployment[]}, next: {instances: Deployment[]}) {
  const saved = new Map(previous.instances.map(item => [item.id, item]));
  return {instances: next.instances.map(item => reconcileDeployment(saved.get(item.id) ?? item, item))};
}
