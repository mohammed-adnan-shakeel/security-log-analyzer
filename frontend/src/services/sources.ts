
import { api } from '../lib/api';
import type {
  CredentialMetadata,
  IssuedCredential,
  MonitoringSource,
  SourceCreateResponse,
} from '../types/api';

export async function listSources(orgId: string): Promise<MonitoringSource[]> {
  return api.get<MonitoringSource[]>(`/api/v1/organizations/${orgId}/sources`);
}

export async function createSource(
  orgId: string,
  payload: { name: string; hostname?: string; platform?: string },
): Promise<SourceCreateResponse> {
  return api.post<SourceCreateResponse>(
    `/api/v1/organizations/${orgId}/sources`,
    payload,
  );
}

export async function deleteSource(
  orgId: string,
  sourceId: string,
): Promise<void> {
  return api.delete(`/api/v1/organizations/${orgId}/sources/${sourceId}`);
}

export async function rotateCredential(
  orgId: string,
  sourceId: string,
): Promise<IssuedCredential> {
  return api.post<IssuedCredential>(
    `/api/v1/organizations/${orgId}/sources/${sourceId}/credentials`,
  );
}

export async function listCredentials(
  orgId: string,
  sourceId: string,
): Promise<CredentialMetadata[]> {
  return api.get<CredentialMetadata[]>(
    `/api/v1/organizations/${orgId}/sources/${sourceId}/credentials`,
  );
}

export async function revokeCredential(
  orgId: string,
  sourceId: string,
  credentialId: string,
): Promise<void> {
  return api.delete(
    `/api/v1/organizations/${orgId}/sources/${sourceId}/credentials/${credentialId}`,
  );
}
