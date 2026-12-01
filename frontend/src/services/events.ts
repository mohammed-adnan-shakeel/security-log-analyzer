import { api } from '../lib/api';
import { toQueryString } from '../lib/query';
import type { EventListResponse, EventType, Severity } from '../types/api';

export interface EventQuery {
  limit?: number;
  offset?: number;
  event_type?: EventType;
  source_ip?: string;
  username?: string;
  /** ISO-8601 UTC (e.g. 2026-11-30T00:00:00Z) */
  since?: string;
  /** ISO-8601 UTC */
  until?: string;
  severity?: Severity;
}

export async function listEvents(
  orgId: string,
  query: EventQuery = {},
): Promise<EventListResponse> {
  return api.get<EventListResponse>(
    `/api/v1/organizations/${orgId}/events${toQueryString({ ...query })}`,
  );
}