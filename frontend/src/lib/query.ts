/**
 * Serialize a flat object to a querystring.
 * Skips null, undefined, and empty string — those indicate "no filter".
 * Values are encoded; keys are encoded; result starts with '?'.
 * Returns '' when no keys survive.
 */
export function toQueryString(
  params: Record<string, string | number | undefined | null>,
): string {
  const parts: string[] = [];
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === '') continue;
    parts.push(`${encodeURIComponent(key)}=${encodeURIComponent(String(value))}`);
  }
  return parts.length > 0 ? `?${parts.join('&')}` : '';
}