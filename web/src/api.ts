import { activityLabel, track } from "./operations";
import { formatUtcDateTime } from "./datetime";

export class ApiError extends Error {
  status: number;
  code: string;
  details: Record<string, unknown>;
  requestId: string;

  constructor(
    status: number,
    code: string,
    message: string,
    details: Record<string, unknown> = {},
    requestId = ""
  ) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
    this.requestId = requestId;
  }
}

export function apiErrorTitle(error: ApiError | null, fallback = "Something went wrong"): string {
  if (!error) return fallback;
  if (error.status === 0) return "Connection problem";
  if (error.status === 401) return "Sign in required";
  if (error.status === 403) {
    return error.code === "MFA_STEP_UP_REQUIRED"
      ? "MFA confirmation required"
      : "Permission required";
  }
  if (error.status === 404) return "Not available on this origin";
  if (error.status === 429) return "Please wait and try again";
  if (error.status >= 500) return "Service temporarily unavailable";
  return fallback;
}

function cookie(name: string): string {
  const prefix = encodeURIComponent(name) + "=";
  for (const part of document.cookie.split(";")) {
    const trimmed = part.trim();
    if (trimmed.startsWith(prefix)) {
      return decodeURIComponent(trimmed.slice(prefix.length));
    }
  }
  return "";
}

type RequestOptions = {
  method?: "GET" | "POST" | "PUT" | "DELETE";
  body?: unknown;
  idempotencyKey?: string;
  allowMfaStepUp?: boolean;
  signal?: AbortSignal;
};

type MfaStepUpContext = {
  message: string;
  validForSeconds: number;
};

type MfaStepUpHandler = (context: MfaStepUpContext) => Promise<boolean>;

let mfaStepUpHandler: MfaStepUpHandler | null = null;
let pendingMfaStepUp: Promise<boolean> | null = null;

export function registerMfaStepUpHandler(
  handler: MfaStepUpHandler
): () => void {
  mfaStepUpHandler = handler;
  return () => {
    if (mfaStepUpHandler === handler) mfaStepUpHandler = null;
  };
}

function requestMfaStepUp(error: ApiError): Promise<boolean> {
  if (!mfaStepUpHandler) return Promise.resolve(false);
  if (!pendingMfaStepUp) {
    const handler = mfaStepUpHandler;
    pendingMfaStepUp = handler({
      message: error.message,
      validForSeconds:
        typeof error.details.mfa_valid_for_seconds === "number"
          ? error.details.mfa_valid_for_seconds
          : 600
    }).finally(() => {
      pendingMfaStepUp = null;
    });
  }
  return pendingMfaStepUp;
}

async function performRequest<T>(
  path: string,
  options: RequestOptions
): Promise<T> {
  const method = options.method ?? "GET";
  const headers: Record<string, string> = {
    Accept: "application/json"
  };
  if (method !== "GET") {
    headers["X-CSRF-Token"] = cookie("coresome_csrf");
  }
  if (options.body !== undefined) {
    headers["Content-Type"] = "application/json";
  }
  if (options.idempotencyKey) {
    headers["Idempotency-Key"] = options.idempotencyKey;
  }
  let response: Response;
  try {
    response = await fetch(path, {
      method,
      headers,
      credentials: "same-origin",
      signal: options.signal,
      body:
        options.body === undefined ? undefined : JSON.stringify(options.body)
    });
  } catch {
    throw new ApiError(
      0,
      "NETWORK_ERROR",
      "Coresome could not be reached. Check your connection and try again."
    );
  }
  const raw = await response.text();
  let payload: Record<string, unknown> | null = null;
  if (raw) {
    try {
      const parsed: unknown = JSON.parse(raw);
      if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
        payload = parsed as Record<string, unknown>;
      }
    } catch {
      payload = null;
    }
  }
  if (!response.ok) {
    const requestId =
      typeof payload?.request_id === "string" ? payload.request_id : "";
    let code =
      typeof payload?.error === "string" ? payload.error : "REQUEST_FAILED";
    let message =
      typeof payload?.message === "string"
        ? payload.message
        : response.status === 401
          ? "Your session has expired. Sign in again to continue."
          : response.status === 403
            ? "Your account does not have permission for this action."
            : response.status === 404
              ? "This feature is not available on the current Coresome origin."
              : response.status === 429
                ? "Too many requests were sent. Wait briefly and try again."
                : response.status >= 500
                  ? "Coresome's backend is temporarily unavailable. Try again shortly."
                  : "The request could not be completed.";
    if (code === "AUTH_REQUIRED") {
      message = "Your session has expired. Sign in again to continue.";
    }
    if (requestId) {
      message = `${message} Reference: ${requestId}.`;
    }
    throw new ApiError(
      response.status,
      code,
      message,
      payload ?? {},
      requestId
    );
  }
  return payload as T;
}

export async function api<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const method = options.method ?? "GET";
  if (method === "GET" && /^\/api\/v1\/instances\/dep-[a-z0-9-]+(?:\/inference)?$/.test(path)) {
    try {
      return await authenticatedRequest<T>(path, options);
    } catch (error) {
      // A network change can drop the lifecycle snapshot and its detail request together.
      // Retry the read once. Never replay a mutation or a server denial.
      if (!(error instanceof ApiError) || error.code !== "NETWORK_ERROR" || error.status !== 0 || options.signal?.aborted) throw error;
      await new Promise((resolve) => setTimeout(resolve, 750));
      if (options.signal?.aborted) throw error;
      return authenticatedRequest<T>(path, options);
    }
  }
  if (method === "GET" || typeof window === "undefined") return authenticatedRequest<T>(path, options);
  // A lifecycle POST only acknowledges the request. The instance page shows
  // progress from the deployment state until the host confirms completion.
  if (method === "POST" && /^\/api\/v1\/instances\/[^/]+\/(start|stop|restart|terminate)$/.test(path))
    return authenticatedRequest<T>(path, options);
  const finish = track(activityLabel(path, method));
  try {
    const result = await authenticatedRequest<T>(path, options);
    finish("complete");
    return result;
  } catch (error) {
    finish(options.signal?.aborted ? "cancelled" : "failed");
    throw error;
  }
}

async function authenticatedRequest<T>(
  path: string,
  options: RequestOptions = {}
): Promise<T> {
  try {
    return await performRequest<T>(path, options);
  } catch (error) {
    if (
      error instanceof ApiError &&
      error.code === "MFA_STEP_UP_REQUIRED" &&
      options.allowMfaStepUp !== false &&
      (await requestMfaStepUp(error))
    ) {
      return performRequest<T>(path, options);
    }
    throw error;
  }
}

export function formatUsd(value: number, digits = 2): string {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: Math.min(2, digits),
    maximumFractionDigits: digits
  }).format(value);
}

export function formatDate(
  value: string | number | null | undefined,
  fallback = "—"
): string {
  return formatUtcDateTime(value, fallback);
}

export function formatDuration(seconds: number): string {
  if (seconds < 60) return `${Math.round(seconds)}s`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m ${Math.round(seconds % 60)}s`;
  return `${Math.floor(seconds / 3600)}h ${Math.floor((seconds % 3600) / 60)}m`;
}

export function formatBytes(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  const units = ["B", "KiB", "MiB", "GiB", "TiB"];
  let current = value;
  let index = 0;
  while (current >= 1024 && index < units.length - 1) {
    current /= 1024;
    index += 1;
  }
  return `${current.toFixed(index >= 3 ? 1 : 0)} ${units[index]}`;
}

export function newIdempotencyKey(): string {
  if (crypto.randomUUID) return crypto.randomUUID();
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  return Array.from(bytes, (value) => value.toString(16).padStart(2, "0")).join("");
}
