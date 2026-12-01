import { api } from '../lib/api';
import { toQueryString } from '../lib/query';
import type {
  Alert,
  AlertListResponse,
  AlertStatus,
  AlertStatusUpdate,
  AlertTimeline,
  Severity,
} from '../types/api';

export interface AlertQuery {
  limit?: number;
  offset?: number;
  status?: AlertStatus;
  severity?: Severity;
  rule_code?: string;
  source_ip?: string;
  username?: string;
  /** ISO-8601 UTC */
  since?: string;
  /** ISO-8601 UTC */
  until?: string;
}

export async function listAlerts(
  orgId: string,
  query: AlertQuery = {},
): Promise<AlertListResponse> {
  return api.get<AlertListResponse>(
    `/api/v1/organizations/${orgId}/alerts${toQueryString({ ...query })}`,
  );
}

export async function getAlert(orgId: string, alertId: string): Promise<Alert> {
  return api.get<Alert>(`/api/v1/organizations/${orgId}/alerts/${alertId}`);
}

export async function getAlertTimeline(
  orgId: string,
  alertId: string,
): Promise<AlertTimeline> {
  return api.get<AlertTimeline>(
    `/api/v1/organizations/${orgId}/alerts/${alertId}/timeline`,
  );
}

/**
 * Note: `AlertStatusUpdate` intentionally excludes `'new'` — the backend
 * only permits the four transition targets after initial creation.
 */
export async function updateAlertStatus(
  orgId: string,
  alertId: string,
  status: AlertStatusUpdate,
): Promise<Alert> {
  return api.patch<Alert>(`/api/v1/organizations/${orgId}/alerts/${alertId}`, {
    status,
  });
}