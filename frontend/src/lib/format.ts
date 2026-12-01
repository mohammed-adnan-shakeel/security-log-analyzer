// ---------------------------------------------------------------------------
// Date formatting
// ---------------------------------------------------------------------------

/**
 * Full date + time in the user's locale.
 * Returns '—' for null/undefined/empty string/unparseable input.
 */
export function formatAbsolute(iso: string | null | undefined): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '—';
  return d.toLocaleString(undefined, {
    year: 'numeric',
    month: 'short',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  });
}

/**
 * Relative time: "just now", "42s ago", "5m ago", "3h ago", "2d ago",
 * or absolute date when older than 30 days.
 * Future timestamps (client/server clock drift) → "just now" rather than
 * a negative duration.
 * Returns '—' for null/undefined/empty string/unparseable input.
 */
export function formatRelative(iso: string | null | undefined): string {
  if (!iso) return '—';
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) return '—';

  const diff = Date.now() - then;
  if (diff < 0) return 'just now'; // future — clock skew, not a bug to expose

  const sec = Math.floor(diff / 1000);
  if (sec < 5) return 'just now';
  if (sec < 60) return `${sec}s ago`;

  const min = Math.floor(sec / 60);
  if (min < 60) return `${min}m ago`;

  const hr = Math.floor(min / 60);
  if (hr < 24) return `${hr}h ago`;

  const day = Math.floor(hr / 24);
  if (day < 30) return `${day}d ago`;

  return new Date(iso).toLocaleDateString();
}

// ---------------------------------------------------------------------------
// Number formatting
// ---------------------------------------------------------------------------

/**
 * Compact number: "42", "1.2k", "3.4M".
 * NaN / Infinity (arithmetic overflow, missing data) → '—'.
 */
export function formatNumber(n: number): string {
  if (!Number.isFinite(n)) return '—';
  if (n < 1000) return String(n);
  if (n < 1_000_000) return `${(n / 1000).toFixed(1)}k`;
  return `${(n / 1_000_000).toFixed(1)}M`;
}

/**
 * Human duration: "45s", "5m", "2h", "3d".
 * Negative or non-finite seconds → '—'.
 */
export function formatDuration(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds < 0) return '—';
  if (seconds < 60) return `${seconds}s`;
  if (seconds < 3600) return `${Math.round(seconds / 60)}m`;
  if (seconds < 86400) return `${Math.round(seconds / 3600)}h`;
  return `${Math.round(seconds / 86400)}d`;
}

// ---------------------------------------------------------------------------
// String formatting
// ---------------------------------------------------------------------------

/**
 * Truncate string to `n` characters, appending an ellipsis only when the
 * input is strictly longer. Returns '' for null/undefined.
 */
export function truncate(s: string | null | undefined, n = 80): string {
  if (!s) return '';
  return s.length > n ? `${s.slice(0, n)}…` : s;
}