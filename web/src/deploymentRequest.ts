import { api } from "./api";
import type { PricingQuote } from "./types";

export function submitQuotedDeployment({
  quote, offerId, template, count, model, configuration, gpuModel, automaticName,
  requireStudio = false, idempotencyKey, sshKey = "", env = {},
}: {
  quote: PricingQuote;
  offerId: string;
  template: string;
  count: number;
  model?: string;
  configuration?: string;
  gpuModel?: string;
  requireStudio?: boolean;
  automaticName: { name: string; suggestedName: string; reservationToken: string };
  idempotencyKey: string;
  sshKey?: string;
  env?: Record<string, string>;
}) {
  const name = automaticName.name.trim();
  const automatic = Boolean(automaticName.reservationToken && name === automaticName.suggestedName);
  return api<{ id: string }>("/api/v1/instances", {
    method: "POST",
    idempotencyKey,
    body: {
      name,
      name_source: automatic ? "automatic" : "custom",
      name_reservation_token: automatic ? automaticName.reservationToken : "",
      offer_id: offerId,
      gpu_count: count,
      template_id: template,
      model_id: model,
      model_configuration_id: configuration,
      ...(requireStudio ? { require_creator_studio: true } : {}),
      gpu_model: gpuModel,
      ssh_key_id: sshKey,
      env,
      ...(quote.resource_limits?.cpu_policy_version === 2 ? {
        vcpus: quote.configuration.vcpus,
        expected_vcpus: quote.configuration.vcpus,
        expected_memory_mb: quote.configuration.memory_mb,
      } : {}),
      storage_gb: quote.configuration.storage_gib,
      expected_storage_gb: quote.configuration.storage_gib,
      expected_policy_version: quote.policy_version,
      expected_pricing_version: quote.pricing_version,
      expected_hourly_usd: quote.totals.per_hour_usd,
      expected_quote_id: quote.quote_id,
      expected_quote_signature: quote.quote_signature,
      quote_signature_expires_at: quote.signature_expires_at,
    },
  });
}
