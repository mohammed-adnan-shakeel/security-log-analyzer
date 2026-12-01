import { api } from '../lib/api';
import type { Organization } from '../types/api';

export async function listOrganizations(): Promise<Organization[]> {
  return api.get<Organization[]>('/api/v1/organizations');
}

export async function createOrganization(name: string): Promise<Organization> {
  return api.post<Organization>('/api/v1/organizations', { name });
}