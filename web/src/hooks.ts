import { useCallback, useEffect, useMemo, useState } from "react";
import { api, ApiError } from "./api";
import type { TemplateCatalogResponse } from "./types";

export function useApi<T>(
  path: string | null,
  dependencies: unknown[] = [],
): {
  data: T | null;
  error: ApiError | null;
  loading: boolean;
  reload: () => void;
} {
  const [result, setResult] = useState<{
    path: string;
    data: T | null;
    error: ApiError | null;
  } | null>(null);
  const [loading, setLoading] = useState(Boolean(path));
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    if (!path) {
      setLoading(false);
      return;
    }
    let active = true;
    setLoading(true);
    api<T>(path)
      .then((value) => {
        if (active) {
          setResult({ path, data: value, error: null });
        }
      })
      .catch((caught: unknown) => {
        if (!active) return;
        setResult({
          path,
          data: null,
          error:
            caught instanceof ApiError
              ? caught
              : new ApiError(0, "UNKNOWN", "Unexpected application error"),
        });
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
    // The caller supplies the request dependencies explicitly.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, revision, ...dependencies]);

  const reload = useCallback(() => setRevision((value) => value + 1), []);
  const current = result?.path === path ? result : null;
  return {
    data: path ? (current?.data ?? null) : null,
    error: path ? (current?.error ?? null) : null,
    loading: Boolean(path) && (!current || loading),
    reload,
  };
}

// A host qualification can be broader than the active template's own limits.
// The configuration endpoint requires both. Never widen either in the UI.
export function useOfferTemplates(offerId: string | undefined, count: number) {
  const request = useApi<TemplateCatalogResponse>(
    offerId
      ? `/api/v1/public/templates?offer_id=${encodeURIComponent(offerId)}&gpu_count=${count}`
      : null,
  );
  const data = useMemo(() => {
    const catalog = request.data;
    if (
      !catalog ||
      catalog.offer_id !== offerId ||
      catalog.gpu_count !== count
    ) {
      return null;
    }
    return {
      ...catalog,
      templates: catalog.templates.map((template) => {
        if (
          !template.compatible ||
          (count >= template.min_gpu_count && count <= template.max_gpu_count)
        ) {
          return template;
        }
        return {
          ...template,
          compatible: false,
          deployable_for_current_account: false,
          disabled_reason: `Choose ${template.min_gpu_count}–${template.max_gpu_count} GPUs for this environment, or select a different template.`,
        };
      }),
    };
  }, [request.data, offerId, count]);
  return { ...request, data };
}
