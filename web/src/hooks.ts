import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, ApiError } from "./api";
import type { Deployment, TemplateCatalogResponse } from "./types";

export function useApi<T>(
  path: string | null,
  dependencies: unknown[] = [],
  reconcile?: (previous: T, next: T) => T,
): {
  data: T | null;
  error: ApiError | null;
  loading: boolean;
  reload: () => void;
  setData: (value: T) => void;
  update: (apply: (current: T) => T) => void;
} {
  const [result, setResult] = useState<{
    path: string;
    data: T | null;
    error: ApiError | null;
  } | null>(null);
  const [loading, setLoading] = useState(Boolean(path));
  const [revision, setRevision] = useState(0);

  const receive = useCallback((value: T) => {
    if (!path) return;
    setResult(previous => ({
      path, error: null,
      data: reconcile && previous?.path === path && previous.data != null
        ? reconcile(previous.data, value) : value,
    }));
  }, [path, reconcile]);
  const update = useCallback((apply: (current: T) => T) => {
    setResult(previous => previous?.path === path && previous.data != null
      ? {...previous, data: apply(previous.data)} : previous);
  }, [path]);

  useEffect(() => {
    if (!path) {
      setLoading(false);
      return;
    }
    const request = new AbortController();
    setLoading(true);
    api<T>(path, { signal: request.signal })
      .then((value) => {
        if (!request.signal.aborted) {
          receive(value);
        }
      })
      .catch((caught: unknown) => {
        if (request.signal.aborted) return;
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
        if (!request.signal.aborted) setLoading(false);
      });
    return () => {
      request.abort();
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
    setData: receive,
    update,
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

export type LifecycleEventPayload = {
  event_id: number;
  deployment_id: string;
  status: string;
  status_reason: string;
  updated_at: string | null;
  ready_at: string | null;
  terminated_at: string | null;
};

export type LifecycleSnapshotPayload = {
  instances: Deployment[];
  event_cursor: number;
};

// Authenticated SSE drives near-real-time updates. EventSource reconnects on
// transient network failures; while it is unavailable, bounded polling keeps
// the UI current and focus/online events force an immediate synchronization.
export function useInstanceEvents(options: {
  enabled?: boolean;
  transitional?: boolean;
  onSnapshot?: (snapshot: LifecycleSnapshotPayload) => void;
  onLifecycle?: (event: LifecycleEventPayload) => void;
  poll: () => void | Promise<void>;
}): { connected: boolean } {
  const { enabled = true, transitional = false, onSnapshot, onLifecycle, poll } =
    options;
  const [connected, setConnected] = useState(false);
  const transitionalRef = useRef(transitional);
  const snapshotRef = useRef(onSnapshot);
  const lifecycleRef = useRef(onLifecycle);
  const pollRef = useRef(poll);
  const rescheduleFallbackRef = useRef<(() => void) | null>(null);
  const lastEventIdRef = useRef(0);
  transitionalRef.current = transitional;
  snapshotRef.current = onSnapshot;
  lifecycleRef.current = onLifecycle;
  pollRef.current = poll;

  useEffect(() => {
    rescheduleFallbackRef.current?.();
  }, [transitional]);

  useEffect(() => {
    if (!enabled) return;
    let stopped = false;
    let fallbackTimer: number | null = null;
    let source: EventSource | null = null;

    const scheduleFallback = () => {
      if (stopped || fallbackTimer !== null) return;
      fallbackTimer = window.setTimeout(() => {
        fallbackTimer = null;
        if (stopped || (source && source.readyState === EventSource.OPEN)) return;
        Promise.resolve(pollRef.current()).finally(scheduleFallback);
      }, transitionalRef.current ? 2_500 : 12_000);
    };

    rescheduleFallbackRef.current = () => {
      if (fallbackTimer === null) return;
      window.clearTimeout(fallbackTimer);
      fallbackTimer = null;
      scheduleFallback();
    };
    if (typeof EventSource !== "undefined") {
      source = new EventSource("/api/v1/instances/events", { withCredentials: true });
    }
    scheduleFallback();
    source?.addEventListener("open", () => {
      setConnected(true);
      if (fallbackTimer !== null) {
        window.clearTimeout(fallbackTimer);
        fallbackTimer = null;
      }
    });
    source?.addEventListener("snapshot", (raw) => {
      if (raw instanceof MessageEvent) {
        try {
          const snapshot = JSON.parse(raw.data) as LifecycleSnapshotPayload;
          const cursor = Number(snapshot.event_cursor) || 0;
          if (cursor < lastEventIdRef.current) return;
          lastEventIdRef.current = cursor;
          snapshotRef.current?.(snapshot);
        } catch {
          // The next poll or reconnect snapshot restores authoritative state.
        }
      }
    });
    source?.addEventListener("lifecycle", (raw) => {
      if (raw instanceof MessageEvent) {
        try {
          const event = JSON.parse(raw.data) as LifecycleEventPayload;
          const eventId = Number(event.event_id) || 0;
          if (eventId && eventId <= lastEventIdRef.current) return;
          lastEventIdRef.current = Math.max(lastEventIdRef.current, eventId);
          lifecycleRef.current?.(event);
        } catch {
          // Ignore a malformed advisory event and let authoritative sync repair.
        }
      }
    });
    source?.addEventListener("error", () => {
      setConnected(false);
      // EventSource reconnects automatically; polling covers the outage.
      scheduleFallback();
    });

    const sync = () => {
      if (!document.hidden) void pollRef.current();
    };
    window.addEventListener("focus", sync);
    window.addEventListener("online", sync);
    document.addEventListener("visibilitychange", sync);
    return () => {
      stopped = true;
      rescheduleFallbackRef.current = null;
      source?.close();
      if (fallbackTimer !== null) window.clearTimeout(fallbackTimer);
      window.removeEventListener("focus", sync);
      window.removeEventListener("online", sync);
      document.removeEventListener("visibilitychange", sync);
    };
  }, [enabled]);

  return { connected };
}

export function useAutomaticInstanceName(
  templateId: string,
  enabled: boolean,
): {
  name: string;
  suggestedName: string;
  reservationToken: string;
  loading: boolean;
  error: string;
  setName: (value: string) => void;
  retry: () => void;
} {
  const [revision, setRevision] = useState(0);
  const [allocation, setAllocation] = useState<{
    templateId: string;
    name: string;
    token: string;
  }>({ templateId: "", name: "", token: "" });
  const [nameValue, setNameValue] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!enabled || !templateId) return;
    if (allocation.templateId === templateId && allocation.name) return;
    let active = true;
    setNameValue("");
    setLoading(true);
    setError("");
    api<{
      name: string;
      reservation_token: string;
    }>("/api/v1/instance-names", {
      method: "POST",
      body: { template_id: templateId },
    })
      .then((result) => {
        if (!active) return;
        setAllocation({
          templateId,
          name: result.name,
          token: result.reservation_token,
        });
        setNameValue(result.name);
      })
      .catch((caught: unknown) => {
        if (!active) return;
        setError(
          caught instanceof ApiError
            ? caught.message
            : "The suggested instance name could not be loaded.",
        );
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [enabled, templateId, revision, allocation.templateId, allocation.name]);

  const suggestedName =
    allocation.templateId === templateId ? allocation.name : "";
  return {
    name:
      allocation.templateId === templateId || error ? nameValue : "",
    suggestedName,
    reservationToken:
      allocation.templateId === templateId ? allocation.token : "",
    loading,
    error,
    setName: setNameValue,
    retry: () => setRevision((value) => value + 1),
  };
}
