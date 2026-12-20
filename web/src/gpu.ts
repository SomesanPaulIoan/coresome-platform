export function gpuModelName(model: string): string {
  return model.replace("NVIDIA GeForce ", "");
}

export type GpuModelCount = {
  model: string;
  count: number;
};

export function formatGpuModels(
  models: GpuModelCount[] | undefined,
  fallbackModel: string,
  fallbackCount = 1,
): string {
  if (models && models.length > 0) {
    return models
      .map((item) => `${item.count} × ${gpuModelName(item.model)}`)
      .join(" + ");
  }
  return `${fallbackCount} × ${gpuModelName(fallbackModel)}`;
}

export function formatQuoteGpuBreakdown(
  breakdown:
    | Array<{
        model: string;
      }>
    | undefined,
): string {
  if (!breakdown || breakdown.length === 0) return "";
  const counts = new Map<string, number>();
  for (const item of breakdown) {
    const model = gpuModelName(item.model);
    counts.set(model, (counts.get(model) ?? 0) + 1);
  }
  return Array.from(counts.entries())
    .map(([model, count]) => `${count} × ${model}`)
    .join(" + ");
}
