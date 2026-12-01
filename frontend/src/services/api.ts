const API_BASE = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000';

export async function fetchHealth(): Promise<{
  status: string;
  app: string;
  version: string;
  environment: string;
}> {
  const res = await fetch(`${API_BASE}/api/v1/health`);
  if (!res.ok) throw new Error(`Health check failed: ${res.status}`);
  return res.json();
}

export async function fetchReadiness(): Promise<{
  status: string;
  database: string;
}> {
  const res = await fetch(`${API_BASE}/api/v1/health/ready`);
  return res.json();
}