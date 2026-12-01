import { api } from '../lib/api';
import type { IngestionBatch, UploadResponse } from '../types/api';

export type UploadFormat = 'auto' | 'linux_auth' | 'json' | 'csv';

export async function uploadLog(
  orgId: string,
  file: File,
  format: UploadFormat,
  sourceHostname?: string,
): Promise<UploadResponse> {
  const fd = new FormData();
  fd.append('file', file);
  fd.append('format', format);
  if (sourceHostname) fd.append('source_hostname', sourceHostname);
  return api.upload<UploadResponse>(
    `/api/v1/ingest/organizations/${orgId}/upload`,
    fd,
  );
}

export async function listBatches(orgId: string): Promise<IngestionBatch[]> {
  return api.get<IngestionBatch[]>(
    `/api/v1/ingest/organizations/${orgId}/batches`,
  );
}