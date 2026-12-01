// TypeScript mirrors of backend Pydantic response/request schemas.
// Verified against backend/app/schemas/*.ts equivalents per phase.
// When backend contracts change, update this file — nothing else.
//
// NOT INCLUDED (endpoint doesn't exist yet):
//   DashboardOverviewResponse — added in Phase 6.3 with the backend endpoint.

// ---------------------------------------------------------------------------
// Auth (backend/app/schemas/auth.py)
// ---------------------------------------------------------------------------
export interface User {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
}

export interface TokenPair {
  access_token: string;
  refresh_token: string;
  token_type: string;
}

// ---------------------------------------------------------------------------
// Organizations (backend/app/schemas/organization.py)
// ---------------------------------------------------------------------------
export type OrgRole = 'admin' | 'analyst';

export interface Organization {
  id: string;
  name: string;
  created_at: string;
  role: OrgRole;
}

export interface Member {
  user_id: string;
  email: string;
  full_name: string;
  role: OrgRole;
  created_at: string;
}

// ---------------------------------------------------------------------------
// Events (backend/app/schemas/event.py)
// ---------------------------------------------------------------------------
export type Severity = 'info' | 'low' | 'medium' | 'high' | 'critical';

export type EventType =
  | 'authentication_success'
  | 'authentication_failure'
  | 'authentication_failure_invalid_user'
  | 'authorization_failure'
  | 'privilege_change'
  | 'session_started'
  | 'session_ended'
  | 'informational'
  | 'unknown';

export interface SecurityEvent {
  id: string;
  event_uid: string;
  event_timestamp: string;
  received_at: string;
  event_type: EventType;
  source_ip: string | null;
  destination_ip: string | null;
  username: string | null;
  hostname: string | null;
  service: string | null;
  severity: Severity;
  message: string | null;
  normalized_data: Record<string, unknown>;
}

export interface EventListResponse {
  items: SecurityEvent[];
  total: number;
  limit: number;
  offset: number;
}

// ---------------------------------------------------------------------------
// Ingestion (backend/app/schemas/ingestion.py)
// ---------------------------------------------------------------------------
export type IngestionStatus = 'processing' | 'completed' | 'partial' | 'failed';

export interface IngestionBatch {
  id: string;
  batch_uid: string;
  kind: string;
  filename: string | null;
  received_count: number;
  accepted_count: number;
  rejected_count: number;
  status: IngestionStatus;
  error_message: string | null;
  received_at: string;
  completed_at: string | null;
}

export interface UploadResponse {
  batch: IngestionBatch;
  error_sample: string[];
}

// ---------------------------------------------------------------------------
// Sources (backend/app/schemas/source.py)
// ---------------------------------------------------------------------------
export type SourceStatus = 'never_connected' | 'online' | 'offline';

export interface MonitoringSource {
  id: string;
  name: string;
  hostname: string | null;
  platform: string | null;
  agent_version: string | null;
  status: SourceStatus;
  last_heartbeat: string | null;
  last_event_at: string | null;
  created_at: string;
}

export interface IssuedCredential {
  credential_id: string;
  key: string;
  key_prefix: string;
  created_at: string;
}

export interface SourceCreateResponse {
  source: MonitoringSource;
  initial_credential: IssuedCredential;
}

export interface CredentialMetadata {
  id: string;
  key_prefix: string;
  created_at: string;
  revoked_at: string | null;
}

// ---------------------------------------------------------------------------
// Alerts (backend/app/schemas/alert.py)
// ---------------------------------------------------------------------------
export type AlertStatus =
  | 'new'
  | 'acknowledged'
  | 'investigating'
  | 'resolved'
  | 'false_positive';

export type AlertStatusUpdate =
  | 'acknowledged'
  | 'investigating'
  | 'resolved'
  | 'false_positive';

export interface Alert {
  id: string;
  rule_id: string;
  rule_code: string;
  title: string;
  description: string | null;
  severity: Severity;
  status: AlertStatus;
  source_ip: string | null;
  username: string | null;
  first_seen: string;
  last_seen: string;
  event_count: number;
  created_at: string;
  updated_at: string;
}

export interface AlertListResponse {
  items: Alert[];
  total: number;
  limit: number;
  offset: number;
}

export interface AlertTimelineItem {
  event: SecurityEvent;
  linked_at: string;
}

export interface AlertTimeline {
  alert: Alert;
  items: AlertTimelineItem[];
}

// ---------------------------------------------------------------------------
// Detection rules (backend/app/schemas/detection_rule.py)
// ---------------------------------------------------------------------------
export interface DetectionRule {
  id: string;
  rule_code: string;
  name: string;
  description: string | null;
  threshold: number;
  time_window_seconds: number;
  severity: Severity;
  attack_technique: string | null;
  enabled: boolean;
  created_at: string;
  updated_at: string;
}

export interface DetectionRuleUpdate {
  enabled?: boolean;
  threshold?: number;
  time_window_seconds?: number;
  severity?: Severity;
}


// ---------------------------------------------------------------------------
// Dashboard (backend/app/schemas/dashboard.py) — added in Phase 6.3
// ---------------------------------------------------------------------------
export interface TrendBucket {
  bucket: string;
  count: number;
}

export interface IpCount {
  ip: string;
  count: number;
}

export interface DashboardOverview {
  total_events: number;
  total_alerts: number;
  open_alerts: number;
  alerts_by_severity: Record<Severity, number>;
  events_last_24h: number;
  sources_total: number;
  sources_online: number;
  top_source_ips: IpCount[];
  event_trend: TrendBucket[];
  recent_alerts: Alert[];
}