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
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [loading, setLoading] = useState(Boolean(path));
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    if (!path) {
      setLoading(false);
      return;
    }
    let active = true;
    setLoading(true);
    setError(null);
    api<T>(path)
      .then((value) => {
        if (active) setData(value);
      })
      .catch((caught: unknown) => {
        if (!active) return;
        setError(
          caught instanceof ApiError
            ? caught
            : new ApiError(0, "UNKNOWN", "Unexpected application error")
        );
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
  return { data, error, loading, reload };
}
