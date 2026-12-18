import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "./api";

export function useApi<T>(
  path: string | null,
  dependencies: unknown[] = []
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
              : new ApiError(0, "UNKNOWN", "Unexpected application error")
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
    data: path ? current?.data ?? null : null,
    error: path ? current?.error ?? null : null,
    loading: Boolean(path) && (!current || loading),
    reload
  };
}
