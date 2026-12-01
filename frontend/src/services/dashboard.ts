import { api } from '../lib/api';
import type { DashboardOverview } from '../types/api';

export async function fetchDashboard(orgId: string): Promise<DashboardOverview> {
  return api.get<DashboardOverview>(`/api/v1/organizations/${orgId}/dashboard`);
}