import { api } from '../lib/api';
import type { DetectionRule, DetectionRuleUpdate } from '../types/api';

export async function listRules(orgId: string): Promise<DetectionRule[]> {
  return api.get<DetectionRule[]>(`/api/v1/organizations/${orgId}/rules`);
}

export async function updateRule(
  orgId: string,
  ruleId: string,
  patch: DetectionRuleUpdate,
): Promise<DetectionRule> {
  return api.patch<DetectionRule>(
    `/api/v1/organizations/${orgId}/rules/${ruleId}`,
    patch,
  );
}