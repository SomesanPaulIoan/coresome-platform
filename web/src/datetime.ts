export type TimestampInput = string | number | null | undefined;

const NUMERIC_TIMESTAMP = /^[+-]?(?:\d+(?:\.\d+)?|\.\d+)$/;

// Coresome APIs historically exposed SQLite Unix seconds, while a few older
// clients and records used Unix milliseconds or ISO strings. Accept all three
// shapes explicitly and fail closed to an unavailable date.
export function parseTimestamp(value: TimestampInput): Date | null {
  if (value === null || value === undefined) return null;

  let numeric: number | null = null;
  if (typeof value === "number") {
    numeric = value;
  } else {
    const trimmed = value.trim();
    if (!trimmed) return null;
    if (NUMERIC_TIMESTAMP.test(trimmed)) {
      numeric = Number(trimmed);
    } else {
      const parsed = Date.parse(trimmed);
      return Number.isFinite(parsed) ? new Date(parsed) : null;
    }
  }

  if (numeric === null || !Number.isFinite(numeric)) return null;
  const milliseconds = Math.abs(numeric) >= 1_000_000_000_000
    ? numeric
    : numeric * 1000;
  const date = new Date(milliseconds);
  return Number.isFinite(date.getTime()) ? date : null;
}

export function formatUtcDateTime(
  value: TimestampInput,
  fallback = "—",
): string {
  const date = parseTimestamp(value);
  if (!date) return fallback;
  return new Intl.DateTimeFormat("en-GB", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "UTC",
    timeZoneName: "short",
  }).format(date);
}
